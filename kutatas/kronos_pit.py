"""A 'kronos' profil időpont-helyes vizsgálata (S&P 500 a kiesett papírokkal, mint a pit_backtest.py).

v6.2: ez a v6.1-es stratégiaszintű összevetés. A pit_backtest.Sim Kronos-horga azóta az előre rögzített szűrőt
modellezi (a 30 jelöltből az alsó 30% nem vehető); a v6.1-es súlyozás, zárás és méretezés kikerült a döntésből. A
Kronos értékelése és a döntési szabály: kronos_ertekeles.py és KRONOS.md (rang-IC a tiszta időszakon).

Két lépés:
  1) havi Kronos-előrejelzések a jelöltekre (ez a lassú rész, csak torch-csal és a súlyokkal megy):
       python kutatas/kronos_pit.py cache --modell small --tol 2015-01-01
     Minden hónap utolsó kereskedési napjának záróárán (ez a havi forduló döntési pontja) az akkor érvényes, vehető
     papírok momentum-rangsorának első 4N helyére (lendulet/kronos: 12 papír) előrejelzést készít az utolsó 400 napi
     gyertyából; a kutatas/kronos_cache/<modell>_s<minta>_h<horizont>/ mappába ír, és folytatható.
  2) összevetés:
       python kutatas/kronos_pit.py futtat --modell small
     lendulet | kronos | kronos + inverz volatilitás | kontroll (véletlen pontszám) - külön a Kronos számára
     SZENNYEZETT (2024-06-30-ig: a modell ezeken az árakon is tanulhatott) és a TISZTA (2024-07-01-től) időszakra.
     A kontroll: ha van Kronos-gyorsítótár, ugyanazokat az előrejelzés-értékeket keveri össze véletlenszerűen a
     jelöltek között (ugyanannyi kihagyás, véletlen sorrend); ha nincs, N(0, 6%) véletlen várható hozamot használ.
     20 véletlen maggal fut; a medián és a 10-90. percentilis a „szerencse” sávja, ezt kell a Kronosnak meghaladnia.
     (A percentilis oszloponként értendő: a CAGR és a MaxDD sávja nem ugyanannak a magnak a sora.)
Csak a beépített alapbeállítások (súly 0.5, zárási küszöb -10%) futnak: ugyanazon az adaton nem optimalizálunk.
"""
import argparse
import dataclasses
import json
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import pit_backtest as pb  # noqa: E402

CUTOFF = "2024-06-30"                       # a Kronos előtanító adatainak vége (a cikk szerint)
CLEAN_FROM = "2024-07-01"
CACHE = HERE / "kronos_cache"
EXTRA_BEARS = {"2025 vámsokk": ("2025-02-19", "2025-04-08")}


def cache_dir(model: str, samples: int, horizon: int, tag: str = "") -> Path:
    return CACHE / f"{model}_s{samples}_h{horizon}{tag}"


def month_ends(P, start: str, end: str):
    d = P.dates
    a = int(d.searchsorted(pd.Timestamp(start)))
    b = int(d.searchsorted(pd.Timestamp(end), side="right")) - 1 if end else len(d) - 2
    return [t for t in range(max(a, 260), min(b, len(d) - 2) + 1) if d[t + 1].month != d[t].month]


def candidates(P, t: int, c, k: int = 4):
    """A t. nap záróárán vehető papírok (mint a pit_backtest.Sim) momentum-sorrendben, az első k*N."""
    valid = P.member[t] & np.isfinite(P.RAM[t]) & np.isfinite(P.MOM[t])
    valid[P.ci["SPY"]] = False
    elig = valid & (P.raw[t] >= c.min_price) & (P.DV20[t] >= P.dv_thr[t]) & (P.MOM12[t] > 0)
    ej = np.flatnonzero(elig)
    order = ej[np.argsort(-P.MOM[t][ej], kind="stable")]
    return [P.cols[j] for j in order[:k * c.top_n]]


def frame(P, col: str, t: int, n: int = 400) -> pd.DataFrame:
    j = P.ci[col]
    a = max(0, t - n - 30)
    sl = slice(a, t + 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        vol = P.DV[sl, j] / P.C0[sl, j]          # splittel korrigált darabszám (mint az élő adatban)
    df = pd.DataFrame({"open": P.O[sl, j], "high": P.H[sl, j], "low": P.L[sl, j], "close": P.C0[sl, j], "volume": vol},
                      index=P.dates[sl]).replace([np.inf, -np.inf], np.nan).dropna()
    return df.tail(n)


def build(P, model: str, samples: int, horizon: int, start: str, end: str, random_weights: bool = False):
    from kronos import elorejelzes as ke
    if random_weights:
        import kronos_meres
        f, tag = kronos_meres.random_forecaster(model, "auto"), "_veletlen"
    else:
        f, tag = ke.Forecaster(model, "auto"), ""
        f.load()
    out = cache_dir(model, samples, horizon, tag)
    out.mkdir(parents=True, exist_ok=True)
    c = pb.srv.profile_cfg("lendulet")
    ts = month_ends(P, start, end)
    t0, n = time.time(), 0
    for k, t in enumerate(ts):
        path = out / f"{P.dates[t].date()}.json"
        have = json.loads(path.read_text()) if path.exists() else {}
        for col in candidates(P, t, c):
            if col in have:
                continue
            df = frame(P, col, t)
            if len(df) < 100:
                continue
            r = f.forecast(df, col, horizon, samples)
            have[col] = {x: r[x] for x in ("exp_ret", "prob_up", "exp_vol")}
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(have))
            tmp.replace(path)                       # atomikus csere: a párhuzamos „futtat” sosem lát félkész fájlt
            n += 1
        el = time.time() - t0
        print(f"{P.dates[t].date()} kész ({k + 1}/{len(ts)}), {n} előrejelzés, {el / max(n, 1):.1f} mp/db", flush=True)


def load_cache(d: Path) -> dict:
    files = sorted(d.glob("*.json"))
    return {"dates": np.array([np.datetime64(f.stem) for f in files]),
            "fc": [json.loads(f.read_text()) for f in files]}


def control(P, kc, start: str, end: str, seed: int = 1) -> dict:
    """Kontroll: a Kronos-értékek véletlen összekeverése a jelöltek között (ha van gyorsítótár), különben N(0, 6%)."""
    c = pb.srv.profile_cfg("lendulet")
    out = {"dates": [], "fc": []}
    if kc is not None and len(kc["dates"]):
        for d, m in zip(kc["dates"], kc["fc"]):
            keys = sorted(m)
            rng = np.random.default_rng(zlib.crc32(f"{seed}|{d}".encode()))
            vals = [m[k] for k in keys]
            perm = rng.permutation(len(vals))
            out["dates"].append(d)
            out["fc"].append({k: vals[p] for k, p in zip(keys, perm)})
    else:
        for t in month_ends(P, start, end):
            d = str(P.dates[t].date())
            m = {}
            for col in candidates(P, t, c):
                rng = np.random.default_rng(zlib.crc32(f"{seed}|{d}|{col}".encode()))
                m[col] = {"exp_ret": float(rng.normal(0.0, 0.06)), "prob_up": 0.5, "exp_vol": 0.3}
            out["dates"].append(np.datetime64(d))
            out["fc"].append(m)
    out["dates"] = np.array(out["dates"])
    return out


def run(P, start: str, end: str, kron=None, sizing: str = ""):
    o = pb.Opts(start=start, end=end)
    if kron is not None:
        o = dataclasses.replace(o, kronos={**kron, "weight": 0.5, "exit": -0.10, "sizing": sizing})
    return pb.run_profile(P, "lendulet", o)


def summarize(name: str, eq: pd.Series) -> dict:
    row = pb.summarize(name, eq)
    for k, (a, b) in EXTRA_BEARS.items():
        row[k] = pb.window_ret(eq, a, b)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("parancs", choices=["cache", "futtat"])
    ap.add_argument("--modell", default="small", choices=["small", "base"])
    ap.add_argument("--mintak", type=int, default=20)
    ap.add_argument("--horizont", type=int, default=21)
    ap.add_argument("--tol", default="2015-01-01")
    ap.add_argument("--ig", default="")
    ap.add_argument("--veletlen", action="store_true", help="véletlen súlyú modell (csak a kód ellenőrzéséhez)")
    ap.add_argument("--adat", default=None)
    ap.add_argument("--magok", type=int, default=20, help="a kontroll ennyi véletlen maggal fut (eloszlás)")
    a = ap.parse_args()
    t0 = time.time()
    P = pb.Panel(a.adat)
    print(f"panel betöltve ({time.time() - t0:.0f} mp)", file=sys.stderr)
    if a.parancs == "cache":
        build(P, a.modell, a.mintak, a.horizont, a.tol, a.ig, a.veletlen)
        return
    end = a.ig or str(P.dates[-1].date())
    d = cache_dir(a.modell, a.mintak, a.horizont, "_veletlen" if a.veletlen else "")
    kc = load_cache(d) if d.exists() and any(d.glob("*.json")) else None
    if kc is None:
        print(f"Nincs Kronos-gyorsítótár ({d}) - a kronos-sorok kimaradnak (először: kronos_pit.py cache).",
              file=sys.stderr)
    ctls = [control(P, kc, a.tol, end, seed=k + 1) for k in range(a.magok)]
    periods = [("teljes", a.tol, end), ("szennyezett", a.tol, CUTOFF), ("tiszta", CLEAN_FROM, end)]
    rows = []
    for lab, s0, s1 in periods:
        if pd.Timestamp(s0) >= pd.Timestamp(s1):
            continue
        spy = pb.bench_curves(P, s0, s1)
        for k, v in spy.items():
            if k.startswith("SPY"):
                rows.append(summarize(f"{lab}: {k}", v))
        rows.append(summarize(f"{lab}: lendulet", run(P, s0, s1)["equity"]))
        if kc is not None:
            rows.append(summarize(f"{lab}: kronos", run(P, s0, s1, kc)["equity"]))
            rows.append(summarize(f"{lab}: kronos + inverz vol", run(P, s0, s1, kc, "invvol")["equity"]))
        cr = [summarize("k", run(P, s0, s1, ctl)["equity"]) for ctl in ctls]
        for q, nm in ((50, "medián"), (10, "10. percentilis"), (90, "90. percentilis")):
            row = {"változat": f"{lab}: kontroll {nm} ({a.magok} mag)"}
            for k in cr[0]:
                if k != "változat":
                    row[k] = float(np.nanpercentile([r[k] for r in cr], q)) if any(pd.notna(r[k]) for r in cr) \
                        else float("nan")
            rows.append(row)
        print(f"{lab} kész ({time.time() - t0:.0f} mp)", file=sys.stderr)
    print(pb.fmt_table(rows))


if __name__ == "__main__":
    main()
