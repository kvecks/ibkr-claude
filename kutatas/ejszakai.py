"""Éjszakai lendület („C modell”): a 12-1 momentum rangsorát az éjszakai (előző záró -> nyitó) hozam 12-1 havi
összegével keveri (Lou-Polk-Skouras 2019, „A tug of war”). Előzetes regisztráció (a szabály, a tesztsor és a K1-K8
elfogadási feltételek, a teszt előtt rögzítve): kutatas/EJSZAKAI_ELOREGISZTRACIO.md; eredmény: kutatas/EJSZAKAI.md.

    PIT_DATA=... python kutatas/ejszakai.py              # a teljes tesztsor (~10 perc) -> ejszakai_eredmeny.csv / .json
    PIT_DATA=... python kutatas/ejszakai.py --diagnozis  # utólag: honnan jött az előzetes mérés többlete

A jelfüggvények (overnight, intraday, window_sum, pct_rank, blend) tisztán a panel tömbjeiből számolnak, a t. napi
érték csak a t-21. napig ismert adatot használja (tests/test_ejszakai.py ellenőrzi).
"""
import json
import math
import statistics
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pit_backtest as pb  # noqa: E402

W, A, B, NEED = 0.5, 252, 21, 200          # előre rögzítve: súly, ablak (252/21 nap), legalább 200 érvényes nap
OUT_CSV = HERE / "ejszakai_eredmeny.csv"
OUT_JSON = HERE / "ejszakai_eredmeny.json"


# ---------------------------------------------------------------- jelek
def _prev(x: np.ndarray) -> np.ndarray:
    return np.vstack([np.full((1, x.shape[1]), np.nan), x[:-1]])


def overnight(P, skip_stale: bool = False, member_only: bool = False) -> np.ndarray:
    """ln(nyitó / előző záró), ha mindkét napon van valódi gyertya. skip_stale: a nyitó = előző záró napot kihagyja
    (elavult nyitóár); member_only: csak tagsági napokon (az előzetes mérés definíciója)."""
    pc = _prev(P.C0)
    with np.errstate(divide="ignore", invalid="ignore"):
        ok = np.isfinite(P.O) & np.isfinite(pc) & np.isfinite(P.C0) & (P.O > 0) & (pc > 0)
        if skip_stale:
            ok &= np.abs(P.O / pc - 1.0) > 1e-9
        if member_only:
            ok &= P.member
        return np.where(ok, np.log(np.where(ok, P.O / np.where(ok, pc, 1.0), 1.0)), np.nan)


def intraday(P) -> np.ndarray:
    """ln(záró / nyitó) - a napközbeni rész (kontrollhoz)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        ok = np.isfinite(P.O) & np.isfinite(P.C0) & (P.O > 0) & (P.C0 > 0)
        return np.where(ok, np.log(np.where(ok, P.C0 / np.where(ok, P.O, 1.0), 1.0)), np.nan)


def window_sum(x: np.ndarray, a: int = A, b: int = B, need: int = NEED) -> np.ndarray:
    """out[t] = x[t-a+1] + ... + x[t-b] (a NaN kimarad); NaN, ha kevesebb mint need érvényes érték van."""
    T, N = x.shape
    v = np.where(np.isfinite(x), x, 0.0)
    n = np.isfinite(x).astype(float)
    cv = np.vstack([np.zeros((1, N)), np.cumsum(v, 0)])
    cn = np.vstack([np.zeros((1, N)), np.cumsum(n, 0)])
    out = np.full((T, N), np.nan)
    if T >= a:
        t = np.arange(a - 1, T)
        out[a - 1:] = cv[t - b + 1] - cv[t - a + 1]
        cnt = cn[t - b + 1] - cn[t - a + 1]
        out[a - 1:][cnt < need] = np.nan
    return out


def pct_rank(x: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Napi percentilis-rang a mask-on belül: (rang-1)/(n-1), 0 = legkisebb; a halmazon kívül NaN."""
    T, N = x.shape
    out = np.full((T, N), np.nan)
    for t in range(T):
        f = np.flatnonzero(mask[t] & np.isfinite(x[t]))
        n = len(f)
        if n < 2:
            continue
        r = np.empty(n)
        r[np.argsort(x[t, f], kind="stable")] = np.arange(n)
        out[t, f] = r / (n - 1)
    return out


def blend(P, onm: np.ndarray, w: float = W, mom: np.ndarray = None, universe: np.ndarray = None) -> np.ndarray:
    """score = (1-w)·pr(MOM) + w·pr(ONM) a napi rangsor-halmazon (tagok, SPY nélkül, mindkét jel véges)."""
    mom = P.MOM if mom is None else mom
    m = (P.member if universe is None else universe) & np.isfinite(mom) & np.isfinite(onm)
    m[:, P.ci["SPY"]] = False
    return (1 - w) * pct_rank(mom, m) + w * pct_rank(onm, m)


def shift(x: np.ndarray, k: int) -> np.ndarray:
    y = np.full_like(x, np.nan)
    if k > 0:
        y[k:] = x[:-k]
    else:
        y[:] = x
    return y


# ---------------------------------------------------------------- futtatás és mérőszámok
def run(P, profile="lendulet", score=None, off=None, cost=None, **ok):
    c = pb.srv.profile_cfg(profile)
    if cost is not None:
        c.cost_bps_side = cost
    return pb.Sim(P, c, pb.Opts(off=off, score=score, **ok)).run()


def met(eq: pd.Series, a=None, b=None) -> dict:
    e = eq.dropna()
    if a:
        e = e[e.index >= pd.Timestamp(a)]
    if b:
        e = e[e.index <= pd.Timestamp(b)]
    if len(e) < 60:                                     # az időszakban nincs (elég) adat, pl. későbbi kezdésnél
        return {"CAGR": float("nan"), "MaxDD": float("nan"), "Sharpe": float("nan"), "Calmar": float("nan"),
                "szorzo": float("nan")}
    e = e / e.iloc[0]
    m = pb.metrics(e)
    return {"CAGR": m["CAGR"], "MaxDD": m["MaxDD"], "Sharpe": m["Sharpe"],
            "Calmar": m["CAGR"] / abs(m["MaxDD"]) if m["MaxDD"] < 0 else float("nan"), "szorzo": float(e.iloc[-1])}


def pct(x, d=1):
    return "n/a" if x is None or not np.isfinite(x) else f"{x * 100:.{d}f}%"


def nw_t(x: np.ndarray, lags: int = 6) -> float:
    """Newey-West t-érték egy idősor átlagára."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 10:
        return float("nan")
    e = x - x.mean()
    s = e @ e / n
    for lag in range(1, lags + 1):
        s += 2 * (1 - lag / (lags + 1)) * (e[lag:] @ e[:-lag]) / n
    return float(x.mean() / math.sqrt(s / n)) if s > 0 else float("nan")


def boot_idx(n: int, mean_block: float, rng) -> np.ndarray:
    """Stacionárius (Politis-Romano) blokk-bootstrap indexek."""
    out, size = [], 0
    while size < n:
        L = int(rng.geometric(1.0 / mean_block))
        s = int(rng.integers(n))
        out.append((s + np.arange(L)) % n)
        size += L
    return np.concatenate(out)[:n]


def path_stats(r: np.ndarray) -> tuple:
    eq = np.cumprod(1 + r)
    return (eq[-1] ** (252 / len(r)) - 1, float((eq / np.maximum.accumulate(eq) - 1).min()),
            float(r.mean() / r.std() * math.sqrt(252)) if r.std() > 0 else float("nan"))


def deflated_sharpe(r: np.ndarray, n_trials: int, sr_var: float) -> float:
    """Bailey-López de Prado (2014) Deflated Sharpe Ratio a napi hozamokra (nem évesített SR-rel)."""
    nd = statistics.NormalDist()
    r = r[np.isfinite(r)]
    n = len(r)
    sr = r.mean() / r.std()
    z = (r - r.mean()) / r.std()
    g3, g4 = float((z ** 3).mean()), float((z ** 4).mean())
    em = 0.5772156649
    sr0 = math.sqrt(sr_var) * ((1 - em) * nd.inv_cdf(1 - 1 / n_trials) + em * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    return nd.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2))


# ---------------------------------------------------------------- a tesztsor
def main():
    warnings.simplefilter("ignore")
    import valsagvedelem as vv
    import forgas
    P = pb.Panel()
    D, T, N = P.dates, len(P.dates), len(P.cols)
    off, _ = vv.market_exit_states(P.spy)
    ON, IN = overnight(P), intraday(P)
    ONM, INM = window_sum(ON), window_sum(IN)
    SC = blend(P, ONM)
    rows, js = [], {}

    def rec(section, variant, eq, extra=None, **tags):
        row = {"szakasz": section, "valtozat": variant, **tags, **met(eq)}
        for a, b, k in (("1997-01-01", "2009-12-31", "97_09"), ("2010-01-01", None, "10_26")):
            m = met(eq, a, b)
            row.update({f"CAGR_{k}": m["CAGR"], f"MaxDD_{k}": m["MaxDD"], f"Sharpe_{k}": m["Sharpe"]})
        row.update(extra or {})
        rows.append(row)
        return row

    def line(r, label):
        print(f"  {label:44s} évi {pct(r['CAGR']):>6}  maxDD {pct(r['MaxDD']):>7}  Sharpe {r['Sharpe']:.2f}  Calmar "
              f"{r['Calmar']:.2f} | 97-09: {pct(r['CAGR_97_09']):>6} / {r['Sharpe_97_09']:.2f} | 10-26: "
              f"{pct(r['CAGR_10_26']):>6} / {r['Sharpe_10_26']:.2f}", flush=True)

    # 1) profilok, válságvédelemmel és anélkül
    print("1) Profilok (1997-2026; félidők ugyanabból a futásból)")
    core = {}
    for profile in ("lendulet", "momentum", "mag"):
        for crisis in (True, False):
            for sig, score in (("mostani", None), ("C", SC)):
                res = run(P, profile, score, off if crisis else None)
                core[(profile, crisis, sig)] = res
                line(rec("1_profilok", sig, res["equity"], profil=profile, valsag=crisis),
                     f"{profile} {'+ KINT' if crisis else 'KINT nélkül'} - {sig}")
    spy = pd.Series(P.spy, index=D)
    spy = spy[spy.index >= "1997-01-02"]
    line(rec("1_profilok", "SPY", spy), "SPY")
    for start in ("2005-01-03", "2010-01-04"):
        for sig, score in (("mostani", None), ("C", SC)):
            res = run(P, "lendulet", score, off, start=start)
            r = rec("1_kezdet", sig, res["equity"], profil="lendulet", valsag=True, kezdet=start)
            print(f"  lendulet + KINT, külön futás {start}-tól - {sig:8s} évi {pct(r['CAGR'])}  maxDD {pct(r['MaxDD'])}  "
                  f"Sharpe {r['Sharpe']:.2f}")
    base, cm = core[("lendulet", True, "mostani")], core[("lendulet", True, "C")]
    eb, ec = base["equity"].dropna(), cm["equity"].dropna()

    # 2) válságablakok
    print("\n2) Válságablakok (lendulet + KINT, csúcstól mélypontig)")
    js["valsagablakok"] = {}
    for name, (a, b) in pb.BEARS.items():
        def win(e):
            x = e[(e.index >= a) & (e.index <= b)]
            return float(x.iloc[-1] / x.iloc[0] - 1)
        s = spy[(spy.index >= a) & (spy.index <= b)]
        js["valsagablakok"][name] = {"mostani": win(eb), "C": win(ec), "SPY": float(s.iloc[-1] / s.iloc[0] - 1)}
        print(f"  {name:42s} mostani {pct(win(eb)):>7}  C {pct(win(ec)):>7}  SPY {pct(js['valsagablakok'][name]['SPY']):>7}")

    # 3) évek és gördülő ablakok
    print("\n3) Évenként (lendulet + KINT): mostani / C / SPY")
    yb = eb.resample("YE").last().pct_change()
    yb.iloc[0] = eb.resample("YE").last().iloc[0] / eb.iloc[0] - 1
    yc = ec.resample("YE").last().pct_change()
    yc.iloc[0] = ec.resample("YE").last().iloc[0] / ec.iloc[0] - 1
    ys = spy.resample("YE").last().pct_change()
    ys.iloc[0] = spy.resample("YE").last().iloc[0] / spy.iloc[0] - 1
    js["evek"] = {str(i.year): [float(yb[i]), float(yc[i]), float(ys[i])] for i in yb.index}
    print("  " + "; ".join(f"{i.year}: {yb[i] * 100:+.0f}/{yc[i] * 100:+.0f}/{ys[i] * 100:+.0f}" for i in yb.index))
    better = int((yc > yb).sum())
    print(f"  a C {better} évben jobb, {len(yb) - better} évben rosszabb vagy egyenlő")
    roll = {}
    for L, name in ((252, "1 éves"), (756, "3 éves")):
        rb, rc = eb.pct_change(L).dropna(), ec.pct_change(L).dropna()
        rs = spy.reindex(eb.index).ffill().pct_change(L).dropna()
        idx = rb.index.intersection(rc.index).intersection(rs.index)
        roll[name] = {"C_jobb_mint_mostani": float((rc[idx] > rb[idx]).mean()),
                      "C_jobb_mint_SPY": float((rc[idx] > rs[idx]).mean()),
                      "mostani_jobb_mint_SPY": float((rb[idx] > rs[idx]).mean())}
        print(f"  gördülő {name} ablakok: C > mostani {roll[name]['C_jobb_mint_mostani'] * 100:.0f}%, C > SPY "
              f"{roll[name]['C_jobb_mint_SPY'] * 100:.0f}%, mostani > SPY {roll[name]['mostani_jobb_mint_SPY'] * 100:.0f}%")
    js["gordulo"] = roll

    # 4) paraméter-szomszédság (lendulet + KINT)
    print("\n4) Paraméter-szomszédság (lendulet + KINT; minden változat, nem válogatva)")
    sharpe = {}
    variants = [("súly 0 (csak a 12-1 rangja, de éjszakai adat is kell)", blend(P, ONM, 0.0)),
                ("súly 0,25", blend(P, ONM, 0.25)), ("súly 0,5 (a C)", SC), ("súly 0,75", blend(P, ONM, 0.75)),
                ("súly 1 (csak éjszakai)", blend(P, ONM, 1.0)),
                ("ablak 6-1 (126/21, min. 100 nap)", blend(P, window_sum(ON, 126, 21, 100))),
                ("ablak 12-0 (252/0, min. 220 nap)", blend(P, window_sum(ON, 252, 0, 220))),
                ("legalább 150 érvényes nap", blend(P, window_sum(ON, A, B, 150))),
                ("elavult nyitóár kihagyva", blend(P, window_sum(overnight(P, skip_stale=True)))),
                ("előzetes mérés definíciója", None)]
    # az előzetes mérés: éjszakai hozam csak tagsági napokon, rang az összes papír között
    onm_pre = window_sum(overnight(P, member_only=True))
    allc = np.ones((T, N), bool)
    variants[-1] = ("előzetes mérés definíciója", blend(P, onm_pre, 0.5, universe=allc))
    for name, score in variants:
        res = run(P, "lendulet", score, off)
        r = rec("4_parameter", name, res["equity"], profil="lendulet", valsag=True)
        sharpe[name] = r["Sharpe"]
        line(r, name)
    rbase = [x for x in rows if x["szakasz"] == "1_profilok" and x.get("profil") == "lendulet" and x.get("valsag")
             and x["valtozat"] == "mostani"][0]
    rC = [x for x in rows if x["szakasz"] == "1_profilok" and x.get("profil") == "lendulet" and x.get("valsag")
          and x["valtozat"] == "C"][0]

    # 5) kontrollok
    print("\n5) Kontrollok")
    res = run(P, "lendulet", blend(P, INM), off)
    r_in = rec("5_kontroll", "napközbeni keverék", res["equity"], profil="lendulet", valsag=True)
    line(r_in, "0,5·12-1 + 0,5·napközbeni (kontroll)")
    noise_sh, noise_cagr, noise_dd = [], [], []
    for seed in range(1, 21):
        rng = np.random.default_rng(seed)
        e = np.where(np.isfinite(ON), rng.standard_normal(ON.shape), np.nan)
        res = run(P, "lendulet", blend(P, window_sum(e)), off)
        m = met(res["equity"])
        noise_sh.append(m["Sharpe"])
        noise_cagr.append(m["CAGR"])
        noise_dd.append(m["MaxDD"])
        rows.append({"szakasz": "5_zaj", "valtozat": f"zaj {seed}", **m})
    p90 = float(np.percentile(noise_sh, 90))
    js["zaj"] = {"sharpe": noise_sh, "cagr": noise_cagr, "maxdd": noise_dd, "p90_sharpe": p90}
    print(f"  20 zajkeverék: Sharpe medián {np.median(noise_sh):.2f}, 90. percentilis {p90:.2f}, max {max(noise_sh):.2f}; "
          f"évi hozam medián {pct(float(np.median(noise_cagr)))}, max. visszaesés medián {pct(float(np.median(noise_dd)))}")
    print(f"  a C Sharpe-ja {rC['Sharpe']:.2f}: a zajkeverékek {np.mean(np.array(noise_sh) < rC['Sharpe']) * 100:.0f}%-a "
          f"alatta van")

    # 6) részuniverzumok
    print("\n6) 12 véletlen, 75%-os részuniverzum (rang a részuniverzumon belül)")
    sub = []
    for seed in range(1, 13):
        rng = np.random.default_rng(100 + seed)
        cm_ = rng.random(N) < 0.75
        rb_ = met(run(P, "lendulet", None, off, cols_mask=cm_)["equity"])
        rc_ = met(run(P, "lendulet", blend(P, ONM, universe=P.member & cm_[None, :]), off, cols_mask=cm_)["equity"])
        sub.append((rb_, rc_))
        rows.append({"szakasz": "6_reszuniverzum", "valtozat": f"{seed} mostani", **rb_})
        rows.append({"szakasz": "6_reszuniverzum", "valtozat": f"{seed} C", **rc_})
        print(f"  {seed:2d}: mostani {pct(rb_['CAGR']):>6} / {pct(rb_['MaxDD']):>7} / {rb_['Sharpe']:.2f}   C "
              f"{pct(rc_['CAGR']):>6} / {pct(rc_['MaxDD']):>7} / {rc_['Sharpe']:.2f}")
    sub_wins = sum(1 for b_, c_ in sub if c_["Sharpe"] > b_["Sharpe"])
    print(f"  a C Sharpe-ja {sub_wins}/12 részuniverzumban nagyobb; évi hozam {sum(c_['CAGR'] > b_['CAGR'] for b_, c_ in sub)}/12-ben, "
          f"kisebb visszaesés {sum(c_['MaxDD'] > b_['MaxDD'] for b_, c_ in sub)}/12-ben")

    # 7) túlélési torzítás: a mai tagok listájával (szándékosan torz)
    print("\n7) Túlélési torzítás: a mai S&P 500 tagok listájával visszamérve (torz, csak összehasonlításul)")
    U = P.universe_mask("current")
    for sig, score in (("mostani", None), ("C", blend(P, ONM, universe=U))):
        line(rec("7_mai_tagok", sig, run(P, "lendulet", score, off, universe="current")["equity"], profil="lendulet",
                 valsag=True), f"mai tagok - {sig}")

    # 8) végrehajtás: költség és késés
    print("\n8) Végrehajtás (lendulet + KINT)")
    exe = {}
    for name, kw, sb, sc in (("15 bp/oldal", {"cost": 15.0}, None, SC), ("30 bp/oldal", {"cost": 30.0}, None, SC),
                             ("1 napos jel-késés", {}, shift(P.MOM, 1), shift(SC, 1)),
                             ("5 napos jel-késés", {}, shift(P.MOM, 5), shift(SC, 5))):
        rb_ = rec("8_vegrehajtas", f"{name} - mostani", run(P, "lendulet", sb, off, **kw)["equity"])
        rc_ = rec("8_vegrehajtas", f"{name} - C", run(P, "lendulet", sc, off, **kw)["equity"])
        exe[name] = (rb_["Sharpe"], rc_["Sharpe"])
        line(rb_, f"{name} - mostani")
        line(rc_, f"{name} - C")

    # 9) kis számla
    print("\n9) Kis számla (egész darab, IBKR Pro díj + 3 bp; lendulet + KINT): évi hozam / max. visszaesés / Sharpe")
    small = {}
    for start in ("2010-01-04", "2015-01-02", "2020-01-02"):
        for eqv in (2_500.0, 5_000.0, 10_000.0, 20_000.0, 1_000_000.0):
            out = []
            for sig, score in (("mostani", None), ("C", SC)):
                res = run(P, "lendulet", score, off, start=start, equity=eqv, small=True)
                m = met(res["equity"])
                st = res["stats"]
                yrs = pb.metrics(res["equity"].dropna())["years"]
                m.update(dij_ev=st["commission"] / yrs / float(res["equity"].mean()), kihagyva=st["unaffordable"])
                rows.append({"szakasz": "9_kisszamla", "valtozat": sig, "kezdet": start, "toke": eqv, **m})
                out.append(m)
            small[(start, eqv)] = out
            print(f"  {start} {eqv:>11,.0f} USD: mostani {pct(out[0]['CAGR']):>6} / {pct(out[0]['MaxDD']):>7} / "
                  f"{out[0]['Sharpe']:.2f} (díj {pct(out[0]['dij_ev'], 2)})   C {pct(out[1]['CAGR']):>6} / "
                  f"{pct(out[1]['MaxDD']):>7} / {out[1]['Sharpe']:.2f} (díj {pct(out[1]['dij_ev'], 2)})")

    # 10) forgás
    print("\n10) Forgás (lendulet + KINT)")
    turn = {}
    for sig, res in (("mostani", base), ("C", cm)):
        yrs = pb.metrics(res["equity"].dropna())["years"]
        kinds = pd.Series([k for _, _, k, _ in res["trades"]]).value_counts()
        h = np.array(forgas.holdings(P, res["trades"]))
        turn[sig] = {"vetel_ev": float((kinds.get("BUY", 0) + kinds.get("HALF", 0)) / yrs),
                     "zaras_ev": float((kinds.get("EXIT", 0) + kinds.get("STOP", 0)) / yrs),
                     "stop_ev": float(kinds.get("STOP", 0) / yrs), "gyors4": float(np.mean(h <= 4)),
                     "gyors6": float(np.mean(h <= 6)), "median_tartas": float(np.median(h)),
                     "koltseg_ev": float(res["fees"] / yrs / res["equity"].mean())}
        t_ = turn[sig]
        print(f"  {sig:8s} vétel/év {t_['vetel_ev']:.0f}, zárás/év {t_['zaras_ev']:.0f} (stop {t_['stop_ev']:.2f}), "
              f"4 napon belüli zárás {t_['gyors4'] * 100:.0f}%, 6 napon belül {t_['gyors6'] * 100:.0f}%, medián tartás "
              f"{t_['median_tartas']:.0f} nap, költség {pct(t_['koltseg_ev'], 2)}/év")
    js["forgas"] = turn

    # 11) keresztmetszet
    print("\n11) Keresztmetszet: havi Fama-MacBeth (a következő havi hozam; együttható %/hó 1 szórásnyi rangra, NW t, 6 késés)")
    me = np.flatnonzero(np.r_[D[1:].month != D[:-1].month, True])
    rev = P.Cf / shift(P.Cf, 21) - 1
    with np.errstate(divide="ignore", invalid="ignore"):
        size = np.log(P.DV20)
    jspy = P.ci["SPY"]
    models = {"MOM + visszafordulás + méret": ("MOM", "REV", "SIZE"),
              "MOM + ONM + visszafordulás + méret (K4)": ("MOM", "ONM", "REV", "SIZE"),
              "ONM + napközbeni + visszafordulás + méret": ("ONM", "INM", "REV", "SIZE")}
    sig_arr = {"MOM": P.MOM, "ONM": ONM, "INM": INM, "REV": rev, "SIZE": size}
    coef = {m: [] for m in models}
    dsort, top3, top10, mdates = [], [], [], []
    for k in range(len(me) - 1):
        t, t2 = me[k], me[k + 1]
        if D[t] < pd.Timestamp("1998-01-01"):
            continue
        fwd = P.last[t2] / P.last[t] - 1
        u = P.member[t] & np.isfinite(fwd) & (P.raw[t] >= 5) & (P.DV20[t] >= P.dv_thr[t])
        for a_ in sig_arr.values():
            u &= np.isfinite(a_[t])
        u[jspy] = False
        if u.sum() < 100:
            continue
        mdates.append(D[t])
        z = {}
        for nm, a_ in sig_arr.items():
            r = pd.Series(a_[t, u]).rank().to_numpy()
            z[nm] = (r - r.mean()) / r.std()
        y = fwd[u]
        for mname, cols in models.items():
            X = np.column_stack([np.ones(u.sum())] + [z[c] for c in cols])
            b_, *_ = np.linalg.lstsq(X, y, rcond=None)
            coef[mname].append(dict(zip(cols, b_[1:])))
        prm = pd.Series(P.MOM[t, u]).rank(pct=True).to_numpy()
        pro = pd.Series(ONM[t, u]).rank(pct=True).to_numpy()
        topq = prm >= 0.8
        if topq.sum() >= 15:
            o_ = pd.Series(ONM[t, u][topq]).rank(pct=True).to_numpy()
            dsort.append(y[topq][o_ > 2 / 3].mean() - y[topq][o_ <= 1 / 3].mean())
        bl = 0.5 * prm + 0.5 * pro
        for kk, lst in ((3, top3), (10, top10)):
            lst.append(y[np.argsort(-bl)[:kk]].mean() - y[np.argsort(-prm)[:kk]].mean())
    mdates = pd.DatetimeIndex(mdates)
    halves = {"1998-2026": np.ones(len(mdates), bool), "1998-2009": mdates.year <= 2009, "2010-2026": mdates.year >= 2010}
    js["fama_macbeth"] = {}
    for mname, lst in coef.items():
        df = pd.DataFrame(lst)
        out = {}
        for hn, hm in halves.items():
            out[hn] = {c: (float(df[c][hm].mean() * 100), nw_t(df[c][hm].to_numpy())) for c in df.columns}
        js["fama_macbeth"][mname] = out
        print(f"  {mname}:")
        for hn, d_ in out.items():
            print(f"    {hn}: " + ", ".join(f"{c} {v[0]:+.2f} (t={v[1]:.1f})" for c, v in d_.items()))
    js["kettos_rendezes"] = {hn: (float(np.mean(np.array(dsort)[hm]) * 100), nw_t(np.array(dsort)[hm]))
                             for hn, hm in halves.items()}
    js["top3_kulonbseg"] = {hn: (float(np.mean(np.array(top3)[hm]) * 100), nw_t(np.array(top3)[hm]))
                            for hn, hm in halves.items()}
    js["top10_kulonbseg"] = {hn: (float(np.mean(np.array(top10)[hm]) * 100), nw_t(np.array(top10)[hm]))
                             for hn, hm in halves.items()}
    print("  kettős rendezés a 12-1 felső ötödében (felső mínusz alsó éjszakai harmad, %/hó): " +
          ", ".join(f"{hn} {v[0]:+.2f} (t={v[1]:.1f})" for hn, v in js["kettos_rendezes"].items()))
    print("  egyszerű havi top-3 (keverék mínusz 12-1, %/hó): " +
          ", ".join(f"{hn} {v[0]:+.2f} (t={v[1]:.1f})" for hn, v in js["top3_kulonbseg"].items()))
    print("  egyszerű havi top-10 (keverék mínusz 12-1, %/hó): " +
          ", ".join(f"{hn} {v[0]:+.2f} (t={v[1]:.1f})" for hn, v in js["top10_kulonbseg"].items()))

    # 12) statisztika: páros blokk-bootstrap és Deflated Sharpe
    print("\n12) Páros blokk-bootstrap (napi hozamok, átlagos blokk 63 nap, 2000 ismétlés; lendulet + KINT)")
    idx = eb.index.intersection(ec.index)
    rb = eb[idx].pct_change().fillna(0).to_numpy()
    rc = ec[idx].pct_change().fillna(0).to_numpy()
    rng = np.random.default_rng(7)
    dif = []
    for _ in range(2000):
        ii = boot_idx(len(rb), 63, rng)
        a_, c_ = path_stats(rb[ii]), path_stats(rc[ii])
        dif.append([c_[0] - a_[0], c_[1] - a_[1], c_[2] - a_[2]])
    dif = np.array(dif)
    js["bootstrap"] = {}
    for k_, nm in enumerate(("évi hozam", "max. visszaesés", "Sharpe")):
        q = np.percentile(dif[:, k_], [5, 50, 95])
        p = float((dif[:, k_] > 0).mean())
        js["bootstrap"][nm] = {"p5": float(q[0]), "median": float(q[1]), "p95": float(q[2]), "P_C_jobb": p}
        unit = 100 if k_ < 2 else 1
        print(f"  C - mostani, {nm}: medián {q[1] * unit:+.2f}{' pont' if k_ < 2 else ''}, 90%-os sáv "
              f"[{q[0] * unit:+.2f}; {q[2] * unit:+.2f}], P(a C jobb) = {p * 100:.0f}%")
    srs = [x["Sharpe"] / math.sqrt(252) for x in rows if x["szakasz"] == "4_parameter"] + \
          [s / math.sqrt(252) for s in noise_sh]
    sr_var = float(np.var(srs))
    js["dsr"] = {str(n): deflated_sharpe(rc, n, sr_var) for n in (30, 100)}
    print("  Deflated Sharpe Ratio (a C napi hozamaira; a változatok Sharpe-szórásával): " +
          ", ".join(f"{n} kísérlettel {v:.3f}" for n, v in js["dsr"].items()))

    # 13) adatminőség
    print("\n13) Adatminőség: elavult nyitóár (nyitó = előző záró) aránya a tagsági napokon")
    pc = _prev(P.C0)
    okm = P.member & np.isfinite(P.O) & np.isfinite(pc) & np.isfinite(P.C0)
    with np.errstate(divide="ignore", invalid="ignore"):
        stale = okm & (np.abs(P.O / pc - 1) < 1e-9)
    yrs_ = pd.Series(D.year)
    js["elavult_nyito"] = {int(y): float(stale[(yrs_ == y).values].sum() / max(1, okm[(yrs_ == y).values].sum()))
                           for y in sorted(set(D.year)) if y >= 1997}
    print("  " + ", ".join(f"{y}: {v * 100:.1f}%" for y, v in js["elavult_nyito"].items() if y % 2 == 1 or y >= 2024))

    # elfogadási feltételek
    print("\nELFOGADÁSI FELTÉTELEK (EJSZAKAI_ELOREGISZTRACIO.md)")
    fm = js["fama_macbeth"]["MOM + ONM + visszafordulás + méret (K4)"]
    small5 = [small[(s, 5_000.0)] for s in ("2010-01-04", "2015-01-02", "2020-01-02")]
    K = {
        "K1": rC["Sharpe"] > rbase["Sharpe"] and rC["Sharpe_97_09"] > rbase["Sharpe_97_09"]
        and rC["Sharpe_10_26"] > rbase["Sharpe_10_26"],
        "K2": rC["MaxDD"] > rbase["MaxDD"],
        "K3": rC["Sharpe"] > p90,
        "K4": fm["1998-2026"]["ONM"][0] > 0 and fm["1998-2026"]["ONM"][1] >= 2.0 and fm["1998-2009"]["ONM"][0] > 0
        and fm["2010-2026"]["ONM"][0] > 0,
        "K5": exe["15 bp/oldal"][1] > exe["15 bp/oldal"][0] and exe["5 napos jel-késés"][1] > exe["5 napos jel-késés"][0],
        "K6": sum(1 for b_, c_ in small5 if c_["Sharpe"] > b_["Sharpe"]) >= 2,
        "K7": sharpe["súly 0,25"] > rbase["Sharpe"] and sharpe["súly 0,75"] > rbase["Sharpe"],
        "K8": sub_wins >= 9,
    }
    js["K"] = K
    for k_, v in K.items():
        print(f"  {k_}: {'TELJESÜL' if v else 'NEM TELJESÜL'}")
    print("  DÖNTÉS:", "ÁTMENT" if all(K.values()) else "NEM MENT ÁT (" + ", ".join(k for k, v in K.items() if not v) + ")")
    pd.DataFrame(rows).to_csv(OUT_CSV, index=False)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(js, f, ensure_ascii=False, indent=1, default=float)
    print(f"\n-> {OUT_CSV.name}, {OUT_JSON.name}")


def diagnozis():
    """Utólagos diagnózis (nem része az előzetes regisztrációnak): honnan jött az előzetes mérés 2010 utáni többlete?
    Az előzetes mérés két ponton tért el: (1) éjszakai hozam csak tagsági napokon, ami legalább 200 tagsági napot
    követel az ablakban (a frissen felvett papír ~10 hónapig kimarad); (2) rang az összes papír között."""
    warnings.simplefilter("ignore")
    import valsagvedelem as vv
    P = pb.Panel()
    T, N = P.C0.shape
    off, _ = vv.market_exit_states(P.spy)
    allc = np.ones((T, N), bool)
    seasoned = np.nan_to_num(window_sum(np.where(P.member, 1.0, np.nan), A, B, 0)) >= NEED
    on_all, on_mem = overnight(P), overnight(P, member_only=True)
    variants = {
        "mostani (12-1)": None,
        "mostani + csak régi tag (>=200 tagsági nap az ablakban)": np.where(seasoned, P.MOM, np.nan),
        "C (végleges)": blend(P, window_sum(on_all)),
        "C, de rang az összes papír között": blend(P, window_sum(on_all), universe=allc),
        "C, de éjszakai hozam csak tagsági napokon": blend(P, window_sum(on_mem)),
        "előzetes mérés (mindkét eltérés)": blend(P, window_sum(on_mem), universe=allc),
        "C + csak régi tag": np.where(seasoned, blend(P, window_sum(on_all)), np.nan),
    }
    for name, sc in variants.items():
        e = run(P, "lendulet", sc, off)["equity"]
        m, a_, b_ = met(e), met(e, "1997-01-01", "2009-12-31"), met(e, "2010-01-01")
        print(f"{name:58s} évi {pct(m['CAGR'])}  maxDD {pct(m['MaxDD'])}  Sharpe {m['Sharpe']:.2f} | 97-09 "
              f"{pct(a_['CAGR'])} | 10-26 {pct(b_['CAGR'])}", flush=True)
    hits = []
    for t in range(400, T, 5):
        f = np.flatnonzero(P.member[t] & np.isfinite(P.MOM[t]))
        if len(f) >= 50:
            hits.append(np.mean(~seasoned[t, f[np.argsort(-P.MOM[t, f])[:10]]]))
    print(f"a 12-1 top-10 közül új tag (<200 tagsági nap az ablakban) átlagosan: {np.mean(hits) * 100:.1f}%")


if __name__ == "__main__":
    diagnozis() if "--diagnozis" in sys.argv else main()
