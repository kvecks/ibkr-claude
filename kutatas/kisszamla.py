"""Kis számla realitása: egész darab, IBKR Pro fix díj, csúszás, megfizethetetlen jelölt (pit_backtest Opts.small).

A kutatási motor alapból tört darabbal és fix 6 bp/oldal költséggel számol. Kis számlán ez túl optimista:
  - csak egész darab vehető, a tényleges (nem korrigált) árfolyamon;
  - IBKR Pro fix díj: 0,005 USD/db, min. 1 USD, max. a kötés értékének 1%-a, plusz 3 bp csúszás;
  - ha egy darab drágább a célértéknél, a jelölt már a döntésnél kimarad, és a következő jön (mint a szerverben).

Reprodukálás: lendulet + válságvédelem, 5000 USD, 2020-01-02-tól (külső előzetes mérés: évi 24,2% a 25,4% helyett,
díj a tőke ~1,2%-a évente, túl drága papír miatt nem kellett vételt kihagyni, 10 000 USD-tól a különbség eltűnik).

    python kutatas/kisszamla.py                 # táblák a kimenetre
"""
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pit_backtest as pb  # noqa: E402
import valsagvedelem as vv  # noqa: E402

START = "2020-01-02"
STARTS = ("2020-01-02", "2015-01-02", "2010-01-04")
SIZES = (2_500.0, 5_000.0, 10_000.0, 20_000.0, 1_000_000.0)      # 1 M USD: a súrlódásmentes viszonyítás
OUT = HERE / "kisszamla_eredmeny.csv"


def run(P, off, profile: str, equity: float, small: bool, pool: str, start: str = START) -> dict:
    r = pb.run_profile(P, profile, pb.Opts(start=start, off=off, equity=equity, small=small, entry_pool=pool))
    m = pb.metrics(r["equity"])
    yrs = m["years"]
    avg_eq = float(r["equity"].mean())
    st = r.get("stats") or {}
    kinds = Counter(k for _, _, k, _ in r["trades"])
    out = {"profile": profile, "start": start, "equity": equity, "small": small, "pool": pool, "CAGR": m["CAGR"],
           "MaxDD": m["MaxDD"], "cost_pct_yr": r["fees"] / yrs / avg_eq, "trades_yr": len(r["trades"]) / yrs,
           "expo": float(r["expo"].mean()), "kinds": dict(kinds), "years": yrs}
    if small:
        out.update(commission_pct_yr=st["commission"] / yrs / avg_eq, slippage_pct_yr=st["slippage"] / yrs / avg_eq,
                   orders_yr=st["orders"] / yrs, min_fee_share=st["min_fee_orders"] / max(1, st["orders"]),
                   unaffordable=st["unaffordable"], unaffordable_names=st["unaffordable_names"][:10],
                   topup_too_small=st["topup_too_small"])
    return out


def main():
    P = pb.Panel()
    off, _ = vv.market_exit_states(P.spy)
    rows = []
    for pool in ("3N", "lim"):
        for start in STARTS:
            rows.append(run(P, off, "lendulet", 5_000.0, False, pool, start))
            for eq in SIZES:
                rows.append(run(P, off, "lendulet", eq, True, pool, start))
                print(f"{pool} {start} {eq:,.0f}: kész", file=sys.stderr, flush=True)
    df = pd.DataFrame([{k: v for k, v in r.items() if k not in ("kinds", "unaffordable_names")} for r in rows])
    df.to_csv(OUT, index=False)
    print(f"lendulet + válságvédelem; tört darab, 6 bp = a kutatási motor alapbeállítása; kis számla = egész darab, "
          f"IBKR Pro fix díj + 3 bp csúszás; -> {OUT.name}\n")
    for pool in ("3N", "lim"):
        for start in STARTS:
            g = {(r["small"], r["equity"]): r for r in rows if r["pool"] == pool and r["start"] == start}
            ref = g[(True, 1_000_000.0)]["CAGR"]
            base = g[(False, 5_000.0)]
            print(f"{pool}, {start} - {P.dates[-1].date()}: tört darab 6 bp {base['CAGR'] * 100:.1f}% "
                  f"(költség {base['cost_pct_yr'] * 100:.2f}%/év)")
            for eq in SIZES:
                r = g[(True, eq)]
                print(f"  {eq:>11,.0f} USD: {r['CAGR'] * 100:5.1f}%  (a nagy számlához {(r['CAGR'] - ref) * 100:+.2f} pont)  "
                      f"díj {r['commission_pct_yr'] * 100:.2f}% + csúszás {r['slippage_pct_yr'] * 100:.2f}%/év, "
                      f"minimumdíjas {r['min_fee_share'] * 100:.0f}%, kitettség {r['expo'] * 100:.0f}%, "
                      f"drága jelölt kihagyva: {r['unaffordable']}")
    return rows


if __name__ == "__main__":
    main()
