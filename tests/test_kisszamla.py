"""Kis számla (3. rész): egész darab a tényleges árfolyamon, IBKR Pro fix díj, a megfizethetetlen jelölt kihagyása -
a szerver méretezése, a napi rutin indoklása, a bot összefoglalója, és a kutatási motor díja ugyanaz, mint a szerveré."""
import datetime as dt
import importlib
import sys

import pandas as pd
import pytest

from conftest import ROOT
import szintetikus
from test_valsagvedelem import CrisisRun, crisis_data

NAP = dt.date(2026, 10, 14)


def test_kutatasi_dij_egyezik_a_szerverevel(load_server, monkeypatch, tmp_path):
    srv = load_server(env={"IBKR_PRICING": "fixed"})
    monkeypatch.setenv("IBKR_OUT_DIR", str(tmp_path / "kutatas"))
    sys.path.insert(0, str(ROOT / "kutatas"))
    pb = importlib.import_module("pit_backtest")
    for n in (1, 5, 150, 199, 200, 201, 1000, 5000):
        for px in (0.5, 3.0, 50.0, 500.0, 1500.0):
            assert pb.ibkr_fee(n, px) == pytest.approx(srv.commission_usd(n, px)), (n, px)
    assert pb.ibkr_fee(0, 100.0) == 0.0
    assert pb.Opts().small is False and pb.Opts().slip_bps == 3.0


def test_size_position_egesz_darab_es_megfizethetetlen(load_server):
    srv = load_server(env={"IBKR_RISK_PROFILE": "lendulet"})
    sz = srv.size_position(2_500.0, 300.0, 165.0)
    assert isinstance(sz["shares"], int) and sz["shares"] == 2              # a számla harmada: 833 USD -> 2 db
    assert sz["commission"] == 1.0 and not sz["unaffordable"]                # minimumdíj
    sz = srv.size_position(2_500.0, 1_200.0, 660.0)
    assert sz["shares"] == 0 and sz["unaffordable"] and sz["target_usd"] == pytest.approx(2_500.0 / 3)
    assert "egy darab (1200.00 USD) drágább a keretnél (833 USD)" in sz["binding"]


def test_megfizethetetlen_jelolt_kimarad_es_a_kovetkezo_jon(make_env):
    e = make_env("lendulet", day=NAP, equity=2_500.0)
    srv = e.srv
    uni = srv.FALLBACK_UNIVERSE
    rank = srv.rank_universe({s: d for s, d in e.data.items() if s in uni}, uni)
    order = list(srv.eligible_rank(rank)["symbol"])
    top = order[0]
    df = e.data[top].copy()
    for col in ("open", "high", "low", "close"):
        df[col] = df[col] * 20.0                                             # ugyanaz a momentum, 20x drágább darab
    df["volume"] = df["volume"] / 20.0
    e.data[top] = df
    szintetikus.write_cache(srv, e.data)
    e.ib.prices[top] = float(df["close"].iloc[-1])
    txt = srv.run_daily_routine()
    syms = [p["symbol"] for p in e.proposals()]
    assert top not in syms and len(syms) >= 2
    assert f"{top} (megfizethetetlen: 1 db ({df['close'].iloc[-1]:.2f} USD) drágább a célértéknél (833 USD) - a " \
           "következő jelölt jön)" in txt
    assert "Becsült díj a javaslatokon:" in txt and "min. 1 USD" in txt
    for p in e.proposals():
        assert float(p["qty_hint"]).is_integer() and p["qty_hint"] * p["price"] <= 2_500.0 / 3 + 1e-6


def test_bot_osszefoglalo_kihagyott_jelolt(load_server, tmp_path):
    run = CrisisRun(load_server, tmp_path)
    run.ib.equity, run.ib.cash = 2_500.0, 2_500.0
    data = crisis_data(run.srv.FALLBACK_UNIVERSE, pd.Timestamp("2019-11-15"))
    top = sorted(run.srv.FALLBACK_UNIVERSE)[0]                               # a crisis_data-ban a legerősebb
    df = data[top].copy()
    for col in ("open", "high", "low", "close"):
        df[col] = df[col] * 30.0
    data[top] = df
    bot, new = run.day(data, str(data["SPY"].index[-2].date()))
    buys = [t.contract.symbol for t in new if t.order.action == "BUY"]
    assert top not in buys and buys
    assert f"Kihagyott jelöltek (kis számla): {top} - megfizethetetlen: 1 db" in run.sent.msgs[-1]
