"""Kockázati kapu, jelszavas megerősítés, duplikáció-védelem és zárás (stop törlése / átméretezése) hamis IB-vel."""
import datetime as dt

import pytest

from conftest import PHRASE

NAP = dt.date(2026, 10, 14)


@pytest.fixture
def e(make_env):
    return make_env("lendulet", day=NAP, spy="bika")


def _buy_args(e, sym="NVDA", frac=0.15):
    px = e.px(sym)
    lim = round(px * 1.0002, 2)
    qty = int(frac * 20_000 // lim)
    return sym, qty, lim, round(lim * 0.55, 2)


def _parents(e):
    return [t for t in e.ib.placed if t.order.action == "BUY"]


def test_vetel_jelszoval_bracket(e):
    sym, qty, lim, stop = _buy_args(e)
    out = e.srv.prepare_order(sym, qty, lim, stop)
    assert "VÉTEL ELŐKÉSZÍTVE" in out, out
    tok = e.token_of(out)
    assert not e.ib.placed                                            # előkészítéskor semmi nem megy ki
    assert "Hiányzik a megerősítő jelszó" in e.srv.confirm_order(tok, "")
    assert "Hibás megerősítő jelszó" in e.srv.confirm_order(tok, "rossz jelszó")
    assert not e.ib.placed
    res = e.srv.confirm_order(tok, PHRASE.lower())                   # kis-/nagybetű mindegy
    assert "BEKÜLDVE" in res, res
    parent, child = e.ib.placed
    assert (parent.order.action, parent.order.orderType, parent.order.tif) == ("BUY", "LMT", "DAY")
    assert parent.order.transmit is False and parent.order.totalQuantity == qty
    assert (child.order.action, child.order.orderType, child.order.tif) == ("SELL", "STP", "GTC")
    assert child.order.parentId == parent.order.orderId and child.order.auxPrice == stop
    assert parent.order.orderRef == child.order.orderRef == f"MCP-{tok}"
    # ugyanaz a token még egyszer: nem küld újra
    again = e.srv.confirm_order(tok, PHRASE)
    assert "Nem hajtom végre" in again and len(e.ib.placed) == 2
    st = e.srv.load_state()
    assert st["trades"] == 1 and st["new_syms"] == [sym]


def test_harom_hibas_jelszo_ervenytelenit(e):
    sym, qty, lim, stop = _buy_args(e)
    tok = e.token_of(e.srv.prepare_order(sym, qty, lim, stop))
    for _ in range(3):
        e.srv.confirm_order(tok, "rossz")
    res = e.srv.confirm_order(tok, PHRASE)
    assert "Nem hajtom végre" in res and "invalidated" in res
    assert not e.ib.placed


def test_dupla_kuldes_vedelem_orderref_alapjan(e):
    """Ha a beküldés után (pl. újraindítás miatt) ugyanaz a token újra végrehajtódna, az orderRef megállítja."""
    sym, qty, lim, stop = _buy_args(e)
    tok = e.token_of(e.srv.prepare_order(sym, qty, lim, stop))
    rec = e.srv.token_get(tok)
    assert "BEKÜLDVE" in e.srv.confirm_order(tok, PHRASE)
    res = e.srv.execute_buy(e.ib, None, tok, rec)
    assert "már be van küldve" in res
    assert len(_parents(e)) == 1


@pytest.mark.parametrize("eset, varhato", [
    ("nincs_stop", "védő stop kötelező"),
    ("tul_mely_stop", "több mint 50%-kal"),
    ("tul_nagy", "kitettség (meglévő + függő + új)"),
    ("kill", "KILL SWITCH aktív"),
    ("zart_piac", "a piac most zárva"),
    ("eles_szamla", "nem paper számla"),
    ("napi_veszteseg", "napi veszteséglimit elérve"),
    ("limit_tavol", "eltér az aktuális ártól"),
    ("szektor", "szektorlimit"),
    ("poziciok_szama", "maximum 3 pozíció"),
    ("fedezet", "nincs elég fedezet"),
])
def test_kockazati_kapu_tilt(make_env, eset, varhato):
    kw = {}
    if eset == "zart_piac":
        kw["market_open"] = False
    if eset == "eles_szamla":
        kw["account"] = "U7654321"
    if eset == "napi_veszteseg":
        kw["daily_pnl"] = -2_500.0                                # -11% > a lendulet napi -10%-os limitje
    if eset == "fedezet":
        kw["cash"] = 1_000.0
    e = make_env("lendulet", day=NAP, spy="bika", **kw)
    sym, qty, lim, stop = _buy_args(e, "NVDA")
    if eset == "nincs_stop":
        stop = lim
    elif eset == "tul_mely_stop":
        stop = round(lim * 0.4, 2)
    elif eset == "tul_nagy":
        qty = int(0.40 * 20_000 // lim)
    elif eset == "kill":
        e.srv.activate_kill_file("teszt")
    elif eset == "limit_tavol":
        lim, stop = round(lim * 1.05, 2), round(lim * 0.6, 2)
    elif eset == "szektor":
        for s in ("AMD", "AVGO"):
            e.ib.add_position(s, 5, avg_cost=e.px(s))
    elif eset == "poziciok_szama":
        for s in ("LLY", "JPM", "XOM"):
            e.ib.add_position(s, 5, avg_cost=e.px(s))
    out = e.srv.prepare_order(sym, qty, lim, stop)
    assert "ELUTASÍTVA" in out and varhato in out, out
    assert not e.ib.placed


def test_megerositeskor_ujra_ellenoriz(e):
    """Az előkészítés után bekapcsolt vészfék a megerősítéskor is megfogja a vételt (élő adatokkal újra fut a kapu)."""
    sym, qty, lim, stop = _buy_args(e)
    tok = e.token_of(e.srv.prepare_order(sym, qty, lim, stop))
    e.srv.activate_kill_switch("teszt")
    res = e.srv.confirm_order(tok, PHRASE)
    assert "ELUTASÍTVA a kockázati kapun" in res and "KILL SWITCH" in res
    assert not _parents(e)


def test_zaras_torli_a_stopot(e):
    px = e.px("NVDA")
    e.ib.add_position("NVDA", 10, avg_cost=px)
    stop = e.ib.add_stop("NVDA", 10, round(px * 0.55, 2))
    out = e.srv.prepare_close_position("NVDA")
    assert "ZÁRÁS ELŐKÉSZÍTVE" in out and "törlés" in out, out
    res = e.srv.confirm_order(e.token_of(out), PHRASE)
    assert "ZÁRÁS" in res and "teljesült: 10" in res, res
    assert stop.orderStatus.status == "Cancelled"
    sells = [t for t in e.ib.placed if t.order.action == "SELL" and t.order.orderType == "LMT"]
    assert len(sells) == 1 and sells[0].order.totalQuantity == 10
    assert sells[0].order.lmtPrice < px                              # piacképes limit a bid alatt
    assert "NVDA" not in e.ib.positions_


def test_reszleges_zaras_atmeretezi_a_stopot(e):
    px = e.px("NVDA")
    e.ib.add_position("NVDA", 10, avg_cost=px)
    stop = e.ib.add_stop("NVDA", 10, round(px * 0.55, 2))
    out = e.srv.prepare_close_position("NVDA", 4)
    assert "átméretezés 10 -> 6 db" in out, out
    res = e.srv.confirm_order(e.token_of(out), PHRASE)
    assert "átméretezve 10 -> 6 db" in res, res
    assert stop.order.totalQuantity == 6 and stop.orderStatus.status != "Cancelled"
    assert e.ib.positions_["NVDA"]["qty"] == 6


def test_zaras_kill_switch_mellett_is_megy(e):
    px = e.px("LLY")
    e.ib.add_position("LLY", 5, avg_cost=px)
    e.ib.add_stop("LLY", 5, round(px * 0.55, 2))
    e.srv.activate_kill_file("teszt")
    out = e.srv.prepare_close_position("LLY")
    assert "ZÁRÁS ELŐKÉSZÍTVE" in out
    assert "teljesült: 5" in e.srv.confirm_order(e.token_of(out), PHRASE)


def test_idegen_stop_mellett_nem_zar(e):
    px = e.px("NVDA")
    e.ib.add_position("NVDA", 10, avg_cost=px)
    e.ib.add_stop("NVDA", 10, round(px * 0.55, 2), client_id=999)
    out = e.srv.prepare_close_position("NVDA")
    assert "nem ez a szerver adott be" in out, out


def test_meglevo_opcio_zarhato_es_lejarati_figyelmeztetes(e):
    key = e.ib.add_option("NVDA", "2026-10-16", 150.0, "C", qty=2, avg_premium=4.0, bid=6.0, ask=6.2)
    ctx = e.srv.build_context(e.ib, None)
    issues, _ = e.srv.protection_report(ctx)
    assert any("2 nap múlva lejár" in i for i in issues)
    out = e.srv.prepare_close_position("NVDA")                       # egyetlen NVDA-opció: azt zárja
    assert "OPCIÓ ZÁRÁSA ELŐKÉSZÍTVE" in out, out
    res = e.srv.confirm_order(e.token_of(out), PHRASE)
    assert "OPCIÓ ZÁRÁSA" in res and "teljesült: 2" in res, res
    assert key not in e.ib.positions_


def test_vészfék_torli_a_fuggo_veteleket_de_a_stopokat_nem(e):
    px = e.px("LLY")
    e.ib.add_position("LLY", 5, avg_cost=px)
    stop = e.ib.add_stop("LLY", 5, round(px * 0.55, 2))
    sym, qty, lim, st = _buy_args(e)
    assert "BEKÜLDVE" in e.srv.confirm_order(e.token_of(e.srv.prepare_order(sym, qty, lim, st)), PHRASE)
    out = e.srv.activate_kill_switch("teszt")
    assert "KILL SWITCH BEKAPCSOLVA" in out
    parent = _parents(e)[0]
    assert parent.orderStatus.status == "Cancelled"
    assert stop.orderStatus.status == "PreSubmitted"
    assert "Hibás" in e.srv.deactivate_kill_switch("rossz")
    assert "kikapcsolva" in e.srv.deactivate_kill_switch(PHRASE)


@pytest.mark.parametrize("args, varhato", [
    (["NVDA"], "SELL 10 / 10 db NVDA"),
    (["NVDA", "4"], "SELL 4 / 10 db NVDA"),
    (["NVDA", "4db"], "SELL 4 / 10 db NVDA"),
    (["NVDA 4"], "SELL 4 / 10 db NVDA"),                                    # a menüből egy sorban
    (["NVDA", "2026-11-20", "150C"], "SELL 2 / 2 × NVDA 2026-11-20 150C"),
    (["NVDA", "2026-11-20", "150C", "1"], "SELL 1 / 2 × NVDA 2026-11-20 150C"),
    (["NVDA", "xyz"], "Nem értem"),
])
def test_parancssori_zaras(e, capsys, args, varhato):
    px = e.px("NVDA")
    e.ib.add_position("NVDA", 10, avg_cost=px)
    e.ib.add_stop("NVDA", 10, round(px * 0.55, 2))
    e.ib.add_option("NVDA", "2026-11-20", 150.0, "C", qty=2, avg_premium=4.0, bid=6.0, ask=6.2)
    e.srv._cli_input = lambda prompt: ""                              # a jelszókérésnél megszakítja
    out = e.srv._cli_run("zaras", args) + capsys.readouterr().out
    assert varhato in out, out
    assert not e.ib.placed


def test_megszunt_tokeattetes_etf_zarasi_javaslatot_kap(e):
    e.ib.prices["SOXL"] = 40.0
    e.ib.add_position("SOXL", 10, avg_cost=40.0)
    txt = e.srv.run_daily_routine()
    assert "- SOXL: a v6.0-ban megszűnt tőkeáttételes profil" in txt
