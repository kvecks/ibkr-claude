"""Kronos-értékelés (v6.2): rang-IC a tiszta időszakon, előre rögzített döntési szabállyal (kutatas/KRONOS.md).

Miért nem a stratégia hozamán ítélünk: a szűrt és a szűretlen 3 papíros stratégia hozama évi ~8%-os szórással tér el,
így évi 0,5 pont javulás kimutatásához ~1000 év kellene. Helyette naponta mérjük a 20 napos előrejelzett hozam
rang-IC-jét (Spearman) a tényleges 20 napos hozamhoz képest, az időpont-helyes S&P 500 tagokon:
  a) a teljes univerzumon,
  b) csak a 12-1 momentum szerinti első 30 jelölt között (a lendulet vehető papírjai közül),
  c) a 12-1 momentumra kontrollálva (részleges rang-IC a teljes univerzumon; kiegészítésként a 30 jelölt között is).
A napi IC-sor átlagának t-értéke Newey-West-szórással, 20 kereskedési napos késleltetéssel (a 20 napos hozamok
átfednek). Kontrollok ugyanerre az időszakra: véletlen előrejelzés, a 12-1 momentum és a 21 napos visszafordulás.

Tiszta időszak: a Kronos nyilvános megjelenése (2025-08) után. A tanítóadatok vége nincs publikálva, ezért a korábbi
időszak nem tiszta.

Előre rögzített döntési szabály: a Kronos csak akkor kerülhet a vételi döntésbe (szűrőként: a 30 jelölt előrejelzés
szerinti alsó 30%-a kimarad), ha a b) vagy a c) IC legalább 0,05 ÉS a t-értéke legalább 2. Különben a kereskedési
döntésekben nem használjuk. Az eredményt a kutatas/kronos_ertekeles.json tárolja; a szerver ebből dönti el, hogy a
'kronos' profilban élhet-e a szűrő.

Használat:
  1) előrejelzések (lassú: torch + a Kronos-súlyok kellenek; folytatható, a kész napokat kihagyja):
       python kutatas/kronos_ertekeles.py elorejelzes --kor jeloltek            # minden nap a 30 jelölt (b, c')
       python kutatas/kronos_ertekeles.py elorejelzes --kor mind --lepes 5      # minden 5. nap a teljes univerzum (a, c)
       ... --szelet 0/4 (1/4, 2/4, 3/4)   # párhuzamosan, 4 folyamatban (OMP_NUM_THREADS=1 mellett ~4x gyorsabb)
       python kutatas/kronos_ertekeles.py osszesit                              # -> kronos_ertekeles/elorejelzesek.csv.gz
  2) értékelés (gyors, Kronos nélkül is fut - akkor csak a kontrollokat számolja):
       python kutatas/kronos_ertekeles.py ertekel                               # tábla + kutatas/kronos_ertekeles.json
  3) viszonyítás: python kutatas/kronos_ertekeles.py szimulacio               # szintetikus 0 / 0,05 / 0,10 IC-jű szűrő
                                                                              # a lendulet-en (válságvédelemmel)
"""
import argparse
import datetime as dt
import gzip
import json
import math
import sys
import time
import warnings
import zlib
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import pit_backtest as pb  # noqa: E402
from kronos_pit import candidates, frame  # noqa: E402

CLEAN_FROM = "2025-08-01"           # a Kronos nyilvános megjelenése (arXiv 2508.02739, 2025 augusztus) után
MODEL, SAMPLES, HORIZON, LOOKBACK = "small", 20, 20, 400
POOL, DROP = 30, 0.30               # a szűrő: a 30 jelöltből az előrejelzés szerinti alsó 30% kimarad
IC_MIN, T_MIN = 0.05, 2.0           # előre rögzített küszöbök
NW_DAYS = 20                        # Newey-West késleltetés kereskedési napban (a horizont)
MIN_HIST = 260                      # a 12-1 momentumhoz és a Kronos 400 napos kontextusához (legalább ennyi nap)
OUT = HERE / "kronos_ertekeles"
SUMMARY = OUT / "elorejelzesek.csv.gz"
VERDICT = HERE / "kronos_ertekeles.json"
SETS = ("jeloltek", "mind")


# ----------------------------------------------------------------------------------------------- napok és halmazok

def eval_days(P, start: str = CLEAN_FROM, horizon: int = HORIZON) -> List[int]:
    """A tiszta időszak napjai, amelyekre a 20 napos tényleges hozam már ismert."""
    a = int(P.dates.searchsorted(pd.Timestamp(start)))
    return list(range(max(a, MIN_HIST), len(P.dates) - horizon))


def universe(P, t: int) -> List[str]:
    """a) a teljes univerzum: a t. napi S&P 500 tagok, amelyeknek van elég (>= 260 napos) áradatuk."""
    ok = P.member[t] & np.isfinite(P.MOM[t]) & np.isfinite(P.C0[t])
    ok[P.ci["SPY"]] = False
    return [P.cols[j] for j in np.flatnonzero(ok)]


def top30(P, t: int) -> List[str]:
    """b) a lendulet vehető papírjai (likviditás, ár, abszolút momentum) a 12-1 momentum szerint, az első 30."""
    c = pb.srv.profile_cfg("lendulet")
    return candidates(P, t, c, k=POOL // c.top_n)


def set_members(P, t: int, kor: str) -> List[str]:
    return top30(P, t) if kor == "jeloltek" else universe(P, t)


def set_days(P, kor: str, step: int = 1, start: str = CLEAN_FROM) -> List[int]:
    days = eval_days(P, start)
    return days[::max(1, step)]


# ----------------------------------------------------------------------------------------------- előrejelzés

def forecast_dir(kor: str, model: str = MODEL) -> Path:
    return OUT / f"{model}_s{SAMPLES}_h{HORIZON}" / kor


def build(P, kor: str, step: int, model: str = MODEL, limit_days: int = 0, random_weights: bool = False,
          shard: Optional[tuple] = None):
    """shard = (i, n): csak minden n. nap az i.-től (párhuzamos futtatáshoz, egyszálú torch-csal folyamatonként)."""
    from kronos import elorejelzes as ke
    if random_weights:
        import kronos_meres
        f = kronos_meres.random_forecaster(model, "auto")
        d = forecast_dir(kor, model + "_veletlen")
    else:
        f = ke.Forecaster(model, "auto")
        f.load()
        d = forecast_dir(kor, model)
    d.mkdir(parents=True, exist_ok=True)
    days = set_days(P, kor, step)
    if limit_days:
        days = days[:limit_days]
    if shard:
        days = days[shard[0]::shard[1]]
    t0, n = time.time(), 0
    for k, t in enumerate(days):
        path = d / f"{P.dates[t].date()}.json"
        have = json.loads(path.read_text()) if path.exists() else {}
        todo = [s for s in set_members(P, t, kor) if s not in have]
        for s in todo:
            df = frame(P, s, t, LOOKBACK)
            if len(df) < 100:
                have[s] = None
                continue
            r = f.forecast(df, s, HORIZON, SAMPLES)
            have[s] = {x: round(float(r[x]), 6) for x in ("exp_ret", "prob_up", "exp_vol")}
            n += 1
        if todo:
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(have))
            tmp.replace(path)
        el = time.time() - t0
        print(f"{kor} {P.dates[t].date()} kész ({k + 1}/{len(days)}), {n} előrejelzés, "
              f"{el / max(n, 1):.2f} mp/db, eddig {el / 60:.0f} perc", flush=True)


def consolidate(model: str = MODEL) -> Path:
    rows = []
    for kor in SETS:
        for f in sorted(forecast_dir(kor, model).glob("*.json")):
            for s, v in json.loads(f.read_text()).items():
                if v:
                    rows.append((f.stem, kor, s, v["exp_ret"], v["prob_up"], v["exp_vol"]))
    df = pd.DataFrame(rows, columns=["date", "kor", "symbol", "exp_ret", "prob_up", "exp_vol"])
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(SUMMARY, "wt", encoding="utf-8", newline="") as fh:
        df.to_csv(fh, index=False)
    print(f"{len(df)} előrejelzés -> {SUMMARY}")
    return SUMMARY


def load_forecasts() -> Optional[pd.DataFrame]:
    """Az összesített előrejelzések (ha vannak); különben a nyers napi fájlok."""
    if SUMMARY.exists():
        return pd.read_csv(SUMMARY)
    rows = []
    for kor in SETS:
        for f in sorted(forecast_dir(kor).glob("*.json")):
            for s, v in json.loads(f.read_text()).items():
                if v:
                    rows.append((f.stem, kor, s, v["exp_ret"], v["prob_up"], v["exp_vol"]))
    if not rows:
        return None
    return pd.DataFrame(rows, columns=["date", "kor", "symbol", "exp_ret", "prob_up", "exp_vol"])


# ----------------------------------------------------------------------------------------------- statisztika

def _rank(x: np.ndarray) -> np.ndarray:
    return pd.Series(x).rank(method="average").to_numpy()


def spearman(f: np.ndarray, r: np.ndarray) -> float:
    ok = np.isfinite(f) & np.isfinite(r)
    if ok.sum() < 10:
        return float("nan")
    a, b = _rank(f[ok]), _rank(r[ok])
    if a.std() == 0 or b.std() == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def partial_spearman(f: np.ndarray, r: np.ndarray, z: np.ndarray) -> float:
    """Részleges rang-korreláció: f és r rangja a z rangjára regresszálva, a maradékok korrelációja."""
    ok = np.isfinite(f) & np.isfinite(r) & np.isfinite(z)
    if ok.sum() < 10:
        return float("nan")
    a, b, c = _rank(f[ok]), _rank(r[ok]), _rank(z[ok])
    X = np.column_stack([np.ones(len(c)), c])
    ea = a - X @ np.linalg.lstsq(X, a, rcond=None)[0]
    eb = b - X @ np.linalg.lstsq(X, b, rcond=None)[0]
    if ea.std() < 1e-12 or eb.std() < 1e-12:
        return float("nan")
    return float(np.corrcoef(ea, eb)[0, 1])


def nw_t(x, lag: int) -> dict:
    """Az átlag és a Newey-West (Bartlett-kernel) t-értéke."""
    x = np.asarray([v for v in x if np.isfinite(v)], dtype=float)
    n = len(x)
    if n < 5:
        return {"mean": float("nan"), "t": float("nan"), "n": n}
    m = x.mean()
    e = x - m
    v = e @ e / n
    for k in range(1, min(lag, n - 1) + 1):
        v += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    se = math.sqrt(max(v, 1e-18) / n)
    return {"mean": float(m), "t": float(m / se), "n": n}


# ----------------------------------------------------------------------------------------------- jelek

def fwd_ret(P, t: int, h: int = HORIZON) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return P.Cf[t + h] / P.Cf[t] - 1.0


def rev21(P, t: int) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return -(P.Cf[t] / P.Cf[t - 21] - 1.0)


def _nanstd(x: np.ndarray) -> np.ndarray:
    ok = np.isfinite(x).sum(axis=0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        v = np.nanstd(x, axis=0, ddof=1)
    return np.where(ok >= max(5, int(0.8 * len(x))), v, np.nan)


def realized_vol(P, t: int, h: int = HORIZON) -> np.ndarray:
    return _nanstd(P.LR[t + 1:t + h + 1]) * math.sqrt(252)


def hist_vol(P, t: int, n: int) -> np.ndarray:
    return _nanstd(P.LR[t - n + 1:t + 1]) * math.sqrt(252)


def ewma_vol(P, lam: float = 0.94) -> np.ndarray:
    """RiskMetrics EWMA (lambda = 0,94) a napi log-hozamokból, évesítve; [t] = a t. nap zárójáig."""
    r2 = pd.DataFrame(np.nan_to_num(P.LR, nan=0.0) ** 2)
    v = r2.ewm(alpha=1 - lam, adjust=False).mean().to_numpy()
    return np.sqrt(v * 252)


# ----------------------------------------------------------------------------------------------- értékelés

def ic_series(P, days: List[int], members_fn, signal_fn, kind: str = "ic") -> List[float]:
    out = []
    for t in days:
        names = members_fn(t)
        if len(names) < 10:
            continue
        js = np.array([P.ci[s] for s in names])
        f = signal_fn(t, names, js)
        r = fwd_ret(P, t)[js]
        if kind == "ic":
            out.append(spearman(f, r))
        else:
            out.append(partial_spearman(f, r, P.MOM[t][js]))
    return out


def summarize_ic(series: List[float], step: int) -> dict:
    lag = max(1, int(round(NW_DAYS / max(1, step))))
    s = nw_t(series, lag)
    s["lag"] = lag
    return s


def random_control(P, days: List[int], members_fn, step: int, seeds: int = 200, kind: str = "ic") -> dict:
    ts, ms = [], []
    for seed in range(1, seeds + 1):
        def sig(t, names, js, seed=seed):
            rng = np.random.default_rng(zlib.crc32(f"{seed}|{t}".encode()))
            return rng.standard_normal(len(js))
        s = summarize_ic(ic_series(P, days, members_fn, sig, kind), step)
        ts.append(s["t"])
        ms.append(s["mean"])
    ts, ms = np.array(ts), np.array(ms)
    return {"mean_ic": float(np.mean(ms)), "sd_ic": float(np.std(ms)), "max_ic": float(np.max(ms)),
            "t_p95_abs": float(np.percentile(np.abs(ts), 95)),
            "share_t_ge_2": float(np.mean(ts >= 2.0)), "share_abs_t_ge_2": float(np.mean(np.abs(ts) >= 2.0)),
            "share_rule": float(np.mean((ms >= IC_MIN) & (ts >= T_MIN))), "seeds": seeds}


def evaluate(P, fc: Optional[pd.DataFrame], step_all: int = 5, seeds: int = 200) -> dict:
    days_b = eval_days(P)
    days_a = days_b[::step_all]
    m_all = lambda t: universe(P, t)          # noqa: E731
    m_top = lambda t: top30(P, t)             # noqa: E731
    mom = lambda t, names, js: P.MOM[t][js]   # noqa: E731
    rev = lambda t, names, js: rev21(P, t)[js]  # noqa: E731
    res: Dict[str, dict] = {"period": [str(P.dates[days_b[0]].date()), str(P.dates[days_b[-1]].date())],
                            "days_b": len(days_b), "days_a": len(days_a), "step_a": step_all,
                            "model": MODEL, "samples": SAMPLES, "horizon": HORIZON, "lookback": LOOKBACK,
                            "pool": POOL, "drop": DROP, "ic_min": IC_MIN, "t_min": T_MIN, "nw_days": NW_DAYS}
    ctrl = {}
    ctrl["mom"] = {"a": summarize_ic(ic_series(P, days_b, m_all, mom), 1),
                   "a_step": summarize_ic(ic_series(P, days_a, m_all, mom), step_all),
                   "b": summarize_ic(ic_series(P, days_b, m_top, mom), 1)}
    ctrl["rev21"] = {"a": summarize_ic(ic_series(P, days_b, m_all, rev), 1),
                     "a_step": summarize_ic(ic_series(P, days_a, m_all, rev), step_all),
                     "b": summarize_ic(ic_series(P, days_b, m_top, rev), 1),
                     "c": summarize_ic(ic_series(P, days_a, m_all, rev, "partial"), step_all),
                     "c_top30": summarize_ic(ic_series(P, days_b, m_top, rev, "partial"), 1)}
    ctrl["random"] = {"a": random_control(P, days_a, m_all, step_all, seeds),
                      "b": random_control(P, days_b, m_top, 1, seeds),
                      "c": random_control(P, days_a, m_all, step_all, seeds, "partial")}
    res["controls"] = ctrl
    res["vol"] = vol_compare(P, fc, days_b, days_a)
    if fc is None or fc.empty:
        res.update(status="nem_futott", passed=False, ic=None,
                   reason="a Kronos-előrejelzések még nem készültek el (kutatas/kronos_ertekeles.py elorejelzes)")
        return res
    # Kronos-előrejelzések: {kor: {dátum: {szimb: exp_ret}}}
    look: Dict[str, Dict[str, Dict[str, float]]] = {}
    for kor, g in fc.groupby("kor"):
        look[kor] = {d: dict(zip(gg["symbol"], gg["exp_ret"])) for d, gg in g.groupby("date")}

    def kr(kor):
        def sig(t, names, js):
            m = look.get(kor, {}).get(str(P.dates[t].date()), {})
            return np.array([m.get(s, np.nan) for s in names], dtype=float)
        return sig

    have_b = [t for t in days_b if str(P.dates[t].date()) in look.get("jeloltek", {})]
    have_a = [t for t in days_a if str(P.dates[t].date()) in look.get("mind", {})]
    ic = {"b": summarize_ic(ic_series(P, have_b, m_top, kr("jeloltek")), 1),
          "c_top30": summarize_ic(ic_series(P, have_b, m_top, kr("jeloltek"), "partial"), 1),
          "a": summarize_ic(ic_series(P, have_a, m_all, kr("mind")), step_all),
          "c": summarize_ic(ic_series(P, have_a, m_all, kr("mind"), "partial"), step_all)}
    ic["coverage"] = {"b_days": len(have_b), "b_days_all": len(days_b), "a_days": len(have_a), "a_days_all": len(days_a)}
    res["ic"] = ic
    ok_b = np.isfinite(ic["b"]["mean"]) and ic["b"]["mean"] >= IC_MIN and ic["b"]["t"] >= T_MIN
    ok_c = np.isfinite(ic["c"]["mean"]) and ic["c"]["mean"] >= IC_MIN and ic["c"]["t"] >= T_MIN
    complete = len(have_b) >= 0.95 * len(days_b) and len(have_a) >= 0.95 * len(days_a)
    passed = bool((ok_b or ok_c) and complete)
    why = []
    for k, ok in (("b", ok_b), ("c", ok_c)):
        s = ic[k]
        why.append(f"{k}) IC {s['mean']:+.3f}, t {s['t']:+.2f} -> {'MEGFELEL' if ok else 'nem felel meg'}")
    if not complete:
        why.append(f"hiányos előrejelzés (b: {len(have_b)}/{len(days_b)} nap, a/c: {len(have_a)}/{len(days_a)} nap)")
    res.update(status="kesz" if complete else "reszleges", passed=passed,
               reason=("ÁTMENT: " if passed else "NEM MENT ÁT: ") + "; ".join(why))
    return res


def vol_compare(P, fc: Optional[pd.DataFrame], days_b: List[int], days_a: List[int]) -> dict:
    """A Kronos 20 napos volatilitás-előrejelzésének hibája a múltbeli 20 / 60 napos és az EWMA-volatilitáséhoz képest."""
    ew = ewma_vol(P)
    out = {}
    look = {}
    if fc is not None and not fc.empty:
        for kor, g in fc.groupby("kor"):
            look[kor] = {d: dict(zip(gg["symbol"], gg["exp_vol"])) for d, gg in g.groupby("date")}
    for kor, days, mfn in (("jeloltek", days_b, lambda t: top30(P, t)), ("mind", days_a, lambda t: universe(P, t))):
        rows = []
        for t in days:
            names = mfn(t)
            js = np.array([P.ci[s] for s in names])
            if not len(js):
                continue
            rv = realized_vol(P, t)[js]
            kmap = look.get(kor, {}).get(str(P.dates[t].date()), {})
            kv = np.array([kmap.get(s, np.nan) for s in names], dtype=float)
            rows.append(pd.DataFrame({"t": t, "rv": rv, "kronos": kv, "h20": hist_vol(P, t, 20)[js],
                                      "h60": hist_vol(P, t, 60)[js], "ewma": ew[t][js]}))
        if not rows:
            continue
        df = pd.concat(rows, ignore_index=True)
        df = df[np.isfinite(df["rv"]) & (df["rv"] > 0)]
        has_k = np.isfinite(df["kronos"]).any()
        sub = df[np.isfinite(df["kronos"])] if has_k else df
        res = {"n": int(len(sub)), "kronos_n": int(np.isfinite(df["kronos"]).sum())}
        for col in ("kronos", "h20", "h60", "ewma"):
            x = sub[[col, "rv", "t"]].dropna()
            x = x[x[col] > 0]
            if x.empty:
                res[col] = None
                continue
            e = x[col] - x["rv"]
            ratio = (x["rv"] / x[col]) ** 2
            res[col] = {"rmse": float(np.sqrt(np.mean(e ** 2))), "mae": float(np.mean(np.abs(e))),
                        "bias": float(np.mean(e)), "qlike": float(np.mean(ratio - np.log(ratio) - 1)),
                        "rank_ic": float(np.nanmean([spearman(g[col].to_numpy(), g["rv"].to_numpy())
                                                     for _, g in x.groupby("t")]))}
        out[kor] = res
    return out


def fmt_report(res: dict) -> str:
    L = [f"Kronos-értékelés: {res['period'][0]} - {res['period'][1]} (b: {res['days_b']} nap, a/c: {res['days_a']} nap, "
         f"minden {res['step_a']}. nap); Kronos-{res['model']}, {res['samples']} minta, {res['horizon']} napos horizont",
         f"Szabály: b) vagy c) IC >= {IC_MIN} és t >= {T_MIN} (Newey-West, {NW_DAYS} napos késleltetés)", ""]

    def row(name, s):
        return f"  {name:<34} IC {s['mean']:+.4f}   t {s['t']:+.2f}   ({s['n']} nap, NW-lag {s['lag']})"
    if res.get("ic"):
        L.append("Kronos (20 napos várható hozam):")
        for k, nm in (("a", "a) teljes univerzum"), ("b", "b) első 30 jelölt"), ("c", "c) részleges, momentumra kontr."),
                      ("c_top30", "c') részleges, a 30 jelölt között")):
            L.append(row(nm, res["ic"][k]))
    else:
        L.append("Kronos: " + res["reason"])
    c = res["controls"]
    L += ["", "Kontrollok (ugyanerre az időszakra):"]
    L.append(row("12-1 momentum, a) minden nap", c["mom"]["a"]))
    L.append(row("12-1 momentum, b) 30 jelölt", c["mom"]["b"]))
    L.append(row("21 napos visszafordulás, a)", c["rev21"]["a"]))
    L.append(row("21 napos visszafordulás, b)", c["rev21"]["b"]))
    L.append(row("21 napos visszafordulás, c)", c["rev21"]["c"]))
    for k in ("a", "b", "c"):
        r = c["random"][k]
        L.append(f"  véletlen előrejelzés, {k}) ({r['seeds']} mag): átlagos IC {r['mean_ic']:+.4f} (szórás "
                 f"{r['sd_ic']:.4f}, legnagyobb {r['max_ic']:+.4f}), |t| 95. percentilise {r['t_p95_abs']:.2f}, "
                 f"t >= 2: {r['share_t_ge_2'] * 100:.1f}%, a szabályon átmenne: {r['share_rule'] * 100:.1f}%")
    L += ["", "Volatilitás (20 napos, évesített; RMSE / MAE / torzítás / QLIKE / keresztmetszeti rang-IC):"]
    for kor, v in res["vol"].items():
        L.append(f"  {kor} ({v['n']} megfigyelés, ebből Kronos-előrejelzés: {v['kronos_n']}):")
        for col, nm in (("kronos", "Kronos"), ("h20", "múltbeli 20 nap"), ("h60", "múltbeli 60 nap"), ("ewma", "EWMA 0,94")):
            s = v.get(col)
            if s:
                L.append(f"    {nm:<16} {s['rmse']:.3f} / {s['mae']:.3f} / {s['bias']:+.3f} / {s['qlike']:.3f} / "
                         f"{s['rank_ic']:+.3f}")
    L += ["", "DÖNTÉS: " + res["reason"]]
    return "\n".join(L)


def write_verdict(res: dict, path: Path = VERDICT) -> None:
    out = dict(res)
    out["generated"] = dt.date.today().isoformat()
    out["rule"] = (f"A Kronos csak akkor kerülhet a vételi döntésbe (szűrő: a {POOL} jelöltből az előrejelzés szerinti "
                   f"alsó {DROP * 100:.0f}% kimarad), ha a b) vagy a c) IC >= {IC_MIN} és t >= {T_MIN}.")
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=float) + "\n", encoding="utf-8")


# ----------------------------------------------------------------------------------------------- szimuláció

def synthetic_forecasts(P, days: List[int], ic: float, seed: int) -> dict:
    """Szintetikus előrejelzés a 30 jelöltre adott (körülbelüli) rang-IC-vel: a tényleges 20 napos hozam rangjából és
    zajból kevert pontszám. Csak viszonyításra: megmutatja, mennyit érne egy ilyen erős jel a lendulet-en."""
    rho = min(0.999, ic / 0.955)                      # Spearman ~ 0,955 x Pearson normális eloszlásnál, kis rho-ra
    dates, fcs = [], []
    for t in days:
        names = top30(P, t)
        if len(names) < 3:
            continue
        js = np.array([P.ci[s] for s in names])
        r = fwd_ret(P, t)[js]
        z = np.where(np.isfinite(r), _rank(np.nan_to_num(r, nan=0.0)), np.nan)
        z = (z - np.nanmean(z)) / (np.nanstd(z) + 1e-12)
        rng = np.random.default_rng(zlib.crc32(f"{seed}|{t}".encode()))
        s = rho * np.nan_to_num(z) + math.sqrt(1 - rho ** 2) * rng.standard_normal(len(js))
        dates.append(np.datetime64(P.dates[t].date()))
        fcs.append({n: {"exp_ret": float(v)} for n, v in zip(names, s)})
    return {"dates": np.array(dates), "fc": fcs, "filter": {"pool": POOL, "drop": DROP}}


def simulate(P, ics=(0.0, 0.05, 0.10), seeds: int = 10, start: str = "1997-01-02") -> pd.DataFrame:
    import valsagvedelem as vv
    off, _ = vv.market_exit_states(P.spy)
    days = [t for t in range(int(P.dates.searchsorted(pd.Timestamp(start))), len(P.dates) - HORIZON)]
    base = pb.run_profile(P, "lendulet", pb.Opts(start=start, off=off))
    rows = [{"ic": "nincs szűrő", "seed": 0, **pb.metrics(base["equity"])}]
    for ic in ics:
        for seed in range(1, seeds + 1):
            k = synthetic_forecasts(P, days, ic, seed)
            r = pb.run_profile(P, "lendulet", pb.Opts(start=start, off=off, kronos=k))
            rows.append({"ic": ic, "seed": seed, **pb.metrics(r["equity"])})
            print(f"IC {ic}: mag {seed} kész", flush=True)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------------------------- parancssor

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("parancs", choices=["elorejelzes", "osszesit", "ertekel", "szimulacio"])
    ap.add_argument("--kor", choices=SETS, default="jeloltek")
    ap.add_argument("--lepes", type=int, default=0, help="minden hányadik nap (alap: jeloltek 1, mind 5)")
    ap.add_argument("--napok", type=int, default=0, help="csak az első N nap (próbafutás)")
    ap.add_argument("--veletlen", action="store_true", help="véletlen súlyú modell (csak a csővezeték próbája)")
    ap.add_argument("--magok", type=int, default=200)
    ap.add_argument("--adat", default=None, help="a PIT-adat mappája (alap: PIT_DATA)")
    ap.add_argument("--szelet", default="", help="párhuzamos futtatás: i/n = minden n. nap az i.-től (pl. 0/4 ... 3/4)")
    a = ap.parse_args()
    step = a.lepes or (1 if a.kor == "jeloltek" else 5)
    if a.parancs == "osszesit":
        consolidate()
        return
    P = pb.Panel(a.adat)
    if a.parancs == "elorejelzes":
        shard = tuple(int(x) for x in a.szelet.split("/")) if a.szelet else None
        build(P, a.kor, step, limit_days=a.napok, random_weights=a.veletlen, shard=shard)
    elif a.parancs == "ertekel":
        res = evaluate(P, load_forecasts(), step_all=a.lepes or 5, seeds=a.magok)
        print(fmt_report(res))
        write_verdict(res)
        print(f"\n-> {VERDICT}")
    else:
        df = simulate(P)
        out = OUT / "szimulacio.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out, index=False)
        g = df.groupby(df["ic"].astype(str))[["CAGR", "MaxDD", "Sharpe"]].agg(["mean", "std", "min", "max"])
        print(g.to_string())
        print(f"-> {out}")


if __name__ == "__main__":
    main()
