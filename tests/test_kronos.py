"""Kronos (v6.1): a szerver torch nélkül is fut; a rutin hamis Kronos-válasszal és Kronos-hibával; a 'kronos' profil
sorrendje, kihagyása, zárási javaslata és (kísérleti) inverz volatilitású méretezése; a mag / momentum / lendulet
döntései bitre azonosak maradnak; a Kronos-eszközök és a backtest szennyezett / tiszta bontása."""
import datetime as dt
import json
import time
import zlib

import numpy as np
import pandas as pd
import pytest

from conftest import PHRASE, ROOT

import sys
sys.path.insert(0, str(ROOT))
from kronos import elorejelzes as ke  # noqa: E402  (torch nélkül is importálható)

NAP = dt.date(2026, 10, 14)


def fake_fc(df: pd.DataFrame, sym: str, exp_ret: float, vol: float = 0.3, horizon: int = 21, samples: int = 20) -> dict:
    """Szintetikus mintautak a megadott várható hozammal és volatilitással -> a valódi summarize kimenete."""
    rng = np.random.default_rng(zlib.crc32(sym.encode()))
    last = float(df["close"].iloc[-1])
    d = vol / np.sqrt(252)
    lr = rng.standard_normal((samples, horizon)) * d
    lr -= lr.mean(axis=0, keepdims=True)
    lr += np.log1p(exp_ret) / horizon
    paths = last * np.exp(np.cumsum(lr, axis=1))
    paths *= (1 + exp_ret) * last / paths[:, -1].mean()               # pontosan a kért várható hozam
    out = ke.summarize(paths, last, ke.future_days(df.index[-1], horizon))
    out.update(symbol=sym, asof=str(df.index[-1].date()), model="small", device="cpu")
    return out


class FakeForecaster:
    def __init__(self, table=None, vols=None, default=0.02, fail=None, delay=0.0):
        self.table, self.vols, self.default = table or {}, vols or {}, default
        self.fail, self.delay = fail, delay
        self.calls = []

    def forecast(self, df, symbol="", horizon=21, samples=20):
        self.calls.append(symbol)
        if self.delay:
            time.sleep(self.delay)
        if self.fail:
            raise self.fail
        return fake_fc(df, symbol, self.table.get(symbol, self.default), self.vols.get(symbol, 0.3), horizon, samples)


def use_fake(srv, fake):
    srv.kronos_forecaster = lambda: fake
    return fake


def _eligible(e):
    uni = e.srv.FALLBACK_UNIVERSE
    rank = e.srv.rank_universe({s: d for s, d in e.data.items() if s in uni}, uni)
    return list(e.srv.eligible_rank(rank)["symbol"]), rank


def _strip(props):
    return [{k: v for k, v in p.items() if k != "kronos"} for p in props]


def test_kronos_profil_sorrend_kihagyas(make_env):
    e = make_env("kronos", day=NAP)
    order, rank = _eligible(e)
    pool = order[:6]
    table = {pool[0]: -0.05, pool[1]: 0.01, pool[2]: 0.02, pool[3]: 0.12, pool[4]: 0.09, pool[5]: 0.00}
    fake = use_fake(e.srv, FakeForecaster(table))
    txt = e.srv.run_daily_routine()
    props = e.proposals()
    syms = [p["symbol"] for p in props]
    assert pool[0] not in syms                                        # negatív várható hozam: nem veszi
    assert f"{pool[0]} (Kronos: negatív várható hozam (-5.0%))" in txt
    mom = dict(zip(rank["symbol"], rank["mom"]))
    want, _ = e.srv.kronos_rerank([(x, float(mom[x])) for x in pool], {k: {"exp_ret": v} for k, v in table.items()}, 0.5)
    assert syms[0] == want[0][0]                                      # a pontszám szerinti első
    assert all("kronos" in p for p in props)
    assert "a jelöltek sorrendje momentum + Kronos" in txt
    assert set(fake.calls) >= set(pool)


def test_kronos_zarasi_javaslat(make_env):
    e = make_env("kronos", day=NAP)
    order, _ = _eligible(e)
    held = order[1]
    e.ib.add_position(held, 5, avg_cost=e.px(held))
    e.ib.add_stop(held, 5, round(e.px(held) * 0.55, 2))
    use_fake(e.srv, FakeForecaster({held: -0.20}))
    txt = e.srv.run_daily_routine()
    assert f"- {held}: Kronos: várható 21 napos hozam -20.0% (küszöb -10%" in txt


def test_kronos_hiba_eseten_lendulet_szerint(make_env):
    e1 = make_env("lendulet", day=NAP)
    e1.srv.run_daily_routine()
    base = e1.proposals()
    e = make_env("kronos", day=NAP)
    use_fake(e.srv, FakeForecaster(fail=RuntimeError("letöltési hiba (teszt)")))
    txt = e.srv.run_daily_routine()
    assert "Kronos-hiba" in txt and "Kronos nélkül, a lendulet szabályai szerint" in txt
    assert _strip(e.proposals()) == _strip(base)


def test_kronos_nem_elerheto_torch_nelkul(make_env):
    e = make_env("kronos", day=NAP)
    if not e.srv._kronos_module().missing_packages():
        pytest.skip("ebben a környezetben a torch telepítve van")
    txt = e.srv.run_daily_routine()
    assert "A Kronos nem elérhető: hiányzó csomag" in txt
    assert len(e.proposals()) == 3
    assert "NEM ELÉRHETŐ" in e.srv.status()
    assert "A Kronos nem elérhető" in e.srv.kronos_elorejelzes("NVDA")


def test_kronos_idotullepes(make_env):
    e = make_env("kronos", day=NAP, env={"IBKR_KRONOS_TIMEOUT": "0.5"})
    use_fake(e.srv, FakeForecaster(delay=0.4))
    t0 = time.time()
    txt = e.srv.run_daily_routine()
    assert time.time() - t0 < 20
    assert "Kronos-időtúllépés" in txt
    assert e.proposals()                                              # a rutin végigfutott


@pytest.mark.parametrize("profil", ["mag", "momentum", "lendulet"])
def test_tobbi_profil_bitre_azonos(make_env, profil):
    e0 = make_env(profil, day=NAP)
    txt0 = e0.srv.run_daily_routine()
    e1 = make_env(profil, day=NAP, env={"IBKR_KRONOS": "1"})
    order, _ = _eligible(e1)
    use_fake(e1.srv, FakeForecaster({order[0]: -0.3, order[3]: 0.5}))
    txt1 = e1.srv.run_daily_routine()
    assert json.dumps(_strip(e1.proposals())) == json.dumps(_strip(e0.proposals()))
    assert all("kronos" in p for p in e1.proposals())                 # tájékoztatásul megjelenik
    assert "csak tájékoztató" in txt1 and "Kronos" not in txt0
    c = e1.srv.profile_cfg(profil)
    kfn = lambda day, syms: {x: {"exp_ret": -1.0} for x in syms}      # noqa: E731 - nem szabad hatnia
    r0 = e0.srv.window_backtest(e0.data, e0.srv.FALLBACK_UNIVERSE, months=24, equity_usd=20_000, cfg=c)
    r1 = e1.srv.window_backtest(e1.data, e1.srv.FALLBACK_UNIVERSE, months=24, equity_usd=20_000, cfg=c, kronos_fn=kfn)
    assert r0["live_total"] == r1["live_total"] and r0["sig_total"] == r1["sig_total"]
    assert [p["live"]["positions"] for p in r0["periods"]] == [p["live"]["positions"] for p in r1["periods"]]


def test_inverz_volatilitas_meretezes(make_env):
    e = make_env("kronos", day=NAP, env={"IBKR_KRONOS_SIZING": "invvol"})
    order, _ = _eligible(e)
    vols = {x: (0.9 if k % 2 else 0.2) for k, x in enumerate(order[:6])}
    use_fake(e.srv, FakeForecaster(default=0.03, vols=vols))
    e.srv.run_daily_routine()
    props = e.proposals()
    cap = e.srv.CFG.max_position_pct * 20_000
    assert props
    for p in props:
        assert p["value_hint"] <= cap + 1e-6
    hi = [p for p in props if vols[p["symbol"]] > 0.5]
    lo = [p for p in props if vols[p["symbol"]] < 0.5]
    assert hi and lo and max(p["value_hint"] for p in hi) < min(p["value_hint"] for p in lo)


def test_kronos_eszkozok(make_env):
    e = make_env("lendulet", day=NAP, env={"IBKR_KRONOS": "1"})
    order, _ = _eligible(e)
    use_fake(e.srv, FakeForecaster({order[0]: -0.04, order[1]: 0.06}))
    out = e.srv.kronos_elorejelzes(order[1], 21)
    for t in ("KRONOS-ELŐREJELZÉS", "10-90% sáv", "Emelkedés valószínűsége", "várható volatilitás", "+6.0%"):
        assert t in out, out
    assert "Grafikon:" in out
    out = e.srv.kronos_rangsor()
    assert "KRONOS-RANGSOR" in out and "pontszám" in out and f"kihagyná: {order[0]}" in out, out
    assert "kronos NVDA" in e.srv.parancsok()
    assert e.srv._norm_profile("Kronos") == "kronos"


def test_kronos_backtest_szennyezett_es_tiszta(make_env):
    e = make_env("kronos", day=NAP, days=1300)
    use_fake(e.srv, FakeForecaster(default=0.02))
    out = e.srv.run_backtest(46, 20_000, "kronos")
    assert "BACKTEST: az elmúlt 46 hónap" in out, out
    assert "SZENNYEZETT" in out
    assert "- szennyezett (2024-06-30-ig): " in out and "- tiszta (2024-07-01-től): " in out
    i = out.index("- szennyezett")
    assert "nincs ilyen hónap" not in out[i:i + 200]


def test_kronos_profilvaltas(load_server):
    srv = load_server()
    out = srv.set_risk_profile("kronos", PHRASE)
    assert "Aktív kockázati profil: kronos" in out and "KÍSÉRLETI" in out
    assert srv.CFG.use_kronos and srv.CFG.top_n == 3 and srv.CFG.max_position_pct == 0.34
    srv.set_risk_profile("lendület", PHRASE)
    assert not srv.CFG.use_kronos


def test_summarize():
    last = 100.0
    paths = np.array([[101, 102, 110], [99, 98, 90], [100, 101, 105], [100, 100, 99]], dtype=float)
    f = ke.summarize(paths, last, pd.bdate_range("2026-10-05", periods=3))
    assert f["exp_ret"] == pytest.approx((110 + 90 + 105 + 99) / 4 / 100 - 1)
    assert f["prob_up"] == 0.5 and f["horizon"] == 3 and f["samples"] == 4
    assert f["p10"][-1] < f["median"][-1] < f["p90"][-1]
    assert f["exp_vol"] > 0


def test_kronos_mintavetel_egyezik_az_eredetivel():
    """Valódi torch-csal (ha telepítve): a saját mintavétel átlaga = a Kronos KronosPredictor.predict kimenete
    (véletlen súlyú, Kronos-small méretű modellen; a valódi súlyok letöltése nélkül)."""
    torch = pytest.importorskip("torch")
    pytest.importorskip("einops")
    pytest.importorskip("huggingface_hub")
    from kronos.model import Kronos, KronosPredictor, KronosTokenizer
    torch.manual_seed(0)
    tok = KronosTokenizer(d_in=6, d_model=64, n_heads=4, ff_dim=128, n_enc_layers=2, n_dec_layers=2, ffn_dropout_p=0,
                          attn_dropout_p=0, resid_dropout_p=0, s1_bits=10, s2_bits=10, beta=0.05, gamma0=1.0, gamma=1.1,
                          zeta=0.05, group_size=4).eval()
    m = Kronos(s1_bits=10, s2_bits=10, n_layers=2, d_model=64, n_heads=4, ff_dim=128, ffn_dropout_p=0, attn_dropout_p=0,
               resid_dropout_p=0, token_dropout_p=0, learn_te=True).eval()
    f = ke.Forecaster("small", "cpu")
    f._loaded = (torch, tok, m, "cpu")
    idx = pd.bdate_range(end="2026-10-02", periods=450)
    c = 100 * np.exp(np.cumsum(0.01 * np.random.default_rng(1).standard_normal(450)))
    df = pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1e6}, index=idx)
    seed = ke.seed_for("TEST", df.index[-1])
    ours = f.sample_closes(df, 10, 8, seed)
    p = KronosPredictor(m, tok, device="cpu", max_context=512)
    torch.manual_seed(seed % 2 ** 31)
    d = df.tail(ke.LOOKBACK)
    ref = p.predict(d.reset_index(drop=True), pd.Series(d.index), pd.Series(ke.future_days(d.index[-1], 10)), pred_len=10,
                    T=ke.TEMPERATURE, top_p=ke.TOP_P, sample_count=8, verbose=False)
    assert np.allclose(ours.mean(axis=0), ref["close"].values, rtol=1e-4)
    r1, r2 = f.forecast(df, "TEST", 10, 8), f.forecast(df, "TEST", 10, 8)
    assert r1["exp_ret"] == r2["exp_ret"]                              # determinisztikus (szimbólum + dátum mag)


def test_kronos_parancssor(make_env):
    e = make_env("lendulet", day=NAP, env={"IBKR_KRONOS": "1"})
    use_fake(e.srv, FakeForecaster(default=0.03))
    out = e.srv._cli_run("kronos", ["NVDA", "10"])
    assert "KRONOS-ELŐREJELZÉS: NVDA" in out and "10 kereskedési nap" in out, out
    assert "KRONOS-RANGSOR" in e.srv._cli_run("kronos", ["rangsor"])
    assert e.srv.CLI_CMDS["kronos"] == "kronos"


def test_rerank_logika(load_server):
    srv = load_server()
    cands = [("A", 0.9), ("B", 0.8), ("C", 0.7), ("D", 0.6)]
    fcs = {"A": {"exp_ret": -0.01}, "B": {"exp_ret": 0.01}, "C": {"exp_ret": 0.10}, "D": {"exp_ret": 0.02}}
    order, sk = srv.kronos_rerank(cands, fcs, 0.5)
    assert sk == [("A", "Kronos: negatív várható hozam (-1.0%)")]
    assert [x for x, _ in order][0] == "C"                            # a legjobb Kronos-érték előre kerül
    order0, _ = srv.kronos_rerank(cands, fcs, 0.0)                    # 0 súly: csak momentum
    assert [x for x, _ in order0] == ["B", "C", "D"]
    same = {k: {"exp_ret": 0.03 + 1e-15 * i} for i, k in enumerate("ABCD")}
    order1, _ = srv.kronos_rerank(cands, same, 0.5)                   # kerekítési zaj nem rendez át
    assert [x for x, _ in order1] == ["A", "B", "C", "D"]
    nofc, _ = srv.kronos_rerank(cands, {}, 0.5)                       # előrejelzés nélkül: momentum-sorrend
    assert [x for x, _ in nofc] == ["A", "B", "C", "D"]


def test_hiba_utan_ujraprobal(make_env):
    """Egy sikertelen előrejelzés nem ragad be egész napra: a következő hívás újrapróbálja."""
    e = make_env("lendulet", day=NAP, env={"IBKR_KRONOS": "1"})
    fake = use_fake(e.srv, FakeForecaster(fail=RuntimeError("átmeneti hiba")))
    assert "hibával állt le" in e.srv.kronos_elorejelzes("NVDA")
    fake.fail = None
    assert "KRONOS-ELŐREJELZÉS: NVDA" in e.srv.kronos_elorejelzes("NVDA")


def test_kronos_backtest_kronos_nelkul_nem_lesz_lendulet(make_env):
    e = make_env("kronos", day=NAP)
    use_fake(e.srv, FakeForecaster(fail=RuntimeError("nincs modell")))
    out = e.srv.run_backtest(6, 20_000, "kronos")
    assert "hibával állt le" in out and "nincs Kronos-előrejelzés" in out, out
    assert "BACKTEST" not in out


def test_idotullepes_utan_nem_all_sorba(make_env):
    e = make_env("kronos", day=NAP, env={"IBKR_KRONOS_TIMEOUT": "0.3"})
    use_fake(e.srv, FakeForecaster(delay=1.5))
    txt = e.srv.run_daily_routine()
    assert "Kronos-időtúllépés" in txt
    t0 = time.time()
    txt2 = e.srv.run_daily_routine()                                  # a régi feladat még fut: nem vár rá újra
    assert time.time() - t0 < 3 and "korábbi feladaton dolgozik" in txt2
