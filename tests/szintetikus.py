"""Determinisztikus, szintetikus napi árfolyamok a tesztekhez (hálózat nélkül).

A momentum-sorrend szándékosan ismert: az ELEJE lista papírjai a legerősebbek, ebben a sorrendben. Az első három
(NVDA, AVGO, AMD) mind 'Tech', így a 2-es szektorlimit miatt a harmadik kimarad; a negyedik (LLY) a lendulet
profil (top-3) havi fordulóján már a tartási határon kívül van, más napokon (top-6) belül."""
import datetime as dt
from typing import Dict, Optional

import numpy as np
import pandas as pd

ELEJE = ["NVDA", "AVGO", "AMD", "LLY", "JPM", "XOM", "CAT", "COST", "NFLX", "HD", "LIN", "NEE", "GE", "WMT"]
GYENGE = ["INTC", "BA", "NKE", "VZ"]       # negatív 12 havi hozam (abszolút momentum: nem vehető)


def _frame(idx: pd.DatetimeIndex, logret: np.ndarray, last_px: float, volume_usd: float = 80e6) -> pd.DataFrame:
    path = np.exp(np.cumsum(logret))
    close = last_px * path / path[-1]
    return pd.DataFrame({"open": close * 0.999, "high": close * 1.004, "low": close * 0.996, "close": close,
                         "volume": volume_usd / close}, index=idx)


def market(universe: Dict[str, str], end: dt.date, days: int = 820, spy: str = "bika",
           seed: int = 7) -> Dict[str, pd.DataFrame]:
    """{szimbólum: OHLCV} a SPY-jal együtt, az `end` napig (bezárólag).
    spy='bika': a SPY a 200 napos átlaga fölött; spy='medve': az utolsó ~3 hónapban enyhén a 200 napos átlag alá esik
    (0,95 és 1,00 x SMA200 közé: félméret, de a piaci kiszállás még nem); spy='valsag': mélyen az átlag alá (KINT)."""
    idx = pd.bdate_range(end=pd.Timestamp(end), periods=days)
    rng = np.random.default_rng(seed)
    out: Dict[str, pd.DataFrame] = {}
    syms = sorted(universe)
    rest = [s for s in syms if s not in ELEJE and s not in GYENGE]
    drift: Dict[str, float] = {}
    for i, s in enumerate(ELEJE):
        drift[s] = 1.10 - 0.07 * i                       # 1.10, 1.03, 0.96, ... (éves log-hozam)
    for i, s in enumerate(rest):
        drift[s] = 0.15 - 0.30 * i / max(1, len(rest) - 1)   # +0.15 ... -0.15
    for s in GYENGE:
        drift[s] = -0.40
    for i, s in enumerate(syms):
        mu = drift.get(s, 0.0) / 252.0
        r = mu + 0.002 * rng.standard_normal(days)
        out[s] = _frame(idx, r, last_px=60.0 + 3.0 * i)
    r = np.full(days, 0.12 / 252.0) + 0.001 * rng.standard_normal(days)
    if spy == "medve":
        r[-70:] = -0.25 / 252.0
    elif spy == "valsag":
        r[-70:] = -0.90 / 252.0
    out["SPY"] = _frame(idx, r, last_px=500.0, volume_usd=20e9)
    return out


def last_close(data: Dict[str, pd.DataFrame], sym: str) -> float:
    return float(data[sym]["close"].iloc[-1])


def prev_business_day(d: dt.date) -> dt.date:
    p = d - dt.timedelta(days=1)
    while p.weekday() >= 5:
        p -= dt.timedelta(days=1)
    return p


def write_cache(srv, data: Dict[str, pd.DataFrame], only: Optional[set] = None) -> None:
    """A szerver gyorsítótárába írja az adatokat (a mai kulcs alá), így a load_prices hálózat nélkül megtalálja."""
    srv.ensure_dirs()
    for s, df in data.items():
        if only is None or s in only:
            df.to_csv(srv._cache_path(s))
