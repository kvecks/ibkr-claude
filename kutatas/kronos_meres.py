"""A Kronos futásideje CPU-n (vagy GPU-n): egy papír előrejelzése és egy teljes napi rutin Kronos-lépése.

    python kutatas/kronos_meres.py                      # a valódi súlyokkal (első futáskor letölti őket)
    python kutatas/kronos_meres.py --veletlen           # véletlen súlyokkal, ugyanakkora modellel (letöltés nélkül:
                                                        # a futásidő ugyanaz, az előrejelzés értelmetlen)
    python kutatas/kronos_meres.py --modell base --mintak 20 --horizont 21 --papirok 9

A számítási idő a modell méretétől, a mintaszámtól (sample_count), a horizonttól és a kontextustól (400 napi gyertya)
függ, a súlyok értékétől nem - ezért a véletlen súlyú mérés a valódi modell futásidejét adja.
"""
import argparse
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kronos import elorejelzes as ke  # noqa: E402

# A Hugging Face-en közzétett konfigurációk (paraméterszám: small 24.7M, base 102.3M, tokenizer ~4M)
ARCH = {"small": dict(n_layers=8, d_model=512, n_heads=8, ff_dim=1024),
        "base": dict(n_layers=12, d_model=832, n_heads=16, ff_dim=2048)}
TOK = dict(d_in=6, d_model=256, n_heads=4, ff_dim=512, n_enc_layers=4, n_dec_layers=4, ffn_dropout_p=0.0,
           attn_dropout_p=0.0, resid_dropout_p=0.0, s1_bits=10, s2_bits=10, beta=0.05, gamma0=1.0, gamma=1.1, zeta=0.05,
           group_size=4)


def random_forecaster(model: str, device: str):
    import torch
    from kronos.model import Kronos, KronosTokenizer
    torch.manual_seed(0)
    tok = KronosTokenizer(**TOK).eval()
    m = Kronos(s1_bits=10, s2_bits=10, ffn_dropout_p=0.0, attn_dropout_p=0.0, resid_dropout_p=0.0, token_dropout_p=0.0,
               learn_te=True, **ARCH[model]).eval()
    dev = "cuda" if device == "auto" and torch.cuda.is_available() else ("cpu" if device == "auto" else device)
    f = ke.Forecaster(model, dev)
    f._loaded = (torch, tok.to(dev), m.to(dev), dev)
    return f


def frame(n: int = 450, seed: int = 0) -> pd.DataFrame:
    idx = pd.bdate_range(end="2026-10-02", periods=n)
    c = 100 * np.exp(np.cumsum(0.015 * np.random.default_rng(seed).standard_normal(n)))
    return pd.DataFrame({"open": c * 0.999, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 2e6}, index=idx)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modell", default="small", choices=["small", "base"])
    ap.add_argument("--eszkoz", default="auto")
    ap.add_argument("--mintak", type=int, default=20)
    ap.add_argument("--horizont", type=int, default=21)
    ap.add_argument("--papirok", type=int, default=9, help="egy rutin Kronos-lépése (lendulet/kronos: max. 6 jelölt + 3 tartott)")
    ap.add_argument("--veletlen", action="store_true", help="véletlen súlyok (letöltés nélkül)")
    a = ap.parse_args()
    import torch
    print(f"gép: {platform.processor() or platform.machine()} | {os.cpu_count()} logikai mag | torch {torch.__version__} "
          f"({torch.get_num_threads()} szál)")
    t0 = time.time()
    f = random_forecaster(a.modell, a.eszkoz) if a.veletlen else ke.Forecaster(a.modell, a.eszkoz)
    if not a.veletlen:
        f.load()
    print(f"modell: Kronos-{a.modell} ({'véletlen súlyok' if a.veletlen else 'valódi súlyok'}), eszköz: {f.device}, "
          f"betöltés {time.time() - t0:.1f} mp")
    times = []
    for k in range(a.papirok):
        t = time.time()
        r = f.forecast(frame(seed=k), f"P{k}", a.horizont, a.mintak)
        times.append(time.time() - t)
        print(f"  {k + 1}. papír: {times[-1]:.1f} mp (várható {r['exp_ret'] * 100:+.1f}%)")
    print(f"egy papír: átlag {np.mean(times):.1f} mp (min {np.min(times):.1f}, max {np.max(times):.1f}); "
          f"{a.papirok} papír (egy rutin Kronos-lépése): {np.sum(times):.0f} mp")


if __name__ == "__main__":
    main()
