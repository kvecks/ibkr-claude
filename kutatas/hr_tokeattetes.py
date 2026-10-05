"""A) család: tőkeáttételes rezsim-szörfözés szintetikus 2x / 3x ETF-ekkel (TQQQ / UPRO / SOXL / SQQQ / SPXU-szerű).

Ötlet: kockázatvállalási rezsimben (risk-on) 100% egy 3x (2x) long ETF, egyébként (risk-off) készpénz, kötvény-ETF,
inverz 3x ETF vagy 1x SPY. A tőkeáttételes ETF-ek szintetikusak (ugyanaz a képlet, mint hr_common.leveraged: napi
újrasúlyozás, finanszírozás rf+0.5%, díj évi 0.95%), a mögöttes index az osztalékkal korrigált ETF-árfolyam.

Változatok (a rácsot és a kipróbált konfigurációk számát a kimenet és a CSV rögzíti):
  1. szakasz: alaptermék (SPY / QQQ / SOXX / XLK) x tőkeáttétel (2, 3) x jelforrás (SPY, a saját árfolyam, 3x-nél
     mindkettő egyszerre) x szabály (SMA200 +/- sáv 0 / 1 / 3% hiszterézissel, vagy SMA50/200 kereszt)
     x ellenőrzés (napi / heti); risk-off = készpénz, nincs volatilitás-szűrő.
  2. szakasz: az 1. szakasz legjobb (mintán belüli) alapjaira risk-off eszköz (készpénz / IEF / TLT / inverz -L x /
     1x SPY) x volatilitás-szűrő (nincs, vagy 20 napos vol > k x a saját 3 éves medián vol -> risk-off);
     2b: robusztusság a nyertes körül (vol-küszöb, sáv, gyakoriság, tőkeáttétel, alaptermék).
  3. rotáció: risk-on idején a SPY / QQQ / SOXX közül a legjobb 3 / 6 havi momentumú 3x ETF.
  4. hibrid: a legjobb tőkeáttételes görbék + a meglévő 'lendulet' profil 30/70, 50/50, 70/30 arányban, havi
     újrasúlyozással (költség a forgalmon).
  5. a kiválasztottak újrafuttatása más előtörténettel (lásd lent), összehasonlításként (nem a rács része).

Előtörténet: amíg egy alaptermékről nincs 200 napnyi valódi adat (QQQ: 1999-12, XLK: 1999-10, SOXX: 2002-05), a SPY a
jelforrás és a kereskedett alaptermék (élesben is végrehajtható szabály, nincs benne utólagos tudás); a SHY / IEF / TLT
előtt (2002-07) készpénz. Következmény: a SOXX-változatok mintán belüli (1997-2011) eredménye a 2000-02-es félvezető-
összeomlást NEM tartalmazza (akkor még 3x SPY-t tartanak). Érzékenységként (5. szakasz) a kiválasztottakat
előtörténettel is lefuttatjuk:
  - SOXX 2001-07 előtt: 14 nagy félvezető-papír egyenlő súlyú kosara (napi korreláció a SOXX-szal 0.975, béta 1.0;
    erős utólagos torzítás: benne van a QCOM és az NVDA, hiányoznak a csődbe ment / felvásárolt dotcom-félvezetők,
    2000-02 között -74% a valódi SOX kb. -84%-ával szemben);
  - QQQ / XLK 1999 előtt: az S&P 500 akkori Tech-szektor tagjai egyenlő súllyal (korreláció 0.93, magasabb vol).

Szabályok: a jel a t. nap záróárán születik, a kötés a (t+1). nap záróárán; költség oldalanként 5 bp (ETF), 6 bp
(egyedi részvény, a hibrid 'lendulet' része). Paraméterválasztás csak a mintán belül (1997-2011): a legnagyobb IS CAGR,
ha az IS max. visszaesés jobb, mint -80% (szigorú szabály). Robusztus szabály: a -80%-os feltételnek az előtörténettel
(px_ oszlopok: SOXX félvezető-, QQQ/XLK tech-kosár) is teljesülnie kell - így a 2001 után indult SOXX sem "ússza meg"
a dotcom-összeomlást.

Használat:  timeout 3000 python kutatas/hr_tokeattetes.py
"""
import itertools
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hr_common as hc  # noqa: E402

OUT_DIR = HERE / "hr_eredmenyek"
OUT_CSV = OUT_DIR / "tokeattetes.csv"
START = "1997-01-02"
COMMON_START = "2002-07-31"      # innentől minden alaptermék valódi adat és a kötvény-ETF-ek is élnek (közös ablak)
MIN_OBS = 200                    # ennyi záróár kell egy alaptermékhez (SMA200)
UNDERLYINGS = ("SPY", "QQQ", "SOXX", "XLK")
BONDS = ("SHY", "IEF", "TLT")
MAXDD_LIMIT = -0.80              # a mintán belüli kiválasztás feltétele
PARAMS = ("fam", "und", "L", "src", "rule", "band", "freq", "volk", "off", "lb", "dual", "base", "w")
# a SOXX előtörténetéhez: a SOX index nagy, 1995 óta adatot adó tagjai (egyenlő súly)
SEMIS = ("INTC", "TXN", "AMD", "MU", "AMAT", "KLAC", "ADI", "XLNX", "MXIM", "NVDA", "LRCX", "MCHP", "QCOM", "TER")
DEFAULT_PROXY = {}              # alap: nincs előtörténet (SPY-helyettesítés)


# ----------------------------------------------------------------------------- adatok
def proxy_returns(P, kind):
    """Napi hozam egy helyettesítő kosárra: 'semis' = SEMIS egyenlő súllyal; 'tech' = az előző napi S&P 500 tagok
    közül a Tech szektor egyenlő súllyal. NaN, ha túl kevés papírnak van adata."""
    R = np.vstack([np.full((1, P.C0.shape[1]), np.nan), P.C0[1:] / P.C0[:-1] - 1])
    if kind == "semis":
        J = [P.ci[s] for s in SEMIS if s in P.ci]
        M = np.isfinite(R[:, J])
        Rs = np.where(M, R[:, J], 0.0)
        need = 5
    elif kind == "tech":
        tech = np.array([s == "Tech" for s in P.sec])
        prev = np.vstack([P.member[:1], P.member[:-1]])
        M = prev & tech[None, :] & np.isfinite(R)
        Rs = np.where(M, R, 0.0)
        need = 10
    else:
        raise ValueError(kind)
    k = M.sum(1)
    return np.where(k >= need, Rs.sum(1) / np.maximum(k, 1), np.nan)


def lev_returns(px, L, rf):
    """Szintetikus L-szeres napi ETF hozama (a hr_common.leveraged képlete), 0 ott, ahol nincs adat."""
    r = pd.Series(px).pct_change().to_numpy()
    rl = L * r + (1 - L) * rf - abs(L - 1) * hc.FIN_SPREAD / 252.0 - hc.FEE / 252.0
    return np.clip(np.nan_to_num(rl, nan=0.0), -0.999, None)


class Data:
    """A szükséges ETF-sorok a panelből, előtörténettel; hozam-, SMA- és volatilitás-gyorsítótárral.
    proxies: {alaptermék: 'semis' | 'tech'} - a saját adat előtti szakasz visszaszámolása a kosár hozamaiból."""

    def __init__(self, P, proxies=None):
        self.P = P
        self.proxies = dict(DEFAULT_PROXY if proxies is None else proxies)
        self.dates = P.dates
        self.n = len(P.dates)
        self.rf = hc.rf_daily(P.dates)
        self.px, self.cnt, self.real0 = {}, {}, {}
        for tk in UNDERLYINGS + BONDS:
            j = P.ci[tk]
            px = P.last[:, j].astype(float).copy()
            f = int(np.argmax(np.isfinite(P.C0[:, j])))
            self.real0[tk] = f
            if tk in self.proxies and f > 0:
                pr = proxy_returns(P, self.proxies[tk])
                for t in range(f - 1, -1, -1):          # visszaszámolás: px[t] = px[t+1] / (1 + r[t+1])
                    if not np.isfinite(pr[t + 1]):
                        break
                    px[t] = px[t + 1] / (1 + pr[t + 1])
            self.px[tk] = px
            self.cnt[tk] = np.cumsum(np.isfinite(px))
        wk = self.dates.to_period("W")
        mo = self.dates.to_period("M")
        # a hét / hónap utolsó kereskedési napja (a naptár előre ismert, nem jövőbelátás)
        self.ev = {"D": np.ones(self.n, bool),
                   "W": np.r_[wk[1:] != wk[:-1], True],
                   "M": np.r_[mo[1:] != mo[:-1], True]}
        self._ret, self._c = {}, {}

    def avail(self, tk):
        return self.cnt[tk] >= MIN_OBS

    def hist_until(self, tk):
        """Az a nap, amelytől az alaptermék valódi (nem helyettesített) adatból kereskedik."""
        if tk == "SPY":
            return ""
        a = int(np.argmax(self.avail(tk)))
        return str(self.dates[max(a, self.real0[tk])].date())

    def ret(self, key):
        """Napi hozam a d. napon (zár d-1 -> zár d). Kulcs: 'cash' vagy 'L:TICKER' (pl. '3:QQQ', '-3:SPY', '1:IEF')."""
        if key not in self._ret:
            if key == "cash":
                r = self.rf
            else:
                L, tk = key.split(":")
                L = float(L)
                if L == 1.0:      # 1x ETF: a díj már benne van az árfolyamban
                    r = np.nan_to_num(pd.Series(self.px[tk]).pct_change().to_numpy(), nan=0.0)
                else:
                    r = lev_returns(self.px[tk], L, self.rf)
            self._ret[key] = np.asarray(r, float)
        return self._ret[key]

    def sma(self, tk, n):
        k = ("sma", tk, n)
        if k not in self._c:
            self._c[k] = pd.Series(self.px[tk]).rolling(n, min_periods=n).mean().to_numpy()
        return self._c[k]

    def vol_ratio(self, tk):
        """20 napos realizált vol / a 20 napos vol 3 éves (756 nap) mediánja - mindkettő csak a t. napig."""
        k = ("vr", tk)
        if k not in self._c:
            lr = np.log(pd.Series(self.px[tk])).diff()
            v20 = lr.rolling(20, min_periods=20).std() * math.sqrt(252)
            med = v20.rolling(756, min_periods=180).median()
            self._c[k] = (v20 / med).to_numpy()
        return self._c[k]

    def mom(self, tk, lb):
        k = ("mom", tk, lb)
        if k not in self._c:
            s = pd.Series(self.px[tk])
            self._c[k] = (s / s.shift(lb) - 1).to_numpy()
        return self._c[k]


# ----------------------------------------------------------------------------- jelek
def regime_state(D: Data, src, rule, band, freq):
    """Risk-on állapot (bool tömb) a t. nap záróárán. sma: be, ha ár > SMA200*(1+sáv), ki, ha ár < SMA200*(1-sáv),
    közte marad az előző állapot; cross: SMA50 > SMA200. Heti ellenőrzésnél csak a hét utolsó napján vált."""
    k = ("reg", src, rule, band, freq)
    if k in D._c:
        return D._c[k]
    S = D.px[src]
    s200 = D.sma(src, 200)
    ok = np.isfinite(s200) & np.isfinite(S)
    if rule == "cross":
        s50 = D.sma(src, 50)
        up = ok & (s50 > s200)
        dn = ok & ~(s50 > s200)
    else:
        up = ok & (S > s200 * (1 + band))
        dn = ok & (S < s200 * (1 - band))
    ev = D.ev[freq]
    st = np.zeros(D.n, bool)
    s = False
    for t in range(D.n):
        if not ok[t]:
            s = False
        elif ev[t]:
            if up[t]:
                s = True
            elif dn[t]:
                s = False
        st[t] = s
    D._c[k] = st
    return st


# ----------------------------------------------------------------------------- szimuláció
def simulate(D: Data, keys, tgt, start=START, cost_bps=hc.COST_BPS):
    """tgt[t]: a t. nap záróárán eldöntött pozíció (index a keys-be), kötés a (t+1). záróáron. Mindig 100% egy
    eszközben. Költség: váltáskor oldalanként cost_bps a nem készpénz lábakra."""
    keys = list(keys)
    if "cash" not in keys:
        keys.append("cash")
    ci = keys.index("cash")
    R = np.vstack([D.ret(k) for k in keys])
    nonc = np.array([k != "cash" for k in keys], float)
    t0 = int(D.dates.searchsorted(pd.Timestamp(start)))
    n = D.n
    held = np.full(n, ci, int)                 # a d. nap záróára UTÁN tartott eszköz
    held[t0 + 1:] = tgt[t0:n - 1]
    d = np.arange(t0 + 1, n)
    r = R[held[d - 1], d]
    chg = held[d] != held[d - 1]
    fee = np.where(chg, cost_bps / 1e4 * (nonc[held[d - 1]] + nonc[held[d]]), 0.0)
    eq = np.r_[1.0, np.cumprod((1 + r) * (1 - fee))]
    yrs = (n - t0) / 252.0
    info = {"switches_per_year": float(chg.sum()) / yrs,
            "trades_per_year": float((nonc[held[d - 1]] * chg).sum() + (nonc[held[d]] * chg).sum()) / yrs}
    return pd.Series(eq, index=D.dates[t0:]), held, info


def off_key(off, u_t, L):
    """A risk-off eszköz kulcsa a t. napon (u_t: az aznap kereskedett alaptermék)."""
    if off == "cash":
        return "cash"
    if off in BONDS:
        return f"1:{off}"
    if off == "inv":
        return f"{-L:g}:{u_t}"
    if off == "spy1":
        return "1:SPY"
    raise ValueError(off)


class _Keys:
    def __init__(self):
        self.keys, self.idx = [], {}

    def __call__(self, k):
        if k not in self.idx:
            self.idx[k] = len(self.keys)
            self.keys.append(k)
        return self.idx[k]


def run_regime(D: Data, und, L, src, rule, band, freq, volk, off):
    """Egy alaptermékes rezsim-szörfözés. src: 'SPY', 'own' (az alaptermék saját árfolyama) vagy 'both' (mindkettő)."""
    av = D.avail(und)
    u_arr = np.where(av, und, "SPY")                          # helyettesítés SPY-jal, amíg nincs 200 napnyi adat
    st_spy = regime_state(D, "SPY", rule, band, freq)
    if src == "own" and und != "SPY":
        st = np.where(av, regime_state(D, und, rule, band, freq), st_spy)
    elif src == "both" and und != "SPY":            # a SPY-nak ÉS az alapterméknek is risk-on-ban kell lennie
        st = np.where(av, regime_state(D, und, rule, band, freq) & st_spy, st_spy)
    else:
        st = st_spy
    on = st.copy()
    if volk:
        vr = np.where(av, D.vol_ratio(und), D.vol_ratio("SPY"))
        on &= ~(np.isfinite(vr) & (vr > volk))
    ix = _Keys()
    tgt = np.empty(D.n, int)
    bond_ok = {b: D.cnt[b] >= 1 for b in BONDS}
    for t in range(D.n):
        u = u_arr[t]
        if on[t]:
            tgt[t] = ix(f"{L:g}:{u}")
        else:
            o = off
            if o in BONDS and not bond_ok[o][t]:
                o = "cash"
            tgt[t] = ix(off_key(o, u, L))
    eq, held, info = simulate(D, ix.keys, tgt)
    info["time_on"] = float(np.mean(on[D.dates.searchsorted(pd.Timestamp(START)):]))
    info["hist_until"] = D.hist_until(und)
    return eq, info


def run_rotation(D: Data, lb, freq, dual, band, off, L, volk=0.0, cands=("SPY", "QQQ", "SOXX")):
    """Rotáció: risk-on (SPY vs SMA200 +/- sáv, napi) idején a legjobb lb napos momentumú alaptermék L-szeres ETF-je;
    a választás a hét / hónap utolsó napján frissül. dual=1: a választottnak pozitív momentum és saját SMA200 feletti
    ár is kell (különben a következő; ha egyik sem, risk-off)."""
    reg = regime_state(D, "SPY", "sma", band, "D")
    ev = D.ev[freq]
    av = {u: D.cnt[u] >= max(MIN_OBS, lb + 1) for u in cands}
    mom = {u: D.mom(u, lb) for u in cands}
    s200 = {u: D.sma(u, 200) for u in cands}
    vr = {u: D.vol_ratio(u) for u in cands}
    ix = _Keys()
    bond_ok = {b: D.cnt[b] >= 1 for b in BONDS}
    tgt = np.empty(D.n, int)
    chosen = None
    on_arr = np.zeros(D.n, bool)
    for t in range(D.n):
        if ev[t] or t == 0:
            ranked = sorted([u for u in cands if av[u][t] and np.isfinite(mom[u][t])], key=lambda u: -mom[u][t])
            chosen = None
            for u in ranked:
                if dual and not (mom[u][t] > 0 and D.px[u][t] > s200[u][t]):
                    continue
                chosen = u
                break
        on = bool(reg[t]) and chosen is not None
        if on and volk and np.isfinite(vr[chosen][t]) and vr[chosen][t] > volk:
            on = False
        on_arr[t] = on
        if on:
            tgt[t] = ix(f"{L:g}:{chosen}")
        else:
            o = off
            if o in BONDS and not bond_ok[o][t]:
                o = "cash"
            tgt[t] = ix(off_key(o, "SPY", L))
    eq, held, info = simulate(D, ix.keys, tgt)
    info["time_on"] = float(np.mean(on_arr[D.dates.searchsorted(pd.Timestamp(START)):]))
    info["hist_until"] = max(D.hist_until(u) for u in cands)
    return eq, info


def blend(eq_a: pd.Series, eq_b: pd.Series, w, cost_a=hc.COST_BPS, cost_b=hc.STOCK_COST_BPS):
    """Két görbe w / (1-w) arányban, havi újrasúlyozás (döntés a hónap utolsó napján, kötés a következő záróáron),
    költség a forgalmon (mindkét láb)."""
    idx = eq_a.index.intersection(eq_b.index)
    ra = eq_a.reindex(idx).pct_change().fillna(0.0).to_numpy()
    rb = eq_b.reindex(idx).pct_change().fillna(0.0).to_numpy()
    mo = idx.to_period("M")
    exec_day = np.r_[False, mo[1:] != mo[:-1]]                # a hónap első kereskedési napja
    va, vb = w, 1.0 - w
    out = np.empty(len(idx))
    turn = 0.0
    for d in range(len(idx)):
        if d > 0:
            va *= 1 + ra[d]
            vb *= 1 + rb[d]
            if exec_day[d]:
                tot = va + vb
                dA = w * tot - va
                fee = abs(dA) * (cost_a + cost_b) / 1e4
                turn += abs(dA) / tot
                tot -= fee
                va, vb = w * tot, (1 - w) * tot
        out[d] = va + vb
    yrs = len(idx) / 252.0
    return pd.Series(out, index=idx), {"rebal_turnover_per_year": turn / yrs}


def run_cfg(D: Data, p, le, params_by_name, cache=None):
    """Egy konfiguráció futtatása a paraméterei alapján (a hibridnél az alap konfiguráció neve alapján;
    cache: név -> (görbe, info) a már lefuttatott alapokhoz ugyanazon az adaton)."""
    if p["fam"] == "regime":
        return run_regime(D, p["und"], p["L"], p["src"], p["rule"], p["band"], p["freq"], p["volk"], p["off"])
    if p["fam"] == "rotation":
        return run_rotation(D, p["lb"], p["freq"], p["dual"], p["band"], p["off"], p["L"], p["volk"])
    if p["fam"] == "hybrid":
        if cache is not None and p["base"] in cache:
            eq_b, info_b = cache[p["base"]]
        else:
            eq_b, info_b = run_cfg(D, params_by_name[p["base"]], le, params_by_name)
        eq, info = blend(eq_b, le, p["w"])
        info["hist_until"] = info_b.get("hist_until", "")
        return eq, info
    raise ValueError(p["fam"])


# ----------------------------------------------------------------------------- kiértékelés
def evaluate(name, eq, info, params):
    row = hc.report(name, eq, START)
    c = hc.report(name, eq, COMMON_START)
    for k in ("CAGR", "Sharpe", "MaxDD"):
        row[f"common_{k}"] = c[k]
    row["OOS_CAGR_2012_2025"] = hc._m(eq.loc["2012-01-01":"2025-12-31"])["CAGR"]   # a 2026-os rész-év nélkül
    hu = info.get("hist_until") or ""
    o = hc.report(name, eq, hu) if hu else row
    for k in ("CAGR", "Sharpe", "MaxDD"):
        row[f"own_{k}"] = o[k]
    row.update({k: v for k, v in info.items()})
    for p in PARAMS:
        row[p] = params.get(p, "")
    row["params"] = ", ".join(f"{k}={params[k]}" for k in PARAMS if k in params and params[k] != "")
    return row


def regime_name(p):
    rule = "x50/200" if p["rule"] == "cross" else f"sma200b{p['band'] * 100:g}"
    s = f"{p['und']}x{p['L']:g}|{p['src']}|{rule}|{p['freq']}"
    if p.get("volk"):
        s += f"|vol>{p['volk']:g}med"
    return s + f"|off={p['off']}"


def rot_name(p):
    s = f"ROT{{SPY,QQQ,SOXX}}x{p['L']:g}|mom{p['lb']}|{p['freq']}|dual{p['dual']}|sma200b{p['band'] * 100:g}"
    if p.get("volk"):
        s += f"|vol>{p['volk']:g}med"
    return s + f"|off={p['off']}"


def pick(df, fam=None, robust=False):
    """Mintán belüli kiválasztás: a legnagyobb IS CAGR, ha az IS max. visszaesés jobb, mint -80%.
    robust=True: a feltételnek az előtörténettel (px_: SOXX félvezető-, QQQ/XLK tech-kosár) is teljesülnie kell."""
    d = df if fam is None else df[df["fam"].isin(fam)]
    d = d[d["IS_MaxDD"] > MAXDD_LIMIT]
    if robust:
        d = d[d["px_IS_MaxDD"] > MAXDD_LIMIT]
    return d.sort_values("IS_CAGR", ascending=False)


def neighbours(df, row, cols=PARAMS):
    """Az a rácspont, amely pontosan egy paraméterben tér el a nyertestől (robusztusság)."""
    same_fam = df[df["fam"] == row["fam"]]
    out = []
    for _, r in same_fam.iterrows():
        diff = [c for c in cols if str(r[c]) != str(row[c])]
        if len(diff) == 1:
            out.append((diff[0], r))
    return out


def main():
    t_start = time.time()
    P = hc.panel()
    D = Data(P)
    # ellenőrzés: a saját tőkeáttételes képlet = hr_common.leveraged (előtörténet nélküli alapterméken)
    chk = hc.leveraged(P, "QQQ", 3.0).pct_change().dropna()
    mine = pd.Series(D.ret("3:QQQ"), index=D.dates).reindex(chk.index)
    assert float((chk - mine).abs().max()) < 1e-12, "lev_returns eltér a hr_common.leveraged-től"
    print(f"panel betöltve: {time.time() - t_start:.0f} mp", flush=True)
    rows, curves, pbn = [], {}, {}
    D_px = Data(P, {"SOXX": "semis", "QQQ": "tech", "XLK": "tech"})     # előtörténettel (érzékenység)
    cache, cache_px = {}, {}

    def add(name, eq, info, params, stage):
        params = dict(params)
        r = evaluate(name, eq, info, params)
        r["stage"] = stage
        pbn[name] = params
        cache[name] = (eq, info)
        # ugyanez előtörténettel: a SOXX / QQQ / XLK a saját adat előtt helyettesítő kosárral (csak IS-szűrőhöz)
        eq_px, info_px = run_cfg(D_px, params, le, pbn, cache_px)
        cache_px[name] = (eq_px, info_px)
        x = hc.report(name, eq_px, START)
        for k in ("CAGR", "MaxDD", "IS_CAGR", "IS_MaxDD", "dotcom 2000-02 ret", "dotcom 2000-02 dd"):
            r[f"px_{k}"] = x[k]
        rows.append(r)
        curves[name] = eq

    # ---- viszonyítási alapok (nem számítanak a rácsba)
    bench = [hc.report("SPY 1x tartás", pd.Series(D.px["SPY"], index=D.dates), START)]
    for tk, L in (("SPY", 3), ("QQQ", 3), ("SOXX", 3), ("QQQ", 2)):
        bench.append(hc.report(f"{tk} {L}x tartás (saját kezdettől)", hc.leveraged(P, tk, L), START))
    D_semis = Data(P, {"SOXX": "semis"})
    eqs = pd.Series(np.cumprod(1 + D_semis.ret("3:SOXX")), index=D.dates)
    bench.append(hc.report("SOXX* 3x tartás (félvezető-előtörténettel)", eqs, START))
    eqs = pd.Series(np.cumprod(1 + D_semis.ret("1:SOXX")), index=D.dates)
    bench.append(hc.report("SOXX* 1x tartás (félvezető-előtörténettel)", eqs, START))
    le = hc.lendulet_curve(P, START)
    bench.append(hc.report("lendulet (meglévő profil)", le, START))
    print("\n=== Viszonyítás ===")
    print(hc.table(bench))

    # ---- 1. szakasz
    grid1 = []
    for und, L, freq in itertools.product(UNDERLYINGS, (3.0, 2.0), ("D", "W")):
        srcs = ("SPY",) if und == "SPY" else (("SPY", "own", "both") if L == 3.0 else ("SPY", "own"))
        for src in srcs:
            for rule, band in (("sma", 0.0), ("sma", 0.01), ("sma", 0.03), ("cross", 0.0)):
                grid1.append(dict(fam="regime", und=und, L=L, src=src, rule=rule, band=band, freq=freq, volk=0.0,
                                  off="cash"))
    for p in grid1:
        eq, info = run_cfg(D, p, le, pbn, cache)
        add(regime_name(p), eq, info, p, 1)
    n1 = len(rows)
    df1 = pd.DataFrame(rows)
    print(f"\n1. szakasz: {n1} konfiguráció ({time.time() - t_start:.0f} mp)", flush=True)

    # ---- 2. szakasz: a legjobb alapok (IS) risk-off eszközzel és vol-szűrővel
    # alapok: a 3 legjobb (IS CAGR, IS MaxDD > -80%) + alaptermékenként és tőkeáttételenként a legjobb IS CAGR
    # (itt korlát nélkül, mert a kötvény / vol-szűrő még csökkentheti a visszaesést) - mind csak mintán belüli adat
    ok1 = pick(df1)
    bases = list(ok1.head(3)["name"])
    for und, L in itertools.product(UNDERLYINGS, (3.0, 2.0)):
        b = df1[(df1["und"] == und) & (df1["L"] == L)].sort_values("IS_CAGR", ascending=False).head(1)["name"].tolist()
        bases += [x for x in b if x not in bases]
    print("2. szakasz alapjai:", bases)
    done = set(df1["name"])

    def run_p(p, stage):
        nm = regime_name(p)
        if nm in done:
            return
        done.add(nm)
        eq, info = run_cfg(D, p, le, pbn, cache)
        add(nm, eq, info, p, stage)

    def base_p(b, **over):
        p = dict(fam="regime", und=b["und"], L=float(b["L"]), src=b["src"], rule=b["rule"], band=float(b["band"]),
                 freq=b["freq"], volk=float(b["volk"]), off=b["off"])
        p.update(over)
        return p

    for bname in bases:
        b = df1[df1["name"] == bname].iloc[0]
        for off, volk in itertools.product(("cash", "IEF", "TLT", "inv", "spy1"), (0.0, 1.5, 2.0)):
            run_p(base_p(b, off=off, volk=volk), 2)
    # a felhasználó szó szerinti specifikációja (SPY < SMA200 -> inverz / készpénz), ha még nincs benne
    for und in ("QQQ", "SPY", "SOXX", "XLK"):
        for off in ("cash", "inv"):
            run_p(dict(fam="regime", und=und, L=3.0, src="SPY", rule="sma", band=0.0, freq="D", volk=0.0, off=off), 2)
    n2 = len(rows) - n1
    print(f"2. szakasz: {n2} konfiguráció ({time.time() - t_start:.0f} mp)", flush=True)

    # ---- 2b. robusztusság a 2. szakasz IS-nyertesei körül (szigorú és robusztus szabály szerint):
    # vol-küszöb, sáv, gyakoriság, tőkeáttétel, alaptermék, jelforrás
    d2 = pd.DataFrame(rows)
    winners = [pick(d2, ["regime"]).iloc[0], pick(d2, ["regime"], robust=True).iloc[0]]
    for w in winners:
        print("2b. nyertes:", w["name"])
        for volk in (1.5, 2.0, 2.5, 3.0):
            run_p(base_p(w, volk=volk), 5)
        for band in (0.0, 0.01, 0.02, 0.03, 0.05):
            run_p(base_p(w, rule="sma", band=band), 5)
        run_p(base_p(w, rule="cross", band=0.0), 5)
        for freq in ("D", "W"):
            run_p(base_p(w, freq=freq), 5)
        for L in (2.0, 3.0):                              # csak létező termékek (2x, 3x)
            run_p(base_p(w, L=L), 5)
        for und in UNDERLYINGS:
            run_p(base_p(w, und=und), 5)
        if w["und"] != "SPY":                         # SPY-nál a jelforrás-változatok azonosak
            for src in ("SPY", "own", "both"):
                run_p(base_p(w, src=src), 5)
    n5 = len(rows) - n1 - n2
    print(f"2b. robusztusság: {n5} konfiguráció ({time.time() - t_start:.0f} mp)", flush=True)

    # ---- 3. rotáció
    for lb, freq, dual, band, off in itertools.product((63, 126), ("W", "M"), (0, 1), (0.0, 0.02),
                                                         ("cash", "IEF", "inv")):
        p = dict(fam="rotation", L=3.0, lb=lb, freq=freq, dual=dual, band=band, off=off, volk=0.0)
        eq, info = run_cfg(D, p, le, pbn, cache)
        add(rot_name(p), eq, info, p, 3)
    # a 2 legjobb (IS CAGR) rotáció tőkeáttétellel, vol-szűrővel, TLT-vel
    rot = pd.DataFrame(rows)
    rot = rot[rot["fam"] == "rotation"].sort_values("IS_CAGR", ascending=False).head(2)
    names = set(r["name"] for r in rows)
    for _, b in rot.iterrows():
        for L, volk, off in itertools.product((3.0, 2.0), (0.0, 2.0), ("IEF", "TLT")):
            p = dict(fam="rotation", L=L, lb=int(b["lb"]), freq=b["freq"], dual=int(b["dual"]), band=float(b["band"]),
                     off=off, volk=volk)
            nm = rot_name(p)
            if nm in names:
                continue
            names.add(nm)
            eq, info = run_cfg(D, p, le, pbn, cache)
            add(nm, eq, info, p, 3)
    n3 = len(rows) - n1 - n2 - n5
    print(f"3. rotáció: {n3} konfiguráció ({time.time() - t_start:.0f} mp)", flush=True)

    # ---- 4. hibrid a 'lendulet' profillal: a 3 legjobb (IS) tőkeáttételes görbe, a 2 legjobb robusztus (IS) és a
    # legjobb IS rotáció
    dfa = pd.DataFrame(rows)
    hb = list(pick(dfa, ["regime", "rotation"]).head(3)["name"])
    hb += [x for x in pick(dfa, ["regime", "rotation"], robust=True).head(2)["name"] if x not in hb]
    r1 = pick(dfa, ["rotation"])
    if not len(r1):
        r1 = dfa[dfa["fam"] == "rotation"].sort_values("IS_CAGR", ascending=False)
    hb += [x for x in r1.head(1)["name"] if x not in hb]
    for bname, w_ in itertools.product(hb, (0.3, 0.5, 0.7)):
        p = dict(fam="hybrid", base=bname, w=w_)
        eq, info = run_cfg(D, p, le, pbn, cache)
        add(f"HYB {w_:.0%} [{bname}] + {1 - w_:.0%} lendulet", eq, info, p, 4)
    n4 = len(rows) - n1 - n2 - n5 - n3
    ntot = len(rows)
    print(f"4. hibrid: {n4} konfiguráció; összesen {ntot} ({time.time() - t_start:.0f} mp)", flush=True)

    df = pd.DataFrame(rows)
    df["n_configs_total"] = ntot
    OUT_DIR.mkdir(exist_ok=True)
    df.to_csv(OUT_CSV, index=False, float_format="%.6g")
    print(f"CSV: {OUT_CSV}")

    cols = ("CAGR", "Sharpe", "MaxDD", "IS_CAGR", "IS_MaxDD", "OOS_CAGR", "OOS_Sharpe", "OOS_MaxDD",
            "dotcom 2000-02 ret", "GFC 2007-09 ret", "Covid 2020 ret", "2022 bear ret", "final_x")
    print("\n=== Top 15 (IS CAGR, IS MaxDD > -80%) ===")
    print(hc.table(pick(df).head(15).to_dict("records"), cols))
    print("\n=== Top 12 tiszta tőkeáttételes (regime / rotation; IS CAGR, IS MaxDD > -80%) ===")
    print(hc.table(pick(df, ["regime", "rotation"]).head(12).to_dict("records"), cols))
    pcols = cols[:5] + ("px_IS_CAGR", "px_IS_MaxDD", "px_dotcom 2000-02 ret", "OOS_CAGR", "OOS_MaxDD",
                        "Covid 2020 ret", "2022 bear ret")
    print("\n=== Top 12 robusztus (IS MaxDD > -80% előtörténettel is; px_ = SOXX/QQQ/XLK előtörténettel) ===")
    print(hc.table(pick(df, robust=True).head(12).to_dict("records"), pcols))
    print("\n=== Top 10 robusztus tiszta tőkeáttételes ===")
    print(hc.table(pick(df, ["regime", "rotation"], robust=True).head(10).to_dict("records"), pcols))
    print("\n=== A szigorú top 10 előtörténettel ===")
    print(hc.table(pick(df).head(10).to_dict("records"), pcols))
    print("\n=== Top 10 rotáció (IS CAGR, korlát nélkül) ===")
    print(hc.table(df[df["fam"] == "rotation"].sort_values("IS_CAGR", ascending=False).head(10).to_dict("records"),
                   cols))
    print("\n=== Top 10 a teljes időszak CAGR-je szerint (korlát nélkül, túlillesztett) ===")
    print(hc.table(df.sort_values("CAGR", ascending=False).head(10).to_dict("records"), cols))
    print("\n=== Felhasználói specifikáció szó szerint (SPY vs SMA200, napi, 3x) ===")
    lit = df[(df["fam"] == "regime") & (df["src"] == "SPY") & (df["rule"] == "sma") & (df["band"] == 0.0)
             & (df["freq"] == "D") & (df["volk"] == 0.0) & (df["L"] == 3.0) & df["off"].isin(["cash", "inv"])]
    print(hc.table(lit.to_dict("records"), cols))
    print("\n=== Közös ablak (2002-07-31-től) és saját valódi adattól, top 15 IS ===")
    print(pick(df).head(15)[["name", "common_CAGR", "common_Sharpe", "common_MaxDD", "own_CAGR", "own_MaxDD",
                             "hist_until", "trades_per_year", "time_on"]].to_string(index=False))

    sel = {}
    sel["IS-selected, szigorú szabály (alap előtörténet)"] = pick(df).iloc[0]
    sel["IS-selected, szigorú, tiszta tőkeáttételes"] = pick(df, ["regime", "rotation"]).iloc[0]
    sel["IS-selected, robusztus (előtörténettel is > -80%)"] = pick(df, robust=True).iloc[0]
    sel["IS-selected, robusztus, tiszta tőkeáttételes"] = pick(df, ["regime", "rotation"], robust=True).iloc[0]
    sel["IS-selected, csak SPY-alapú (UPRO-szerű, előtörténettől független)"] = pick(
        df[(df["fam"] == "regime") & (df["und"] == "SPY")]).iloc[0]
    spy_names = set(df[(df["fam"] == "regime") & (df["und"] == "SPY")]["name"])
    sel["IS-selected hibrid SPY-alappal"] = pick(df[(df["fam"] == "hybrid") & df["base"].isin(spy_names)]).iloc[0]
    sel["korlát nélküli max teljes CAGR (túlillesztett)"] = df.sort_values("CAGR", ascending=False).iloc[0]
    print("\n=== Kiválasztott konfigurációk ===")
    for lab, r in sel.items():
        print(f"\n[{lab}] {r['name']}")
        for k in ("CAGR", "Sharpe", "MaxDD", "IS_CAGR", "IS_MaxDD", "OOS_CAGR", "OOS_Sharpe", "OOS_MaxDD",
                  "OOS_CAGR_2012_2025", "common_CAGR", "common_Sharpe", "common_MaxDD", "own_CAGR", "own_MaxDD",
                  "dotcom 2000-02 ret", "dotcom 2000-02 dd",
                  "GFC 2007-09 ret", "GFC 2007-09 dd", "Covid 2020 ret", "Covid 2020 dd", "2022 bear ret",
                  "2022 bear dd", "min_wealth", "trades_per_year", "switches_per_year", "time_on", "final_x",
                  "px_CAGR", "px_MaxDD", "px_IS_CAGR", "px_IS_MaxDD", "px_dotcom 2000-02 ret"):
            v = r.get(k)
            if isinstance(v, float) and not math.isnan(v):
                print(f"  {k:22s} {v:+.4f}")
        print(f"  hist_until             {r.get('hist_until')}")
        if r["fam"] != "hybrid":
            print("  szomszédok (egy paraméter eltér):")
            for c, nb in neighbours(df, r):
                print(f"    {c:6s} -> {nb['name']:58s} IS {nb['IS_CAGR']:+.3f} / {nb['IS_MaxDD']:+.3f}  "
                      f"teljes {nb['CAGR']:+.3f} / {nb['MaxDD']:+.3f}  OOS {nb['OOS_CAGR']:+.3f}")

    # ---- 5. a kiválasztottak más előtörténettel (érzékenység; nem része a rácsnak)
    print("\n=== Érzékenység az előtörténetre (a kiválasztottak újrafuttatva) ===")
    alts = {"alap (SPY-helyettesítés)": D,
            "SOXX: félvezető-kosár": D_semis,
            "SOXX: félv., QQQ/XLK: tech": D_px}
    sens = []
    for lab, r in sel.items():
        for alab, AD in alts.items():
            eq, info = run_cfg(AD, pbn[r["name"]], le, pbn)
            x = hc.report(f"{r['name'][:48]} | {alab[:24]}", eq, START)
            sens.append(x)
    print(hc.table(sens, ("CAGR", "Sharpe", "MaxDD", "IS_CAGR", "IS_MaxDD", "OOS_CAGR", "OOS_MaxDD",
                          "dotcom 2000-02 ret", "GFC 2007-09 ret")))

    # éves hozamok a kiválasztottakra
    yr = {}
    for i, (lab, r) in enumerate(sel.items()):
        if any(r["name"] == q["name"] for q in list(sel.values())[:i]):
            continue
        e = curves[r["name"]]
        ye = e.resample("YE").last()
        yr[f"#{i + 1} {r['name'][:20]}"] = ye.pct_change().fillna(ye.iloc[0] - 1)
    e = le.loc[START:] / le.loc[START:].iloc[0]
    ye = e.resample("YE").last()
    yr["lendulet"] = ye.pct_change().fillna(ye.iloc[0] - 1)
    print("\n=== Éves hozamok (%) ===")
    print((pd.DataFrame(yr) * 100).round(1).to_string())
    print(f"\nkész: {time.time() - t_start:.0f} mp, {ntot} konfiguráció a rácsban")


if __name__ == "__main__":
    main()
