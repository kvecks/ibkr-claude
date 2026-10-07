"""Válság-forgatókönyvek a paper bot stressztesztjéhez (piaci kiszállás, vészfék, Telegram-riasztások).

A forgatókönyv a SPY napi log-hozamainak egy pályája (H kereskedési nap). A tests/test_stressz.py ezt a mai
(2026-10-01-i) SPY-szint után illeszti, a papírokat béta x SPY + zaj szerint mozgatja, és a bot döntési ciklusán
végigjátssza a kulcsnapokat.

Két forrás:
  - kronos:    a Kronos-small mintautai a válság előtti SPY-kontextusból (2008: 2008-09-12-ig, 2020: 2020-02-19-ig,
               400 napi gyertya); a sok mintából a legnagyobb visszaesésű pályák maradnak meg. Ezek nem előrejelzések:
               a modell által „elképzelt” 2008- és 2020-szerű folytatások, változatos alakkal és sebességgel.
               Torch + a Kronos-súlyok kellenek hozzá (a Hugging Face-ről).
  - bootstrap: blokkos újramintavétel a valódi válságablak napi SPY-hozamaiból (Kronos nélkül; a teszt ezt használja,
               ha nincs Kronos-forgatókönyv).

Használat:
  python kutatas/kronos_stressz.py --forras kronos --minta 200 --tart 12    # -> tests/adat/stressz_kronos.npz
  python kutatas/kronos_stressz.py --forras bootstrap                        # -> tests/adat/stressz_bootstrap.npz
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "tests" / "adat"

KINDS = {
    # név: (a kontextus utolsó napja, horizont, a valódi válságablak a bootstraphoz, minimális visszaesés a kiválasztáshoz)
    "2008": ("2008-09-12", 130, ("2008-09-12", "2009-03-20"), -0.25),
    "2020": ("2020-02-19", 70, ("2020-02-19", "2020-05-29"), -0.20),
}


def max_drawdown(lr: np.ndarray) -> np.ndarray:
    """(n, H) log-hozam -> pályánkénti legnagyobb visszaesés (a kiinduló szinthez is mérve)."""
    p = np.exp(np.concatenate([np.zeros((len(lr), 1)), np.cumsum(lr, axis=1)], axis=1))
    return (p / np.maximum.accumulate(p, axis=1) - 1).min(axis=1)


def bootstrap(spy: pd.Series, kind: str, n: int, seed: int = 0, block: int = 10) -> np.ndarray:
    """Blokkos újramintavétel a valódi válságablak napi log-hozamaiból (a blokkok sorrendje véletlen)."""
    _, H, (a, b), _ = KINDS[kind]
    lr = np.log(spy.loc[a:b]).diff().dropna().to_numpy()
    rng = np.random.default_rng(seed)
    out = np.empty((n, H))
    for i in range(n):
        path = []
        while len(path) < H:
            k = int(rng.integers(0, max(1, len(lr) - block)))
            path.extend(lr[k:k + block])
        out[i] = path[:H]
    return out


def kronos_paths(kind: str, n: int, keep: int, seed: int = 0, model: str = "small") -> np.ndarray:
    """A Kronos mintautai a válság előtti kontextusból; a legnagyobb visszaesésű `keep` pálya (log-hozamok)."""
    sys.path.insert(0, str(HERE))
    sys.path.insert(0, str(ROOT))
    import pit_backtest as pb
    from kronos import elorejelzes as ke
    from kronos_pit import frame
    end, H, _, dd_min = KINDS[kind]
    P = pb.Panel()
    t = int(P.dates.searchsorted(pd.Timestamp(end), side="right")) - 1
    look = min(ke.LOOKBACK, ke.MODELS[model]["max_context"] - H)     # a kontextus + horizont férjen a modell ablakába
    df = frame(P, "SPY", t, look)
    f = ke.Forecaster(model, "auto")
    closes = np.concatenate([f.sample_closes(df, H, min(200, n - k), seed + k, lookback=look)   # 200-as adagok (memória)
                             for k in range(0, n, 200)])
    last = float(df["close"].iloc[-1])
    lr = np.diff(np.log(np.column_stack([np.full(n, last), np.maximum(closes, last * 1e-4)])), axis=1)
    dd = max_drawdown(lr)
    order = np.argsort(dd)
    chosen = [int(i) for i in order[:keep] if dd[i] <= dd_min]     # csak a válság-küszöböt elérő pályák
    print(f"Kronos {kind}: {n} pálya, visszaesés medián {np.median(dd) * 100:.1f}%, a legrosszabb "
          f"{dd[order[0]] * 100:.1f}%; {dd_min * 100:.0f}% alatt: {int((dd <= dd_min).sum())} db, megtartva {len(chosen)}")
    return lr[chosen] if chosen else np.empty((0, H))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--forras", choices=["kronos", "bootstrap"], default="bootstrap")
    ap.add_argument("--minta", type=int, default=200, help="Kronos: ennyi mintaút válságtípusonként")
    ap.add_argument("--tart", type=int, default=12, help="ennyi pálya marad meg válságtípusonként")
    ap.add_argument("--mag", type=int, default=0)
    a = ap.parse_args()
    out = {}
    if a.forras == "kronos":
        for kind in KINDS:
            out[kind] = kronos_paths(kind, a.minta, a.tart, a.mag).astype(np.float32)
    else:
        spy = pd.read_csv(OUT / "spy_pit.csv.gz", index_col=0, parse_dates=True)["close"]
        for kind in KINDS:
            out[kind] = bootstrap(spy, kind, a.tart, a.mag).astype(np.float32)
    path = OUT / f"stressz_{a.forras}.npz"
    np.savez_compressed(path, **out)
    for kind, lr in out.items():
        if not len(lr):
            print(f"{kind}: nincs a válság-küszöböt elérő pálya")
            continue
        dd = max_drawdown(lr.astype(float))
        print(f"{kind}: {len(lr)} pálya, {lr.shape[1]} nap, visszaesés {dd.max() * 100:.1f}% ... {dd.min() * 100:.1f}%")
    print(f"-> {path}")


if __name__ == "__main__":
    main()
