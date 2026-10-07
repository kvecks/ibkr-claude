"""Három külső repó (nautilus_trader, skfolio, Vibe-Trading) illeszkedő ötletei a lendulet-en, előre regisztrált teszttel.
Előzetes regisztráció: kutatas/REPOK_ELOREGISZTRACIO.md; eredmény: kutatas/REPOK.md.

Jelöltek (mindegyik a lendulet + válságvédelem egyetlen módosítása):
  M  lottó-szűrő (Vibe-Trading lottery/skew; Bali-Cakici-Whitelaw 2011): a 30 jelöltből a 30% legnagyobb 21 napos MAX-ú
     nem vehető;
  B  béta-szűrő (Vibe-Trading academic_bab): a 30 jelöltből a 30% legnagyobb 252 napos SPY-bétájú nem vehető;
  V  inverz volatilitás szerinti súlyozás (skfolio InverseVolatility + EWVariance, felezési idő 40 nap);
  S  szektorkorlát (Vibe-Trading klaszterkorlát): szektoronként legfeljebb 1 papír.

    PIT_DATA=... python kutatas/repok.py              # a teljes tesztsor (~10 perc) -> repok_eredmeny.csv / .json
    PIT_DATA=... python kutatas/repok.py --diagnozis  # utólag: V a kis számlán, véletlen súlyokkal; mennyi adat kellene
"""
import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pit_backtest as pb  # noqa: E402
from ejszakai import met, nw_t, pct, shift  # noqa: E402

OUT_CSV = HERE / "repok_eredmeny.csv"
OUT_JSON = HERE / "repok_eredmeny.json"
HALVES = (("1997-01-01", "2009-12-31", "97_09"), ("2010-01-01", None, "10_26"))


# ---------------------------------------------------------------- jelek (csak a t. napig ismert adatból)
def daily_returns(P) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        r = P.Cf[1:] / P.Cf[:-1] - 1.0
    return np.vstack([np.full((1, r.shape[1]), np.nan), r])


def max_ret(P, n: int = 21, need: int = 15) -> np.ndarray:
    """MAX(i,t): a legnagyobb napi hozam a t-n+1 ... t napokon."""
    return pd.DataFrame(daily_returns(P)).rolling(n, min_periods=need).max().to_numpy()


def beta(P, n: int = 252, need: int = 200) -> np.ndarray:
    """OLS-béta a SPY napi hozamára a t-n+1 ... t napokon (páronként érvényes napokon)."""
    R = daily_returns(P)
    x = R[:, P.ci["SPY"]]
    valid = np.isfinite(R) & np.isfinite(x)[:, None]
    X = np.where(valid, x[:, None], 0.0)
    Y = np.where(valid, R, 0.0)

    def wsum(a):
        c = np.vstack([np.zeros((1, a.shape[1])), np.cumsum(a, 0)])
        out = np.full(a.shape, np.nan)
        out[n - 1:] = c[n:] - c[:-n]
        return out
    cnt, sx, sy, sxy, sxx = (wsum(a) for a in (valid.astype(float), X, Y, X * Y, X * X))
    with np.errstate(divide="ignore", invalid="ignore"):
        b = (sxy - sx * sy / cnt) / (sxx - sx * sx / cnt)
    b[~(cnt >= need)] = np.nan
    return b


def ewma_vol(P, half_life: float = 40.0, need: int = 20) -> np.ndarray:
    """A napi log-hozamok EWMA-szórása (lambda = 2^(-1/felezési idő)), az induló torzítás korrigálva."""
    with np.errstate(divide="ignore", invalid="ignore"):
        lr = np.log(P.Cf[1:] / P.Cf[:-1])
    lr = np.vstack([np.full((1, lr.shape[1]), np.nan), lr])
    lam = 2.0 ** (-1.0 / half_life)
    T, N = lr.shape
    v, w, k = np.zeros(N), np.zeros(N), np.zeros(N)
    out = np.full((T, N), np.nan)
    for t in range(T):
        ok = np.isfinite(lr[t])
        v[ok] = lam * v[ok] + (1 - lam) * lr[t, ok] ** 2
        w[ok] = lam * w[ok] + (1 - lam)
        k[ok] += 1
        good = (w > 0) & (k >= need)
        out[t, good] = np.sqrt(v[good] / w[good])
    return out


# ---------------------------------------------------------------- futtatás
def run(P, score=None, off=None, cost=None, over=None, **ok):
    c = pb.srv.profile_cfg("lendulet")
    for k, v in (over or {}).items():
        setattr(c, k, v)
    if cost is not None:
        c.cost_bps_side = cost
    return pb.Sim(P, c, pb.Opts(off=off, score=score, **ok)).run()


def mets(eq) -> dict:
    out = met(eq)
    for a, b, k in HALVES:
        m = met(eq, a, b)
        out.update({f"CAGR_{k}": m["CAGR"], f"MaxDD_{k}": m["MaxDD"], f"Sharpe_{k}": m["Sharpe"]})
    r = eq.dropna().pct_change().dropna()
    out["vol"] = float(r.std() * math.sqrt(252))
    for a, b, k in HALVES:
        x = r[(r.index >= a) & ((r.index <= b) if b else True)]
        out[f"vol_{k}"] = float(x.std() * math.sqrt(252))
    return out


def line(r, label):
    print(f"  {label:44s} évi {pct(r['CAGR']):>6}  maxDD {pct(r['MaxDD']):>7}  Sharpe {r['Sharpe']:.2f} | 97-09: "
          f"{pct(r['CAGR_97_09']):>6} / {r['Sharpe_97_09']:.2f} | 10-26: {pct(r['CAGR_10_26']):>6} / "
          f"{r['Sharpe_10_26']:.2f}", flush=True)


def screen_spread(P, X: np.ndarray, drop: float = 0.30) -> dict:
    """Havonta a 30 jelölt között: a kizártak (X szerinti legnagyobb drop rész) mínusz a megtartottak következő havi
    hozama; átlag (%/hó) és Newey-West t (6 késés), a teljes időszakra és a félidőkre."""
    from kronos_pit import candidates
    c = pb.srv.profile_cfg("lendulet")
    D = P.dates
    me = np.flatnonzero(np.r_[D[1:].month != D[:-1].month, True])
    diffs, days = [], []
    for k in range(len(me) - 1):
        t, t2 = me[k], me[k + 1]
        if D[t] < pd.Timestamp("1998-01-01"):
            continue
        names = candidates(P, t, c, k=30 // c.top_n)
        js = np.array([P.ci[s] for s in names])
        if len(js) < 15:
            continue
        x = X[t, js]
        fwd = P.last[t2, js] / P.last[t, js] - 1
        ok = np.isfinite(x) & np.isfinite(fwd)
        if ok.sum() < 15:
            continue
        n_ex = int(math.ceil(drop * ok.sum() - 1e-9))
        order = np.argsort(-x[ok], kind="stable")
        f = fwd[ok]
        diffs.append(f[order[:n_ex]].mean() - f[order[n_ex:]].mean())
        days.append(D[t])
    d = np.array(diffs)
    yrs = pd.DatetimeIndex(days).year
    out = {}
    for name, m in (("1998-2026", np.ones(len(d), bool)), ("1998-2009", yrs <= 2009), ("2010-2026", yrs >= 2010)):
        out[name] = (float(d[m].mean() * 100), nw_t(d[m], 6), int(m.sum()))
    return out


def rand_weights(W: np.ndarray, seed: int) -> np.ndarray:
    """V véletlen-kontrollja: a súlysorok véletlen papírhoz rendelve (ugyanaz az eloszlás, más papír); a hiány a napi
    medián."""
    perm = np.random.default_rng(seed).permutation(W.shape[1])
    X = W[:, perm]
    med = np.nanmedian(X, axis=1, keepdims=True)
    return np.where(np.isfinite(X), X, med)


def held_corr(P, res_snaps: dict, R: np.ndarray, n: int = 126) -> dict:
    """A tartott momentum-papírok átlagos páronkénti korrelációja (az előző n nap napi hozamaiból) a rögzített napokon."""
    vals, days = [], []
    for t, s in sorted(res_snaps.items()):
        js = sorted({L["j"] for L in s["lots"]})
        if len(js) < 2 or t < n:
            continue
        sub = pd.DataFrame(R[t - n + 1:t + 1, js]).corr().to_numpy()
        iu = np.triu_indices(len(js), 1)
        vals.append(float(np.nanmean(sub[iu])))
        days.append(P.dates[t])
    v = np.array(vals)
    yrs = pd.DatetimeIndex(days).year
    return {"1997-2026": float(np.nanmean(v)), "1997-2009": float(np.nanmean(v[yrs <= 2009])),
            "2010-2026": float(np.nanmean(v[yrs >= 2010]))}


# ---------------------------------------------------------------- a tesztsor
def main():
    warnings.simplefilter("ignore")
    import valsagvedelem as vv
    import tobbszoros as tb
    P = pb.Panel()
    T, N = P.C0.shape
    off, _ = vv.market_exit_states(P.spy)
    R = daily_returns(P)
    MAX21 = max_ret(P)
    BETA = beta(P)
    SIG = {hl: ewma_vol(P, hl) for hl in (20, 40, 60)}
    INV = {hl: 1.0 / s for hl, s in SIG.items()}
    rows, js = [], {}
    rets = {}

    def rec(cand, variant, res, **tags):
        eq = res["equity"]
        m = mets(eq)
        rows.append({"jelolt": cand, "valtozat": variant, **tags, **m})
        return m

    # alapváltozat
    print("Alap: lendulet + válságvédelem (a mostani)")
    base = run(P, off=off)
    mb = rec("alap", "mostani", base)
    line(mb, "mostani")
    rets["mostani"] = base["equity"].pct_change()
    base15 = mets(run(P, off=off, cost=15.0)["equity"])
    base_d5 = mets(run(P, score=shift(P.MOM, 5), off=off)["equity"])
    base_small = {s: mets(run(P, off=off, start=s, equity=5000.0, small=True)["equity"])
                  for s in ("2010-01-04", "2015-01-02", "2020-01-02")}
    masks = [np.random.default_rng(100 + k).random(N) < 0.75 for k in range(1, 13)]
    base_sub = [mets(run(P, off=off, cols_mask=m)["equity"]) for m in masks]
    month_ends = np.flatnonzero(np.r_[P.dates[1:].month != P.dates[:-1].month, True])
    base_rec = run(P, off=off, record=frozenset(int(t) for t in month_ends))
    corr_base = held_corr(P, base_rec["snaps"], R)

    veq = mets(run(P, off=off, weights_raw=np.ones_like(P.MOM))["equity"])
    js["V_egyenlo_suly"] = veq
    line({**veq}, "ellenőrzés: V egyenlő súllyal")
    # jelöltek: (név, Opts-kulcsszavak, konfiguráció-felülírás, szomszédok, kontroll-gyártó, késleltetett változat)
    def cand_M(drop=0.30, X=MAX21):
        return {"screen": X, "screen_drop": drop}, {}

    def cand_B(drop=0.30, X=BETA):
        return {"screen": X, "screen_drop": drop}, {}

    def cand_V(hl=40, W=None):
        return {"weights_raw": INV[hl] if W is None else W}, {}

    def cand_S(sector=1, corr=None):
        over = {"max_per_sector": sector}
        if corr is not None:
            over["corr_max"] = corr
        return {}, over

    def rand_rolling(seed, n, how):
        e = np.where(np.isfinite(R), np.random.default_rng(seed).standard_normal(R.shape), np.nan)
        df = pd.DataFrame(e).rolling(n, min_periods=int(n * 0.7))
        return (df.max() if how == "max" else df.mean()).to_numpy()

    def rand_V(seed):
        return rand_weights(INV[40], seed)

    cands = {
        "M": dict(main=cand_M(), neigh={"M 20%": cand_M(0.20), "M 40%": cand_M(0.40)},
                  ctrl=lambda s: cand_M(X=rand_rolling(s, 21, "max")), delay=lambda: cand_M(X=shift(MAX21, 5))),
        "B": dict(main=cand_B(), neigh={"B 20%": cand_B(0.20), "B 40%": cand_B(0.40)},
                  ctrl=lambda s: cand_B(X=rand_rolling(s, 252, "mean")), delay=lambda: cand_B(X=shift(BETA, 5))),
        "V": dict(main=cand_V(), neigh={"V felezési idő 20": cand_V(20), "V felezési idő 60": cand_V(60)},
                  ctrl=lambda s: cand_V(W=rand_V(s)), delay=lambda: cand_V(W=shift(INV[40], 5))),
        "S": dict(main=cand_S(), neigh={"S korr. 0,80": cand_S(2, 0.80), "S korr. 0,70": cand_S(2, 0.70)},
                  ctrl=None, delay=lambda: cand_S()),
    }
    names = {"M": "lottó-szűrő (MAX)", "B": "béta-szűrő", "V": "inverz volatilitás súly", "S": "szektorkorlát 1"}
    K = {}
    for cid, spec in cands.items():
        print(f"\n=== {cid}: {names[cid]} ===")
        ok, over = spec["main"]
        res = run(P, off=off, over=over, **ok)
        mc = rec(cid, "fő", res)
        rets[cid] = res["equity"].pct_change()
        line(mc, f"{cid} (fő)")
        # szomszédok
        neigh = {}
        for nm, (ok2, over2) in spec["neigh"].items():
            r2 = run(P, off=off, over=over2, **ok2)
            m2 = rec(cid, nm, r2)
            rets[nm] = r2["equity"].pct_change()
            neigh[nm] = m2
            line(m2, nm)
        # kontroll
        ctrl = []
        for seed in range(1, 21):
            if cid == "S":
                rng = np.random.default_rng(seed)
                sec0 = list(P.sec)
                P.sec = list(np.array(sec0)[rng.permutation(len(sec0))])
                try:
                    mcx = mets(run(P, off=off, over=over, **ok)["equity"])
                finally:
                    P.sec = sec0
            else:
                okc, overc = spec["ctrl"](seed)
                mcx = mets(run(P, off=off, over=overc, **okc)["equity"])
            ctrl.append(mcx["Sharpe"])
            rows.append({"jelolt": cid, "valtozat": f"kontroll {seed}", **mcx})
        p90 = float(np.percentile(ctrl, 90))
        print(f"  20 véletlen kontroll: Sharpe medián {np.median(ctrl):.2f}, 90. percentilis {p90:.2f}, max {max(ctrl):.2f}")
        # költség és késés
        c15 = mets(run(P, off=off, cost=15.0, over=over, **ok)["equity"])
        okd, overd = spec["delay"]()
        cd5 = mets(run(P, score=shift(P.MOM, 5), off=off, over=overd, **okd)["equity"])
        print(f"  15 bp: Sharpe {base15['Sharpe']:.2f} -> {c15['Sharpe']:.2f}; 5 napos késés: {base_d5['Sharpe']:.2f} -> "
              f"{cd5['Sharpe']:.2f}")
        # kis számla
        sm = {s: mets(run(P, off=off, over=over, start=s, equity=5000.0, small=True, **ok)["equity"])
              for s in base_small}
        print("  kis számla (5000 USD): " + "; ".join(f"{s[:4]}: {base_small[s]['Sharpe']:.2f} -> {sm[s]['Sharpe']:.2f} "
                                                      f"({pct(base_small[s]['CAGR'])} -> {pct(sm[s]['CAGR'])})" for s in sm))
        # részuniverzumok
        sub = [mets(run(P, off=off, over=over, cols_mask=m, **ok)["equity"]) for m in masks]
        wins = sum(1 for a, b in zip(base_sub, sub) if b["Sharpe"] > a["Sharpe"])
        print(f"  részuniverzumok: a Sharpe {wins}/12-ben nagyobb")
        # mechanizmus
        if cid in ("M", "B"):
            mech = screen_spread(P, MAX21 if cid == "M" else BETA)
            k4 = (mech["1998-2026"][1] <= -2.0 and mech["1998-2009"][0] < 0 and mech["2010-2026"][0] < 0)
            print("  mechanizmus (kizártak - megtartottak, %/hó, NW t): " +
                  ", ".join(f"{k}: {v[0]:+.2f} (t={v[1]:.1f}, {v[2]} hó)" for k, v in mech.items()))
        elif cid == "V":
            mech = {k: (mb[f"vol{s}"], mc[f"vol{s}"]) for k, s in (("1997-2026", ""), ("1997-2009", "_97_09"),
                                                                  ("2010-2026", "_10_26"))}
            k4 = all(v[1] < v[0] for v in mech.values())
            print("  mechanizmus (napi volatilitás, évesítve): " +
                  ", ".join(f"{k}: {v[0] * 100:.1f}% -> {v[1] * 100:.1f}%" for k, v in mech.items()))
        else:
            rs = run(P, off=off, over=over, record=frozenset(int(t) for t in month_ends), **ok)
            cs = held_corr(P, rs["snaps"], R)
            mech = {k: (corr_base[k], cs[k]) for k in corr_base}
            k4 = all(v[1] < v[0] for v in mech.values())
            print("  mechanizmus (a tartott papírok átlagos páronkénti korrelációja): " +
                  ", ".join(f"{k}: {v[0]:.2f} -> {v[1]:.2f}" for k, v in mech.items()))
        kk = {
            "K1": mc["Sharpe"] > mb["Sharpe"] and mc["Sharpe_97_09"] > mb["Sharpe_97_09"]
            and mc["Sharpe_10_26"] > mb["Sharpe_10_26"],
            "K2": mc["MaxDD"] >= mb["MaxDD"] - 0.02,
            "K3": mc["Sharpe"] > p90,
            "K4": bool(k4),
            "K5": c15["Sharpe"] > base15["Sharpe"] and cd5["Sharpe"] > base_d5["Sharpe"],
            "K6": sum(1 for s in sm if sm[s]["Sharpe"] > base_small[s]["Sharpe"]) >= 2,
            "K7": all(v["Sharpe"] > mb["Sharpe"] for v in neigh.values()),
            "K8": wins >= 9,
        }
        K[cid] = kk
        print("  " + "  ".join(f"{k}:{'+' if v else '-'}" for k, v in kk.items()) + "  ->  " +
              ("ÁTMENT" if all(kk.values()) else "NEM MENT ÁT (" + ", ".join(k for k, v in kk.items() if not v) + ")"))
        js[cid] = {"fo": mc, "szomszedok": neigh, "kontroll_sharpe": ctrl, "kontroll_p90": p90, "k15": c15,
                   "kesleltetes5": cd5, "kisszamla": sm, "reszuniverzum_nyer": wins, "mechanizmus": mech, "K": kk}
    js["alap"] = {"fo": mb, "k15": base15, "kesleltetes5": base_d5, "kisszamla": base_small,
                  "reszuniverzum": base_sub, "korrelacio": corr_base}

    # túltanulás: PBO az összes nem-kontroll változatra; BH-FDR a szűrők K4 p-értékeire
    M = pd.DataFrame(rets).dropna()
    pbo = tb.pbo_cscv(M.to_numpy(), blocks=16)
    js["pbo"] = {"valtozatok": list(M.columns), **pbo}
    print(f"\nPBO (CSCV, 16 blokk, {M.shape[1]} változat): {pbo['pbo']:.2f}; a mintán belüli nyertes mintán kívüli "
          f"logit-rangjának mediánja {pbo['lambda_median']:+.2f}; negatív mintán kívüli Sharpe: {pbo['deg_ratio']:.2f}")
    pv = {c: tb.p_from_t(js[c]["mechanizmus"]["1998-2026"][1]) for c in ("M", "B")}
    fdr = tb.bh_fdr(list(pv.values()), q=0.10)
    js["fdr"] = {c: {"p": pv[c], "szignifikans_q10": f} for c, f in zip(pv, fdr)}
    print("BH-FDR (q = 10%) a szűrők mechanizmus-tesztjére: " +
          ", ".join(f"{c}: p={pv[c]:.3f} {'szignifikáns' if f else 'nem szignifikáns'}" for c, f in zip(pv, fdr)))

    passed = [c for c, kk in K.items() if all(kk.values())]
    js["atment"] = passed
    print("\nÁTMENT:", ", ".join(passed) if passed else "egyik sem")
    pd.DataFrame(rows).to_csv(OUT_CSV, index=False)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(js, f, ensure_ascii=False, indent=1, default=float)
    print(f"-> {OUT_CSV.name}, {OUT_JSON.name}")


def diagnozis():
    """Utólagos diagnózis (nem része az előzetes regisztrációnak, a döntést nem változtatja): a kis számlán (5000 USD,
    2010/2015/2020-as kezdés) V többet hozott. Kis-számla-hatás, időszak-hatás vagy véletlen súlyozás is ennyit adna?
    Ugyanazokból a kezdésekből nagy (100 000 USD) és kis számlán: mostani, egyenlő súly, 1/σ és 20 véletlen súlyozás.
    Végül: a V és a korrelációs limit 0,70 különbségét a mostanihoz képest mennyi új adat mutatná ki (t = 2)?"""
    warnings.simplefilter("ignore")
    import valsagvedelem as vv
    P = pb.Panel()
    off, _ = vv.market_exit_states(P.spy)
    inv = 1.0 / ewma_vol(P, 40)
    ones = np.ones_like(P.MOM)
    out = {}
    print(f"{'kezdés':8s} {'számla':6s} {'mostani':>14s} {'egyenlő súly':>14s} {'V (1/σ)':>14s}   véletlen súly (20): "
          f"medián / 90. pc / max Sharpe, V rangja")
    for s in ("2010-01-04", "2015-01-02", "2020-01-02"):
        for acct, kw in (("nagy", {}), ("kis", {"equity": 5000.0, "small": True})):
            def m(**ok):
                return met(run(P, off=off, start=s, **kw, **ok)["equity"])
            base, eq, v = m(), m(weights_raw=ones), m(weights_raw=inv)
            ctrl = [m(weights_raw=rand_weights(inv, seed))["Sharpe"] for seed in range(1, 21)]
            rank = 1 + sum(c > v["Sharpe"] for c in ctrl)
            out[f"{s[:4]} {acct}"] = {"mostani": base, "egyenlo_suly": eq, "V": v, "veletlen_sharpe": ctrl,
                                      "V_rangja_21_bol": rank}
            f = lambda r: f"{pct(r['CAGR']):>6} / {r['Sharpe']:.2f}"  # noqa: E731
            print(f"{s[:4]:8s} {acct:6s} {f(base):>14s} {f(eq):>14s} {f(v):>14s}   {np.median(ctrl):.2f} / "
                  f"{np.percentile(ctrl, 90):.2f} / {max(ctrl):.2f}, {rank}/21", flush=True)
    # mennyi új adat kellene? a napi hozamkülönbség (változat - mostani) évesített átlaga / szórása = információs ráta;
    # t = 2-höz (2 / IR)^2 év kell
    base_r = run(P, off=off)["equity"].pct_change()
    print("\nA különbség a mostanihoz képest (napi hozamkülönbség):")
    for name, ok, over in (("V (1/σ)", {"weights_raw": inv}, {}),
                           ("korrelációs limit 0,70", {}, {"max_per_sector": 2, "corr_max": 0.70})):
        d_all = (run(P, off=off, over=over, **ok)["equity"].pct_change() - base_r).dropna()
        for per, a in (("1997-2026", "1997-01-01"), ("2010-2026", "2010-01-01")):
            d = d_all[d_all.index >= a]
            mu, te = float(d.mean() * 252), float(d.std() * math.sqrt(252))
            ir = mu / te if te > 0 else float("nan")
            years = (2 / ir) ** 2 if ir > 0 else float("inf")
            t = nw_t(d.to_numpy(), 20)
            out[f"kulonbseg {name} {per}"] = {"evi_atlag": mu, "kovetesi_hiba": te, "IR": ir, "NW_t": t,
                                              "ev_t2_hoz": years}
            print(f"  {name:24s} {per}: évi átlag {mu * 100:+.2f} pont, követési hiba {te * 100:.1f}%, IR {ir:.2f}, "
                  f"NW t {t:.2f} -> t = 2-höz ~{years:.0f} év adat kell", flush=True)
    with open(HERE / "repok_diagnozis.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1, default=float)
    print("-> repok_diagnozis.json")


if __name__ == "__main__":
    diagnozis() if "--diagnozis" in sys.argv else main()
