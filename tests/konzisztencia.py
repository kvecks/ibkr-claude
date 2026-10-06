"""Bot–motor egyezés: a szerver napi rutinjának döntési függvényei (daily_plan) a PIT-adaton, hamis IB-vel, összevetve
a kutatási motor (kutatas/pit_backtest.py) ugyanarra a napra hozott döntéseivel.

Egy t napra: a motor a t. nap zárója után dönt (Sim.snaps[t]: tőke, készpénz, pozíciók, félméretes pozíciók, zárás,
vétel, feltöltés). A szerver ugyanezt a t+1. nap délelőttjén látja: a t. napig tartó (lezárt) napi gyertyák, az akkori
S&P 500 tagok, a motor pozíciói és készpénze a hamis IB-ben. Összevetés: zárások, vételek, feltöltések (a halmazok
egyezése) és a méretek (+-10%).

A két kód azonos szabályokat valósít meg; a szándékos különbségeket a beállítás kiegyenlíti, és a jelentés felsorolja:
  - likviditási küszöb: a motor a régi években a tagok mediánjához skálázza (ma 20 M USD), a szerver fix 20 M USD-t
    használ -> a teszt az adott napi motor-küszöböt állítja be a szervernek;
  - megbízásonkénti USD-limit (alap 10 000 USD): a motorban nincs -> a teszt kikapcsolja;
  - gyorsjelentés-tiltás: a motorban nincs -> a teszt nem ad gyorsjelentés-dátumot.

    PIT_DATA=... python tests/konzisztencia.py --napok 200            # a teljes vizsgálat (kutatas/KONZISZTENCIA.md)
"""
import argparse
import datetime as dt
import importlib.util
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import fake_ib  # noqa: E402

SERVER = ROOT / "ibkr_mcp_v5.py"
TOL = 0.10                                 # méret-tűrés


def pit_available() -> bool:
    d = os.environ.get("PIT_DATA")
    return bool(d) and (Path(d) / "panel.npz").exists()


def research():
    """A kutatási motor modulja (kutatas/pit_backtest.py)."""
    sys.path.insert(0, str(ROOT / "kutatas"))
    import pit_backtest as pb
    return pb


def load_panel():
    pb = research()
    return pb, pb.Panel()


def synthetic_panel(pb, frames: Dict[str, pd.DataFrame], sectors: Dict[str, str]):
    """A kutatási motor panelje szintetikus napi gyertyákból (a CI-ben futó konzisztencia-teszthez, PIT-adat nélkül).
    Minden papír végig tag (a SPY nem); a tényleges ár = a záróár (nincs split)."""
    cols = sorted(frames)
    idx = frames["SPY"].index

    def wide(col):
        return np.column_stack([frames[c][col].reindex(idx).to_numpy(dtype=float) for c in cols])
    C = wide("close")
    member = np.ones_like(C, dtype=bool)
    member[:, cols.index("SPY")] = False
    arrays = {"dates": idx.values.astype("datetime64[D]"), "cols": np.array(cols), "C": C, "O": wide("open"),
              "H": wide("high"), "L": wide("low"), "raw": C.copy(), "dv": C * wide("volume"), "member": member}
    meta = {"sectors": dict(sectors), "current": cols}
    return pb.Panel(arrays=(arrays, meta))


def sample_days(P, n: int, seed: int = 1, start: str = "1999-01-04", decision_days=None, min_idx: int = 400
                ) -> List[int]:
    """n döntési nap: a fele olyan nap, amikor a motor zárt / vett / feltöltött (decision_days), a másik fele véletlen.
    min_idx: a szerver piaci szabályához legalább 400 nap SPY-előzmény kell."""
    a = max(int(P.dates.searchsorted(pd.Timestamp(start))), min_idx)
    rng = np.random.default_rng(seed)
    pool = np.arange(a, len(P.dates) - 2)
    dec = sorted(d for d in (decision_days or []) if a <= d < len(P.dates) - 2)
    k = min(len(dec), n // 2)
    pick = set(int(x) for x in rng.choice(dec, size=k, replace=False)) if k else set()
    rest = np.array([d for d in pool if d not in pick])
    pick |= set(int(x) for x in rng.choice(rest, size=n - len(pick), replace=False))
    return sorted(pick)


def decision_days(pb, P, profile: str, start: str = "1997-01-02") -> List[int]:
    """A motor döntési napjai (a kötés előtti kereskedési nap)."""
    import valsagvedelem as vv
    off, _ = vv.market_exit_states(P.spy)
    r = pb.run_profile(P, profile, pb.Opts(start=start, off=off))
    out = set()
    for d, _, kind, _ in r["trades"]:
        if kind in ("BUY", "HALF", "TOPUP", "EXIT"):
            out.add(int(P.dates.get_loc(d)) - 1)
    return sorted(out)


def run_sim(pb, P, profile: str, days: List[int], start: str = "1997-01-02"):
    import valsagvedelem as vv
    off, _ = vv.market_exit_states(P.spy)
    r = pb.run_profile(P, profile, pb.Opts(start=start, off=off, record=frozenset(days)))
    return r["snaps"]


def _frame(P, j: int, a: int, t: int) -> pd.DataFrame:
    """A t. napig tartó napi gyertyák úgy, ahogy az élő adatforrás adná: korrigált múlt, a t. napi záró a tényleges ár."""
    cf = P.Cf[a:t + 1, j]
    last = P.Cf[t, j]
    scale = P.raw[t, j] / last if (np.isfinite(P.raw[t, j]) and np.isfinite(last) and last > 0) else 1.0
    close = cf * scale

    def ohl(arr):
        x = arr[a:t + 1, j] * scale
        return np.where(np.isfinite(x), x, close)
    with np.errstate(divide="ignore", invalid="ignore"):
        vol = P.DV[a:t + 1, j] / close
    df = pd.DataFrame({"open": ohl(P.O), "high": ohl(P.H), "low": ohl(P.L), "close": close, "volume": vol},
                      index=P.dates[a:t + 1])
    ok = np.flatnonzero(np.isfinite(close))
    return df.iloc[ok[0]:] if len(ok) else df.iloc[0:0]


def install(srv, P, t: int, snap: dict, hist_days: int = 1260):
    """A szerver környezete a t. nap zárója utáni rutinhoz (t+1. nap, 10:30 New York)."""
    day = P.dates[t + 1].date()
    now = dt.datetime.combine(day, dt.time(10, 30))
    members = [P.cols[j] for j in np.flatnonzero(P.member[t]) if P.cols[j] != "SPY"]
    held: Dict[str, float] = {}
    for L_ in snap["lots"]:
        s = P.cols[L_["j"]]
        held[s] = held.get(s, 0.0) + L_["sh"] * P.last[t, L_["j"]]
    a = max(0, t - hist_days + 1)
    data = {}
    for s in sorted(set(members) | set(held) | {"SPY"}):
        df = _frame(P, P.ci[s], a, t)
        if len(df):
            data[s] = df
    uni = {s: P.sec[P.ci[s]] for s in members}
    srv.universe = lambda: dict(uni)
    srv.sector_of = lambda s: P.sec[P.ci[s]] if s in P.ci else "Ismeretlen"
    srv.universe_dropouts = lambda: {s: str(P.dates[t].date()) for s in held if s not in uni}
    srv.load_prices = lambda symbols, **kw: ({s: data[s] for s in symbols if s in data},
                                             {s: "pit" for s in symbols if s in data})
    srv.load_cached = lambda sym, *a_, **k: data.get(sym)
    srv.CFG.min_dollar_vol = float(P.dv_thr[t])
    prices = {s: float(df["close"].iloc[-1]) for s, df in data.items()}
    ib = fake_ib.FakeIB(equity=snap["eq"], cash=snap["cash"], prices=prices, today=day)
    for s, v in held.items():
        px = prices[s]
        ib.add_position(s, v / px, avg_cost=px)
        ib.add_stop(s, v / px, round(px * 0.55, 4))
    ib.cash, ib.equity = snap["cash"], snap["eq"]
    srv.ny_now = lambda: now
    srv.ib_job = lambda fn, wait=None, **kw: fn(ib, fake_ib.IBM)
    srv.next_earnings = lambda s: None
    srv.news_items = lambda s, n=3: []
    srv.fetch_yahoo = lambda symbols, period="5y": {}
    for j in snap["half"]:
        srv.half_positions_update(add=P.cols[j])
    return data, ib


def compare(P, t: int, snap: dict, plan: dict, tol: float = TOL) -> dict:
    sim_exits = {P.cols[j] for j in snap["exits"]}
    srv_exits = {s for s, _ in plan["exits"]}
    sim_buys = {P.cols[j]: v for j, v, h, k in snap["buys"] if k in ("buy", "half")}
    sim_top = {P.cols[j]: v for j, v, h, k in snap["buys"] if k == "topup"}
    srv_buys = {p["symbol"]: p["value_hint"] for p in plan["proposals"] if p.get("kind") != "feltöltés"}
    srv_top = {p["symbol"]: p["value_hint"] for p in plan["proposals"] if p.get("kind") == "feltöltés"}
    diffs = []
    ratios = [b[s] / a[s] for a, b in ((sim_buys, srv_buys), (sim_top, srv_top)) for s in set(a) & set(b) if a[s] > 0]
    if sim_exits != srv_exits:
        diffs.append({"kind": "zárás", "sim": sorted(sim_exits), "srv": sorted(srv_exits)})
    for kind, a, b in (("vétel", sim_buys, srv_buys), ("feltöltés", sim_top, srv_top)):
        if set(a) != set(b):
            diffs.append({"kind": kind, "sim": sorted(a), "srv": sorted(b)})
        for s in set(a) & set(b):
            if a[s] > 0 and abs(b[s] / a[s] - 1) > tol:
                diffs.append({"kind": f"{kind}-méret", "symbol": s, "sim": round(a[s], 2), "srv": round(b[s], 2)})
    return {"t": t, "date": str(P.dates[t].date()), "ok": not diffs, "diffs": diffs, "size_ratios": ratios,
            "n_exits": len(sim_exits), "n_buys": len(sim_buys), "n_top": len(sim_top),
            "blockers": plan.get("blockers", []), "skipped": plan.get("skipped", [])[:6]}


def check_day(load_server, P, t: int, snap: dict, profile: str) -> dict:
    srv = load_server(profile)
    install(srv, P, t, snap)
    plan = srv.daily_plan(lambda m: None)
    return compare(P, t, snap, plan)


def _cli_loader(base: Path):
    def load(profile: str):
        for k in list(os.environ):
            if k.startswith("IBKR_"):
                del os.environ[k]
        out = base / uuid.uuid4().hex[:8]
        os.environ.update({"IBKR_OUT_DIR": str(out), "IBKR_UNIVERSE_SOURCE": "fix", "IBKR_DATA_SOURCE": "yahoo",
                           "IBKR_CONFIRM_PHRASE": "konzisztencia-teszt", "IBKR_PORT": "7497",
                           "IBKR_RISK_PROFILE": profile, "IBKR_MAX_ORDER_VALUE_USD": "1e15"})
        name = f"ibkr_srv_konz_{uuid.uuid4().hex[:8]}"
        spec = importlib.util.spec_from_file_location(name, SERVER)
        m = importlib.util.module_from_spec(spec)
        sys.modules[name] = m
        spec.loader.exec_module(m)
        m.KRONOS_VERDICT_FILE = out / "nincs.json"
        return m
    return load


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--napok", type=int, default=200)
    ap.add_argument("--profil", default="lendulet")
    ap.add_argument("--mag", type=int, default=1)
    ap.add_argument("--ki", default="", help="az eredmény JSON-fájlja")
    a = ap.parse_args()
    pb, P = load_panel()
    days = sample_days(P, a.napok, a.mag, decision_days=decision_days(pb, P, a.profil))
    snaps = run_sim(pb, P, a.profil, days)
    load = _cli_loader(Path(tempfile.mkdtemp(prefix="konz_")))
    res = []
    for k, t in enumerate(days):
        r = check_day(load, P, t, snaps[t], a.profil)
        res.append(r)
        print(f"{k + 1}/{len(days)} {r['date']}: {'OK' if r['ok'] else 'ELTÉRÉS ' + json.dumps(r['diffs'], ensure_ascii=False)}",
              flush=True)
    bad = [r for r in res if not r["ok"]]
    rat = np.array([x for r in res for x in r["size_ratios"]])
    print(f"\n{len(res) - len(bad)}/{len(res)} nap egyezik; zárás {sum(r['n_exits'] for r in res)}, vétel "
          f"{sum(r['n_buys'] for r in res)}, feltöltés {sum(r['n_top'] for r in res)} döntés a motorban")
    if len(rat):
        print(f"méret (szerver / motor): medián {np.median(rat):.4f}, legkisebb {rat.min():.4f}, legnagyobb {rat.max():.4f}, "
              f"|eltérés| átlag {np.mean(np.abs(rat - 1)) * 100:.2f}%")
    if a.ki:
        Path(a.ki).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
