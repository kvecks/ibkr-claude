"""Kronos (v6.1, v6.2): a szerver torch nélkül is fut; a rutin hamis Kronos-válasszal és Kronos-hibával. v6.2: a Kronos
csak az előre rögzített szűrőként vehet részt a 'kronos' profil vételi döntésében, és csak ha az értékelés átment
(kutatas/kronos_ertekeles.json); addig a döntések a lendulettel azonosak. A mag / momentum / lendulet döntései bitre
azonosak maradnak; a Kronos-eszközök, a backtest, a gyorsított mintavétel egyezése az eredetivel."""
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


def verdict(srv, passed=True, b=(0.06, 2.5), c=(0.01, 0.5), **over):
    """Értékelés-fájl a teszthez (alapból átment: b) IC 0,06, t 2,5)."""
    d = {"status": "kesz", "passed": passed, "reason": "teszt", "model": srv.CFG.kronos_model,
         "samples": srv.CFG.kronos_samples, "horizon": srv.CFG.kronos_horizon,
         "ic": {"b": {"mean": b[0], "t": b[1]}, "c": {"mean": c[0], "t": c[1]}}}
    d.update(over)
    srv.KRONOS_VERDICT_FILE.parent.mkdir(parents=True, exist_ok=True)
    srv.KRONOS_VERDICT_FILE.write_text(json.dumps(d), encoding="utf-8")


def test_kronos_kapu_zarva_a_dontes_a_lendulete(make_env):
    """Értékelés nélkül (alapállapot) a 'kronos' profil döntései bitre azonosak a lendulet-tel; a Kronos tájékoztat."""
    e1 = make_env("lendulet", day=NAP)
    e1.srv.run_daily_routine()
    base = e1.proposals()
    e = make_env("kronos", day=NAP)
    order, _ = _eligible(e)
    use_fake(e.srv, FakeForecaster({order[0]: -0.30, order[1]: -0.25}))
    assert not e.srv.kronos_decision_on()
    txt = e.srv.run_daily_routine()
    assert _strip(e.proposals()) == _strip(base)
    assert "a döntésben nem vesz részt" in txt and "az értékelés még nem futott le" in txt
    assert all("kronos" in p for p in e.proposals())                  # tájékoztatásul megjelenik


def test_kronos_szuro_ha_az_ertekeles_atment(make_env):
    e = make_env("kronos", day=NAP)
    verdict(e.srv)
    assert e.srv.kronos_decision_on()
    order, rank = _eligible(e)
    head = order[:30]
    table = {x: 0.05 for x in head}
    table[order[0]] = -0.08                                           # a legjobb momentumú, de a legrosszabb előrejelzés
    fake = use_fake(e.srv, FakeForecaster(table))
    txt = e.srv.run_daily_routine()
    syms = [p["symbol"] for p in e.proposals()]
    assert order[0] not in syms
    assert f"{order[0]} (Kronos-szűrő: az előrejelzés szerinti alsó 30%-ban (várható -8.0%))" in txt
    assert "Kronos-szűrő: a 30 jelöltből" in txt
    assert set(fake.calls) >= set(head)                               # a szűrőhöz mind a 30 jelölt kell
    excl, _ = e.srv.kronos_filter(head, {k: {"exp_ret": v} for k, v in table.items()})
    assert not set(syms) & excl


def test_kronos_nincs_zarasi_javaslat_es_meretezes(make_env):
    """A v6.1-es Kronos-zárás és -méretezés kikerült: a szűrő csak vételt tilt, tartott papírt nem zár."""
    e = make_env("kronos", day=NAP)
    verdict(e.srv)
    order, _ = _eligible(e)
    held = order[1]
    e.ib.add_position(held, 5, avg_cost=e.px(held))
    e.ib.add_stop(held, 5, round(e.px(held) * 0.55, 2))
    use_fake(e.srv, FakeForecaster({held: -0.20}))
    txt = e.srv.run_daily_routine()
    assert f"- {held}: Kronos" not in txt
    assert not hasattr(e.srv, "kronos_exit_suggestions") and not hasattr(e.srv, "kronos_size_scale")


def test_kronos_hiba_eseten_lendulet_szerint(make_env):
    e1 = make_env("lendulet", day=NAP)
    e1.srv.run_daily_routine()
    base = e1.proposals()
    e = make_env("kronos", day=NAP)
    verdict(e.srv)
    use_fake(e.srv, FakeForecaster(fail=RuntimeError("letöltési hiba (teszt)")))
    txt = e.srv.run_daily_routine()
    assert "Kronos-hiba" in txt and "a Kronos-szűrő most nem futott" in txt
    assert _strip(e.proposals()) == _strip(base)


def test_ertekeles_fajl_kapu(load_server):
    srv = load_server(env={"IBKR_RISK_PROFILE": "kronos"})
    assert srv.kronos_verdict()["reason"] == "az értékelés még nem futott le"
    verdict(srv, passed=False, reason="NEM MENT ÁT: b) IC +0.010")
    assert not srv.kronos_decision_on() and "NEM MENT ÁT" in srv.kronos_verdict_text()
    verdict(srv, b=(0.04, 3.0), c=(0.06, 1.9))                        # a fájl szerint átment, de a számok nem
    assert not srv.kronos_decision_on() and "nem teljesítik" in srv.kronos_verdict()["reason"]
    verdict(srv, b=(0.02, 1.0), c=(0.05, 2.0))                        # c) pontosan a küszöbön: átmegy
    assert srv.kronos_decision_on()
    verdict(srv, horizon=21)                                          # más beállításra szól
    assert not srv.kronos_decision_on() and "más beállításra" in srv.kronos_verdict()["reason"]
    verdict(srv, status="reszleges")
    assert not srv.kronos_decision_on()
    srv.KRONOS_VERDICT_FILE.write_text("{hibás", encoding="utf-8")
    assert not srv.kronos_decision_on()
    verdict(srv)
    lend = load_server(env={"IBKR_RISK_PROFILE": "lendulet"})        # más profilban sosem dönt
    lend.KRONOS_VERDICT_FILE = srv.KRONOS_VERDICT_FILE
    assert not lend.kronos_decision_on()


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


def test_kronos_eszkozok(make_env):
    e = make_env("lendulet", day=NAP, env={"IBKR_KRONOS": "1"})
    order, _ = _eligible(e)
    use_fake(e.srv, FakeForecaster({order[0]: -0.04, order[1]: 0.06}))
    out = e.srv.kronos_elorejelzes(order[1], 21)
    for t in ("KRONOS-ELŐREJELZÉS", "10-90% sáv", "Emelkedés valószínűsége", "várható volatilitás", "+6.0%"):
        assert t in out, out
    assert "Grafikon:" in out
    out = e.srv.kronos_rangsor()
    assert "KRONOS-RANGSOR" in out and f"{order[0]} (" in out and "a szűrő kizárná (alsó 30%)" in out, out
    assert "A Kronos a döntésben: nem" in out
    assert "kronos NVDA" in e.srv.parancsok()
    assert e.srv._norm_profile("Kronos") == "kronos"


def test_kronos_backtest_kapu_zarva_lendulet(make_env):
    e = make_env("kronos", day=NAP, days=1300)
    fake = use_fake(e.srv, FakeForecaster(default=0.02))
    out = e.srv.run_backtest(12, 20_000, "kronos")
    assert "a backtest a lendulet szabályaival fut" in out and "BACKTEST" in out, out
    assert not fake.calls


def test_kronos_backtest_szennyezett_es_tiszta(make_env):
    e = make_env("kronos", day=NAP, days=1300)
    verdict(e.srv)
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


def test_szuro_logika(load_server):
    srv = load_server()
    cands = [f"P{k:02d}" for k in range(30)]
    fcs = {x: {"exp_ret": 0.01 * k} for k, x in enumerate(cands)}     # P00 a legrosszabb előrejelzés
    excl, why = srv.kronos_filter(cands, fcs)
    assert excl == {f"P{k:02d}" for k in range(9)}                   # 30 x 30% = 9
    assert why[0] == ("P00", "Kronos-szűrő: az előrejelzés szerinti alsó 30%-ban (várható +0.0%)")
    excl, _ = srv.kronos_filter(cands[:10], {x: fcs[x] for x in cands[:10]})
    assert len(excl) == 3                                             # 10 x 30% = 3 (felfelé kerekítve)
    tie = {x: {"exp_ret": 0.02} for x in cands[:4]}
    excl, _ = srv.kronos_filter(cands[:4], tie)                       # egyenlőségnél a gyengébb momentum esik ki
    assert excl == {"P03", "P02"}
    few = {x: fcs[x] for x in cands[:10]}                             # a jelöltek felénél kevesebbre van előrejelzés
    assert srv.kronos_filter(cands, few) == (set(), [])
    assert srv.kronos_filter(cands, {}) == (set(), [])


def test_gyorsitott_mintavetel_egyezik_a_referenciaval():
    """A KV-gyorsítótáras mintavétel ugyanazzal a maggal ugyanazokat a mintákat adja, mint az eredeti eljárás
    (véletlen súlyú, kis modellen; a valódi súlyok letöltése nélkül)."""
    torch = pytest.importorskip("torch")
    pytest.importorskip("einops")
    pytest.importorskip("huggingface_hub")
    from kronos.model import Kronos, KronosTokenizer
    torch.manual_seed(0)
    tok = KronosTokenizer(d_in=6, d_model=64, n_heads=4, ff_dim=128, n_enc_layers=3, n_dec_layers=3, ffn_dropout_p=0,
                          attn_dropout_p=0, resid_dropout_p=0, s1_bits=10, s2_bits=10, beta=0.05, gamma0=1.0, gamma=1.1,
                          zeta=0.05, group_size=4).eval()
    m = Kronos(s1_bits=10, s2_bits=10, n_layers=3, d_model=64, n_heads=4, ff_dim=128, ffn_dropout_p=0, attn_dropout_p=0,
               resid_dropout_p=0, token_dropout_p=0, learn_te=True).eval()
    f = ke.Forecaster("small", "cpu")
    f._loaded = (torch, tok, m, "cpu")
    idx = pd.bdate_range(end="2026-10-02", periods=450)
    for seed in (1, 2):
        c = 100 * np.exp(np.cumsum(0.015 * np.random.default_rng(seed).standard_normal(450)))
        df = pd.DataFrame({"open": c * 0.999, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 2e6}, index=idx)
        fast = f.sample_closes(df, 20, 12, seed)
        ref = f.sample_closes_reference(df, 20, 12, seed)
        assert fast.shape == ref.shape == (12, 20)
        assert np.allclose(fast, ref, rtol=1e-5, atol=1e-4)
    short = pd.DataFrame({"open": c[:80], "high": c[:80], "low": c[:80], "close": c[:80], "volume": 1e6}, index=idx[:80])
    assert np.allclose(f.sample_closes(short, 5, 4, 7), f.sample_closes_reference(short, 5, 4, 7), rtol=1e-5, atol=1e-4)


def test_hiba_utan_ujraprobal(make_env):
    """Egy sikertelen előrejelzés nem ragad be egész napra: a következő hívás újrapróbálja."""
    e = make_env("lendulet", day=NAP, env={"IBKR_KRONOS": "1"})
    fake = use_fake(e.srv, FakeForecaster(fail=RuntimeError("átmeneti hiba")))
    assert "hibával állt le" in e.srv.kronos_elorejelzes("NVDA")
    fake.fail = None
    assert "KRONOS-ELŐREJELZÉS: NVDA" in e.srv.kronos_elorejelzes("NVDA")


def test_kronos_backtest_kronos_nelkul_nem_lesz_lendulet(make_env):
    e = make_env("kronos", day=NAP)
    verdict(e.srv)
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
