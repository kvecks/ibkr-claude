"""A három külső repó ötleteinek tesztje (kutatas/repok.py, kutatas/tobbszoros.py): a jelek nem látnak a jövőbe, a
kutatási motor szűrő- és súlyozási hookja, a súlykorlát, a PBO és a Benjamini-Hochberg. Szintetikus adaton (CI)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "kutatas"))
import repok as rp  # noqa: E402
import tobbszoros as tb  # noqa: E402
from test_ejszakai import panel  # noqa: E402


def test_jelek_nem_latnak_a_jovobe():
    t0 = 520
    _, P1, _ = panel()
    _, P2, _ = panel(change_after=t0 + 1)
    for f in (rp.max_ret, rp.beta, rp.ewma_vol):
        a, b = f(P1), f(P2)
        assert np.isfinite(a[t0]).sum() >= 20, f.__name__
        np.testing.assert_array_equal(a[:t0 + 1], b[:t0 + 1])
        assert not np.allclose(np.nan_to_num(a[-1]), np.nan_to_num(b[-1]))


def test_jelek_ertekei():
    _, P, _ = panel()
    r = rp.daily_returns(P)
    j, t = P.ci["S03"], 400
    assert rp.max_ret(P)[t, j] == np.nanmax(r[t - 20:t + 1, j])
    x, y = r[t - 251:t + 1, P.ci["SPY"]], r[t - 251:t + 1, j]
    np.testing.assert_allclose(rp.beta(P)[t, j], np.cov(x, y)[0, 1] / np.var(x, ddof=1), rtol=1e-9)
    lr = np.log(P.Cf[1:t + 1, j] / P.Cf[:t, j])
    lam = 2 ** (-1 / 40)
    wts = (1 - lam) * lam ** np.arange(len(lr))[::-1]
    np.testing.assert_allclose(rp.ewma_vol(P, 40)[t, j], np.sqrt((wts * lr ** 2).sum() / wts.sum()), rtol=1e-9)


def test_sulykorlat():
    np.testing.assert_allclose(rp.pb.capped_weights(np.array([1.0, 1.0, 10.0]), 0.5), [0.25, 0.25, 0.5])
    np.testing.assert_allclose(rp.pb.capped_weights(np.array([2.0, 1.0, 1.0]), 0.5), [0.5, 0.25, 0.25])
    np.testing.assert_allclose(rp.pb.capped_weights(np.array([1.0]), 0.5), [0.5])     # a maradék készpénz


def test_motor_szuro_es_suly_hook():
    pb, P, _ = panel()
    start = str(P.dates[300].date())
    base = pb.run_profile(P, "lendulet", pb.Opts(start=start))
    zero = pb.run_profile(P, "lendulet", pb.Opts(start=start, screen=np.zeros_like(P.MOM), screen_drop=0.0))
    pd.testing.assert_series_equal(base["equity"], zero["equity"])
    ones = pb.run_profile(P, "lendulet", pb.Opts(start=start, weights_raw=np.ones_like(P.MOM)))
    assert base["trades"] == ones["trades"]
    # egyenlő súllyal ugyanaz, csak félméret-módban a teljes cél fele (1/6), a mostani 0,34/2 helyett: < 0,2% eltérés
    np.testing.assert_allclose(base["equity"].to_numpy(), ones["equity"].to_numpy(), rtol=2e-3)
    bought = sorted({s for _, s, k, _ in base["trades"] if k in ("BUY", "HALF")})
    bad = np.zeros_like(P.MOM)
    bad[:, P.ci[bought[0]]] = 1.0                       # ez a papír mindig a "legrosszabb" a szűrő szerint
    scr = pb.run_profile(P, "lendulet", pb.Opts(start=start, screen=bad, screen_drop=0.05))
    assert bought[0] not in {s for _, s, k, _ in scr["trades"] if k in ("BUY", "HALF")}
    w = np.ones_like(P.MOM)
    w[:, P.ci[bought[0]]] = 3.0                         # nagyobb súly -> nagyobb célérték az első vételnél
    big = pb.run_profile(P, "lendulet", pb.Opts(start=start, weights_raw=w))
    assert big["trades"] and big["equity"].notna().any()


def test_pbo_es_fdr():
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 0.01, (4000, 8))
    assert 0.2 <= tb.pbo_cscv(noise, 16)["pbo"] <= 0.8                               # tiszta zaj: ~0,5
    good = noise.copy()
    good[:, 0] += 0.002                                                               # egy valódi előny
    assert tb.pbo_cscv(good, 16)["pbo"] < 0.1
    assert tb.bh_fdr([0.001, 0.02, 0.04, 0.5], q=0.10) == [True, True, True, False]
    assert tb.bh_fdr([0.2, 0.3], q=0.10) == [False, False]


def test_veletlen_sulyok():
    W = np.array([[1.0, 2.0, np.nan, 4.0], [np.nan, 1.0, 3.0, 5.0]])
    X = rp.rand_weights(W, 7)
    for r in range(len(W)):                             # soronként ugyanazok az értékek, a hiány a medián
        fin = W[r][np.isfinite(W[r])]
        np.testing.assert_allclose(np.sort(X[r]), np.sort(np.r_[fin, np.median(fin)]))
    np.testing.assert_array_equal(X, rp.rand_weights(W, 7))
    assert not np.array_equal(X, rp.rand_weights(W, 8))
