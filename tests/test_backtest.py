"""A megmaradt három profil 24 hónapos backtestje (run_backtest) szintetikus adaton, IB és hálózat nélkül."""
import datetime as dt

import pytest

NAP = dt.date(2026, 10, 14)


@pytest.mark.parametrize("profil", ["mag", "momentum", "lendulet"])
def test_24_honapos_backtest(make_env, profil):
    e = make_env(profil, day=NAP, spy="bika")
    srv = e.srv
    seen = []
    orig = srv._live_period

    def spy_live(data, sectors, closes, opens, lows, i, a, b, ranked, eq, cfg=None, carry=None, new_scale=1.0,
                 **kw):
        r = orig(data, sectors, closes, opens, lows, i, a, b, ranked, eq, cfg=cfg, carry=carry, new_scale=new_scale, **kw)
        seen.append((closes.index[a].date(), list(ranked), cfg, r))
        return r

    srv._live_period = spy_live
    out = srv.run_backtest(24, 20_000, profil)
    assert "BACKTEST: az elmúlt 24 hónap" in out and f"profil: {profil}" in out, out
    assert out.count("\n- jel ") == 24
    assert srv.SURVIVORSHIP_WARNING in out
    assert "Vételi kör: csak a tartási határon belülről" in out
    main = seen[:24]                                                  # az első 24 hívás a fő ablak (utána a 3/6/12 hó)
    cf = srv.profile_cfg(profil)
    for day, ranked, cfg, r in main:
        assert cfg.risk_profile == profil
        pool = srv.exit_rank_limit(cfg, day)[0]
        assert pool == (cf.top_n if day.day <= cf.rotation_days else 2 * cf.top_n)
        syms = [p["symbol"] for p in r["positions"]]
        assert set(syms) <= set(ranked[:pool]), (day, syms, ranked[:pool])
        assert len(syms) <= cf.max_positions - (1 if cf.core_frac > 0 else 0)
        for p in r["positions"]:
            assert p["weight"] <= cf.max_position_pct + 1e-9
        secs = [srv.sector_of(s) for s in syms]
        assert max((secs.count(x) for x in set(secs)), default=0) <= cf.max_per_sector
        if cf.core_frac > 0:
            assert "core_ret" in r
    # determinisztikus: ugyanaz az adat ugyanazt az eredményt adja
    srv._live_period = orig
    r1 = srv.window_backtest(e.data, srv.FALLBACK_UNIVERSE, months=24, equity_usd=20_000, cfg=cf)
    r2 = srv.window_backtest(e.data, srv.FALLBACK_UNIVERSE, months=24, equity_usd=20_000, cfg=cf)
    assert r1["live_total"] == r2["live_total"] and r1["sig_total"] == r2["sig_total"]
    assert r1["live_total"] > 0                                       # a szintetikus piacon a momentum nyer


def test_backtest_vedekezo_rezsimben_fel_meret(make_env):
    # a szintetikus piacon a számla gyorsan nő: a megbízásonkénti USD-limit ne legyen a szűk keresztmetszet
    # az 1. lépcső önmagában (mély esés, a 2. lépcső - piaci kiszállás - kikapcsolva)
    e = make_env("lendulet", day=NAP, spy="valsag", env={"IBKR_MAX_ORDER_VALUE_USD": "1e9", "IBKR_MARKET_EXIT": "0"})
    srv = e.srv
    r = srv.window_backtest(e.data, srv.FALLBACK_UNIVERSE, months=24, equity_usd=20_000, cfg=srv.profile_cfg("lendulet"))
    assert r["ok"]
    bear = [p for p in r["periods"] if not p["regime_ok"]]
    assert bear, "a teszt feltétele: legyen védekező hónap"
    cap = srv.profile_cfg("lendulet").max_position_pct
    halves = [q for p in bear for q in p["live"]["positions"] if q["scale"] < 1.0]
    assert halves, "védekező rezsimben az új pozíció fél méretű"
    for q in halves:
        assert q["weight"] <= cap * 0.5 + 1e-9
    # a megtartott (korábban teljes méretben vett) pozíció nem zsugorodik
    kept = [q for p in bear for q in p["live"]["positions"] if q["scale"] >= 1.0]
    for q in kept:
        assert q["weight"] > cap * 0.5


def test_backtest_profilok_kulonboznek(make_env):
    e = make_env("mag", day=NAP, spy="bika")
    srv = e.srv
    res = {p: srv.window_backtest(e.data, srv.FALLBACK_UNIVERSE, months=24, equity_usd=20_000, cfg=srv.profile_cfg(p))
           for p in ("mag", "momentum", "lendulet")}
    assert all(r["ok"] for r in res.values())
    assert res["mag"]["core_frac"] == 0.5 and res["momentum"]["core_frac"] == 0.0
    assert len({round(r["live_total"], 6) for r in res.values()}) == 3
