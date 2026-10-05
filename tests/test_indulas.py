"""A szerver az opcionális csomagok (ib_async/ib_insync, yfinance, reportlab, matplotlib, lxml, tzdata) és hálózat
nélkül is elindul, MCP-n válaszol, és csak a v6.0-ban megmaradt eszközöket kínálja."""
import datetime as dt
import json
import os
import queue
import subprocess
import sys
import textwrap
import threading

import pytest

from conftest import PROXY_VARS, SERVER

VERSION_SERVER = next(line.split('"')[1] for line in SERVER.read_text(encoding="utf-8").splitlines()
                      if line.startswith("VERSION = "))

MEGMARADT = {"status", "check_balance", "get_stock_price", "market_news", "start_daily_routine",
             "daily_routine_status", "prepare_proposal_order", "prepare_order", "prepare_close_position",
             "confirm_order", "order_status", "cancel_order", "reconcile", "activate_kill_switch",
             "deactivate_kill_switch", "set_risk_profile", "show_risk_profile", "run_backtest", "generate_pdf_report",
             "calculate_position_size", "parancsok", "kronos_elorejelzes", "kronos_rangsor"}
KIVETT = {"opportunity_scan", "option_ideas", "prepare_option_order", "prepare_option_auto", "find_mispricing",
          "analyze_upside_for_tickers", "scan_market", "run_monte_carlo"}

# Indító: letiltja az opcionális csomagokat és a külső hálózatot, majd a szervert __main__-ként futtatja.
BOOT = textwrap.dedent("""
    import importlib.abc, runpy, socket, sys
    BLOCK = {"ib_async", "ib_insync", "yfinance", "reportlab", "matplotlib", "lxml", "html5lib", "bs4", "tzdata",
             "torch", "einops", "huggingface_hub", "safetensors"}
    class _Blocker(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path, target=None):
            if name.split(".")[0] in BLOCK:
                raise ImportError(f"No module named {name!r} (teszt: nincs telepítve)")
            return None
    sys.meta_path.insert(0, _Blocker())
    for _m in list(sys.modules):
        if _m.split(".")[0] in BLOCK:
            del sys.modules[_m]
    _real = socket.socket.connect
    def _guard(self, addr):
        if isinstance(addr, tuple) and addr[0] in ("127.0.0.1", "::1") and addr[1] not in (7496, 7497, 4001, 4002):
            return _real(self, addr)
        raise OSError("teszt: nincs hálózat")
    socket.socket.connect = _guard
    server = sys.argv[1]
    sys.argv = [server] + sys.argv[2:]
    runpy.run_path(server, run_name="__main__")
""")


def _env(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("IBKR_") and k not in PROXY_VARS}
    env.update(IBKR_OUT_DIR=str(tmp_path / "out"), PYTHONIOENCODING="utf-8", IBKR_WAIT_SEC="20")
    return env


class _Mcp:
    def __init__(self, tmp_path):
        self.p = subprocess.Popen([sys.executable, "-c", BOOT, str(SERVER), "--mcp"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=_env(tmp_path),
                                  cwd=str(tmp_path), text=True, encoding="utf-8")
        self.q: "queue.Queue[str]" = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.err: list = []
        threading.Thread(target=lambda: self.err.extend(self.p.stderr), daemon=True).start()
        self.n = 0

    def _read(self):
        for line in self.p.stdout:
            self.q.put(line)

    def send(self, method, params=None, notify=False, timeout=90):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()
        if notify:
            return None
        while True:
            try:
                line = self.q.get(timeout=timeout)
            except queue.Empty:
                raise AssertionError("nincs válasz: " + method + "\n" + "".join(self.err[-30:]))
            d = json.loads(line)
            if d.get("id") == self.n:
                assert "error" not in d, d
                return d["result"]

    def call(self, name, **args):
        r = self.send("tools/call", {"name": name, "arguments": args})
        return "\n".join(c.get("text", "") for c in r["content"])

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=20)
        except Exception:
            self.p.kill()


@pytest.fixture
def mcp_proc(tmp_path):
    m = _Mcp(tmp_path)
    yield m
    m.close()


def test_mcp_szerver_opcionalis_csomagok_nelkul(mcp_proc, tmp_path):
    m = mcp_proc
    init = m.send("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "teszt", "version": "1"}})
    assert f"v{VERSION_SERVER}" in (init.get("instructions") or "")
    m.send("notifications/initialized", notify=True)
    names = {t["name"] for t in m.send("tools/list")["tools"]}
    assert names == MEGMARADT
    assert not names & KIVETT
    assert "„vétel 1”" in m.call("parancsok")
    assert "Aktív profil: mag" in m.call("show_risk_profile")
    st = m.call("status")
    assert "Hiányzó csomag" in st                                     # olvasható hiba, nem összeomlás
    assert "Hiányzó csomag" in m.call("generate_pdf_report", filename="x", content="# Cím\nszöveg")
    rut = m.call("start_daily_routine")                               # nincs IB, nincs Yahoo: a rutin hibát jelez
    assert "hibával állt le" in rut and "Hiányzó csomag" in rut, rut
    m.close()
    assert m.p.returncode == 0, "".join(m.err[-30:])
    assert any(f"IBKR Quant MCP v{VERSION_SERVER} indul" in line for line in m.err)


def test_parancssor_opcionalis_csomagok_nelkul(tmp_path):
    r = subprocess.run([sys.executable, "-c", BOOT, str(SERVER), "segitseg"], capture_output=True, text=True,
                       encoding="utf-8", env=_env(tmp_path), cwd=str(tmp_path), timeout=120)
    assert r.returncode == 0, r.stderr
    assert "python ibkr_mcp_v5.py vetel 1" in r.stdout
    r = subprocess.run([sys.executable, "-c", BOOT, str(SERVER), "statusz"], capture_output=True, text=True,
                       encoding="utf-8", env=_env(tmp_path), cwd=str(tmp_path), timeout=120)
    assert r.returncode == 0 and "Hiányzó csomag" in r.stdout, r.stdout + r.stderr


def test_new_york_ido_tzdata_nelkul(load_server):
    """A tartalék nyári időszámítás-számítás (Windows, tzdata nélkül) egyezik a zoneinfo-val, az átállások körül is."""
    from zoneinfo import ZoneInfo
    srv = load_server()
    ny = ZoneInfo("America/New_York")
    start = dt.datetime(2026, 1, 1)
    for h in range(0, 24 * 365 * 2, 7):
        u = start + dt.timedelta(hours=h)
        want = u.replace(tzinfo=dt.timezone.utc).astimezone(ny).utcoffset()
        assert srv._us_eastern_offset(u) == want, u
    for u in (dt.datetime(2026, 3, 8, 6, 59), dt.datetime(2026, 3, 8, 7, 0), dt.datetime(2026, 11, 1, 5, 59),
              dt.datetime(2026, 11, 1, 6, 0)):
        want = u.replace(tzinfo=dt.timezone.utc).astimezone(ny).utcoffset()
        assert srv._us_eastern_offset(u) == want, u
