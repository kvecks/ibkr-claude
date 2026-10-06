"""Bot–motor egyezés (4. rész): a szerver napi rutinjának döntései = a kutatási motor döntései ugyanarra a napra
(zárások, vételek, feltöltések, méretek +-10%), szintetikus piacon (mindig fut) és a PIT-adaton (ha PIT_DATA meg
van adva; IBKR_KONZ_NAPOK napon, alap 20 - a teljes, 200 napos vizsgálat: python tests/konzisztencia.py). Továbbá: a
szerver backtestje adott kezdőnaptól, és a paper bot heti Telegram-jelentése."""
import datetime as dt
import json
import os

import pandas as pd
import pytest

import konzisztencia as kz
import szintetikus
from test_valsagvedelem import CrisisRun, crisis_data


def _loader(load_server):
    return lambda prof: load_server(env={"IBKR_RISK_PROFILE": prof, "IBKR_MAX_ORDER_VALUE_USD": "1e15"})


@pytest.mark.parametrize("piac", ["bika", "medve", "valsag"])
def test_szintetikus_piacon_egyezik(load_server, piac):
    srv0 = load_server()
    frames = szintetikus.market(srv0.FALLBACK_UNIVERSE, dt.date(2026, 9, 30), days=1200, spy=piac)
    pb = kz.research()
    P = kz.synthetic_panel(pb, frames, srv0.FALLBACK_UNIVERSE)
    start = str(P.dates[400].date())
    dec = kz.decision_days(pb, P, "lendulet", start=start)
    assert dec, "a motor nem döntött a szintetikus piacon"
    days = kz.sample_days(P, 14, seed=3, start=start, decision_days=dec, min_idx=401)
    snaps = kz.run_sim(pb, P, "lendulet", days, start=start)
    res = [kz.check_day(_loader(load_server), P, t, snaps[t], "lendulet") for t in days]
    bad = [r for r in res if not r["ok"]]
    assert not bad, json.dumps(bad, ensure_ascii=False, indent=1)[:3000]
    assert sum(r["n_buys"] + r["n_exits"] + r["n_top"] for r in res) >= 3     # tényleges döntéseket hasonlított össze
    if piac == "valsag":
        assert any(snaps[t]["off"] for t in days) or any(r["n_exits"] for r in res)


@pytest.mark.skipif(not kz.pit_available(), reason="nincs PIT-adat (PIT_DATA): a teljes vizsgálat kutatas/KONZISZTENCIA.md")
def test_pit_adaton_egyezik(load_server):
    n = int(os.environ.get("IBKR_KONZ_NAPOK", "20"))
    pb, P = kz.load_panel()
    days = kz.sample_days(P, n, seed=7, decision_days=kz.decision_days(pb, P, "lendulet"))
    snaps = kz.run_sim(pb, P, "lendulet", days)
    res = [kz.check_day(_loader(load_server), P, t, snaps[t], "lendulet") for t in days]
    bad = [r for r in res if not r["ok"]]
    assert not bad, json.dumps(bad, ensure_ascii=False, indent=1)[:3000]


def test_backtest_adott_kezdonaptol(make_env):
    e = make_env("lendulet", day=dt.date(2026, 10, 14), days=900)
    srv = e.srv
    start = dt.date(2026, 9, 1)
    r = srv.window_backtest(e.data, srv.FALLBACK_UNIVERSE, equity_usd=20_000, context=False, start=start)
    assert r["ok"], r
    assert r["start"] == "2026-09-01" and r["end"] == str(e.data["SPY"].index[-1].date())
    assert r["periods"][0]["entry_date"] == "2026-09-01"
    assert r["periods"][-1]["exit_date"] == r["end"]
    late = srv.window_backtest(e.data, srv.FALLBACK_UNIVERSE, start=dt.date(2026, 10, 30))
    assert not late["ok"] and "még nincs lezárt" in late["reason"]


def test_heti_jelentes(load_server, tmp_path):
    run = CrisisRun(load_server, tmp_path)
    run.ib.equity = 0.0                                   # a számlaérték a pozíciókból (piaci áron) jön
    data = crisis_data(run.srv.FALLBACK_UNIVERSE, pd.Timestamp("2019-11-15"))
    for d in ("2019-11-04", "2019-11-05", "2019-11-06", "2019-11-07", "2019-11-08"):
        for s, p in run.ib.positions_.items():
            p["price"] = float(data[s]["close"].loc[:pd.Timestamp(d)].iloc[-2])
        run.day(data, d)
    assert not any("HETI JELENTÉS" in m for m in run.sent.msgs)               # az indulás hetében még nincs
    fills = (tmp_path / "naplo" / "kotesek.csv").read_text(encoding="utf-8-sig")
    assert fills.startswith("datum;ido;papir;oldal;darab;ar;dij;tipus;ref;exec_id") and "BUY" in fills
    run.day(data, "2019-11-11")                                                # új hét: jelentés az előzőről
    rep = [m for m in run.sent.msgs if m.startswith("📊 HETI JELENTÉS")]
    assert len(rep) == 1, run.sent.msgs[-3:]
    txt = rep[0]
    for part in ("Hozam az elmúlt héten", "Hozam az indulás (2019-11-04) óta", "A szerver backtestje ugyanerre az "
                 "időszakra (2019-11-04 ->", "SPY", "- kötési ár:", "- díj:", "- ki nem teljesült megbízás: 0",
                 "- időzítés:", "Szabálykövetés:", "nem a hozam a mérce"):
        assert part in txt, (part, txt)
    run.day(data, "2019-11-12")                                                # ugyanazon a héten nem ismétli
    assert len([m for m in run.sent.msgs if m.startswith("📊 HETI JELENTÉS")]) == 1
