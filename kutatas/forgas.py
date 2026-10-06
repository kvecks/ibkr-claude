"""Fölösleges forgás: a vételi kör a tartási határon belül (v6.0, entry_pool="lim") a v5.3-as top-3N helyett.

A v5.3-ig a napi rutin a rangsor első 3N helyéről vett, de a havi fordulón top-N-en, egyébként top-2N-en kívül
zárt. Ami a 2N+1 ... 3N helyről jött, az másnap zárási javaslatot kaphatott: fölösleges ki-be, kis számlán sok
minimumdíj. A javítás (v6.0): a vételi jelölt csak a tartási határon belülről jön.

Ez a szkript a két vételi kört veti össze külön számokkal, ugyanazon az időpont-helyes adaton (1997-2026, 6 bp/oldal),
válságvédelemmel és nélküle: hozam, visszaesés, vételek / zárások évente, a vétel után 4, illetve 6 kereskedési napon
belüli zárások aránya, átlagos tartási idő, és a kis számla (5000 USD) díjterhe.

    python kutatas/forgas.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pit_backtest as pb  # noqa: E402
import valsagvedelem as vv  # noqa: E402

OUT = HERE / "forgas_eredmeny.csv"


def holdings(P, trades) -> list:
    """A lezárt pozíciók tartási ideje kereskedési napban (vétel / félméretes vétel -> zárás / stop)."""
    open_, out = {}, []
    for d, s, k, _ in trades:
        i = int(P.dates.get_loc(d))
        if k in ("BUY", "HALF"):
            open_.setdefault(s, i)
        elif k in ("EXIT", "STOP") and s in open_:
            out.append(i - open_.pop(s))
    return out


def stats(P, profile: str, pool: str, off) -> dict:
    r = pb.run_profile(P, profile, pb.Opts(off=off, entry_pool=pool))
    m = pb.metrics(r["equity"])
    yrs = m["years"]
    kinds = pd.Series([k for _, _, k, _ in r["trades"]]).value_counts()
    h = np.array(holdings(P, r["trades"]))
    return {"profile": profile, "pool": pool, "crisis": off is not None, "CAGR": m["CAGR"], "MaxDD": m["MaxDD"],
            "Sharpe": m["Sharpe"], "buys_yr": (kinds.get("BUY", 0) + kinds.get("HALF", 0)) / yrs,
            "topups_yr": kinds.get("TOPUP", 0) / yrs, "closes_yr": (kinds.get("EXIT", 0) + kinds.get("STOP", 0)) / yrs,
            "quick4": float(np.mean(h <= 4)) if len(h) else float("nan"),
            "quick6": float(np.mean(h <= 6)) if len(h) else float("nan"),
            "hold_days": float(np.median(h)) if len(h) else float("nan"), "cost_pct_yr": r["fees"] / yrs /
            float(r["equity"].mean())}


def small_fees(P, off, pool: str, start: str) -> dict:
    r = pb.run_profile(P, "lendulet", pb.Opts(start=start, off=off, entry_pool=pool, equity=5_000.0, small=True))
    m = pb.metrics(r["equity"])
    yrs, avg = m["years"], float(r["equity"].mean())
    st = r["stats"]
    return {"pool": pool, "start": start, "CAGR": m["CAGR"], "orders_yr": st["orders"] / yrs,
            "commission_pct_yr": st["commission"] / yrs / avg, "slippage_pct_yr": st["slippage"] / yrs / avg}


def main():
    P = pb.Panel()
    off, _ = vv.market_exit_states(P.spy)
    rows = []
    for crisis in (False, True):
        for profile in ("lendulet", "momentum", "mag"):
            for pool in ("3N", "lim"):
                rows.append(stats(P, profile, pool, off if crisis else None))
                print(f"{profile} {pool} {'válságvédelemmel' if crisis else 'nélküle'}: kész", file=sys.stderr, flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)
    for crisis in (False, True):
        print(f"\n{'Válságvédelemmel' if crisis else 'Válságvédelem nélkül'} (1997-2026, 6 bp/oldal):")
        print("| profil | vételi kör | évi hozam | max. visszaesés | vétel / év | feltöltés / év | zárás / év | "
              "zárás 4 napon belül | zárás 6 napon belül | medián tartás (nap) |")
        print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for _, r in df[df.crisis == crisis].iterrows():
            print(f"| {r.profile} | {'top-3N (v5.3)' if r.pool == '3N' else 'tartási határ (v6.0)'} | "
                  f"{r.CAGR * 100:.1f}% | {r.MaxDD * 100:.1f}% | {r.buys_yr:.0f} | {r.topups_yr:.1f} | {r.closes_yr:.0f} | "
                  f"{r.quick4 * 100:.0f}% | {r.quick6 * 100:.0f}% | {r.hold_days:.0f} |")
    print("\nKis számla (lendulet + válságvédelem, 5000 USD, egész darab, IBKR Pro díj + 3 bp):")
    for start in ("2010-01-04", "2020-01-02"):
        for pool in ("3N", "lim"):
            f = small_fees(P, off, pool, start)
            print(f"  {start}-tól, {pool}: {f['orders_yr']:.0f} megbízás / év, díj {f['commission_pct_yr'] * 100:.2f}% + "
                  f"csúszás {f['slippage_pct_yr'] * 100:.2f}% a tőkéből évente, évi hozam {f['CAGR'] * 100:.1f}%")
    print(f"\n-> {OUT}")


if __name__ == "__main__":
    main()
