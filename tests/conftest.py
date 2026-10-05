"""Közös tesztkellékek: a szerver betöltése ideiglenes mappával, hamis IB, szintetikus adat, hálózati tiltás."""
import datetime as dt
import importlib.util
import json
import logging
import os
import socket
import sys
import uuid
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SERVER = ROOT / "ibkr_mcp_v5.py"
PHRASE = "TESZT JELSZO"
sys.path.insert(0, str(HERE))

import fake_ib  # noqa: E402
import szintetikus  # noqa: E402

IB_PORTS = {7496, 7497, 4001, 4002}
PROXY_VARS = ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "all_proxy")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """A tesztek nem mehetnek ki a hálózatra, és a gépen futó TWS-hez sem kapcsolódhatnak."""
    real = socket.socket.connect

    def guarded(self, address):
        host, port = (address[0], address[1]) if isinstance(address, tuple) else (address, None)
        if host in ("127.0.0.1", "::1", "localhost") and port not in IB_PORTS:
            return real(self, address)
        raise OSError(f"a tesztekben nincs hálózat ({address})")

    monkeypatch.setattr(socket.socket, "connect", guarded)
    for k in PROXY_VARS:                    # proxyn át a helyi kapcsolat is kijutna
        monkeypatch.delenv(k, raising=False)


def _close_log_handlers():
    lg = logging.getLogger("ibkr_quant")
    for h in list(lg.handlers):
        try:
            h.close()
        finally:
            lg.removeHandler(h)


@pytest.fixture
def load_server(tmp_path, monkeypatch):
    """Friss szerver-modul ideiglenes IBKR_OUT_DIR-rel. A modulszintű kód (profil betöltése) a környezeti
    változókat és a profilfájlt olvassa, ezért ezeket a betöltés ELŐTT kell beállítani."""
    loaded = []

    def _load(env=None, profile_file=None, out_dir=None):
        for k in list(os.environ):
            if k.startswith("IBKR_"):
                monkeypatch.delenv(k, raising=False)
        out = Path(out_dir or tmp_path / "out")
        base = {"IBKR_OUT_DIR": str(out), "IBKR_UNIVERSE_SOURCE": "fix", "IBKR_DATA_SOURCE": "yahoo",
                "IBKR_CONFIRM_PHRASE": PHRASE, "IBKR_PORT": "7497"}
        base.update(env or {})
        for k, v in base.items():
            monkeypatch.setenv(k, str(v))
        if profile_file is not None:
            (out / "state").mkdir(parents=True, exist_ok=True)
            (out / "state" / "profile.json").write_text(json.dumps(profile_file), encoding="utf-8")
        _close_log_handlers()
        name = f"ibkr_srv_teszt_{uuid.uuid4().hex[:8]}"
        spec = importlib.util.spec_from_file_location(name, SERVER)
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
        m.KRONOS_VERDICT_FILE = out / "kronos_ertekeles.json"     # alapból nincs értékelés: a Kronos-szűrő zárva
        loaded.append((name, m))
        return m

    yield _load
    for name, m in loaded:
        try:
            m._IB_POOL.shutdown(wait=False)
        except Exception:
            pass
        sys.modules.pop(name, None)
    _close_log_handlers()


def install_fake(srv, ib, now: dt.datetime):
    """A szerver IB-hívásai a hamis IB-re mennek (ugyanazon a szálon), az idő rögzített, a Yahoo-hívások üresek."""
    srv.ny_now = lambda: now
    srv.ib_job = lambda fn, wait=None, **kw: fn(ib, fake_ib.IBM)
    srv.next_earnings = lambda s: None
    srv.news_items = lambda s, n=3: []
    srv.fetch_yahoo = lambda symbols, period="5y": {}
    return srv


class Env:
    """Egy teljes tesztkörnyezet: szerver + hamis IB + szintetikus adat a gyorsítótárban."""

    def __init__(self, srv, ib, data, now):
        self.srv, self.ib, self.data, self.now = srv, ib, data, now

    def px(self, sym: str) -> float:
        return szintetikus.last_close(self.data, sym)

    def proposals(self):
        return json.loads(self.srv.PROPOSALS_FILE.read_text(encoding="utf-8"))["items"]

    def token_of(self, text: str) -> str:
        import re
        m = re.search(r"Token: ([0-9A-F]{8})", text)
        assert m, text
        return m.group(1)


@pytest.fixture
def make_env(load_server):
    """make_env(profile, day, spy='bika'|'medve', equity=20000, env={}, **fake_ib_kw) -> Env.
    Az idő: a megadott nap 10:30 New York-i idő szerint (nyitott piac); az adat az előző munkanapig tart."""

    def _make(profile="lendulet", day=dt.date(2026, 10, 14), spy="bika", equity=20_000.0, env=None,
              hour=dt.time(10, 30), days=820, **kw):
        srv = load_server(env={"IBKR_RISK_PROFILE": profile, **(env or {})})
        now = dt.datetime.combine(day, hour)
        data = szintetikus.market(srv.FALLBACK_UNIVERSE, szintetikus.prev_business_day(day), spy=spy, days=days)
        prices = {s: szintetikus.last_close(data, s) for s in data}
        ib = fake_ib.FakeIB(equity=equity, prices=prices, today=day, **kw)
        install_fake(srv, ib, now)
        szintetikus.write_cache(srv, data)
        return Env(srv, ib, data, now)

    return _make
