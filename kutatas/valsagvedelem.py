"""Kétlépcsős piaci védelem (válságvédelem) időpont-helyes vizsgálata a pit_backtest.Sim motorral.

1. lépcső (a meglévő szabály): SPY < SMA200 -> az új pozíciók fél méretűek, fölötte feltöltés.
2. lépcső (új), állapotgép a SPY osztalékkal korrigált napi záróárán és a 200 napos egyszerű átlagán (a mai zárással):
     BENT: ha záró < 0.95 x SMA200 -> KINT;   KINT: ha záró > 1.00 x SMA200 -> BENT.   Kezdőállapot: BENT.
   KINT alatt (a t. nap zárója alapján, végrehajtás a t+1. nap záróárán): minden momentum-pozíció zárása, vétel és
   feltöltés tilos; a mag-profil SPY-magja marad, ahogy most.

    python kutatas/valsagvedelem.py            # reprodukálás: 3N (v5.3) és lim (v6.x) vételi körrel, váltási dátumok,
                                               # válságablakok, évenkénti különbség
"""
import sys
import time
from pathlib import Path
from typing import List, Tuple

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pit_backtest as pb  # noqa: E402

BELOW, ABOVE, N = 0.95, 1.00, 200


def market_exit_states(close, below: float = BELOW, above: float = ABOVE, n: int = N
                       ) -> Tuple[np.ndarray, np.ndarray]:
    """(off, arány): off[t] igaz = KINT a t. nap zárója után. A SMA a t. nappal bezárólag az utolsó n záró átlaga;
    amíg nincs n nap, az állapot BENT marad. Szigorú egyenlőtlenségek a küszöbökön."""
    c = np.asarray(close, dtype=float)
    s = pd.Series(c).rolling(n, min_periods=n).mean().to_numpy()
    off = np.zeros(len(c), dtype=bool)
    ratio = np.full(len(c), np.nan)
    state = False
    for t in range(len(c)):
        if np.isfinite(c[t]) and np.isfinite(s[t]) and s[t] > 0:
            ratio[t] = c[t] / s[t]
            if not state and c[t] < below * s[t]:
                state = True
            elif state and c[t] > above * s[t]:
                state = False
        off[t] = state
    return off, ratio


def transitions(dates, off) -> List[Tuple[str, str]]:
    out = []
    for t in range(1, len(off)):
        if off[t] != off[t - 1]:
            out.append(("KI" if off[t] else "BE", str(pd.Timestamp(dates[t]).date())))
    return out


def run(P, profile: str, start: str, end: str = "", off=None, pool: str = "lim", core_hold: bool = False):
    o = pb.Opts(start=start, end=end, off=off, entry_pool=pool, off_core_hold=core_hold)
    return pb.run_profile(P, profile, o)


def yearly(eq: pd.Series) -> pd.Series:
    y = eq.groupby(eq.index.year).last()
    first = eq.iloc[0]
    return y / pd.concat([pd.Series([first], index=[y.index[0] - 1]), y.iloc[:-1]]).values - 1


def main():
    t0 = time.time()
    P = pb.Panel(sys.argv[1] if len(sys.argv) > 1 else None)
    spy = P.spy
    off, ratio = market_exit_states(spy)
    start = "1997-01-02"
    a = int(P.dates.searchsorted(pd.Timestamp(start)))
    tr = [x for x in transitions(P.dates, off) if x[1] >= start]
    print(f"SPY-adat: {P.dates[np.flatnonzero(np.isfinite(spy))[0]].date()} - {P.dates[-1].date()}")
    print(f"váltások {start} óta: {len(tr)} ({sum(1 for k, _ in tr if k == 'KI')} kiszállás); KINT az idő "
          f"{off[a:].mean() * 100:.1f}%-ában")
    print("  " + "; ".join(f"{k} {d}" for k, d in tr))
    rows, curves = [], {}
    for pool in ("3N", "lim"):
        for prof in ("lendulet", "momentum", "mag"):
            for lab, o_ in (("alap", None), ("+ válságvédelem", off)):
                r = run(P, prof, start, off=o_, pool=pool)
                eq = r["equity"]
                curves[(pool, prof, lab)] = eq
                row = pb.summarize(f"{prof} / {pool} / {lab}", eq)
                for k2, (x, y) in (("1997-2011", ("1997-01-02", "2011-12-31")), ("2012-2026", ("2012-01-01", "2026-12-31"))):
                    row[k2] = pb.metrics(eq.loc[x:y])["CAGR"]
                rows.append(row)
            print(f"{pool}/{prof} kész ({time.time() - t0:.0f} mp)", file=sys.stderr)
    for pool in ("3N", "lim"):                 # a mag ETF-magja KINT alatt nem igazodik vissza (mint az élő szerver)
        eq = run(P, "mag", start, off=off, pool=pool, core_hold=True)["equity"]
        row = pb.summarize(f"mag / {pool} / + válságvédelem, mag KINT alatt nem igazítva", eq)
        for k2, (x, y) in (("1997-2011", ("1997-01-02", "2011-12-31")), ("2012-2026", ("2012-01-01", "2026-12-31"))):
            row[k2] = pb.metrics(eq.loc[x:y])["CAGR"]
        rows.append(row)
    print(pb.fmt_table(rows))
    print("\nÉvenkénti különbség (lendulet, lim: válságvédelem - alap, százalékpont):")
    ya, yb = yearly(curves[("lim", "lendulet", "alap")]), yearly(curves[("lim", "lendulet", "+ válságvédelem")])
    d = ((yb - ya) * 100).round(1)
    print("  " + ", ".join(f"{y}: {v:+.1f}" for y, v in d.items()))
    ya3, yb3 = yearly(curves[("3N", "lendulet", "alap")]), yearly(curves[("3N", "lendulet", "+ válságvédelem")])
    d3 = ((yb3 - ya3) * 100).round(1)
    print("Ugyanez 3N vételi körrel:\n  " + ", ".join(f"{y}: {v:+.1f}" for y, v in d3.items()))


if __name__ == "__main__":
    main()
