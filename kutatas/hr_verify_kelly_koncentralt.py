"""Független ellenőrzés: a B család (kelly_koncentralt) IS-kiválasztott konfigurációja, top1_k100_p45_m12_cash.

Saját, minimális újraírás (a hr_kelly.py-t NEM importálja). Csak a panelt (hc.panel), a szerver monte_carlo-ját
(a Kelly-hányadhoz) és a hc.report mutatóit használja. Szabályok:
  - döntés a t. nap zárásán, teljesítés a t+1. nap záróárán; stop napon belül min(nyitó, stop) áron;
  - univerzum: az akkori S&P 500 tagok (SPY nélkül), ár >= 5 USD, DV20 >= küszöb, 252 nap előzmény;
  - jel: 12-1 momentum, csak pozitív 12 havi hozam; SPY < SMA200 -> minden készpénzbe, nincs vétel;
  - tartás: a forduló napjain (következő nap a hónap 1-7.) top-1, egyébként top-2; vétel csak üres számlánál,
    a rangsor első 3 helyéről, méret = min(kelly_full, 1) x tőke; fix 45%-os stop a belépési ártól.
Használat: python kutatas/hr_verify_kelly_koncentralt.py [--seed N] [--sims N] [--nokelly]
"""
import argparse
import dataclasses
import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hr_common as hc  # noqa: E402
import pit_backtest as pb  # noqa: E402

srv = pb.srv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0, help="0: ugyanaz a mag-séma, mint a szerző (crc32(j|t))")
    ap.add_argument("--sims", type=int, default=1000)
    ap.add_argument("--nokelly", action="store_true", help="Kelly nélkül (teljes tőke)")
    ap.add_argument("--bucket", type=int, default=1, help="MC gyorsítótár vödör (napok), pit_backtest.Sim: 5")
    ap.add_argument("--stalefix", action="store_true", help="adat nélküli kiszállás 0 értéken (szigorú teszt)")
    a = ap.parse_args()

    P = hc.panel()
    D = P.dates
    nT, nN = P.Cf.shape
    COST = 6.0 / 1e4
    STOP = 0.45

    # --- saját jelek (csak a t. napi zárásig ismert adat)
    cf = pd.DataFrame(P.Cf)
    mom = (cf.shift(21) / cf.shift(252) - 1).to_numpy()
    r12 = (cf / cf.shift(252) - 1).to_numpy()
    lr = np.log(cf).diff()
    hist_ok = (lr.rolling(252).count() >= 252).to_numpy()
    jspy = P.ci["SPY"]
    spy = cf[jspy]
    regime = (spy > spy.rolling(200).mean()).to_numpy()
    dv20 = P.DV20      # panel: 20 napos átlagos dollárforgalom
    del cf, lr

    # MC-hez a szerver globális beállításai (lendulet + felülírások)
    c = srv.profile_cfg("lendulet")
    c.stop_mode, c.stop_pct = "pct", STOP
    c.cost_bps_side = 6.0
    srv.apply_profile("lendulet")
    for f in dataclasses.fields(c):
        setattr(srv.CFG, f.name, getattr(c, f.name))
    mc_cache = {}

    def kelly(j, t):
        if a.nokelly:
            return 1.0
        tk = (t // a.bucket) * a.bucket if a.bucket > 1 else t
        key = (j, tk)
        if key in mc_cache:
            return mc_cache[key]
        cl = P.Cf[max(0, t - 300):t + 1, j]
        cl = cl[np.isfinite(cl)]
        sd = f"{j}|{t}" if a.seed == 0 else f"v{a.seed}|{j}|{t}"
        try:
            r = srv.monte_carlo(cl, P.ATR[t, j], sims=a.sims, seed=zlib.crc32(sd.encode()), cost_rt=2 * COST)
            k = float(r["kelly_full"])
        except ValueError:
            k = 0.0
        mc_cache[key] = k
        return k

    t0 = int(D.searchsorted(pd.Timestamp("1997-01-02")))
    cash, pos = 100_000.0, None       # pos: dict(j, sh, entry, stop, t)
    eq = np.full(nT, np.nan)
    pend_exit, pend_buy = False, None  # pend_buy: (j, érték)
    log = []                           # (belépés, kilépés, papír, hozam, fajta, stale)
    for t in range(t0, nT):
        # 1) napon belüli stop (a belépés másnapjától)
        if pos is not None and t > pos["t"]:
            lo, op = P.L[t, pos["j"]], P.O[t, pos["j"]]
            if np.isfinite(lo) and lo <= pos["stop"]:
                px = min(op, pos["stop"]) if np.isfinite(op) else pos["stop"]
                cash += pos["sh"] * px * (1 - COST)
                log.append((D[pos["t"]], D[t], P.cols[pos["j"]], px / pos["entry"] - 1, "STOP", False))
                pos, pend_exit = None, False
        # 2) tegnapi döntések: zárás, majd vétel a mai záróáron
        if pend_exit and pos is not None:
            j = pos["j"]
            stale = not np.isfinite(P.C0[t, j])
            px = P.last[t, j]
            if stale and a.stalefix:
                px = 0.0
            cash += pos["sh"] * px * (1 - COST)
            log.append((D[pos["t"]], D[t], P.cols[j], px / pos["entry"] - 1, "EXIT", stale))
            pos = None
        pend_exit = False
        if pend_buy is not None and pos is None:
            j, val = pend_buy
            px = P.C0[t, j]
            if np.isfinite(px) and px > 0:
                val = min(val, cash / (1 + COST))
                if val > 1.0:
                    cash -= val * (1 + COST)
                    pos = {"j": j, "sh": val / px, "entry": px, "stop": px * (1 - STOP), "t": t}
        pend_buy = None
        # 3) értékelés
        pv = pos["sh"] * P.last[t, pos["j"]] if pos is not None else 0.0
        E = cash + pv
        eq[t] = E
        if t == nT - 1:
            break
        # 4) döntés a mai zárás alapján
        rot = D[t + 1].day <= 7
        mem = P.member[t].copy()
        mem[jspy] = False
        valid = mem & hist_ok[t] & np.isfinite(mom[t])
        liq = valid & (P.raw[t] >= 5.0) & (dv20[t] >= P.dv_thr[t])
        elig = liq & (r12[t] > 0)
        ej = np.flatnonzero(elig)
        rank = ej[np.argsort(-mom[t, ej], kind="stable")]
        reg = bool(regime[t])
        if pos is not None:
            j = pos["j"]
            keep_n = 1 if rot else 2
            if (not reg) or (not valid[j]) or not (r12[t, j] > 0) or (j not in set(rank[:keep_n].tolist())):
                pend_exit = True
        elif reg:
            for j in rank[:3]:
                k = kelly(int(j), t)
                v = min(k, 1.0, cash / E) * E
                if v >= 1.0:
                    pend_buy = (int(j), v)
                    break

    eqs = pd.Series(eq[t0:], index=D[t0:]).dropna()
    rep = hc.report("verify top1_k100_p45_m12_cash", eqs)
    cols = ["CAGR", "Sharpe", "MaxDD", "IS_CAGR", "IS_MaxDD", "OOS_CAGR", "OOS_Sharpe", "OOS_MaxDD",
            "dotcom 2000-02 ret", "GFC 2007-09 ret", "Covid 2020 ret", "2022 bear ret"]
    print(f"args: {vars(a)}")
    print(hc.table([rep], cols=cols))
    for k in cols:
        print(f"  {k}: {rep[k]:.4f}")
    L = pd.DataFrame(log, columns=["entry", "exit", "sym", "ret", "kind", "stale"])
    yrs = (len(eqs) - 1) / 252
    print(f"lezárt ügyletek: {len(L)} ({len(L) / yrs:.1f}/év), stop: {(L.kind == 'STOP').sum()}, "
          f"adat nélküli (stale) kiszállás: {L.stale.sum()}")
    if L.stale.any():
        print(L[L.stale].to_string())
    print("legjobb ügyletek:\n" + L.sort_values("ret", ascending=False).head(12).to_string())
    print("legrosszabb ügyletek:\n" + L.sort_values("ret").head(6).to_string())
    yr = eqs.resample("YE").last()
    yr = pd.concat([eqs.iloc[:1], yr]).pct_change().dropna()
    print("éves: " + "  ".join(f"{d.year}:{v:+.0%}" for d, v in yr.items()))
    x = eqs.loc["2012-01-01":"2025-12-31"]
    print(f"OOS 2012-2025 CAGR: {hc._m(x)['CAGR']:.4f};  2005- CAGR: {hc._m(eqs.loc['2005-01-01':])['CAGR']:.4f}")
    # legnagyobb napi hozamok (rossz adat-tüskék?)
    r = eqs.pct_change().dropna()
    print("legnagyobb napi hozamok: " + ", ".join(f"{d.date()} {v:+.1%}" for d, v in r.nlargest(8).items()))
    print("legkisebb napi hozamok: " + ", ".join(f"{d.date()} {v:+.1%}" for d, v in r.nsmallest(5).items()))


if __name__ == "__main__":
    main()
