"""kutatas/faktorok.py: a French-fájl olvasása és a Newey-West OLS (szintetikus adaton, hálózat nélkül)."""
import io
import sys
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "kutatas"))
import faktorok as fk  # noqa: E402


def test_parse_ff():
    csv = "Fejléc szöveg\n\n,Mkt-RF,SMB,HML,RF\n19970102,  1.00, -0.50,  0.25,  0.02\n19970103, -2.00,  0.10,  0.00,  0.02\n\nCopyright\n"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("x.csv", csv)
    df = fk.parse_ff(buf.getvalue(), ["MktRF", "SMB", "HML", "RF"])
    assert list(df.index.strftime("%Y-%m-%d")) == ["1997-01-02", "1997-01-03"]
    np.testing.assert_allclose(df.iloc[0].to_numpy(), [0.01, -0.005, 0.0025, 0.0002])


def test_ols_nw():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(5000, 2))
    y = 0.001 + X @ np.array([0.8, -0.3]) + rng.normal(0, 0.1, 5000)
    b, t, r2 = fk.ols_nw(y, X)
    np.testing.assert_allclose(b, [0.001, 0.8, -0.3], atol=0.01)
    assert abs(t[1]) > 100 and 0.9 < r2 < 1
