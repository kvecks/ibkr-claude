"""Válságvédelem (a piaci szabály 2. lépcsője): állapotgép, szerver, run_backtest és a paper bot, hálózat nélkül.
A történelmi tesztek a tests/adat/spy_pit.csv.gz SPY-során futnak (osztalékkal korrigált napi záró, 1995-2026)."""
import datetime as dt
import json
import sys

import numpy as np
import pandas as pd
import pytest

from conftest import HERE, ROOT, install_fake
import fake_ib
import szintetikus

sys.path.insert(0, str(ROOT / "bot"))
import ibkr_bot  # noqa: E402
import idozites  # noqa: E402
import telegram  # noqa: E402
from test_bot import TOKEN, Clock, Sent  # noqa: E402

BUD, NY = idozites.BUD, idozites.NY
SPY = pd.read_csv(HERE / "adat" / "spy_pit.csv.gz", index_col=0, parse_dates=True)["close"]
VARHATO = ("KI 1998-08-31, BE 09-23, KI 10-01, BE 10-20; KI 2000-10-11, BE 2002-01-03, KI 01-29, BE 03-04, KI 04-29, "
           "BE 2003-03-21; KI 2008-01-08, BE 05-06, KI 06-11, BE 2009-05-29; KI 2010-06-29, BE 07-26, KI 08-24, BE 09-10; "
           "KI 2011-08-04, BE 10-27, KI 11-21, BE 12-05; KI 2015-08-24, BE 10-22; KI 2016-01-08, BE 03-11; KI 2018-12-14, "
           "BE 2019-02-04; KI 2020-03-09, BE 05-26; KI 2022-03-07, BE 03-18, KI 04-26, BE 08-16, KI 08-26, BE 11-30, "
           "KI 12-28, BE 2023-01-11; KI 2025-04-03, BE 05-12")


def varhato_valtasok():
    out, year = [], None
    for part in VARHATO.replace(";", ",").split(","):
        kind, d = part.split()
        if len(d) == 10:
            year = d[:4]
        else:
            d = f"{year}-{d}"
        out.append((kind, d))
    return out


@pytest.fixture
def srv(load_server):
    return load_server()


# ---------------- 1. állapotgép

def test_hiszterezis_es_szigoru_kuszobok(srv):
    f = srv.market_exit_states
    # n=2, below=0.5, above=1.0: a küszöbön (pontosan 0.5 x SMA, ill. pontosan az SMA-n) NEM vált
    c = np.array([3.0, 1.0])                         # SMA = 2, arány = 0.5 -> marad BENT
    assert not f(c, 0.5, 1.0, 2)[0][-1]
    c = np.array([3.0, 0.99])                        # arány < 0.5 -> KINT
    assert f(c, 0.5, 1.0, 2)[0][-1]
    c = np.array([3.0, 0.99, 0.99])                  # KINT, záró = SMA -> marad KINT (szigorú >)
    assert f(c, 0.5, 1.0, 2)[0].tolist() == [False, True, True]
    c = np.array([3.0, 0.99, 0.99, 1.0])             # záró > SMA -> BENT
    assert f(c, 0.5, 1.0, 2)[0].tolist() == [False, True, True, False]
    # hiszterézis a valódi küszöbökkel: 0.95 és 1.00 között az állapot az előzménytől függ
    base = np.full(300, 100.0)
    down = np.r_[base, 90.0, 97.0, 97.0]             # 90 < 0.95 x SMA -> KINT; 97 a két küszöb között -> KINT marad
    up = np.r_[base, 97.0, 97.0]                     # 97 a két küszöb között, előtte BENT -> BENT marad
    assert f(down)[0][-3:].tolist() == [True, True, True]
    assert f(up)[0][-2:].tolist() == [False, False]
    # BENT kezdőállapot: amíg nincs 200 nap, nem vált (akármilyen alacsony az ár)
    assert not f(np.linspace(100, 10, 199))[0].any()


def test_5_eves_elozmeny_az_elso_valtas_utan_egyezik(srv):
    full, _ = srv.market_exit_states(SPY.values)
    n = 1260                                          # ~5 év (a szerver IB/Yahoo-adata ennyi)
    checked = 0
    for end in range(n, len(SPY), 40):
        part, _ = srv.market_exit_states(SPY.values[end - n:end])
        ref = full[end - n:end]
        sw = np.flatnonzero(np.diff(part.astype(int)) != 0)
        if not len(sw):
            continue
        k = sw[0] + 1
        assert (part[k:] == ref[k:]).all(), str(SPY.index[end - 1].date())
        checked += 1
    assert checked > 100


# ---------------- 3. történelmi visszajátszás

def test_tortenelmi_valtasok_1997_2026(srv):
    off, ratio = srv.market_exit_states(SPY.values)
    got = []
    for t in range(1, len(off)):
        if off[t] != off[t - 1] and SPY.index[t] >= pd.Timestamp("1997-01-02"):
            got.append(("KI" if off[t] else "BE", str(SPY.index[t].date())))
    want = varhato_valtasok()
    assert len(want) == 40 and len(got) == 40
    idx = {str(d.date()): i for i, d in enumerate(SPY.index)}
    misses = 0
    for (k1, d1), (k2, d2) in zip(got, want):
        assert k1 == k2
        if abs(idx[d1] - idx[d2]) > 1:
            misses += 1
            i = idx[d2]
            assert abs(ratio[i] - 0.95) < 0.002 or abs(ratio[i] - 1.0) < 0.002, (d1, d2)
    assert misses <= 1
    a = SPY.index.searchsorted(pd.Timestamp("1997-01-02"))
    assert abs(off[a:].mean() - 0.18) < 0.01                           # az idők ~18%-ában KINT


# ---------------- szerver: rutin, kapu, napló, backtest

@pytest.fixture
def valsag_env(make_env):
    def _make(profile="lendulet", spy="valsag", **kw):
        e = make_env(profile, day=dt.date(2026, 10, 14), spy=spy, **kw)
        return e
    return _make


def test_rutin_kint_zaras_minden_momentum_poziciora(valsag_env):
    e = valsag_env("mag")
    srv = e.srv
    for s in ("NVDA", "JPM"):
        e.ib.add_position(s, 5, avg_cost=e.px(s))
        e.ib.add_stop(s, 5, round(e.px(s) * 0.55, 2))
    e.ib.prices["CSPX"] = 600.0
    e.ib.add_position("CSPX", 10, avg_cost=600.0)                     # az ETF-mag: nem nyúl hozzá
    txt = srv.run_daily_routine()
    m = srv.market_exit_state()
    assert m["known"] and m["out"]
    reason = f"piaci kiszállás: a SPY 5%-nál mélyebben az SMA200 alatt, {m['since']} óta"
    assert f"- NVDA: {reason}" in txt and f"- JPM: {reason}" in txt
    assert "- CSPX:" not in txt
    assert not e.proposals() and "KINT állapotban új vétel és feltöltés tilos" in txt
    assert "Piaci szabály: KINT" in txt
    assert "nem javaslom a visszatöltését" in txt or "ETF-mag" in txt
    ev = [r for r in open(srv.JOURNAL_FILE, encoding="utf-8").read().splitlines() if "MARKET_EXIT_ON" in r]
    assert len(ev) == 1
    saved = json.loads(srv.MARKET_EXIT_FILE.read_text(encoding="utf-8"))
    assert saved["out"] is True and saved["since"] == m["since"]
    srv.run_daily_routine()                                            # ugyanaz az állapot: nincs új bejegyzés
    assert sum("MARKET_EXIT_ON" in r for r in open(srv.JOURNAL_FILE, encoding="utf-8")) == 1


def test_kapu_tilt_kint_alatt_es_fuggo_vetel_torles(valsag_env):
    e = valsag_env()
    px = e.px("NVDA")
    out = e.srv.prepare_order("NVDA", 5, round(px * 1.0002, 2), round(px * 0.6, 2))
    assert "ELUTASÍTVA" in out and "piaci kiszállás" in out and "KINT állapotban" in out
    # egy korábbról függő vételi megbízást a rutin töröl
    o = fake_ib.LimitOrder("BUY", 3, round(px * 0.9, 2), tif="DAY", orderRef="MCP-X", account=e.ib.account)
    e.ib.placeOrder(fake_ib.Stock("NVDA"), o)
    txt = e.srv.run_daily_routine()
    assert "függő vételi megbízások" in txt
    assert e.ib._trades[-1].orderStatus.status == "Cancelled"


def test_status_es_parancsok(valsag_env):
    e = valsag_env()
    st = e.srv.status()
    assert "Piaci szabály: KINT" in st and "emelkedés kell" in st
    assert "Piaci szabály" in e.srv.parancsok()
    assert "2. lépcső" in e.srv.show_risk_profile()
    b = valsag_env(spy="bika")
    assert "Piaci szabály: BENT - a kiszállásig" in b.srv.status()


def test_kikapcsolhato(valsag_env):
    e = valsag_env(env={"IBKR_MARKET_EXIT": "0"})
    txt = e.srv.run_daily_routine()
    assert "kikapcsolva" in txt and len(e.proposals()) == 3            # félméretben vesz (csak az 1. lépcső)
    assert all(p["size_scale"] == 0.5 for p in e.proposals())


def test_konfig_nevek_es_kuszobok(valsag_env, load_server):
    c = load_server().CFG
    assert (c.market_exit, c.market_exit_below, c.market_reentry_above) == (True, 0.95, 1.00)
    for prof in ("mag", "momentum", "lendulet"):
        assert load_server(env={"IBKR_RISK_PROFILE": prof}).CFG.market_exit
    # a visszatérési küszöb környezeti változóval állítható, és a szerver állapotgépe ezt használja
    e = valsag_env(env={"IBKR_MARKET_REENTRY_ABOVE": "1.50", "IBKR_MARKET_EXIT_BELOW": "0.90"})
    assert (e.srv.CFG.market_exit_below, e.srv.CFG.market_reentry_above) == (0.90, 1.50)
    m = e.srv.market_exit_state()
    assert m["known"] and m["out"] and "1.50 x SMA200" in e.srv.market_exit_text(m)


def test_fajl_ellentmondas_figyelmeztet(valsag_env):
    e = valsag_env()
    m = e.srv.market_exit_state()
    e.srv.MARKET_EXIT_FILE.write_text(json.dumps({"out": False, "since": "2020-01-01", "asof": m["asof"]}),
                                      encoding="utf-8")
    e.srv._MX_MEMO["key"] = None
    m2 = e.srv.market_exit_state()
    assert m2["out"] is True and "a végigjátszást követem" in m2["warn"]


def test_run_backtest_modellezi(valsag_env):
    e = valsag_env(days=900)
    srv = e.srv
    on = srv.window_backtest(e.data, srv.FALLBACK_UNIVERSE, months=12, equity_usd=20_000,
                             cfg=srv.profile_cfg("lendulet"))
    assert any(p["market_out"] or p["market_exit_day"] for p in on["periods"])
    for p in on["periods"]:
        if p["market_out"]:
            assert not p["live"]["positions"]
    txt = srv.run_backtest(12, 20_000, "lendulet")
    assert "Piaci szabály (2. lépcső)" in txt and "KINT" in txt


@pytest.mark.parametrize("hiany", ["nincs", "regi"])
def test_hianyzo_vagy_elavult_spy(valsag_env, hiany):
    e = valsag_env(spy="bika")
    srv = e.srv
    if hiany == "nincs":
        srv._cache_path("SPY").unlink()
    else:
        e.data["SPY"].iloc[:-6].to_csv(srv._cache_path("SPY"))
    e.ib.add_position("NVDA", 5, avg_cost=e.px("NVDA"))
    e.ib.add_stop("NVDA", 5, round(e.px("NVDA") * 0.55, 2))
    txt = srv.run_daily_routine()
    m = srv.market_exit_state()
    assert not m["known"] and ("ISMERETLEN" in txt)
    assert not e.proposals()
    assert "piaci kiszállás: a SPY" not in txt                         # nincs kényszereladás


# ---------------- a bot: válság-visszajátszás a valódi SPY-úton

def crisis_data(universe, end: pd.Timestamp, days: int = 900):
    idx = SPY.loc[:end].index[-days:]
    rng = np.random.default_rng(3)
    out = {"SPY": pd.DataFrame({"open": SPY.loc[idx] * 0.999, "high": SPY.loc[idx] * 1.004, "low": SPY.loc[idx] * 0.996,
                                "close": SPY.loc[idx], "volume": 20e9 / SPY.loc[idx]}, index=idx)}
    syms = sorted(universe)
    for i, s in enumerate(syms):
        drift = (1.0 - 0.02 * i) / 252
        r = drift + 0.002 * rng.standard_normal(len(idx))
        out[s] = szintetikus._frame(idx, r, last_px=60.0 + 3.0 * i)
    return out


class CrisisRun:
    def __init__(self, load_server, tmp_path, profile="lendulet", env=None):
        self.srv = load_server(env=env or {})
        ibkr_bot.configure_server(self.srv, profile)
        self.sent = Sent()
        self.tg = telegram.Telegram({"token": TOKEN, "chat_id": "1"}, sender=self.sent)
        self.ib = fake_ib.FakeIB(equity=20_000.0, prices={})
        self.clock = Clock(dt.datetime(2000, 1, 3, 15, 35, tzinfo=BUD))
        install_fake(self.srv, self.ib, self.clock.ny_naive())
        self.srv.ny_now = self.clock.ny_naive
        self.tmp = tmp_path

    def day(self, data_full, day: str):
        d = pd.Timestamp(day)
        i = data_full["SPY"].index.get_loc(d)
        prev = data_full["SPY"].index[i - 1]
        assert idozites.prev_trading_day(d.date()) == prev.date(), "a teszt napja ünnep utáni nap"
        self.clock.t = dt.datetime.combine(d.date(), dt.time(15, 35), tzinfo=BUD)
        self.ib.today = d.date()
        self.ib.prices = {s: float(df["close"].loc[d]) for s, df in data_full.items()}
        n0 = len(self.ib.placed)
        szintetikus.write_cache(self.srv, {s: df.loc[:prev] for s, df in data_full.items()})
        bot = ibkr_bot.Bot(self.srv, self.tg, now_fn=self.clock.now, sleep_fn=self.clock.sleep,
                           stop_file=self.tmp / "STOP", naplo=self.tmp / "naplo")
        assert bot.run() == 0
        new = self.ib.placed[n0:]
        self.ib.auction()                                              # 16:00: a LOC-ok teljesülnek
        return bot, new


@pytest.mark.parametrize("ki, kint, be", [
    ("2008-01-08", "2008-02-15", "2008-05-06"),
    ("2020-03-09", "2020-04-15", "2020-05-26"),
    ("2025-04-03", "2025-04-22", "2025-05-12"),
])
def test_bot_valsag_visszajatszas(load_server, tmp_path, ki, kint, be):
    nxt = lambda d: str(SPY.index[SPY.index.get_loc(pd.Timestamp(d)) + 1].date())   # noqa: E731
    data = crisis_data(load_server().FALLBACK_UNIVERSE, SPY.index[SPY.index.get_loc(pd.Timestamp(be)) + 3])
    run = CrisisRun(load_server, tmp_path)
    # a jel napján még BENT (a döntés a tegnapi záróból): vesz
    bot, new = run.day(data, ki)
    buys = [t for t in new if t.order.action == "BUY"]
    assert len(buys) == 3
    held = sorted(t.contract.symbol for t in buys)
    # a jel utáni napon: KINT -> minden momentum-pozícióra eladás a záróáron, vétel nincs, Telegram-üzenet
    bot, new = run.day(data, nxt(ki))
    sells = sorted(t.contract.symbol for t in new if t.order.action == "SELL" and t.order.orderType == "LOC")
    assert sells == held
    assert not [t for t in new if t.order.action == "BUY"]
    assert any("PIACI KISZÁLLÁS" in m for m in run.sent.msgs)
    assert "Piaci szabály: KINT" in run.sent.msgs[-1]
    assert not any(p["qty"] > 0 for k, p in run.ib.positions_.items())
    # KINT alatt egyetlen vételi megbízás sincs
    bot, new = run.day(data, kint)
    assert not [t for t in new if t.order.action == "BUY"]
    assert "a visszatéréshez" in run.sent.msgs[-1]
    # visszatérés után: teljes méretű vételek a top-N-ből
    bot, new = run.day(data, nxt(be))
    buys = [t for t in new if t.order.action == "BUY" and t.order.orderType == "LOC"]
    assert len(buys) == 3
    for t in buys:
        assert t.order.totalQuantity * t.order.lmtPrice > 0.30 * 20_000                 # nem fél méret
    assert any("PIACI VISSZATÉRÉS" in m for m in run.sent.msgs)


def test_bot_ujrainditas_kint_kozbenso_arnal(load_server, tmp_path):
    """KINT után a SPY 0,95 és 1,00 x SMA200 közé emelkedik: újraindítás után is KINT, és nem vesz."""
    end = pd.Timestamp("2020-05-15")                                  # 2020-03-09 óta KINT, májusban 0.95-1.00 között
    off, ratio = load_server().market_exit_states(SPY.loc[:end].values)
    assert off[-1] and 0.95 < ratio[-1] < 1.0
    data = crisis_data(load_server().FALLBACK_UNIVERSE, SPY.index[SPY.index.get_loc(end) + 2])
    run = CrisisRun(load_server, tmp_path)
    d = str(SPY.index[SPY.index.get_loc(end) + 1].date())
    for _ in range(2):                                                 # második futás = újraindítás
        bot, new = run.day(data, d)
        assert not [t for t in new if t.order.action == "BUY"]
        assert bot.plan["market"]["out"]


def test_szintetikus_1987(load_server, tmp_path):
    """Egy nap alatt -20%: napi veszteséglimit, a küszöbnél vészfék + üzenet; másnap piaci kiszállás; más eladás nincs."""
    run = CrisisRun(load_server, tmp_path)
    srv = run.srv
    base = crisis_data(srv.FALLBACK_UNIVERSE, pd.Timestamp("2019-12-31"))
    idx = base["SPY"].index
    crash = idx[-2]                                                    # a krach napja; utána még egy nap
    data = {}
    for s, df in base.items():
        df = df.copy()
        f = np.where(df.index >= crash, 0.8 if s == "SPY" else 0.7, 1.0)
        for col in ("open", "high", "low", "close"):
            df[col] = df[col] * f
        data[s] = df
    pre = str(idx[-3].date())
    bot, new = run.day(data, pre)                                      # előtte: vesz 3 papírt
    held = sorted(t.contract.symbol for t in new if t.order.action == "BUY")
    assert len(held) == 3
    # a krach napja 15:40-kor: a számla -48% (a csúcs 20 000)
    run.ib.equity, run.ib.daily_pnl = 10_400.0, -9_600.0
    bot, new = run.day(data, str(crash.date()))
    assert not [t for t in new if t.order.action == "BUY"]
    assert not [t for t in new if t.order.action == "SELL" and t.order.orderType != "STP"]   # szabályon kívüli eladás nincs
    assert srv.kill_active()
    assert any("VÉSZFÉK BEKAPCSOLT" in m for m in run.sent.msgs)
    assert any("A kill switch vészfék, nem stratégia-jel." in m for m in run.sent.msgs)
    # másnap: a SPY a krach zárójával 0,95 x SMA200 alatt -> KINT -> minden momentum-pozíció eladása (a vészfék mellett is)
    run.ib.daily_pnl = 0.0
    bot, new = run.day(data, str(idx[-1].date()))
    sells = sorted(t.contract.symbol for t in new if t.order.action == "SELL" and t.order.orderType == "LOC")
    assert sells == held
    assert not [t for t in new if t.order.action == "BUY"]
    assert any("Emlékeztető: a VÉSZFÉK aktív" in m for m in run.sent.msgs)
    assert srv.kill_active()                                           # a bot nem kapcsolja ki


def test_bot_hianyzo_spy(load_server, tmp_path):
    run = CrisisRun(load_server, tmp_path)
    data = crisis_data(run.srv.FALLBACK_UNIVERSE, pd.Timestamp("2019-12-31"))
    d = data["SPY"].index[-1]
    data["SPY"] = data["SPY"].iloc[:-6]                               # a SPY 6 napja nem frissült
    data = {s: df for s, df in data.items()}
    run.clock.t = dt.datetime.combine(d.date(), dt.time(15, 35), tzinfo=BUD)
    run.ib.today = d.date()
    run.ib.prices = {s: float(df["close"].iloc[-1]) for s, df in data.items()}
    szintetikus.write_cache(run.srv, {s: (df.iloc[:-1] if s != "SPY" else df) for s, df in data.items()})
    run.ib.add_position("NVDA", 5, avg_cost=100.0)
    run.ib.add_stop("NVDA", 5, 55.0)
    bot = ibkr_bot.Bot(run.srv, run.tg, now_fn=run.clock.now, sleep_fn=run.clock.sleep,
                       stop_file=tmp_path / "STOP", naplo=tmp_path / "naplo")
    bot.run()
    assert not [t for t in run.ib.placed if t.order.orderType in ("LOC", "LMT")]
    assert any("ISMERETLEN" in m for m in run.sent.msgs)


def test_bot_napi_sor_es_hozam_spyhoz(load_server, tmp_path):
    data = crisis_data(load_server().FALLBACK_UNIVERSE, pd.Timestamp("2019-11-15"))
    run = CrisisRun(load_server, tmp_path)
    days = [str(d.date()) for d in data["SPY"].index[-6:-3]]
    run.day(data, days[0])
    assert "Piaci szabály: BENT - a kiszállásig még" in run.sent.msgs[-1]
    assert "Hozam az indulás" in run.sent.msgs[-1] and "SPY (árfolyam):" in run.sent.msgs[-1]
    run.ib.equity = 21_000.0
    run.day(data, days[2])
    assert f"Hozam az indulás ({days[0]}) óta: +5,0%" in run.sent.msgs[-1]


# ---------------- a független átnézés nyomán

def test_kint_csak_a_strategia_papirjait_zarja(valsag_env):
    """KINT alatt a kézzel tartott, nem stratégiai papírokhoz (GLD, SPY, VOO) és az ETF-maghoz nem nyúl."""
    e = valsag_env()
    for s, px in (("GLD", 200.0), ("SPY", 500.0), ("VOO", 450.0)):
        e.ib.prices.setdefault(s, px)
        e.ib.add_position(s, 3, avg_cost=e.ib.prices[s])
    e.ib.add_position("NVDA", 5, avg_cost=e.px("NVDA"))
    e.ib.add_stop("NVDA", 5, round(e.px("NVDA") * 0.55, 2))
    txt = e.srv.run_daily_routine()
    assert "- NVDA: piaci kiszállás" in txt
    for s in ("GLD", "SPY", "VOO"):
        assert f"- {s}:" not in txt


def test_kint_mag_nelkul_sem_javasol_vasarlast(valsag_env):
    e = valsag_env("mag")
    txt = e.srv.run_daily_routine()
    assert "nem javaslom a megvételét" in txt and "kézzel vedd meg" not in txt


def test_regebbi_adat_nem_irja_felul_az_allapotot(valsag_env):
    e = valsag_env()
    srv = e.srv
    m = srv.market_exit_state()                                        # D: KINT
    assert m["out"]
    old = {s: df.iloc[:-1] for s, df in e.data.items()}
    old["SPY"] = old["SPY"].copy()
    old["SPY"].iloc[-70:, old["SPY"].columns.get_loc("close")] *= 1.3  # D-1 adatsor, amely szerint BENT
    m_old = srv.market_exit_state(old)
    assert not m_old["out"]
    saved = json.loads(srv.MARKET_EXIT_FILE.read_text(encoding="utf-8"))
    assert saved["out"] is True and saved["asof"] == m["asof"]
    assert sum("MARKET_EXIT_OFF" in r for r in open(srv.JOURNAL_FILE, encoding="utf-8")) == 0


def test_bot_futas_kozben_bekapcsolt_veszfek_meg_aznap_jelez(load_server, tmp_path):
    run = CrisisRun(load_server, tmp_path)
    data = crisis_data(run.srv.FALLBACK_UNIVERSE, pd.Timestamp("2019-11-15"))
    orig = run.ib.placeOrder

    def place(c, o):                                                   # a vételek közben a számla -55%
        run.ib.equity = 9_000.0
        return orig(c, o)
    run.ib.placeOrder = place
    run.day(data, str(data["SPY"].index[-2].date()))
    assert run.srv.kill_active()
    assert any("VÉSZFÉK BEKAPCSOLT" in m for m in run.sent.msgs)


def test_bot_sikertelen_telegram_eseten_masnap_ujrakuldi(load_server, tmp_path):
    nxt = lambda d: str(SPY.index[SPY.index.get_loc(pd.Timestamp(d)) + 1].date())   # noqa: E731
    data = crisis_data(load_server().FALLBACK_UNIVERSE, SPY.index[SPY.index.get_loc(pd.Timestamp("2020-03-20"))])
    run = CrisisRun(load_server, tmp_path)
    run.day(data, "2020-03-09")
    fails = {"n": 0}

    def flaky(token, method, d):
        if "PIACI KISZÁLLÁS" in d["text"] and fails["n"] == 0:
            fails["n"] += 1
            return {"ok": False, "description": "teszt-hiba"}
        return run.sent(token, method, d)
    run.tg.sender = flaky
    run.day(data, nxt("2020-03-09"))
    assert not any(m.startswith("🔴 PIACI KISZÁLLÁS") for m in run.sent.msgs)   # (az összefoglalóban benne van)
    run.day(data, nxt(nxt("2020-03-09")))
    assert any(m.startswith("🔴 PIACI KISZÁLLÁS") for m in run.sent.msgs)       # a következő futás újraküldte


def test_bot_uj_kint_szakasz_ket_futas_kozott(load_server, tmp_path):
    """OUT -> IN -> OUT két futás között (pl. szünet): az új KINT-szakaszról is jön üzenet."""
    run = CrisisRun(load_server, tmp_path)
    data = crisis_data(run.srv.FALLBACK_UNIVERSE, pd.Timestamp("2022-05-20"))
    (tmp_path / "naplo").mkdir(parents=True, exist_ok=True)
    (tmp_path / "naplo" / "allapot.json").write_text(json.dumps(
        {"market": {"out": True, "since": "2022-03-07", "asof": "2022-03-17"}}), encoding="utf-8")
    run.day(data, "2022-05-02")                                        # 03-18 BE, 04-26 KI: új szakasz
    assert any("PIACI KISZÁLLÁS" in m for m in run.sent.msgs)
