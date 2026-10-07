"""Többszörös tesztelés és túltanulás (a Vibe-Trading quantlib/multipletesting.py ötlete alapján, saját kóddal):
  - pbo_cscv: a backtest-túltanulás valószínűsége (Bailey, Borwein, López de Prado, Zhu 2014: combinatorially
    symmetric cross-validation). Bemenet: N változat napi hozamai (T x N). A T napot S egyenlő blokkra osztja; minden
    S/2-es blokk-kombinációnál a mintán belül legjobb (Sharpe) változat mintán kívüli relatív rangját nézi. PBO = annak
    aránya, hogy a mintán belüli nyertes a mintán kívül a medián alá esik.
  - bh_fdr: Benjamini-Hochberg-féle hamis felfedezési arány: mely p-értékek szignifikánsak q szinten.
  - deflated_sharpe: lásd ejszakai.py (Bailey-López de Prado 2014)."""
import math
import statistics
from itertools import combinations

import numpy as np


def pbo_cscv(R: np.ndarray, blocks: int = 16) -> dict:
    """R: (T, N) napi hozamok (N >= 2 változat). Vissza: {'pbo', 'lambda_median', 'n_comb', 'deg_ratio'}.
    deg_ratio: azon kombinációk aránya, ahol a mintán belüli nyertes mintán kívüli Sharpe-ja negatív."""
    R = np.asarray(R, dtype=float)
    R = R[np.isfinite(R).all(axis=1)]
    T, N = R.shape
    if N < 2 or T < blocks * 10:
        raise ValueError("kevés adat a CSCV-hez")
    edges = np.linspace(0, T, blocks + 1).astype(int)
    s1 = np.array([R[edges[b]:edges[b + 1]].sum(0) for b in range(blocks)])          # blokkonkénti összeg
    s2 = np.array([(R[edges[b]:edges[b + 1]] ** 2).sum(0) for b in range(blocks)])
    n = np.diff(edges).astype(float)

    def sharpe(idx):
        k = n[list(idx)].sum()
        m = s1[list(idx)].sum(0) / k
        v = s2[list(idx)].sum(0) / k - m ** 2
        return m / np.sqrt(np.maximum(v, 1e-18))

    lam, neg = [], 0
    allb = set(range(blocks))
    for ins in combinations(range(blocks), blocks // 2):
        oos = tuple(sorted(allb - set(ins)))
        a, b = sharpe(ins), sharpe(oos)
        best = int(np.argmax(a))
        rank = (b < b[best]).sum() + 0.5 * ((b == b[best]).sum() - 1) + 1          # 1 ... N
        w = rank / (N + 1)
        lam.append(math.log(w / (1 - w)))
        neg += b[best] < 0
    lam = np.array(lam)
    return {"pbo": float((lam <= 0).mean()), "lambda_median": float(np.median(lam)), "n_comb": int(len(lam)),
            "deg_ratio": float(neg / len(lam))}


def bh_fdr(pvals, q: float = 0.10) -> list:
    """Benjamini-Hochberg: a p-értékek közül melyek szignifikánsak q hamis felfedezési arány mellett (bool lista)."""
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    order = np.argsort(p)
    thresh = q * (np.arange(1, m + 1) / m)
    ok = p[order] <= thresh
    k = int(np.max(np.where(ok)[0]) + 1) if ok.any() else 0
    out = np.zeros(m, dtype=bool)
    out[order[:k]] = True
    return out.tolist()


def p_from_t(t: float) -> float:
    """Kétoldali p-érték normális közelítéssel (nagy mintán, Newey-West t-hez)."""
    if not np.isfinite(t):
        return float("nan")
    return float(2 * (1 - statistics.NormalDist().cdf(abs(t))))
