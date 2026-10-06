"""Éjszakai lendület (C modell, kutatas/ejszakai.py): a jel számítása, előretekintés nélkül, és a kutatási motor
pontszám- / részuniverzum-felülírása. Szintetikus adaton (PIT-adat és hálózat nélkül, a CI-ben is fut)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import konzisztencia as kz

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "kutatas"))
import ejszakai as ej  # noqa: E402

SECTORS = ["Tech", "Pénzügy", "Ipar", "Energia", "Egészségügy"]


def frames(seed=3, days=700, n=30, change_after=None):
    """Napi gyertyák ismert éjszakai hozammal: nyitó(t) = záró(t-1)·exp(on_t). change_after: ettől a naptól (index)
    minden árat véletlenszerűen átír (az előretekintés teszteléséhez)."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end="2026-09-30", periods=days)
    out, ons = {}, {}
    for i, s in enumerate([f"S{i:02d}" for i in range(n)] + ["SPY"]):
        on = rng.normal(0.0004 * (i % 7 - 3), 0.01, days)
        intr = rng.normal(0.0, 0.012, days)
        if change_after is not None:
            r2 = np.random.default_rng(1000 + i)
            on[change_after:] = r2.normal(0.01, 0.03, days - change_after)
            intr[change_after:] = r2.normal(-0.01, 0.03, days - change_after)
        c = 50.0 * np.exp(np.cumsum(on + intr))
        o = c / np.exp(intr)
        out[s] = pd.DataFrame({"open": o, "high": np.maximum(o, c) * 1.01, "low": np.minimum(o, c) * 0.99,
                               "close": c, "volume": 1e9 / c}, index=idx)
        ons[s] = on
    return out, ons


def panel(**kw):
    fr, ons = frames(**kw)
    pb = kz.research()
    sec = {s: SECTORS[i % len(SECTORS)] for i, s in enumerate(sorted(fr))}
    return pb, kz.synthetic_panel(pb, fr, sec), ons


def test_ejszakai_hozam_es_ablak():
    pb, P, ons = panel()
    ON = ej.overnight(P)
    j = P.ci["S05"]
    assert np.isnan(ON[0, j])
    np.testing.assert_allclose(ON[1:, j], ons["S05"][1:], rtol=0, atol=1e-12)
    S = ej.window_sum(ON, 30, 5, 20)
    for t in (29, 30, 200, 699):
        np.testing.assert_allclose(S[t, j], np.nansum(ON[t - 29:t - 4, j]), atol=1e-12)   # x[t-29] ... x[t-5]
    assert np.isnan(S[28, j])                                                             # még nincs teljes ablak
    S2 = ej.window_sum(ON, 30, 5, 25)                     # a 25 napos ablak t=29-nél a 0. napot is tartalmazza (NaN)
    assert np.isnan(S2[29, j]) and np.isfinite(S2[200, j])


def test_rang_a_halmazon_belul():
    x = np.array([[3.0, 1.0, np.nan, 2.0, 9.0]])
    m = np.array([[True, True, True, True, False]])
    np.testing.assert_allclose(ej.pct_rank(x, m)[0], [1.0, 0.0, np.nan, 0.5, np.nan])


def test_nincs_eloretekintes():
    """A t0. napi pontszám nem változhat, ha a t0 utáni árakat átírjuk."""
    t0 = 520
    pb, P1, _ = panel()
    _, P2, _ = panel(change_after=t0 + 1)
    s1 = ej.blend(P1, ej.window_sum(ej.overnight(P1)))
    s2 = ej.blend(P2, ej.window_sum(ej.overnight(P2)))
    assert np.isfinite(s1[t0]).sum() >= 20
    np.testing.assert_array_equal(s1[:t0 + 1], s2[:t0 + 1])
    assert not np.allclose(np.nan_to_num(s1[-1]), np.nan_to_num(s2[-1]))      # a jövő tényleg más


def test_motor_pontszam_es_reszuniverzum():
    pb, P, _ = panel()
    start = str(P.dates[300].date())
    base = pb.run_profile(P, "lendulet", pb.Opts(start=start))
    same = pb.run_profile(P, "lendulet", pb.Opts(start=start, score=P.MOM, cols_mask=np.ones(len(P.cols), bool)))
    pd.testing.assert_series_equal(base["equity"], same["equity"])
    assert base["trades"] == same["trades"]
    bought = {s for _, s, k, _ in base["trades"] if k in ("BUY", "HALF")}
    assert bought
    drop = sorted(bought)[0]
    mask = np.array([c != drop for c in P.cols])
    sub = pb.run_profile(P, "lendulet", pb.Opts(start=start, cols_mask=mask))
    assert drop not in {s for _, s, k, _ in sub["trades"]}
    sc = ej.blend(P, ej.window_sum(ej.overnight(P), 252, 21, 200))
    c_run = pb.run_profile(P, "lendulet", pb.Opts(start=start, score=sc))
    assert c_run["trades"] and c_run["equity"].notna().any()
