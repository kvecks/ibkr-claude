"""Kronos-előrejelzés napi gyertyákból, sok mintával (az IBKR-szerver és a kutatási backtest közös része).

A modell: Kronos (https://github.com/shiyu-coder/Kronos, MIT licenc, lásd kronos/LICENSE és kronos/FORRAS.md).
A súlyok első használatkor a Hugging Face-ről töltődnek le (NeoQuasar/Kronos-small vagy -base és a hozzájuk tartozó
NeoQuasar/Kronos-Tokenizer-base), utána a helyi gyorsítótárból jönnek. A torch csak az első előrejelzéskor töltődik be;
ha nincs telepítve, a missing_packages() megmondja, mi hiányzik, és a hívó (a szerver) Kronos nélkül fut tovább.

Kimenet (forecast): a következő `horizon` kereskedési nap záróárának mintái, és belőlük
  exp_ret   - várható hozam a horizont végére (a minták átlaga),
  prob_up   - az emelkedés valószínűsége (a minták hány %-a végez a mai záró fölött),
  exp_vol   - várható volatilitás (a mintautak napi log-hozamának szórása, évesítve),
  median / p10 / p90 - napi pálya (medián) és 10-90%-os sáv.
"""
import importlib.util
import math
import threading
import zlib
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

MODELS: Dict[str, dict] = {
    # a revíziók a Kronos saját regressziós tesztjéből (tests/test_kronos_regression.py) - így a letöltés reprodukálható
    "small": {"model": "NeoQuasar/Kronos-small", "model_rev": "901c26c1332695a2a8f243eb2f37243a37bea320",
              "tokenizer": "NeoQuasar/Kronos-Tokenizer-base", "tok_rev": "0e0117387f39004a9016484a186a908917e22426",
              "max_context": 512, "params": "24.7M"},
    "base": {"model": "NeoQuasar/Kronos-base", "model_rev": None,
             "tokenizer": "NeoQuasar/Kronos-Tokenizer-base", "tok_rev": "0e0117387f39004a9016484a186a908917e22426",
             "max_context": 512, "params": "102.3M"},
}
REQUIRED = ("torch", "einops", "huggingface_hub", "safetensors")
LOOKBACK = 400              # ennyi napi gyertyát lát a modell (a max. kontextus 512)
TEMPERATURE = 1.0           # mintavétel (a Kronos README példája szerint)
TOP_P = 0.9
CLIP = 5.0
FEATURES = ["open", "high", "low", "close", "volume", "amount"]


class KronosUnavailable(RuntimeError):
    """A Kronos nem használható (hiányzó csomag, letöltési hiba, ismeretlen modell)."""


def missing_packages() -> List[str]:
    """A hiányzó Python-csomagok (importálás nélkül ellenőrizve)."""
    out = []
    for p in REQUIRED:
        try:
            if importlib.util.find_spec(p) is None:
                out.append(p)
        except (ImportError, ValueError):
            out.append(p)
    return out


def _time_features(ts: pd.DatetimeIndex) -> np.ndarray:
    """Mint a Kronos calc_time_stamps-e: perc, óra, hét napja, nap, hónap."""
    ts = pd.DatetimeIndex(ts)
    return np.stack([ts.minute, ts.hour, ts.weekday, ts.day, ts.month], axis=1).astype(np.float32)


def future_days(last: pd.Timestamp, n: int) -> pd.DatetimeIndex:
    """A következő n munkanap (az amerikai ünnepnapokat nem hagyja ki - a modell csak a dátumjegyeket használja)."""
    return pd.bdate_range(start=pd.Timestamp(last) + pd.Timedelta(days=1), periods=n)


def seed_for(symbol: str, last_day) -> int:
    return zlib.crc32(f"{symbol}|{pd.Timestamp(last_day).date()}".encode())


def summarize(closes: np.ndarray, last_close: float, days: pd.DatetimeIndex) -> dict:
    """closes: (minták, horizont) záróárak -> összefoglaló (JSON-ba írható)."""
    c = np.maximum(np.asarray(closes, dtype=float), last_close * 1e-4)
    final = c[:, -1]
    lr = np.diff(np.log(np.column_stack([np.full(len(c), last_close), c])), axis=1)
    vol = float(np.mean(lr.std(axis=1, ddof=1)) * math.sqrt(252)) if c.shape[1] > 1 else float("nan")
    return {"last": float(last_close), "horizon": int(c.shape[1]), "samples": int(c.shape[0]),
            "exp_ret": float(np.mean(final) / last_close - 1.0), "prob_up": float(np.mean(final > last_close)),
            "exp_vol": vol, "days": [str(d.date()) for d in days],
            "median": np.median(c, axis=0).round(4).tolist(), "p10": np.percentile(c, 10, axis=0).round(4).tolist(),
            "p90": np.percentile(c, 90, axis=0).round(4).tolist()}


class Forecaster:
    """Lustán betöltött Kronos-modell. model: 'small' | 'base'; device: 'auto' | 'cpu' | 'cuda'."""

    def __init__(self, model: str = "small", device: str = "auto", cache_dir: Optional[str] = None):
        if model not in MODELS:
            raise KronosUnavailable(f"ismeretlen Kronos-modell: {model!r} (small | base)")
        self.name = model
        self.spec = MODELS[model]
        self.device_req = (device or "auto").lower()
        self.cache_dir = str(cache_dir) if cache_dir else None
        self._lock = threading.Lock()
        self._loaded = None                       # (torch, tokenizer, model, device)

    def load(self):
        with self._lock:
            if self._loaded is not None:
                return self._loaded
            miss = missing_packages()
            if miss:
                raise KronosUnavailable("hiányzó csomag: " + ", ".join(miss))
            try:
                import torch
                from .model import Kronos, KronosTokenizer
            except Exception as e:                # pl. Windows alatt hiányzó DLL a torch-hoz
                raise KronosUnavailable(f"a torch / a Kronos-kód nem tölthető be ({type(e).__name__}: {e})") from e
            dev = self.device_req
            if dev == "auto":
                dev = "cuda" if torch.cuda.is_available() else "cpu"
            if dev not in ("cpu", "mps") and not dev.startswith("cuda"):
                raise KronosUnavailable(f"ismeretlen eszköz: {dev!r} (auto | cpu | cuda)")
            if dev.startswith("cuda") and not torch.cuda.is_available():
                raise KronosUnavailable("IBKR_KRONOS_DEVICE=cuda, de nincs elérhető CUDA-eszköz")
            try:
                tok = KronosTokenizer.from_pretrained(self.spec["tokenizer"], revision=self.spec["tok_rev"],
                                                      cache_dir=self.cache_dir)
                mdl = Kronos.from_pretrained(self.spec["model"], revision=self.spec["model_rev"], cache_dir=self.cache_dir)
            except Exception as e:                # hálózat, jogosultság, sérült fájl...
                raise KronosUnavailable(f"a Kronos-súlyok nem tölthetők be ({type(e).__name__}: {e})") from e
            try:
                tok, mdl = tok.to(dev).eval(), mdl.to(dev).eval()
            except Exception as e:                # pl. kevés GPU-memória
                raise KronosUnavailable(f"a modell nem tölthető a(z) {dev} eszközre ({type(e).__name__}: {e})") from e
            self._loaded = (torch, tok, mdl, dev)
            return self._loaded

    @property
    def device(self) -> str:
        return self._loaded[3] if self._loaded else self.device_req

    def sample_closes(self, df: pd.DataFrame, horizon: int, samples: int, seed: int = 0,
                      lookback: int = LOOKBACK) -> np.ndarray:
        """(samples, horizon) záróár-minták a df utolsó `lookback` gyertyája alapján."""
        torch, tok, mdl, dev = self.load()
        from .model.kronos import sample_from_logits
        d = df[["open", "high", "low", "close", "volume"]].astype(float).tail(lookback).copy()
        if len(d) < 60 or d.isna().values.any():
            raise ValueError("kevés vagy hiányos adat a Kronos-előrejelzéshez")
        d["amount"] = d["volume"] * d[["open", "high", "low", "close"]].mean(axis=1)
        x = d[FEATURES].values.astype(np.float32)
        mean, std = x.mean(axis=0), x.std(axis=0)
        xn = np.clip((x - mean) / (std + 1e-5), -CLIP, CLIP)
        x_stamp = _time_features(d.index)
        y_stamp = _time_features(future_days(d.index[-1], horizon))
        max_ctx = int(self.spec["max_context"])
        torch.manual_seed(int(seed) % (2 ** 31))
        with torch.no_grad():
            xt = torch.from_numpy(xn)[None].repeat(samples, 1, 1).to(dev)
            xs = torch.from_numpy(x_stamp)[None].repeat(samples, 1, 1).to(dev)
            ys = torch.from_numpy(y_stamp)[None].repeat(samples, 1, 1).to(dev)
            # A Kronos auto_regressive_inference függvénye alapján (MIT), de a mintákat NEM átlagolja: a sávhoz és
            # az emelkedési valószínűséghez minden mintaút kell.
            pre, post = tok.encode(xt, half=True)
            L = xt.size(1)
            full_stamp = torch.cat([xs, ys], dim=1)
            pre_buf = pre.new_zeros(samples, max_ctx)
            post_buf = post.new_zeros(samples, max_ctx)
            n0 = min(L, max_ctx)
            pre_buf[:, :n0] = pre[:, L - n0:]
            post_buf[:, :n0] = post[:, L - n0:]
            gen_pre = pre.new_empty(samples, horizon)
            gen_post = post.new_empty(samples, horizon)
            for i in range(horizon):
                cur = L + i
                w = min(cur, max_ctx)
                if cur <= max_ctx:
                    ip, iq = pre_buf[:, :w], post_buf[:, :w]
                else:
                    ip, iq = pre_buf, post_buf
                stamp = full_stamp[:, max(0, cur - max_ctx):cur, :].contiguous()
                s1_logits, ctx = mdl.decode_s1(ip, iq, stamp)
                s1 = sample_from_logits(s1_logits[:, -1, :], temperature=TEMPERATURE, top_k=0, top_p=TOP_P,
                                        sample_logits=True)
                s2_logits = mdl.decode_s2(ctx, s1)
                s2 = sample_from_logits(s2_logits[:, -1, :], temperature=TEMPERATURE, top_k=0, top_p=TOP_P,
                                        sample_logits=True)
                gen_pre[:, i], gen_post[:, i] = s1.squeeze(-1), s2.squeeze(-1)
                if cur < max_ctx:
                    pre_buf[:, cur], post_buf[:, cur] = s1.squeeze(-1), s2.squeeze(-1)
                else:
                    pre_buf.copy_(torch.roll(pre_buf, shifts=-1, dims=1))
                    post_buf.copy_(torch.roll(post_buf, shifts=-1, dims=1))
                    pre_buf[:, -1], post_buf[:, -1] = s1.squeeze(-1), s2.squeeze(-1)
            full_pre = torch.cat([pre, gen_pre], dim=1)
            full_post = torch.cat([post, gen_post], dim=1)
            tot = L + horizon
            a = max(0, tot - max_ctx)
            z = tok.decode([full_pre[:, a:tot].contiguous(), full_post[:, a:tot].contiguous()], half=True)
            z = z[:, -horizon:, :].float().cpu().numpy()
        z = z * (std + 1e-5) + mean
        return z[:, :, FEATURES.index("close")]

    def forecast(self, df: pd.DataFrame, symbol: str = "", horizon: int = 21, samples: int = 20,
                 lookback: int = LOOKBACK) -> dict:
        """Előrejelzés a df utolsó napja utáni `horizon` kereskedési napra. Determinisztikus (szimbólum + dátum mag)."""
        closes = self.sample_closes(df, horizon, samples, seed_for(symbol, df.index[-1]), lookback)
        out = summarize(closes, float(df["close"].iloc[-1]), future_days(df.index[-1], horizon))
        out.update(symbol=symbol, asof=str(pd.Timestamp(df.index[-1]).date()), model=self.name, device=self.device)
        return out


def load_model_cache_dir(base: Path) -> Path:
    d = Path(base) / "kronos_modellek"
    d.mkdir(parents=True, exist_ok=True)
    return d
