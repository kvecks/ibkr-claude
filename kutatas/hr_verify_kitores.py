"""Független ellenőrzés: a 'kitores' család IS-választott konfigurációja (N20 v3 K2 reg, időstop 40, nincs stop).

Nem importálja a hr_kitores.py-t. Saját jelépítés és saját napi szimuláció:
  jel a t. zárón (PIT tag, nem SPY, ár >= 5, DV20 >= küszöb, záró_t > előző N nap max. csúcsa,
  dollárforgalom_t / előző 50 nap átlaga >= v, SPY > SMA200), vétel t+1 zárón (számla/K, a készpénzig),
  zárás: T nap tartás után a következő zárón; indexből kiesés / adatvesztés: utolsó ismert áron.
Használat: python kutatas/hr_verify_kitores.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hr_common as hc  # noqa: E402
import pit_adat  # noqa: E402


def build(P, N, v, strict=True):
    """Jel és rangsorkulcs (dátum × papír)."""
    dv = np.load(pit_adat.data_dir(hc.DATA) / "panel.npz", allow_pickle=False)["dv"]
    mp50 = 50 if strict else 40
    prev50 = pd.DataFrame(dv).rolling(50, min_periods=mp50).mean().shift(1).to_numpy()
    hiN = pd.DataFrame(P.H).rolling(N, min_periods=N if strict else N - 1).max().shift(1).to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        vr = dv / prev50
        ok = (P.member & np.isfinite(P.C0) & (P.raw >= 5.0) & (P.DV20 >= P.dv_thr[:, None])
              & (P.C0 > hiN) & (vr >= v) & P.regime.astype(bool)[:, None])
        ok[:, P.ci["SPY"]] = False
        strength = P.C0 / hiN - 1
    return ok, strength, vr


def run(P, ok, strength, K=2, T=40, cost_bps=6.0, start="1997-01-02", dead_px_mult=1.0, chan=0, trail=0.0):
    """Napi szimuláció. dead_px_mult: adatvesztéskor (nem indexkiesés) az utolsó ár szorzója (stresszteszthez)."""
    c = cost_bps / 1e4
    dates = P.dates
    t0 = int(dates.searchsorted(pd.Timestamp(start)))
    cash = 1.0
    hold = {}          # j -> [darab, belépési nap, belépési ár]
    orders_buy, orders_sell = [], []
    eqv = np.full(len(dates), np.nan)
    log = []
    lowM = pd.DataFrame(P.L).rolling(chan, min_periods=chan - 1).min().shift(1).to_numpy() if chan else None
    stop = {}          # j -> [stop, legmagasabb záró]
    for t in range(t0, len(dates)):
        # napon belüli csúszó stop (a belépés napja után)
        for j in [j for j in hold if trail > 0 and hold[j][1] < t]:
            lo, op, st = P.L[t, j], P.O[t, j], stop[j][0]
            if np.isfinite(lo) and lo <= st:
                px = min(op, st) if np.isfinite(op) else st
                sh, te, pe = hold.pop(j)
                cash += sh * px * (1 - c)
                log.append((P.cols[j], dates[te], dates[t], px / pe - 1, "stop", sh * pe))
                orders_sell = [(k, w) for k, w in orders_sell if k != j]
        # végrehajtás (tegnapi döntések) a mai zárón
        for j, why in orders_sell:
            sh, te, pe = hold.pop(j)
            px = P.last[t, j]
            if why == "data":
                px *= dead_px_mult
            cash += sh * px * (1 - c)
            log.append((P.cols[j], dates[te], dates[t], px / pe - 1, why, sh * pe))
        orders_sell = []
        for j, val in orders_buy:
            px = P.C0[t, j]
            if not (np.isfinite(px) and px > 0) or j in hold:
                continue
            val = min(val, cash / (1 + c))
            if val <= 0:
                continue
            cash -= val * (1 + c)
            hold[j] = [val / px, t, px]
            a = P.ATR[t, j] if np.isfinite(P.ATR[t, j]) else 0.02 * px
            stop[j] = [px - trail * a, px]
        orders_buy = []
        eq = cash + sum(sh * P.last[t, j] for j, (sh, _, _) in hold.items())
        eqv[t] = eq
        # döntés a mai zárón
        leaving = set()
        for j, (sh, te, pe) in hold.items():
            if not np.isfinite(P.Cf[t, j]):
                orders_sell.append((j, "data")); leaving.add(j)
            elif not P.member[t, j]:
                orders_sell.append((j, "index")); leaving.add(j)
            elif T and t - te >= T:
                orders_sell.append((j, "time")); leaving.add(j)
            elif chan and t > te and np.isfinite(lowM[t, j]) and P.Cf[t, j] < lowM[t, j]:
                orders_sell.append((j, "chan")); leaving.add(j)
        for j in hold:
            if trail > 0 and np.isfinite(P.Cf[t, j]):
                stop[j][1] = max(stop[j][1], P.Cf[t, j])
                if np.isfinite(P.ATR[t, j]):
                    stop[j][0] = max(stop[j][0], stop[j][1] - trail * P.ATR[t, j])
        slots = K - len(hold) + len(leaving)
        if slots > 0:
            cand = [j for j in np.flatnonzero(ok[t]) if j not in hold]
            cand.sort(key=lambda j: -strength[t, j])
            for j in cand[:slots]:
                orders_buy.append((j, eq / K))
    return pd.Series(eqv[t0:], index=dates[t0:]), pd.DataFrame(
        log, columns=["ticker", "entry", "exit", "ret", "why", "notional"])


def main():
    P = hc.panel()
    rows = []
    ok, strength, vr = build(P, 20, 3.0, strict=True)
    eq, tr = run(P, ok, strength)
    rows.append(hc.report("verify N20 v3 K2 reg ts40 (strict windows)", eq))
    ok2, st2, _ = build(P, 20, 3.0, strict=False)
    eq2, tr2 = run(P, ok2, st2)
    rows.append(hc.report("verify (min_periods as theirs)", eq2))
    eq3, tr3 = run(P, ok2, st2, dead_px_mult=0.0)
    rows.append(hc.report("stress: data-loss exits at 0", eq3))
    eq4, _ = run(P, ok2, st2, cost_bps=15.0)
    rows.append(hc.report("cost 15bp", eq4))
    ok5, st5, _ = build(P, 55, 3.0, strict=False)
    eq5, _ = run(P, ok5, st5, K=5, T=40, chan=27)
    rows.append(hc.report("unconstr. N55 v3 K5 reg chan27 ts40", eq5))
    eq6, _ = run(P, ok2, st2, K=5, T=0, chan=10, trail=2.0)
    rows.append(hc.report("stage1 N20 v3 K5 reg t2 chan10", eq6))
    print(hc.table(rows))
    pd.set_option("display.width", 200)
    t = tr2
    yrs = len(eq2) / 252
    print(f"\ntrades {len(t)}, /yr {len(t) / yrs:.1f}, win {np.mean(t.ret > 0):.2f}, why:\n{t.why.value_counts()}")
    print("\nlegnagyobb nyerők:\n", t.sort_values("ret", ascending=False).head(12).to_string())
    print("\nlegnagyobb vesztők:\n", t.sort_values("ret").head(12).to_string())
    print("\nadatvesztéses kiszállások:\n", t[t.why == "data"].to_string())
    # éves hozamok
    yr = eq2.groupby(eq2.index.year).last()
    yr = yr / yr.shift(1).fillna(1.0) - 1
    print("\néves hozam:\n", (yr * 100).round(1).to_string())
    # index-felvétel napi jelek aránya
    sig_days = np.argwhere(ok2)
    new_member = sum(1 for t_, j in sig_days if t_ >= 5 and not P.member[t_ - 5, j])
    print(f"\njelek: {len(sig_days)}, ebből az elmúlt 5 napban felvett tag: {new_member}")
    # napi hozam-kiugrások
    r = eq2.pct_change()
    print("\nlegnagyobb napi mozgások:\n", r.abs().sort_values(ascending=False).head(8).to_string())


if __name__ == "__main__":
    main()
