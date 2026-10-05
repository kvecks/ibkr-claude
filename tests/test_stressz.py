"""Stresszteszt válság-forgatókönyveken (kutatas/kronos_stressz.py): a paper bot döntési ciklusa a kulcsnapokon.

Forrás: tests/adat/stressz_kronos.npz (Kronos-generált 2008- és 2020-szerű SPY-pályák), ha van; mellette mindig fut
néhány blokkos bootstrap-pálya a valódi válságablakokból. A pálya a mai (2026-10-01-i) SPY-szint után jön, a papírok
béta x SPY + zaj szerint mozognak. Ellenőrzés:
  - a jel (SPY < 0,95 x SMA200) utáni napon minden momentum-pozícióra eladás megy ki a záróáron, vétel nincs, és
    Telegram-riasztás megy;
  - KINT alatt egyetlen vételi megbízás sincs;
  - a vészfék csak akkor kapcsol be, ha a csúcstól mért visszaesés eléri a profil küszöbét (akkor üzen is);
  - ha a pálya visszatér (SPY > 1,00 x SMA200), a következő napon teljes méretű vételek jönnek a top-N-ből."""
import datetime as dt
import sys

import numpy as np
import pandas as pd
import pytest

from conftest import ROOT
from test_valsagvedelem import SPY, CrisisRun, crisis_data
import idozites  # noqa: E402  (a test_valsagvedelem a bot/ mappát már a sys.path-ra tette)

sys.path.insert(0, str(ROOT / "kutatas"))
import kronos_stressz  # noqa: E402

NOISE = 0.025                                   # napi egyedi zaj: válságban kb. 0,5-0,6-os páronkénti korreláció
KRONOS_FILE = ROOT / "tests" / "adat" / "stressz_kronos.npz"


def _bootstrap(kind: str, n: int = 2):
    """Blokkos bootstrap-pályák, amelyek tényleg kiváltják a piaci kiszállást (a válságablak hozamaiból)."""
    out, seed = [], 0
    while len(out) < n and seed < 200:
        lr = kronos_stressz.bootstrap(SPY, kind, 1, seed=seed)[0]
        seed += 1
        if np.exp(np.cumsum(lr)).min() <= 0.85:      # legalább 15%-kal a mai szint alá: kiváltja a kiszállást
            out.append(lr)
    return out


def scenarios():
    out = []
    for kind in kronos_stressz.KINDS:
        out += [(f"bootstrap-{kind}-{k}", lr) for k, lr in enumerate(_bootstrap(kind))]
    if KRONOS_FILE.exists():
        z = np.load(KRONOS_FILE)
        for kind in z.files:
            out += [(f"kronos-{kind}-{k}", z[kind][k].astype(float)) for k in range(min(3, len(z[kind])))]
    return out


def scenario_days(n: int) -> pd.DatetimeIndex:
    days, d = [], SPY.index[-1].date()
    while len(days) < n:
        d += dt.timedelta(days=1)
        if idozites.is_trading_day(d):
            days.append(pd.Timestamp(d))
    return pd.DatetimeIndex(days)


def _ohlcv(idx, close, volume):
    close = np.asarray(close, dtype=float)
    return pd.DataFrame({"open": close * 0.999, "high": close * 1.004, "low": close * 0.996, "close": close,
                         "volume": volume}, index=idx)


def scenario_data(universe, lr: np.ndarray, seed: int = 0):
    hist = crisis_data(universe, SPY.index[-1], days=900)
    idx = scenario_days(len(lr))
    rng = np.random.default_rng(seed)
    out = {}
    for k, (s, df) in enumerate(sorted(hist.items())):
        beta = 0.8 + 0.7 * (k % 8) / 7                # 0,8 ... 1,5
        r = lr if s == "SPY" else beta * lr + NOISE * rng.standard_normal(len(lr))
        px = float(df["close"].iloc[-1]) * np.exp(np.cumsum(r))
        out[s] = pd.concat([df, _ohlcv(idx, px, float(df["volume"].iloc[-1]))])
    return out, len(hist["SPY"])


class Account:
    """A hamis IB számlaértéke piaci áron (a futás előtti, azaz előző napi záróáron), napi eredménnyel."""

    def __init__(self, run):
        self.run, self.prev_nav = run, None
        run.ib.equity = 0.0                          # 0: a NetLiquidation a pozíciók piaci értékéből jön

    def mark(self, data, day: pd.Timestamp):
        ib = self.run.ib
        i = data["SPY"].index.get_loc(day)
        prev = data["SPY"].index[i - 1]
        for s, p in ib.positions_.items():
            if s in data:
                p["price"] = float(data[s]["close"].loc[prev])
        nav = ib.nav()
        ib.daily_pnl = 0.0 if self.prev_nav is None else nav - self.prev_nav
        self.prev_nav = nav
        return nav


@pytest.mark.parametrize("name, lr", scenarios(), ids=lambda x: x if isinstance(x, str) else "")
def test_stressz_forgatokonyv(load_server, tmp_path, name, lr):
    run = CrisisRun(load_server, tmp_path)
    srv = run.srv
    data, n0 = scenario_data(srv.FALLBACK_UNIVERSE, lr, seed=len(name))
    days = data["SPY"].index
    off, ratio = srv.market_exit_states(data["SPY"]["close"].values)
    assert not off[n0 - 1], "a forgatókönyv kezdetén BENT kell lennie"
    sig = next((i for i in range(n0, len(days)) if off[i]), None)
    assert sig is not None and sig + 1 < len(days), f"{name}: a pálya nem váltotta ki a piaci kiszállást"
    acct = Account(run)
    thr = srv.CFG.max_drawdown_pct
    peak = 20_000.0

    def day(i):
        nonlocal peak
        nav = acct.mark(data, days[i])
        peak = max(peak, nav)
        bot, new = run.day(data, str(days[i].date()))
        dd = 1 - nav / peak
        if dd < thr - 0.02:                          # a küszöb alatt a vészfék nem kapcsolhat be
            assert not srv.kill_active(), f"{name}: vészfék {dd:.1%} visszaesésnél"
        if dd >= thr:
            assert srv.kill_active() and any("VÉSZFÉK" in m for m in run.sent.msgs)
        return bot, new

    # 1) a forgatókönyv első napja: BENT, a bot vesz
    bot, new = day(n0)
    held = sorted(t.contract.symbol for t in new if t.order.action == "BUY")
    assert len(held) == 3, f"{name}: {held}"
    # 2) a jel utáni nap: minden momentum-pozícióra eladás a záróáron, vétel nincs, riasztás
    before = sorted(s for s, p in run.ib.positions_.items() if p["qty"] > 0)
    assert before == held, f"{name}: a jel előtt elsült stop? {before} / {held}"
    bot, new = day(sig + 1)
    sells = sorted(t.contract.symbol for t in new if t.order.action == "SELL" and t.order.orderType == "LOC")
    assert sells == before, f"{name}: eladás {sells}, tartott {before}"
    assert not any(p["qty"] > 0 for p in run.ib.positions_.values())
    assert not [t for t in new if t.order.action == "BUY"]
    assert any(m.startswith("🔴 PIACI KISZÁLLÁS") for m in run.sent.msgs)
    # 3) KINT alatt (ha a pálya még ott van) nincs vétel
    mids = [i for i in range(sig + 2, len(days)) if off[i - 1] and off[i]]
    if mids:
        bot, new = day(mids[min(3, len(mids) - 1)])
        assert not [t for t in new if t.order.action == "BUY"]
        assert "a visszatéréshez" in run.sent.msgs[-1]
    # 4) visszatérés (ha a pálya visszajön): a következő napon teljes méretű vételek
    back = next((i for i in range(sig + 1, len(days) - 1) if off[i - 1] and not off[i]), None)
    if back is not None and ratio[back] > 1.0:
        bot, new = day(back + 1)
        buys = [t for t in new if t.order.action == "BUY" and t.order.orderType == "LOC"]
        if not srv.kill_active():
            # a bot a terv szerinti, teljes méretű vételeket küldi (a szektor- és korrelációs limit, illetve az
            # abszolút momentum-szűrő mély zuhanás után 3-nál kevesebbet is hagyhat)
            planned = sorted(p["symbol"] for p in bot.plan["proposals"] if p.get("size_scale") == 1.0)
            assert buys and sorted(t.contract.symbol for t in buys) == planned, f"{name}: {planned}"
            eq = run.ib.nav()
            for t in buys:
                assert t.order.totalQuantity * t.order.lmtPrice > 0.25 * eq               # nem fél méret
            assert any(m.startswith("🟢 PIACI VISSZATÉRÉS") for m in run.sent.msgs)
            pool = list(srv.eligible_rank(bot.plan["rank"])["symbol"].head(2 * srv.CFG.top_n))
            assert {t.contract.symbol for t in buys} <= set(pool)                          # a tartási határon belülről
