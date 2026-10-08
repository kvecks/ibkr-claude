"""A lendulet + válságvédelem őszinteségi ellenőrzései (az awesome-systematic-trading lista átnézéséből, lásd AWESOME.md):
  1. faktor-felbontás: a napi többlethozam a SPY-ra, illetve a Fama-French 3 faktorra + momentumra (Newey-West t);
  2. szektorcímkék: a régi papírok szektora a teljes időszak hozamkorrelációjából becsült (jövőbe lát). Mennyit számít?
     Futás szektorlimit nélkül, és 20 véletlen szektorcímkézéssel (a mostani 2-es limittel).

    PIT_DATA=... python kutatas/faktorok.py      # a French-adatot a PIT_DATA/ff mappába tölti le (egyszer)
"""
import io
import sys
import warnings
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
FF_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
PERIODS = (("1997-2009", "1997-01-01", "2009-12-31"), ("2010-2026", "2010-01-01", None), ("teljes", "1997-01-01", None))


def parse_ff(raw: bytes, cols) -> pd.DataFrame:
    """A French-féle napi CSV (zipben): csak az ÉÉÉÉHHNN kezdetű, teljes sorok; százalékból tört."""
    z = zipfile.ZipFile(io.BytesIO(raw))
    lines = z.read(z.namelist()[0]).decode("latin1").splitlines()
    rows = [s.split(",") for s in lines if s[:8].isdigit() and len(s.split(",")) == len(cols) + 1]
    return pd.DataFrame([[float(x) / 100 for x in r[1:]] for r in rows],
                        index=pd.to_datetime([r[0] for r in rows], format="%Y%m%d"), columns=cols)


def ff_factors(d=None) -> pd.DataFrame:
    import pit_adat
    dd = pit_adat.data_dir(d) / "ff"
    dd.mkdir(exist_ok=True)
    out = []
    for name, cols in (("F-F_Research_Data_Factors_daily_CSV.zip", ["MktRF", "SMB", "HML", "RF"]),
                       ("F-F_Momentum_Factor_daily_CSV.zip", ["MOM"])):
        pit_adat._get(FF_URL + name, dd / name)
        out.append(parse_ff((dd / name).read_bytes(), cols))
    return out[0].join(out[1], how="inner")


def ols_nw(y: np.ndarray, X: np.ndarray, lags: int = 10):
    """OLS konstanssal; Newey-West (Bartlett) standard hibák. Vissza: (együtthatók, t-értékek, R²)."""
    X1 = np.column_stack([np.ones(len(y)), X])
    b, *_ = np.linalg.lstsq(X1, y, rcond=None)
    e = y - X1 @ b
    u = X1 * e[:, None]
    S = u.T @ u
    for L in range(1, lags + 1):
        G = u[L:].T @ u[:-L]
        S += (1 - L / (lags + 1)) * (G + G.T)
    inv = np.linalg.inv(X1.T @ X1)
    return b, b / np.sqrt(np.diag(inv @ S @ inv)), float(1 - e.var() / y.var())


def main():
    warnings.simplefilter("ignore")
    import pit_backtest as pb
    import repok as rp
    import valsagvedelem as vv
    P = pb.Panel()
    off, _ = vv.market_exit_states(P.spy)
    eq = rp.run(P, off=off)["equity"].dropna()
    spy = pd.Series(P.spy, index=P.dates).reindex(eq.index).pct_change()
    D = pd.concat([eq.pct_change().rename("S"), spy.rename("SPY"), ff_factors()], axis=1, join="inner").dropna()
    print(f"1. Faktor-felbontás ({D.index[0].date()} - {D.index[-1].date()}, napi, Newey-West 10 késés)")
    for name, a, z in PERIODS:
        d = D[(D.index >= a) & ((D.index <= z) if z else True)]
        y = (d.S - d.RF).to_numpy()
        b, t, r2 = ols_nw(y, (d.SPY - d.RF).to_numpy())
        print(f"  {name:10s} SPY:      alfa {b[0] * 25200:+5.1f} pont/év (t {t[0]:4.2f}), béta {b[1]:.2f}, R² {r2:.2f}")
        b, t, r2 = ols_nw(y, d[["MktRF", "SMB", "HML", "MOM"]].to_numpy())
        print(f"  {name:10s} FF3+MOM:  alfa {b[0] * 25200:+5.1f} pont/év (t {t[0]:4.2f}), piac {b[1]:.2f}, SMB {b[2]:.2f}, "
              f"HML {b[3]:+.2f}, MOM {b[4]:.2f} (t {t[4]:.1f}), R² {r2:.2f}")

    print("\n2. Szektorcímkék (évi hozam / legnagyobb visszaesés / Sharpe | 1997-2009 | 2010-2026 Sharpe)")
    line = lambda n, m: print(f"  {n:34s} {m['CAGR'] * 100:4.1f}% / {m['MaxDD'] * 100:5.1f}% / {m['Sharpe']:.3f} | "  # noqa: E731
                              f"{m['Sharpe_97_09']:.2f} | {m['Sharpe_10_26']:.2f}")
    mb = rp.mets(eq)
    line("mostani (szektoronként 2)", mb)
    line("szektorlimit nélkül", rp.mets(rp.run(P, off=off, over={"max_per_sector": 3})["equity"]))
    sec0, sh = list(P.sec), []
    for seed in range(1, 21):
        P.sec = list(np.array(sec0)[np.random.default_rng(seed).permutation(len(sec0))])
        try:
            sh.append(rp.mets(rp.run(P, off=off)["equity"])["Sharpe"])
        finally:
            P.sec = sec0
    print(f"  20 véletlen szektorcímkézés (limit 2): Sharpe {min(sh):.2f}-{max(sh):.2f}, medián {np.median(sh):.3f}; "
          f"a mostani helye a 21-ből: {1 + sum(s > mb['Sharpe'] for s in sh)}.")


if __name__ == "__main__":
    main()
