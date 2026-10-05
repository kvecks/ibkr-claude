"""Közös eszközök a nagy kockázatú ("high-risk / high-alpha") stratégiák kutatásához.

Mindegyik kutatási szkript ezt használja, hogy az eredmények összehasonlíthatók legyenek:
  - ugyanaz a panel (pit_backtest.Panel: időpont-helyes S&P 500 + ETF-ek, 1995-2026),
  - ugyanaz a kamat- és költségmodell a szintetikus tőkeáttételes ETF-ekhez,
  - ugyanazok a mutatók, mintán belüli / kívüli szakaszok és válságablakok.

Szintetikus tőkeáttételes ETF (napi újrasúlyozás, mint a TQQQ / UPRO / SOXL / SQQQ / SPXU):
    r_L = L * r_index + (1 - L) * rf_napi - |L - 1| * finanszírozási_felár_napi - költséghányad_napi
  L = 3: 3r - 2(rf + felár) - díj;  L = -3: -3r + 4rf - 4·felár - díj. Felár: évi 0.5%, díj: évi 0.95%.
  A mögöttes index: az osztalékkal korrigált ETF-árfolyam (QQQ, SPY, SOXX ...), ezért az osztalék is "tőkeáttételes" -
  ez kicsit kedvezőbb a valóságnál (a valódi 3x ETF a teljes hozamú indexet követi, de a díjak ezt nagyrészt lefedik).

Kockázatmentes kamat: a 3 hónapos amerikai kincstárjegy éves átlaghozama (kerekítve, kézi táblázat), naponta 1/252-ed rész.
"""
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pit_backtest as pb  # noqa: E402

DATA = os.environ.get("PIT_DATA") or None    # None: kutatas/adat (lásd pit_adat.data_dir)

# 3 hónapos T-bill éves átlag (%), kerekítve
TBILL = {1995: 5.5, 1996: 5.0, 1997: 5.1, 1998: 4.8, 1999: 4.6, 2000: 5.8, 2001: 3.4, 2002: 1.6, 2003: 1.0,
         2004: 1.4, 2005: 3.2, 2006: 4.7, 2007: 4.4, 2008: 1.4, 2009: 0.15, 2010: 0.14, 2011: 0.05, 2012: 0.09,
         2013: 0.06, 2014: 0.03, 2015: 0.05, 2016: 0.32, 2017: 0.93, 2018: 1.94, 2019: 2.06, 2020: 0.36,
         2021: 0.04, 2022: 2.02, 2023: 5.07, 2024: 4.97, 2025: 4.2, 2026: 3.8}
FIN_SPREAD = 0.005      # évi finanszírozási felár a tőkeáttételes részre
FEE = 0.0095            # évi költséghányad (TQQQ/UPRO/SOXL/SQQQ ~0.9-1.0%)
COST_BPS = 5.0          # egy oldali kereskedési költség (csúszás + jutalék) bp-ben, ETF-nél
STOCK_COST_BPS = 6.0    # egyedi részvénynél (mint a szerver)

IS_PERIOD = ("1997-01-01", "2011-12-31")    # mintán belül: paraméterválasztás csak itt
OOS_PERIOD = ("2012-01-01", "2026-12-31")   # mintán kívül: csak ellenőrzés
CRISES = {
    "dotcom 2000-02": ("2000-03-24", "2002-10-09"),
    "GFC 2007-09": ("2007-10-09", "2009-03-09"),
    "rebound 2009": ("2009-03-09", "2009-09-30"),
    "2011 nyar": ("2011-04-29", "2011-10-03"),
    "2018 Q4": ("2018-09-20", "2018-12-24"),
    "Covid 2020": ("2020-02-19", "2020-03-23"),
    "2022 bear": ("2022-01-03", "2022-10-12"),
}

_PANEL = None


def panel():
    """A teljes panel (egyszer töltődik be, ~26 mp, ~1.7 GB)."""
    global _PANEL
    if _PANEL is None:
        _PANEL = pb.Panel(DATA)
    return _PANEL


def rf_daily(dates: pd.DatetimeIndex) -> np.ndarray:
    return np.array([TBILL.get(d.year, 2.0) / 100.0 / 252.0 for d in dates])


def series(P, ticker: str) -> pd.Series:
    """Osztalékkal korrigált záróár (előre kitöltve), a panel dátumaival."""
    return pd.Series(P.last[:, P.ci[ticker]], index=P.dates)


def leveraged(P, ticker: str, L: float, fee: float = FEE, spread: float = FIN_SPREAD) -> pd.Series:
    """Szintetikus L-szeres napi újrasúlyozású ETF vagyongörbéje (1.0-ról indul az első érvényes napon)."""
    s = series(P, ticker)
    r = s.pct_change()
    rf = pd.Series(rf_daily(P.dates), index=P.dates)
    rl = L * r + (1 - L) * rf - abs(L - 1) * spread / 252.0 - fee / 252.0
    rl = rl.where(s.notna() & s.shift(1).notna())
    first = rl.first_valid_index()
    rl = rl.loc[first:].fillna(0.0).clip(lower=-0.999)
    return (1 + rl).cumprod()


def cash_curve(P) -> pd.Series:
    return pd.Series(np.cumprod(1 + rf_daily(P.dates)), index=P.dates)


def _m(eq: pd.Series) -> dict:
    eq = eq.dropna()
    if len(eq) < 30:
        return {"CAGR": float("nan"), "Sharpe": float("nan"), "MaxDD": float("nan"), "vol": float("nan")}
    r = eq.pct_change().dropna().to_numpy()
    yrs = len(r) / 252.0
    cagr = float(eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1 if eq.iloc[-1] > 0 else -1.0
    sd = r.std(ddof=1)
    return {"CAGR": cagr, "Sharpe": float(r.mean() / sd * math.sqrt(252)) if sd > 0 else 0.0,
            "MaxDD": float((eq / eq.cummax() - 1).min()), "vol": float(sd * math.sqrt(252))}


def report(name: str, eq: pd.Series, start: str = "1997-01-02") -> dict:
    """Egységes eredménysor: teljes időszak, mintán belül / kívül, válságok (hozam és belső max. visszaesés)."""
    eq = eq.loc[start:].dropna()
    eq = eq / eq.iloc[0]
    out = {"name": name, "start": str(eq.index[0].date()), "end": str(eq.index[-1].date()),
           "final_x": float(eq.iloc[-1])}
    for k, v in _m(eq).items():
        out[k] = v
    for lab, (a, b) in (("IS", IS_PERIOD), ("OOS", OOS_PERIOD)):
        for k, v in _m(eq.loc[a:b]).items():
            out[f"{lab}_{k}"] = v
    for k, (a, b) in CRISES.items():
        s = eq.loc[a:b]
        out[f"{k} ret"] = float(s.iloc[-1] / s.iloc[0] - 1) if len(s) > 1 else float("nan")
        out[f"{k} dd"] = float((s / s.cummax() - 1).min()) if len(s) > 1 else float("nan")
    # "nullázódás": a legmélyebb visszaesés a teljes időszakban és az, hogy a vagyon valaha 10% alá esett-e
    out["min_wealth"] = float(eq.min())
    return out


def table(rows, cols=("CAGR", "Sharpe", "MaxDD", "IS_CAGR", "IS_MaxDD", "OOS_CAGR", "OOS_Sharpe", "OOS_MaxDD",
                      "dotcom 2000-02 ret", "GFC 2007-09 ret", "Covid 2020 ret", "2022 bear ret", "final_x")) -> str:
    df = pd.DataFrame(rows).set_index("name")
    cols = [c for c in cols if c in df.columns]
    out = df[cols].copy()
    for c in cols:
        if c in ("Sharpe", "OOS_Sharpe", "IS_Sharpe"):
            out[c] = df[c].map(lambda v: f"{v:.2f}")
        elif c == "final_x":
            out[c] = df[c].map(lambda v: f"{v:,.0f}x")
        else:
            out[c] = df[c].map(lambda v: f"{v * 100:+.1f}%" if pd.notna(v) else "n/a")
    return out.to_string()


def lendulet_curve(P, start: str = "1997-01-02") -> pd.Series:
    """A meglévő 'lendulet' profil vagyongörbéje az időpont-helyes S&P 500-on (összehasonlítási alap)."""
    return pb.run_profile(P, "lendulet", pb.Opts(start=start))["equity"]
