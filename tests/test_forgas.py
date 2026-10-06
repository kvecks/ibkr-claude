"""Fölösleges forgás (6. rész): a tartási idő számítása a kutatási motor kötéslistájából (kutatas/forgas.py). Maga a
javítás (vétel csak a tartási határon belülről) a tests/test_napi_rutin.py-ban van tesztelve."""
import importlib
import sys
from types import SimpleNamespace

import pandas as pd

from conftest import ROOT


def test_tartasi_ido(monkeypatch, tmp_path):
    monkeypatch.setenv("IBKR_OUT_DIR", str(tmp_path / "kutatas"))
    sys.path.insert(0, str(ROOT / "kutatas"))
    forgas = importlib.import_module("forgas")
    d = pd.bdate_range("2026-01-05", periods=20)
    P = SimpleNamespace(dates=d)
    trades = [(d[0], "A", "BUY", 0.0), (d[1], "B", "HALF", 0.0), (d[2], "B", "TOPUP", 0.0), (d[3], "A", "EXIT", 0.0),
              (d[10], "B", "STOP", 0.0), (d[12], "C", "BUY", 0.0)]
    assert forgas.holdings(P, trades) == [3, 9]                       # a nyitva maradt C nem számít
