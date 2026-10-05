"""A napi rutin hamis számlával: félméret védekező rezsimben, feltöltés jó rezsimben, és a javított vételi kör
(v6.0: csak a tartási határon belülről vesz - havi fordulón top-N, egyébként top-2N)."""
import datetime as dt

from conftest import PHRASE

FORDULO = dt.date(2026, 10, 5)      # hétfő, a hónap első 7 napján belül: havi forduló (top-N)
KOZBENSO = dt.date(2026, 10, 14)    # szerda: top-2N puffer


def _eligible(e):
    srv = e.srv
    uni = srv.FALLBACK_UNIVERSE
    rank = srv.rank_universe({s: d for s, d in e.data.items() if s in uni}, uni)
    return list(srv.eligible_rank(rank)["symbol"]), rank


def test_felmeret_vedekezo_rezsimben(make_env):
    e = make_env("lendulet", day=KOZBENSO, spy="medve")
    txt = e.srv.run_daily_routine()
    assert "védekező" in txt
    props = e.proposals()
    assert len(props) == 3
    cap_half = e.srv.CFG.max_position_pct * 0.5 * 20_000
    for p in props:
        assert p["size_scale"] == 0.5
        assert p["value_hint"] <= cap_half + 1e-6
        assert p["value_hint"] >= 0.8 * cap_half                 # tényleg a fél méret a korlát, nem valami más
    assert txt.count("FÉL MÉRET") == 3
    # a vételi token is fél méretű, és megjelöli a pozíciót (a későbbi feltöltéshez)
    out = e.srv.prepare_proposal_order(1)
    rec = e.srv.token_get(e.token_of(out))
    assert rec["params"].get("half") is True
    assert rec["params"]["qty"] * rec["params"]["limit"] <= cap_half * 1.01
    res = e.srv.confirm_order(e.token_of(out), PHRASE)
    assert "BEKÜLDVE" in res
    assert props[0]["symbol"] in e.srv.half_positions()


def test_feltoltes_jo_rezsimben(make_env):
    e = make_env("lendulet", day=KOZBENSO, spy="bika")
    sym = "NVDA"
    px = e.px(sym)
    half_qty = int(e.srv.CFG.max_position_pct * 0.5 * 20_000 // px)
    e.ib.add_position(sym, half_qty, avg_cost=px)
    e.ib.add_stop(sym, half_qty, round(px * 0.55, 2))
    e.srv.half_positions_update(add=sym)
    txt = e.srv.run_daily_routine()
    tops = [p for p in e.proposals() if p.get("kind") == "feltöltés"]
    assert [p["symbol"] for p in tops] == [sym], txt
    t = tops[0]
    assert t["held_qty"] == half_qty
    full = e.srv.size_position(20_000, px, e.srv.default_stop(px), 0.0, None)["shares"]
    assert t["qty_hint"] == full - half_qty
    assert "FELTÖLTÉS" in txt
    # a feltöltés tokenje élő árral számol, és a beküldés után a papír kikerül a félméretes listából
    out = e.srv.prepare_proposal_order(t["no"])
    tok = e.token_of(out)
    assert e.srv.token_get(tok)["params"].get("topup") is True
    assert "BEKÜLDVE" in e.srv.confirm_order(tok, PHRASE)
    assert sym not in e.srv.half_positions()


def test_nincs_feltoltes_vedekezo_rezsimben(make_env):
    e = make_env("lendulet", day=KOZBENSO, spy="medve")
    px = e.px("NVDA")
    e.ib.add_position("NVDA", 10, avg_cost=px)
    e.ib.add_stop("NVDA", 10, round(px * 0.55, 2))
    e.srv.half_positions_update(add="NVDA")
    e.srv.run_daily_routine()
    assert not [p for p in e.proposals() if p.get("kind") == "feltöltés"]


def test_veteli_kor_fordulo_napjan_csak_top_n(make_env):
    """Havi forduló (lendulet, top-3): az első három papír közül kettő vehető (a harmadik a szektorlimit miatt
    kimarad), a 4. helyezett NEM kerülhet be - másnap a zárási szabály el is adná."""
    e = make_env("lendulet", day=FORDULO, spy="bika")
    order, _ = _eligible(e)
    secs = [e.srv.sector_of(s) for s in order[:3]]
    assert secs == ["Tech"] * 3, "a teszt feltétele: az első három papír egy szektorban van"
    lim, strict = e.srv.exit_rank_limit()
    assert (lim, strict) == (3, True)
    txt = e.srv.run_daily_routine()
    syms = [p["symbol"] for p in e.proposals()]
    assert syms == order[:2], txt
    assert order[3] not in syms
    assert "csak a top-3-ből veszek" in txt


def test_veteli_kor_regi_hibaja(make_env):
    """A v5.3-as top-3N vételi kör (ellenőrzés): ugyanitt a 4. papírt is javasolta volna, amelyet a forduló zárási
    szabálya azonnal eladásra jelölt. Ez a hiba a v6.0-ban javítva (lásd az előző tesztet)."""
    e = make_env("lendulet", day=FORDULO, spy="bika")
    order, rank = _eligible(e)
    e.srv._entry_pool = lambda c, day=None: 3 * c.top_n            # a régi viselkedés
    e.srv.run_daily_routine()
    syms = [p["symbol"] for p in e.proposals()]
    assert order[3] in syms
    for s in syms:
        e.ib.add_position(s, 1, avg_cost=e.px(s))
    ctx = e.srv.build_context(e.ib, None)
    exits = dict(e.srv.exit_suggestions(ctx, rank, e.srv.market_regime(e.data), e.srv.FALLBACK_UNIVERSE))
    assert order[3] in exits and "első 3 helyéről" in exits[order[3]]


def test_veteli_kor_kozbenso_napon_top_2n(make_env):
    e = make_env("lendulet", day=KOZBENSO, spy="bika")
    order, rank = _eligible(e)
    assert e.srv.exit_rank_limit() == (6, False)
    e.srv.run_daily_routine()
    syms = [p["symbol"] for p in e.proposals()]
    assert syms == [order[0], order[1], order[3]]
    # amit ma vett, arra a zárási szabály nem javasol azonnal zárást
    for s in syms:
        e.ib.add_position(s, 1, avg_cost=e.px(s))
    ctx = e.srv.build_context(e.ib, None)
    exits = e.srv.exit_suggestions(ctx, rank, e.srv.market_regime(e.data), e.srv.FALLBACK_UNIVERSE)
    assert not [k for k, _ in exits if k in syms]


def test_mag_profil_top5_es_etf_mag(make_env):
    e = make_env("mag", day=KOZBENSO, spy="bika")
    order, _ = _eligible(e)
    txt = e.srv.run_daily_routine()
    props = e.proposals()
    assert 1 <= len(props) <= 5
    assert all(order.index(p["symbol"]) < 10 for p in props)        # top-2N = top-10
    assert all(p["value_hint"] <= 0.10 * 20_000 + 1e-6 for p in props)
    assert "ETF-mag" in txt


def test_kill_switch_mellett_nincs_vetel_de_zarasi_javaslat_van(make_env):
    e = make_env("lendulet", day=FORDULO, spy="bika")
    order, _ = _eligible(e)
    weak = order[-1]                                                # a rangsor végéről: a forduló zárást javasol rá
    e.ib.add_position(weak, 10, avg_cost=e.px(weak))
    e.ib.add_stop(weak, 10, round(e.px(weak) * 0.55, 2))
    e.srv.activate_kill_file("teszt")
    txt = e.srv.run_daily_routine()
    assert "KILL SWITCH aktív" in txt
    assert not e.proposals()
    assert f"- {weak}:" in txt and "ZÁRÁSI JAVASLATOK" in txt
