"""Hosszú távú backtest a v5.1 szerver napi rutinjának szabályaival, választható univerzummal.

Univerzumok:
  pit      - időpont-helyes S&P 500: minden napon csak az akkori indextagok közül választ (a kiesett papírokkal együtt,
             amennyire az ingyenes adat engedi - lásd pit_adat.py);
  current  - a MAI S&P 500 tagok, visszavetítve a múltba (ezt adná a dinamikus univerzum a backtestben: túlélési torzítás);
  static49 - a szerver 49 papíros fix listája (szintén a mai nyertesek).

A szimuláció napi lépésű, és a napi rutint követi: a jel az i. nap záróárán születik, a végrehajtás az (i+1). nap
záróárán; zárás a stratégia szabályai szerint (rangsor-puffer top-2N, havi forduló a hónap első 7 napján top-N,
abszolút momentum, SMA200, védekező rezsim), vészstop / ATR-stop napon belül (rés esetén a nyitóáron), méretezés a
profil limitjeivel, szektor- és korrelációs limit, félméret-mód feltöltéssel, ETF-mag (SPY) a 'mag' profilban,
Monte Carlo-szűrő és Kelly (konzervatív/agresszív), backtest-kapu havonta az akkor elérhető 5 év adatából.
Költség: oldalanként cost_bps_side (6 bp). Tört darabszám (a minimumjutalékot nem modellezi). Kis számla mód
(Opts.small, lásd kisszamla.py): egész darab a tényleges árfolyamon, IBKR Pro fix díj + 3 bp csúszás, a
megfizethetetlen jelölt kihagyása.

Használat:  python kutatas/pit_backtest.py [adatmappa]
"""
import dataclasses
import importlib.util
import math
import os
import sys
import tempfile
import time
import warnings
import zlib
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pit_adat  # noqa: E402

os.environ.setdefault("IBKR_OUT_DIR", str(Path(tempfile.gettempdir()) / "ibkr_research"))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# A kutatási motor a v5.3-as szerver archív másolatából dolgozik (kutatas/archiv/ibkr_mcp_v53.py): abban megvan minden
# profil (a v6.0-ban kivettek is), a backtest-kapu, az ATR-stop és a Monte Carlo / Kelly. A megmaradt profilok (mag,
# momentum, lendulet) szabályai és limitjei a v6.0 szerverével azonosak - ezt a check_live_profiles() ellenőrzi.
srv = _load("srv_v53", HERE / "archiv" / "ibkr_mcp_v53.py")
_live = None


def live_server():
    """A mai szerver (ibkr_mcp_v5.py) - csak az összevetéshez töltődik be."""
    global _live
    if _live is None:
        _live = _load("srv_live", HERE.parent / "ibkr_mcp_v5.py")
    return _live


def check_live_profiles() -> None:
    """A szimulált profilok limitjei egyezzenek a mai szerverével (különben a kutatás mást mérne, mint ami fut)."""
    lv = live_server()
    for name in lv.PROFILE_NAMES:
        # a 'kronos' profil a lendulet szabályai + Kronos (a Kronos-részt az Opts.kronos adja, lásd kronos_pit.py)
        a, b = srv.profile_cfg("lendulet" if name == "kronos" else name), lv.profile_cfg(name)
        for k in lv.RISK_PROFILES[name]:
            if k == "use_kronos":
                continue
            if getattr(a, k) != getattr(b, k):
                raise AssertionError(f"{name}.{k}: kutatás {getattr(a, k)!r} != szerver {getattr(b, k)!r}")

BEARS = {  # S&P 500 csúcs -> mélypont (záróárak)
    "2000-02 dotcom": ("2000-03-24", "2002-10-09"),
    "2007-09 pénzügyi válság": ("2007-10-09", "2009-03-09"),
    "2009 momentum-összeomlás (fellendülés)": ("2009-03-09", "2009-09-30"),
    "2011 nyár": ("2011-04-29", "2011-10-03"),
    "2018 Q4": ("2018-09-20", "2018-12-24"),
    "2020 Covid": ("2020-02-19", "2020-03-23"),
    "2022 kamatemelés": ("2022-01-03", "2022-10-12"),
}


def _ffill(a: np.ndarray, limit=None) -> np.ndarray:
    return pd.DataFrame(a).ffill(limit=limit).to_numpy()


class Panel:
    def __init__(self, d=None, arrays=None):
        """d: a PIT-adat mappája; arrays: (tömbök, meta) közvetlenül (pl. szintetikus adat a konzisztencia-teszthez)."""
        P, meta = arrays if arrays is not None else pit_adat.load(d)
        self.dates = pd.DatetimeIndex(P["dates"])
        self.cols = list(P["cols"])
        self.ci = {c: k for k, c in enumerate(self.cols)}
        self.sec = [meta["sectors"].get(c, "Ismeretlen") for c in self.cols]
        self.current = set(meta["current"])
        C0 = P["C"]
        self.C0 = C0
        self.Cf = _ffill(C0, 3)
        self.last = _ffill(C0)
        self.O, self.H, self.L = P["O"], P["H"], P["L"]
        self.raw = _ffill(P["raw"], 3)
        self.member = P["member"]
        df = pd.DataFrame(self.Cf)
        lr = np.log(df).diff()
        self.LR = lr.to_numpy()
        self.MOM = (df.shift(21) / df.shift(252) - 1).to_numpy()
        vol = (lr.rolling(252).std() * math.sqrt(252)).to_numpy()
        with np.errstate(divide="ignore", invalid="ignore"):
            self.RAM = np.where(vol > 0, self.MOM / vol, np.nan)
        self.MOM12 = (df / df.shift(252) - 1).to_numpy()
        self.SMA200 = df.rolling(200).mean().to_numpy()
        self.DV = P["dv"]                                      # napi dollárforgalom (a Kronos volumen-bemenetéhez)
        self.DV20 = pd.DataFrame(P["dv"]).rolling(20, min_periods=15).mean().to_numpy()
        pc = np.vstack([self.Cf[:1], self.Cf[:-1]])
        tr = np.fmax.reduce([self.H - self.L, np.abs(self.H - pc), np.abs(self.L - pc)])
        self.ATR = pd.DataFrame(tr).ewm(alpha=1 / 14, adjust=False, ignore_na=True).mean().to_numpy()
        j = self.ci["SPY"]
        spy = df[j]
        self.spy = self.last[:, j]
        self.regime = (spy > spy.rolling(200).mean()).to_numpy()
        # dollárforgalom-küszöb: ma 20 M USD (a szerver beállítása); régebben ugyanannyi a tagok mediánjához mérve
        with warnings.catch_warnings():               # a legelső napokon még nincs 20 napos forgalmi átlag
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.array([np.nanmedian(self.DV20[t, self.member[t]]) if self.member[t].any() else np.nan
                            for t in range(len(self.dates))])
        self.dv_thr = np.minimum(20e6, 0.0695 * pd.Series(med).ffill().bfill().to_numpy())

    def universe_mask(self, kind: str) -> np.ndarray:
        if kind == "pit":
            return self.member
        if kind == "current":
            names = self.current
        elif kind == "static49":
            names = set(srv.FALLBACK_UNIVERSE)
        else:
            raise ValueError(kind)
        m = np.zeros_like(self.member)
        for c in names:
            if c in self.ci and c != "SPY":
                m[:, self.ci[c]] = True
        return m


@dataclasses.dataclass
class Opts:
    universe: str = "pit"
    start: str = "1997-01-02"
    end: str = ""
    equity: float = 100_000.0
    order_cap: float = float("inf")       # a szerver IBKR_MAX_ORDER_VALUE_USD-je (alap 10 000 USD) - itt kikapcsolva
    hold_mult: int = 2                     # rangsor-puffer: top-hold_mult*N-ig tartja (a forduló napjain top-N)
    mc_sims: int = 1000
    sector_limit: bool = True
    corr_limit: bool = True
    kronos: Optional[dict] = None          # Kronos-szűrő (v6.2): {"dates": [...], "fc": [{szimb: {"exp_ret": ...}}]}; a 12-1
                                           # momentum első 30 vehető jelöltjéből az előrejelzés szerinti alsó 30% nem
                                           # vehető (a szerver kronos_filter-e); lásd kronos_ertekeles.py
    off: Optional[np.ndarray] = None       # válságvédelem (2. lépcső): off[t] igaz = KINT a t. nap zárója alapján
                                           # (minden tartott papír zárása, vétel és feltöltés tilos; lásd valsagvedelem.py)
    off_core_hold: bool = False            # KINT alatt a mag-profil ETF-magját sem igazítja vissza (mint az élő szerver)
    small: bool = False                    # kis számla: egész darab a tényleges (nem korrigált) árfolyamon, IBKR Pro fix díj
                                           # (0,005 USD/db, min. 1 USD, max. a kötés 1%-a) + slip_bps csúszás oldalanként a
                                           # 6 bp helyett; a megfizethetetlen jelölt (1 db drágább a célértéknél) már a
                                           # döntésnél kimarad, és a következő jön (mint a szerver size_position-je)
    slip_bps: float = 3.0
    small_whole: bool = True               # kis számla: egész darab (False: tört darab, de IBKR-díjjal - a díjhatás
                                           # és a kerekítés hatásának szétválasztásához)
    record: Optional[frozenset] = None     # konzisztencia-teszt: ezeken a napokon (index) rögzíti a döntés előtti állapotot és a
                                           # döntést (Sim.snaps[t]: tőke, készpénz, pozíciók, félméretesek, zárás, vétel)
    score: Optional[np.ndarray] = None     # saját rangsor-pontszám [nap, papír] a nyers 12-1 momentum helyett (nagyobb =
                                           # előbb); a vétel és a rangsor-alapú zárás is ezt használja (lásd ejszakai.py)
    cols_mask: Optional[np.ndarray] = None  # részuniverzum: csak ezek a papírok (oszlopok) vehetők (robusztussági teszt)
    screen: Optional[np.ndarray] = None    # vételi szűrő [nap, papír] (nagyobb = rosszabb): a pontszám szerinti első
                                           # screen_pool jelöltből a screen_drop arányú legrosszabb nem vehető (repok.py)
    screen_drop: float = 0.30
    screen_pool: int = 30
    weights_raw: Optional[np.ndarray] = None  # súlyozás [nap, papír] (pozitív nyers súly, pl. 1/szórás): a vétel napján
                                           # a meglévő + új momentum-papírok halmazán w ~ nyers súly, papíronként
                                           # legfeljebb weight_cap; az új papír célértéke w × min(1, |halmaz|/top_n) ×
                                           # tőke (félméretnél a fele); a meglévő pozíciót nem méretezi át (repok.py)
    weight_cap: float = 0.5
    entry_pool: str = "lim"                # lim (v6.0, mint a napi rutin): csak a tartási határon belülről vesz (forduló napján
                                           # top-N, egyébként top-2N); 3N: a v5.3-ig használt top-3N vételi kör
                                           # határon belülről (top-N a forduló napjain, egyébként top-2N)


def ibkr_fee(n: int, px: float) -> float:
    """IBKR Pro fix díj: 0,005 USD/db, min. 1 USD, max. a kötés értékének 1%-a (mint a szerver commission_usd-je)."""
    if n <= 0:
        return 0.0
    return min(max(1.0, 0.005 * n), 0.01 * n * px)


def capped_weights(raw: np.ndarray, cap: float) -> np.ndarray:
    """Normalizált súlyok papíronkénti felső korláttal: a korlát fölötti részt a többiek között arányosan osztja szét
    (ha mindenki a korlátnál van, a maradék készpénz marad)."""
    w = np.asarray(raw, dtype=float) / float(np.sum(raw))
    for _ in range(len(w) + 1):
        over = w > cap + 1e-12
        if not over.any():
            break
        extra = float((w[over] - cap).sum())
        w[over] = cap
        free = ~over & (w < cap - 1e-12)
        if not free.any():
            break
        w[free] += extra * w[free] / w[free].sum()
    return w


def size_frac(c, eq, px, stop, kelly_full, exposure, avail, half, order_cap):
    """A szerver size_position-jének tört darabos megfelelője (a pozíció értéke a számla arányában)."""
    mpp = c.max_position_pct * (0.5 if half else 1.0)
    risk_ps = max(px - stop, 0.0)
    cands = [c.risk_per_trade_pct * px / risk_ps if risk_ps > 0 else 0.0, mpp,
             c.max_total_exposure_pct / max(1, c.top_n), max(0.0, c.max_total_exposure_pct - exposure / eq),
             max(0.0, avail) / eq, order_cap / eq]
    if c.kelly_cap:
        cands.append(c.kelly_fraction * kelly_full)
    return max(0.0, min(cands))


class Sim:
    def __init__(self, P: Panel, c, o: Opts):
        self.P, self.c, self.o = P, c, o
        self.U = P.universe_mask(o.universe)
        if o.cols_mask is not None:
            self.U = self.U & np.asarray(o.cols_mask, dtype=bool)[None, :]
        self.score = o.score if o.score is not None else (P.MOM if c.signal == "mom" else P.RAM)
        self.gate_cache = {}
        self.mc_cache = {}
        self.snaps = {}

    # ---------- segédfüggvények
    def weight_targets(self, t, js, eq, half):
        """Célértékek (USD) a js halmazra a nyers súlyokból (Opts.weights_raw), papíronként legfeljebb weight_cap
        súllyal; None, ha valamelyik súly hiányzik (akkor a szokásos egyenlő méretezés marad)."""
        o, c = self.o, self.c
        js = list(dict.fromkeys(int(j) for j in js))
        if not js:
            return None
        raw = np.array([o.weights_raw[t, j] for j in js], dtype=float)
        if not (np.isfinite(raw).all() and (raw > 0).all()):
            return None
        w = capped_weights(raw, o.weight_cap)
        total = c.max_total_exposure_pct * min(1.0, len(js) / max(1, c.top_n)) * (0.5 if half else 1.0)
        return {j: float(w[k] * total * eq) for k, j in enumerate(js)}

    def stop_for(self, px, atr_v):
        return srv.default_stop(px, atr_v if (atr_v is not None and np.isfinite(atr_v)) else px * 0.02, self.c)

    def gate_ok(self, t):
        c = self.c
        if not c.require_gate:
            return True
        key = (self.P.dates[t].year, self.P.dates[t].month)
        if key not in self.gate_cache:
            P = self.P
            a = max(0, t - 1259)
            idx = P.dates[a:t + 1]
            data, secs = {}, {}
            for j in np.flatnonzero(self.U[t]):
                s = pd.Series(P.Cf[a:t + 1, j], index=idx).dropna()
                if len(s) > 300:
                    data[P.cols[j]] = pd.DataFrame({"close": s})
                    secs[P.cols[j]] = P.sec[j]
            data["SPY"] = pd.DataFrame({"close": pd.Series(P.spy[a:t + 1], index=idx)})
            g = srv.backtest_momentum(data, secs, cfg=c)
            self.gate_cache[key] = bool(g.get("ok") and g.get("passed"))
        return self.gate_cache[key]

    def mc(self, j, t):
        key = (j, t // 5)
        if key not in self.mc_cache:
            P = self.P
            cl = P.Cf[max(0, t - 300):t + 1, j]
            cl = cl[np.isfinite(cl)]
            try:
                r = srv.monte_carlo(cl, P.ATR[t, j], sims=self.o.mc_sims, seed=zlib.crc32(f"{j}|{t}".encode()),
                                    cost_rt=2 * self.c.cost_bps_side / 1e4)
                self.mc_cache[key] = (r["exp_net"], r["kelly_full"])
            except ValueError:
                self.mc_cache[key] = (-1.0, 0.0)
        return self.mc_cache[key]

    def kronos_map(self, t):
        """A t. napon érvényes (legutóbbi, legfeljebb 40 napos) havi Kronos-előrejelzés {szimbólum: előrejelzés}."""
        kd = self.o.kronos["dates"]
        k = int(np.searchsorted(kd, np.datetime64(self.P.dates[t]), side="right")) - 1
        if k < 0 or (self.P.dates[t] - pd.Timestamp(kd[k])).days > 40:
            return None
        return self.o.kronos["fc"][k]

    def max_corr(self, j, others, t):
        if not others:
            return None
        R = self.P.LR[max(0, t - 125):t + 1]
        x = R[:, j]
        best = None
        for o in others:
            if o == j or o < 0:
                continue
            y = R[:, o]
            ok = np.isfinite(x) & np.isfinite(y)
            if ok.sum() < 40:
                continue
            cc = np.corrcoef(x[ok], y[ok])[0, 1]
            if np.isfinite(cc) and (best is None or cc > best):
                best = cc
        return best

    # ---------- a szimuláció
    def run(self):
        P, c, o = self.P, self.c, self.o
        srv.apply_profile(c.risk_profile)            # a monte_carlo a globális CFG-t olvassa
        for f in dataclasses.fields(c):
            setattr(srv.CFG, f.name, getattr(c, f.name))
        dates = P.dates
        t0 = int(dates.searchsorted(pd.Timestamp(o.start)))
        t1 = int(dates.searchsorted(pd.Timestamp(o.end))) if o.end else len(dates) - 1
        cost = c.cost_bps_side / 1e4
        CORE = -1                                     # az ETF-mag (SPY) jelölése
        cash = o.equity
        lots = []                                     # {j, sh, entry, stop, t}
        half = set()                                  # fél méretben vett papírok (feltöltésre várnak)
        core_sh = 0.0
        pend_exit, pend_buy = set(), []
        eq_curve = np.full(len(dates), np.nan)
        expo_curve = np.full(len(dates), np.nan)
        npos_curve = np.full(len(dates), np.nan)
        trades = []
        fees = 0.0
        small, slip = o.small, o.slip_bps / 1e4
        st = {"commission": 0.0, "slippage": 0.0, "orders": 0, "min_fee_orders": 0, "unaffordable": 0,
              "unaffordable_names": [], "unaffordable_exec": 0, "topup_too_small": 0}
        jspy = P.ci["SPY"]
        core_n = 0                                    # kis számla: az ETF-mag tényleges darabszáma

        def act_px(tt, j, adj):
            """Az adott napi korrigált árnak megfelelő tényleges (tőzsdei) ár."""
            a, r = P.Cf[tt, j], P.raw[tt, j]
            return adj * r / a if (np.isfinite(a) and np.isfinite(r) and a > 0 and r > 0) else adj

        def fee_of(n, pa):
            f = ibkr_fee(n, pa)
            if f > 0:
                st["commission"] += f
                st["orders"] += 1
                if 0.005 * n < 1.0 and f >= 1.0 - 1e-12:
                    st["min_fee_orders"] += 1
            return f

        def sell_net(tt, j, sh, adj_px):
            """Eladás: (a számlára jutó összeg, költség)."""
            v = sh * adj_px
            if not small:
                return v * (1 - cost), v * cost
            pa = act_px(tt, j, adj_px)
            n = max(1, int(round(v / pa))) if pa > 0 else 1
            f = fee_of(n, pa) + v * slip
            st["slippage"] += v * slip
            return v - f, f

        for t in range(t0, t1 + 1):
            # 1) napon belüli stopok (a belépés napja után)
            keep = []
            for L_ in lots:
                j = L_["j"]
                lo = P.L[t, j]
                if t > L_["t"] and np.isfinite(lo) and lo <= L_["stop"]:
                    op = P.O[t, j]
                    px = min(op, L_["stop"]) if np.isfinite(op) else L_["stop"]
                    net, f = sell_net(t, j, L_["sh"], px)
                    cash += net
                    fees += f
                    trades.append((dates[t], P.cols[j], "STOP", px / L_["entry"] - 1))
                else:
                    keep.append(L_)
            lots = keep
            # 2) az előző napi döntések végrehajtása a mai záróáron: előbb zárás, aztán vétel
            if pend_exit:
                keep = []
                for L_ in lots:
                    if L_["j"] in pend_exit:
                        px = P.last[t, L_["j"]]
                        net, f = sell_net(t, L_["j"], L_["sh"], px)
                        cash += net
                        fees += f
                        trades.append((dates[t], P.cols[L_["j"]], "EXIT", px / L_["entry"] - 1))
                    else:
                        keep.append(L_)
                lots = keep
                half -= pend_exit
                pend_exit = set()
            for j, value, is_half, kind in pend_buy:
                if j == CORE:
                    px = P.spy[t]
                    if small:                         # egész darab SPY a tényleges áron
                        pa = act_px(t, jspy, px)
                        dn = int(value / pa)
                        dn = max(dn, -core_n)
                        if dn > 0:
                            dn = min(dn, int(max(0.0, cash - 1.0) / (pa * (1 + slip))))
                        if dn == 0:
                            continue
                        core_n += dn
                        core_sh += dn * pa / px
                        f = fee_of(abs(dn), pa) + abs(dn) * pa * slip
                        st["slippage"] += abs(dn) * pa * slip
                        cash -= dn * pa + f
                        fees += f
                        continue
                    dsh = value / px
                    if dsh < 0:
                        dsh = max(dsh, -core_sh)
                    core_sh += dsh
                    cash -= dsh * px + abs(dsh * px) * cost
                    fees += abs(dsh * px) * cost
                    continue
                px = P.C0[t, j]
                if not np.isfinite(px) or px <= 0:
                    continue
                if small:                             # value = célérték (USD); darabszám a mai (végrehajtási) áron
                    pa = act_px(t, j, px)
                    n = value / pa
                    if n * pa * (1 + slip) + ibkr_fee(n, pa) > cash:
                        n = max(0.0, cash - max(1.0, 0.005 * n)) / (pa * (1 + slip))
                    n = int(n + 1e-9) if o.small_whole else n
                    if n <= 0 or n * pa < 1.0:
                        if o.small_whole and pa > value and kind != "topup":
                            st["unaffordable_exec"] += 1  # a döntés óta úgy drágult, hogy 1 db sem fér a keretbe
                        continue
                    f = fee_of(n, pa) + n * pa * slip
                    st["slippage"] += n * pa * slip
                    cash -= n * pa + f
                    fees += f
                    sh = n * pa / px
                else:
                    value = min(value, cash / (1 + cost))
                    if value <= 1.0:
                        continue
                    sh = value / px
                    cash -= value * (1 + cost)
                    fees += value * cost
                lots.append({"j": j, "sh": sh, "entry": px, "stop": self.stop_for(px, P.ATR[t - 1, j]), "t": t})
                if kind == "half":
                    half.add(j)
                elif kind == "topup":
                    half.discard(j)
                trades.append((dates[t], P.cols[j], kind.upper(), 0.0))
            pend_buy = []
            # 3) értékelés a mai záróáron
            held_val = {}
            for L_ in lots:
                held_val[L_["j"]] = held_val.get(L_["j"], 0.0) + L_["sh"] * P.last[t, L_["j"]]
            core_val = core_sh * P.spy[t]
            eq = cash + sum(held_val.values()) + core_val
            eq_curve[t] = eq
            expo_curve[t] = (sum(held_val.values()) + core_val) / eq if eq > 0 else 0
            npos_curve[t] = len(held_val)
            if t >= t1:
                break
            # 4) döntés a mai záróár alapján (a holnapi rutin), végrehajtás holnap
            tn = t + 1
            rot_day = c.rotation_days > 0 and dates[tn].day <= c.rotation_days
            reg_ok = bool(P.regime[t])
            sc = self.score[t]
            valid = self.U[t] & np.isfinite(P.RAM[t]) & np.isfinite(sc)
            valid[P.ci["SPY"]] = False
            liquid = valid & (P.raw[t] >= c.min_price) & (P.DV20[t] >= P.dv_thr[t])
            elig = liquid.copy()
            if c.trend_filter:
                elig &= P.Cf[t] > P.SMA200[t]
            if c.abs_mom_filter:
                elig &= P.MOM12[t] > 0
            ej = np.flatnonzero(elig)
            order = ej[np.argsort(-sc[ej], kind="stable")]
            lim = c.top_n if rot_day else o.hold_mult * c.top_n
            top_set = set(order[:lim].tolist())
            kfc = self.kronos_map(t) if o.kronos else None
            off_now = o.off is not None and bool(o.off[t])
            # zárások (exit_suggestions)
            for j in list(held_val):
                why = None
                if off_now:
                    why = "piaci kiszállás"
                elif c.regime_filter and not c.regime_half and not reg_ok:
                    why = "rezsim"
                elif not valid[j]:
                    why = "kikerült az univerzumból / nincs adat"
                elif c.trend_filter and not (P.Cf[t, j] > P.SMA200[t, j]):
                    why = "SMA200"
                elif c.abs_mom_filter and not (P.MOM12[t, j] > 0):
                    why = "abszolút momentum"
                elif j not in top_set:
                    why = "rangsor"
                if why:
                    pend_exit.add(j)
            # ETF-mag: induláskor megvesszük, és ha 10 pontnál többel eltér a céltól, visszaigazítjuk
            if c.core_frac > 0 and not (off_now and o.off_core_hold):
                share = core_val / eq if eq > 0 else 0
                if core_sh == 0 or abs(share - c.core_frac) > 0.10:
                    pend_buy.append((CORE, c.core_frac * eq - core_val, False, "core"))
            # új vételek (run_daily_routine)
            blocked = (c.regime_filter and not c.regime_half and not reg_ok) or (not self.gate_ok(t)) or off_now
            names = set(held_val) | ({CORE} if c.core_frac > 0 else set())
            half_now = bool(c.regime_filter and c.regime_half and not reg_ok)
            exposure = sum(held_val.values()) + core_val
            avail = cash
            if not blocked:
                slots = min(c.max_positions - len(names), c.max_new_per_day)
                if c.core_frac > 0:
                    slots = min(slots, c.top_n - len(names - {CORE}))
                chosen = []
                pool = 3 * c.top_n if o.entry_pool == "3N" else lim
                cands = [int(j) for j in order[:pool]]
                if kfc is not None:                  # Kronos-szűrő: a 30 jelölt alsó 30%-a nem vehető
                    excl, _ = live_server().kronos_filter([P.cols[j] for j in order[:30]], kfc)
                    cands = [j for j in cands if P.cols[j] not in excl]
                if o.screen is not None:             # vételi szűrő: az első screen_pool jelölt legrosszabb része kimarad
                    top = [int(j) for j in order[:o.screen_pool]]
                    vals = np.array([o.screen[t, j] for j in top], dtype=float)
                    okv = np.isfinite(vals)
                    if okv.sum() >= max(2, len(top) // 2):
                        k = int(math.ceil(o.screen_drop * okv.sum() - 1e-9))
                        worst = np.argsort(-np.where(okv, vals, -np.inf), kind="stable")[:k]
                        excl_s = {top[i] for i in worst if okv[i]}
                        cands = [j for j in cands if j not in excl_s]
                for j in cands:
                    if len(chosen) >= max(slots, 0):
                        break
                    j = int(j)
                    if j in names:
                        continue
                    if o.sector_limit:
                        sec = P.sec[j]
                        if sum(1 for x in names | set(chosen) if x >= 0 and P.sec[x] == sec) >= c.max_per_sector:
                            continue
                    if o.corr_limit:
                        cc = self.max_corr(j, list(names) + chosen, t)
                        if cc is not None and cc >= c.corr_max:
                            continue
                    kelly = 1.0
                    if c.mc_filter or c.kelly_cap:
                        exp_net, kelly = self.mc(j, t)
                        if c.mc_filter and exp_net <= 0:
                            continue
                    px = P.Cf[t, j]
                    stop = self.stop_for(px, P.ATR[t, j])
                    fr = size_frac(c, eq, px, stop, kelly, exposure, avail, half_now, o.order_cap)
                    if fr * eq < 1.0:
                        continue
                    if small:                         # a megfizethetetlen jelölt (1 db > célérték) kimarad
                        pa = act_px(t, j, px)
                        if o.small_whole and pa > fr * eq:
                            st["unaffordable"] += 1
                            st["unaffordable_names"].append((str(dates[t].date()), P.cols[j], round(pa, 2),
                                                             round(fr * eq, 2)))
                            continue
                    target = fr * eq                  # a végrehajtás ebből számol darabot (egyszer kerekít, élő áron)
                    if small and o.small_whole:       # a keretben a kerekített érték (mint a szerver javaslata)
                        fr = int(fr * eq / pa) * pa / eq
                    exposure += fr * eq
                    avail -= fr * eq
                    chosen.append(j)
                    pend_buy.append((j, target, half_now, "half" if half_now else "buy"))
                if o.weights_raw is not None and chosen:
                    held_m = [x for x in names if x != CORE and x >= 0]
                    tg = self.weight_targets(t, held_m + chosen, eq, half_now)
                    if tg is not None:
                        new_t = {j: tg[j] for j in chosen}
                        old = sum(v for (jj, v, _, kd) in pend_buy if jj in new_t and kd in ("buy", "half"))
                        room = max(0.0, avail + old)          # a mai új vételek előtti szabad készpénz
                        tot = sum(new_t.values())
                        if tot > room and tot > 0:
                            new_t = {j: v * room / tot for j, v in new_t.items()}
                        avail = room - sum(new_t.values())
                        exposure += sum(new_t.values()) - old
                        pend_buy = [(jj, new_t[jj], h, kd) if (jj in new_t and kd in ("buy", "half")) else (jj, v, h, kd)
                                    for (jj, v, h, kd) in pend_buy]
            # félméret-mód: jó rezsimben feltöltés teljes méretre (topup_proposals)
            if c.regime_filter and c.regime_half and reg_ok and half and self.gate_ok(t) and not off_now:
                for j in sorted(half):
                    if j in pend_exit or j not in held_val:
                        continue
                    px = P.Cf[t, j]
                    stop = self.stop_for(px, P.ATR[t, j])
                    fr = size_frac(c, eq, px, stop, 1.0, exposure - held_val[j], None if False else float("inf"),
                                   False, o.order_cap)
                    if o.weights_raw is not None:
                        tg = self.weight_targets(t, [x for x in held_val if x != CORE and x >= 0], eq, False)
                        if tg is not None and j in tg:
                            fr = tg[j] / eq
                    add = fr * eq - held_val[j]
                    if add <= 0:
                        half.discard(j)
                        continue
                    add = min(add, max(0.0, avail - 2.0))
                    if add <= 1.0:
                        continue
                    if small and o.small_whole:
                        pa = act_px(t, j, px)
                        if int(add / pa) < 1:         # egy darab sem fér bele: nincs feltöltés
                            st["topup_too_small"] += 1
                            continue
                    exposure += add
                    avail -= add
                    pend_buy.append((j, add, False, "topup"))
            if o.record is not None and t in o.record:
                self.snaps[t] = {"eq": eq, "cash": cash, "lots": [dict(L_) for L_ in lots], "half": sorted(half),
                                 "core_sh": core_sh, "exits": sorted(pend_exit), "buys": list(pend_buy),
                                 "off": bool(off_now), "reg_ok": reg_ok, "rot_day": bool(rot_day),
                                 "blocked": bool(blocked), "lim": lim}
        sl = slice(t0, t1 + 1)
        eqs = pd.Series(eq_curve[sl], index=dates[sl])
        return {"equity": eqs, "expo": pd.Series(expo_curve[sl], index=dates[sl]),
                "npos": pd.Series(npos_curve[sl], index=dates[sl]), "trades": trades, "fees": fees, "stats": st,
                "snaps": self.snaps}


def metrics(eq: pd.Series) -> dict:
    r = eq.pct_change().dropna().to_numpy()
    pm = srv.perf_metrics(r)
    yrs = len(r) / 252
    out = {"CAGR": pm["cagr"], "vol": pm["vol"], "Sharpe": pm["sharpe"], "MaxDD": pm["maxdd"],
           "Calmar": pm["cagr"] / abs(pm["maxdd"]) if pm["maxdd"] < 0 else float("nan"),
           "x": float(eq.iloc[-1] / eq.iloc[0]), "years": yrs}
    return out


def window_ret(eq: pd.Series, a: str, b: str) -> float:
    s = eq.loc[a:b]
    return float(s.iloc[-1] / s.iloc[0] - 1) if len(s) > 1 else float("nan")


def window_dd(eq: pd.Series, a: str, b: str) -> float:
    s = eq.loc[a:b]
    return float((s / s.cummax() - 1).min()) if len(s) > 1 else float("nan")


def bench_curves(P: Panel, start: str, end: str = ""):
    idx = P.dates
    t0 = int(idx.searchsorted(pd.Timestamp(start)))
    t1 = int(idx.searchsorted(pd.Timestamp(end))) if end else len(idx) - 1
    spy = pd.Series(P.spy[t0:t1 + 1], index=idx[t0:t1 + 1])
    # egyenlő súlyú PIT S&P 500 (napi újrasúlyozás, az előző napi tagsággal)
    R = np.vstack([np.full((1, P.C0.shape[1]), np.nan), np.diff(P.last, axis=0) / P.last[:-1]])
    m = P.member.copy()
    m[:, P.ci["SPY"]] = False
    prev = np.vstack([m[:1], m[:-1]])
    Rm = np.where(prev & np.isfinite(R), R, np.nan)
    ew = np.nanmean(Rm[t0 + 1:t1 + 1], axis=1)
    ew = pd.Series(np.r_[1.0, np.cumprod(1 + np.nan_to_num(ew))], index=idx[t0:t1 + 1])
    return {"SPY": spy / spy.iloc[0], "EW S&P 500 (PIT)": ew}


def summarize(name: str, eq: pd.Series) -> dict:
    m = metrics(eq)
    row = {"változat": name, **{k: m[k] for k in ("CAGR", "vol", "Sharpe", "MaxDD", "Calmar", "x")}}
    for k, (a, b) in BEARS.items():
        row[k] = window_ret(eq, a, b)
    return row


def run_profile(P: Panel, profile: str, o: Opts, **over):
    c = srv.profile_cfg(profile)
    for k, v in over.items():
        setattr(c, k, v)
    t = time.time()
    res = Sim(P, c, o).run()
    res["secs"] = time.time() - t
    return res


def fmt_table(rows) -> str:
    df = pd.DataFrame(rows).set_index("változat")
    pct = [c for c in df.columns if c not in ("Sharpe", "Calmar", "x", "zárás/év")]
    out = df.copy()
    for c in df.columns:
        if c in pct:
            out[c] = df[c].map(lambda v: f"{v * 100:+.1f}%" if pd.notna(v) else "n/a")
        elif c == "x":
            out[c] = df[c].map(lambda v: f"{v:.1f}x")
        elif c == "zárás/év":
            out[c] = df[c].map(lambda v: f"{v:.0f}" if pd.notna(v) else "n/a")
        else:
            out[c] = df[c].map(lambda v: f"{v:.2f}")
    return out.to_string()


def churn(trades) -> Tuple[float, int]:
    """A zárások hány %-a történt a vétel utáni 4 naptári napon belül, és hány zárás volt összesen."""
    last, n, fast = {}, 0, 0
    for d, s, k, _ in trades:
        if k in ("BUY", "HALF"):
            last[s] = d
        elif k in ("EXIT", "STOP") and s in last:
            n += 1
            fast += (d - last[s]).days <= 4
    return fast / max(n, 1), n


if __name__ == "__main__":
    P = Panel(sys.argv[1] if len(sys.argv) > 1 else None)
    check_live_profiles()
    rows = []
    o = Opts()
    for k, s in bench_curves(P, o.start).items():
        rows.append(summarize(k, s))
    for prof in ("mag", "momentum", "lendulet"):
        for uni in ("pit", "current", "static49"):
            for pool in ("lim", "3N"):
                r = run_profile(P, prof, dataclasses.replace(o, universe=uni, entry_pool=pool))
                row = summarize(f"{prof} / {uni} / {'tartási határ' if pool == 'lim' else 'top-3N (v5.3)'}", r["equity"])
                row["gyors zárás"], n = churn(r["trades"])
                row["zárás/év"] = n / max(1e-9, (r["equity"].index[-1] - r["equity"].index[0]).days / 365.25)
                rows.append(row)
                print(f"{prof}/{uni}/{pool}: {r['secs']:.0f} mp", file=sys.stderr)
    print(fmt_table(rows))
