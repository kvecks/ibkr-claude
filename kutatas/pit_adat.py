"""Adat a hosszú távú, időpont-helyes (point-in-time, PIT) backtesthez.

Forrás (ingyenes, GitHubon tárolt, a Yahoo/Wikipédia elérése nélkül is letölthető):
  - https://github.com/Johnbrick123/sp500-data  (Release 'data'): napi OHLCV 1995-től, ~970 papír, köztük a már
    kiesett / megszűnt S&P 500 tagok egy része; membership_intervals.parquet: ki mikor volt az indexben (1996-tól).
    FIGYELEM: a kiesett papírok árfolyama hiányos (1996: ~46%, 2000: ~59%, 2008: ~85%, 2015-től ~98%), ezért a
    2005 előtti eredmény még mindig felfelé torzít.
  - https://github.com/datasets/s-and-p-500-companies : a mai tagok GICS-szektora.

A régi (ma már nem tag) papírok szektorát nem ismerjük: ezeket a napi hozamaik korrelációja alapján soroljuk a
leghasonlóbb szektorba (a mai tagokból képzett egyenlő súlyú szektorindexekhez mérve).

Használat:  python kutatas/pit_adat.py [adatmappa]     -> letölt és felépíti a panelt (adatmappa/panel.npz)
"""
import io
import json
import os
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

REL = "https://github.com/Johnbrick123/sp500-data/releases/download/data/"
CONST = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
FILES = ("prices.parquet", "membership_intervals.parquet")

GICS_HU = {
    "Information Technology": "Tech", "Communication Services": "Kommunikáció",
    "Consumer Discretionary": "Fogy. ciklikus", "Consumer Staples": "Fogy. alap", "Financials": "Pénzügy",
    "Health Care": "Egészségügy", "Energy": "Energia", "Industrials": "Ipar", "Materials": "Anyag",
    "Utilities": "Közmű", "Real Estate": "Ingatlan",
}


def data_dir(arg=None) -> Path:
    d = Path(arg or os.environ.get("PIT_DATA") or Path(__file__).with_name("adat"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _get(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    print(f"letöltés: {url}", file=sys.stderr)
    req = urllib.request.Request(url, headers={"User-Agent": "ibkr-quant-research/1.0"})
    with urllib.request.urlopen(req, timeout=600) as r, open(dest.with_suffix(".part"), "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    os.replace(dest.with_suffix(".part"), dest)


def download(d: Path) -> None:
    for f in FILES:
        _get(REL + f, d / f)
    _get(CONST, d / "constituents.csv")


def _wide(p: pd.DataFrame, col: str, idx, cols) -> np.ndarray:
    return p.pivot(index="date", columns="ticker", values=col).reindex(index=idx, columns=cols).to_numpy(float)


def build_panel(d: Path) -> Path:
    out = d / "panel.npz"
    if out.exists():
        return out
    download(d)
    p = pd.read_parquet(d / "prices.parquet",
                        columns=["date", "ticker", "open", "high", "low", "close", "adj_close", "volume", "stock_splits"])
    p = p[(p["close"] > 0) & (p["adj_close"] > 0)]
    idx = pd.DatetimeIndex(sorted(p.loc[p.ticker == "SPY", "date"].unique()))
    cols = sorted(p.ticker.unique())
    close = _wide(p, "close", idx, cols)            # splittel korrigált (nem osztalékkal)
    adj = _wide(p, "adj_close", idx, cols)          # split + osztalék
    fac = adj / close
    O, H, L = (_wide(p, c, idx, cols) * fac for c in ("open", "high", "low"))
    vol = _wide(p, "volume", idx, cols)
    spl = _wide(p, "stock_splits", idx, cols)
    spl = np.where(np.isfinite(spl) & (spl > 0), spl, 1.0)
    # a tényleges (tőzsdei) ár: a splittel korrigált záró × az azóta történt splitek szorzata
    after = np.flip(np.cumprod(np.flip(spl, 0), 0), 0) / spl
    raw = close * after
    dv = close * vol                                  # dollárforgalom (a split nem változtatja)
    m = pd.read_parquet(d / "membership_intervals.parquet")
    member = np.zeros((len(idx), len(cols)), bool)
    ci = {c: k for k, c in enumerate(cols)}
    for t, s, e in m[["ticker", "start", "end"]].itertuples(index=False):
        if t not in ci:
            continue
        mask = (idx >= s) & ((idx < e) if pd.notna(e) else True)
        member[mask, ci[t]] = True
    current = set(m.loc[m.end.isna(), "ticker"])
    const = pd.read_csv(d / "constituents.csv")
    const["t"] = const["Symbol"].str.replace(".", "-", regex=False)
    sec_known = {t: GICS_HU.get(s, "Ismeretlen") for t, s in zip(const["t"], const["GICS Sector"])}
    sectors, inferred = infer_sectors(adj, cols, sec_known)
    np.savez_compressed(out, dates=idx.values.astype("datetime64[D]"), cols=np.array(cols), C=adj, O=O, H=H, L=L,
                        raw=raw, dv=dv, member=member)
    with open(d / "meta.json", "w", encoding="utf-8") as f:
        json.dump({"sectors": sectors, "inferred": inferred, "current": sorted(current)}, f, ensure_ascii=False)
    return out


def infer_sectors(adj: np.ndarray, cols, known: dict):
    """A mai tagok szektora ismert; a többinél a legjobban korreláló szektorindex (egyenlő súlyú, napi hozam)."""
    r = np.diff(np.log(adj), axis=0)
    names = sorted(set(known.values()))
    sec_idx = {}
    for s in names:
        j = [k for k, c in enumerate(cols) if known.get(c) == s]
        sec_idx[s] = np.nanmean(r[:, j], axis=1) if j else None
    out, inferred = {}, []
    for k, c in enumerate(cols):
        if c in known:
            out[c] = known[c]
            continue
        x = r[:, k]
        best, bc = "Ismeretlen", -2.0
        for s, y in sec_idx.items():
            ok = np.isfinite(x) & np.isfinite(y)
            if ok.sum() < 120:
                continue
            cc = np.corrcoef(x[ok], y[ok])[0, 1]
            if np.isfinite(cc) and cc > bc:
                best, bc = s, cc
        out[c] = best
        inferred.append(c)
    return out, inferred


def load(d=None):
    d = data_dir(d)
    z = np.load(build_panel(d), allow_pickle=False)
    meta = json.load(open(d / "meta.json", encoding="utf-8"))
    return {k: z[k] for k in z.files}, meta


if __name__ == "__main__":
    dd = data_dir(sys.argv[1] if len(sys.argv) > 1 else None)
    print(build_panel(dd))
