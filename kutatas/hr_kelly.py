"""B család: agresszív Kelly-méretezés + koncentráció + szoros csúszó stop az időpont-helyes S&P 500 részvényein.

A pit_backtest.Sim napi ciklusára épül (jel az i. nap zárásán, végrehajtás az (i+1). nap záróárán, napon belüli stop
min(nyitó, stop) áron, csak az akkori indextagok közül), és ezt adja hozzá:
  - csúszó ATR-stop: stop = max(előző stop, belépés óta legmagasabb záró - k*ATR); a zárón frissül, másnaptól él;
  - gyorsabb jel: 6-1 hónapos (m6) vagy 3 hónapos (m3) momentum a 12-1 (m12) helyett;
  - rezsim: nincs (none) / félméret (half, a mostani) / teljes kiszállás készpénzbe (cash), ha SPY < SMA200;
  - méretezés: egyenlő súly (ew) vagy k×Kelly a szerver monte_carlo-jából (k025 / k050 / k100);
  - forgalom, kötésszám, költségteher mérése; stop utáni újravétel csak akkor, ha a papír ismét a rangsor elején van.
Paraméterválasztás csak 1997-2011-en (IS): a legnagyobb IS CAGR, ha az IS MaxDD jobb, mint -80%.

Használat:
  python kutatas/hr_kelly.py                    # teljes rács + robusztusság -> kutatas/hr_eredmenyek/kelly_koncentralt.csv
  python kutatas/hr_kelly.py --fresh            # ugyanaz, a korábbi CSV figyelmen kívül hagyásával
  python kutatas/hr_kelly.py --cfg top1_ew_t2_m6_cash top2_ew_p45_m12_half+sec0   # csak a megadott konfigurációk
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
import hr_common as hc  # noqa: E402
import pit_backtest as pb  # noqa: E402

srv = pb.srv
OUT_DIR = HERE / "hr_eredmenyek"
CSV = OUT_DIR / "kelly_koncentralt.csv"
MAXDD_LIMIT = -0.80
MC_CACHE = {}       # Monte Carlo-gyorsítótár stop-beállításonként (a jel és a Kelly-hányad nem befolyásolja)


# ---------------------------------------------------------------- konfiguráció
@dataclasses.dataclass(frozen=True)
class Spec:
    top_n: int = 3
    sizing: str = "ew"        # ew | k025 | k050 | k100
    stop: str = "p45"         # p45 (fix 45% a belépéstől) | t<k> (csúszó k×ATR, pl. t2, t1.5)
    sig: str = "m12"          # m12 (12-1) | m6 (6-1) | m3 (3 hónapos)
    reg: str = "half"         # none | half | cash
    sector: bool = True       # szektorlimit (max. 2 / szektor)
    pool: str = "3N"          # vételi jelöltek: 3N (mint a szerver) | lim (csak a tartási határon belül)
    cooldown: int = 0         # stop után ennyi napig nem veszi vissza (0 = mint a szerver)
    rot: int = 7              # havi forduló: a hónap első N napján top-N-en kívül zár
    corr: bool = True         # korrelációs limit (0.90)
    cost: float = hc.STOCK_COST_BPS
    rf: bool = False          # a készpénz kamatozik (3 hónapos T-bill); alapból nem, mint a pit_backtest.Sim
    seed: int = 0             # Monte Carlo-mag eltolása (a Kelly zajérzékenységének méréséhez)

    def name(self) -> str:
        s = f"top{self.top_n}_{self.sizing}_{self.stop}_{self.sig}_{self.reg}"
        if not self.sector:
            s += "+sec0"
        if self.pool != "3N":
            s += "+lim"
        if self.cooldown:
            s += f"+cd{self.cooldown}"
        if self.rot != 7:
            s += f"+rot{self.rot}"
        if not self.corr:
            s += "+corr0"
        if self.cost != hc.STOCK_COST_BPS:
            s += f"+cost{self.cost:g}"
        if self.rf:
            s += "+rf"
        if self.seed:
            s += f"+s{self.seed}"
        return s

    @staticmethod
    def parse(name: str) -> "Spec":
        base, *ext = name.split("+")
        top, sz, st, sig, reg = base.split("_")
        kw = dict(top_n=int(top[3:]), sizing=sz, stop=st, sig=sig, reg=reg)
        for e in ext:
            if e == "sec0":
                kw["sector"] = False
            elif e == "lim":
                kw["pool"] = "lim"
            elif e.startswith("cd"):
                kw["cooldown"] = int(e[2:])
            elif e.startswith("rot"):
                kw["rot"] = int(e[3:])
            elif e == "corr0":
                kw["corr"] = False
            elif e.startswith("cost"):
                kw["cost"] = float(e[4:])
            elif e == "rf":
                kw["rf"] = True
            elif e.startswith("s") and e[1:].isdigit():
                kw["seed"] = int(e[1:])
            else:
                raise ValueError(e)
        return Spec(**kw)


KELLY = {"k025": 0.25, "k050": 0.5, "k100": 1.0}


def make_cfg(s: Spec):
    """A 'lendulet' profilból indul, és a vizsgált mezőket felülírja."""
    c = srv.profile_cfg("lendulet")
    c.signal = "mom"
    c.top_n = c.max_positions = c.max_new_per_day = s.top_n
    c.max_position_pct = 1.0 / s.top_n
    c.max_total_exposure_pct = 1.0
    c.risk_per_trade_pct = 1.0                 # ne kössön
    c.max_per_sector = 2
    c.rotation_days = s.rot
    c.cost_bps_side = s.cost
    if s.sizing == "ew":
        c.kelly_cap, c.kelly_fraction = False, 1.0
    else:
        c.kelly_cap, c.kelly_fraction = True, KELLY[s.sizing]
    if s.stop.startswith("p"):
        c.stop_mode, c.stop_pct = "pct", int(s.stop[1:]) / 100.0
    else:
        c.stop_mode, c.atr_stop_mult = "atr", float(s.stop[1:])
    c.regime_filter = s.reg != "none"
    c.regime_half = s.reg == "half"
    return c


_SIG = {}


def signals(P) -> dict:
    """Jel-mátrixok (dátum x papír); mindegyik csak a t. napi zárásig ismert adatot használja."""
    if not _SIG:
        df = pd.DataFrame(P.Cf)
        _SIG["m12"] = P.MOM                                            # 12-1: C[t-21] / C[t-252] - 1
        _SIG["m6"] = (df.shift(21) / df.shift(126) - 1).to_numpy()     # 6-1
        _SIG["m3"] = (df / df.shift(63) - 1).to_numpy()                # 3 hónapos (a legutóbbi hónappal együtt)
    return _SIG


# ---------------------------------------------------------------- szimuláció
class TrailSim(pb.Sim):
    """A pit_backtest.Sim napi ciklusa csúszó ATR-stoppal, saját jellel, stop utáni szünettel és forgalommérővel."""

    def __init__(self, P, c, o, score, trail_k=None, cooldown=0, rf=False, seed=0):
        super().__init__(P, c, o)
        self.score = score
        self.trail_k = trail_k
        self.cooldown = int(cooldown)
        self.seed = int(seed)
        self.rf = hc.rf_daily(P.dates) if rf else None
        key = (c.stop_mode, c.stop_pct, c.atr_stop_mult, c.cost_bps_side, o.mc_sims, self.seed)
        self.mc_cache = MC_CACHE.setdefault(key, {})

    def mc(self, j, t):
        """Monte Carlo (exp_net, kelly_full) a t. napi zárásig ismert adatból. Napra pontos kulcs (mint a napi
        rutin): így az eredmény független a futtatási sorrendtől. (A pit_backtest.Sim 5 napos vödröt használ, ott a
        vödörben elsőként kérő nap adata számít - a konfigurációk közös gyorsítótárával ez sorrendfüggő lenne.)"""
        key = (j, t)
        if key not in self.mc_cache:
            P = self.P
            cl = P.Cf[max(0, t - 300):t + 1, j]
            cl = cl[np.isfinite(cl)]
            sd = f"{j}|{t}" if not self.seed else f"{j}|{t}|{self.seed}"
            try:
                r = srv.monte_carlo(cl, P.ATR[t, j], sims=self.o.mc_sims, seed=zlib.crc32(sd.encode()),
                                    cost_rt=2 * self.c.cost_bps_side / 1e4)
                self.mc_cache[key] = (r["exp_net"], r["kelly_full"])
            except ValueError:
                self.mc_cache[key] = (-1.0, 0.0)
        return self.mc_cache[key]

    def run(self):
        P, c, o = self.P, self.c, self.o
        srv.apply_profile(c.risk_profile)            # a monte_carlo a globális CFG-t olvassa
        for f in dataclasses.fields(c):
            setattr(srv.CFG, f.name, getattr(c, f.name))
        dates = P.dates
        t0 = int(dates.searchsorted(pd.Timestamp(o.start)))
        t1 = int(dates.searchsorted(pd.Timestamp(o.end))) if o.end else len(dates) - 1
        cost = c.cost_bps_side / 1e4
        k = self.trail_k
        cash = o.equity
        lots = []                                     # {j, sh, entry, stop, t, hc}
        half = set()
        pend_exit, pend_buy = set(), []
        nd = len(dates)
        eq_curve = np.full(nd, np.nan)
        expo_curve = np.full(nd, np.nan)
        tv = np.zeros(nd)                             # forgalom (kereskedett névérték) naponta
        fee = np.zeros(nd)
        trades = []                                   # (dátum, papír, fajta, hozam, tartás, P/L USD, tőke a belépéskor)
        blocked_until = {}
        eq = o.equity
        for t in range(t0, t1 + 1):
            if self.rf is not None and t > t0:
                cash *= 1 + self.rf[t]
            # 1) napon belüli stopok (a belépés napja után), résnél a nyitóáron
            keep = []
            for L_ in lots:
                j = L_["j"]
                lo = P.L[t, j]
                if t > L_["t"] and np.isfinite(lo) and lo <= L_["stop"]:
                    op = P.O[t, j]
                    px = min(op, L_["stop"]) if np.isfinite(op) else L_["stop"]
                    v = L_["sh"] * px
                    cash += v * (1 - cost)
                    tv[t] += v
                    fee[t] += v * cost
                    trades.append((dates[t], P.cols[j], "STOP", px / L_["entry"] - 1, t - L_["t"],
                                   v * (1 - cost) - L_["v0"], L_["eq0"]))
                    if self.cooldown:
                        blocked_until[j] = t + self.cooldown
                else:
                    keep.append(L_)
            lots = keep
            # 2) az előző napi döntések végrehajtása a mai záróáron: előbb zárás, aztán vétel
            if pend_exit:
                keep = []
                for L_ in lots:
                    if L_["j"] in pend_exit:
                        px = P.last[t, L_["j"]]
                        v = L_["sh"] * px
                        cash += v * (1 - cost)
                        tv[t] += v
                        fee[t] += v * cost
                        trades.append((dates[t], P.cols[L_["j"]], "EXIT", px / L_["entry"] - 1, t - L_["t"],
                                       v * (1 - cost) - L_["v0"], L_["eq0"]))
                    else:
                        keep.append(L_)
                lots = keep
                half -= pend_exit
                pend_exit = set()
            for j, value, is_half, kind in pend_buy:
                px = P.C0[t, j]
                if not np.isfinite(px) or px <= 0:
                    continue
                value = min(value, cash / (1 + cost))
                if value <= 1.0:
                    continue
                cash -= value * (1 + cost)
                tv[t] += value
                fee[t] += value * cost
                lots.append({"j": j, "sh": value / px, "entry": px, "stop": self.stop_for(px, P.ATR[t - 1, j]),
                             "t": t, "hc": px, "v0": value * (1 + cost), "eq0": eq})
                if kind == "half":
                    half.add(j)
                elif kind == "topup":
                    half.discard(j)
                trades.append((dates[t], P.cols[j], kind.upper(), 0.0, 0))
            pend_buy = []
            # 3) értékelés a mai záróáron
            held_val = {}
            for L_ in lots:
                held_val[L_["j"]] = held_val.get(L_["j"], 0.0) + L_["sh"] * P.last[t, L_["j"]]
            eq = cash + sum(held_val.values())
            eq_curve[t] = eq
            expo_curve[t] = sum(held_val.values()) / eq if eq > 0 else 0
            # 3b) csúszó stop: a mai zárón frissül, holnaptól él (csak felfelé mozog)
            if k:
                for L_ in lots:
                    j = L_["j"]
                    cl = P.Cf[t, j]
                    if np.isfinite(cl) and cl > L_["hc"]:
                        L_["hc"] = cl
                    a = P.ATR[t, j]
                    if np.isfinite(a):
                        L_["stop"] = max(L_["stop"], L_["hc"] - k * a)
            if t >= t1:
                break
            # 4) döntés a mai záróár alapján, végrehajtás holnap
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
            for j in list(held_val):
                why = None
                if c.regime_filter and not c.regime_half and not reg_ok:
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
            blocked = (c.regime_filter and not c.regime_half and not reg_ok) or (not self.gate_ok(t))
            names = set(held_val)
            half_now = bool(c.regime_filter and c.regime_half and not reg_ok)
            exposure = sum(held_val.values())
            avail = cash
            if not blocked:
                slots = min(c.max_positions - len(names), c.max_new_per_day)
                chosen = []
                pool = 3 * c.top_n if o.entry_pool == "3N" else lim
                for j in order[:pool]:
                    if len(chosen) >= max(slots, 0):
                        break
                    j = int(j)
                    if j in names or blocked_until.get(j, -1) > t:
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
                    fr = pb.size_frac(c, eq, px, stop, kelly, exposure, avail, half_now, o.order_cap)
                    if fr * eq < 1.0:
                        continue
                    exposure += fr * eq
                    avail -= fr * eq
                    chosen.append(j)
                    pend_buy.append((j, fr * eq, half_now, "half" if half_now else "buy"))
            # félméret-mód: jó rezsimben feltöltés teljes méretre
            if c.regime_filter and c.regime_half and reg_ok and half and self.gate_ok(t):
                for j in sorted(half):
                    if j in pend_exit or j not in held_val:
                        continue
                    px = P.Cf[t, j]
                    stop = self.stop_for(px, P.ATR[t, j])
                    fr = pb.size_frac(c, eq, px, stop, 1.0, exposure - held_val[j], float("inf"), False,
                                      o.order_cap)
                    add = fr * eq - held_val[j]
                    if add <= 0:
                        half.discard(j)
                        continue
                    add = min(add, max(0.0, avail - 2.0))
                    if add <= 1.0:
                        continue
                    exposure += add
                    avail -= add
                    pend_buy.append((j, add, False, "topup"))
        sl = slice(t0, t1 + 1)
        return {"equity": pd.Series(eq_curve[sl], index=dates[sl]), "expo": pd.Series(expo_curve[sl], index=dates[sl]),
                "tv": tv[sl], "fee": fee[sl], "trades": trades}


def run_spec(P, s: Spec, start="1997-01-02"):
    c = make_cfg(s)
    o = pb.Opts(start=start, sector_limit=s.sector, corr_limit=s.corr, entry_pool=s.pool)
    k = float(s.stop[1:]) if s.stop.startswith("t") else None
    return TrailSim(P, c, o, signals(P)[s.sig], trail_k=k, cooldown=s.cooldown, rf=s.rf, seed=s.seed).run()


def evaluate(P, s: Spec) -> dict:
    t = time.time()
    res = run_spec(P, s)
    eq = res["equity"]
    row = hc.report(s.name(), eq)
    row.update({k: v for k, v in dataclasses.asdict(s).items()})
    e = eq.to_numpy()
    yrs = (len(e) - 1) / 252.0
    tr = res["trades"]
    closed = [x for x in tr if x[2] in ("STOP", "EXIT")]
    row["CAGR_05"] = hc._m(eq.loc["2005-01-01":] / eq.loc["2005-01-01":].iloc[0])["CAGR"]
    row["entries_yr"] = sum(1 for x in tr if x[2] in ("BUY", "HALF")) / yrs
    row["stops_yr"] = sum(1 for x in tr if x[2] == "STOP") / yrs
    row["exits_yr"] = sum(1 for x in tr if x[2] == "EXIT") / yrs
    row["topups_yr"] = sum(1 for x in tr if x[2] == "TOPUP") / yrs
    row["turnover_yr"] = float(np.nansum(res["tv"] / e) / yrs)          # kereskedett névérték / tőke, évente
    row["cost_drag_yr"] = float(np.nansum(res["fee"] / e) / yrs)        # költség / tőke, évente
    row["avg_hold_days"] = float(np.mean([x[4] for x in closed])) if closed else float("nan")
    row["win_rate"] = float(np.mean([x[3] > 0 for x in closed])) if closed else float("nan")
    row["avg_expo"] = float(res["expo"].mean())
    row["secs"] = time.time() - t
    return row


# ---------------------------------------------------------------- rács, kiválasztás, robusztusság
def grid():
    return [Spec(n, sz, st, sig, reg) for n in (1, 2, 3) for sz in ("ew", "k025", "k050", "k100")
            for st in ("p45", "t1", "t2", "t3") for sig in ("m12", "m6", "m3") for reg in ("none", "half", "cash")]


def variants(s: Spec):
    """Szomszédos / érzékenységi változatok a kiválasztott konfiguráció körül (a rácson kívül)."""
    out = []
    if s.stop.startswith("t"):
        k = float(s.stop[1:])
        for kk in (k - 0.5, k + 0.5, k + 1.0, k + 2.0):
            if kk > 0:
                out.append(dataclasses.replace(s, stop=f"t{kk:g}"))
        out.append(dataclasses.replace(s, cooldown=21))
        out.append(dataclasses.replace(s, cooldown=5))
        out.append(dataclasses.replace(s, stop="p45"))
    else:
        for p in ("p25", "p35", "p50"):
            out.append(dataclasses.replace(s, stop=p))
        out.append(dataclasses.replace(s, stop="t4"))
    out += [dataclasses.replace(s, sector=not s.sector), dataclasses.replace(s, pool="lim"),
            dataclasses.replace(s, rot=0), dataclasses.replace(s, corr=False),
            dataclasses.replace(s, cost=12.0), dataclasses.replace(s, cost=25.0), dataclasses.replace(s, rf=True)]
    for n in (1, 2, 3, 4, 5):
        if n != s.top_n:
            out.append(dataclasses.replace(s, top_n=n))
    if s.sizing != "ew":                       # a Kelly a Monte Carlo zajától is függ
        out += [dataclasses.replace(s, seed=i) for i in (1, 2, 3, 4)]
    return [v for v in out if v != s]


def select(df: pd.DataFrame):
    ok = df[df["IS_MaxDD"] > MAXDD_LIMIT]
    is_best = ok.sort_values("IS_CAGR", ascending=False).iloc[0] if len(ok) else None
    unc = df.sort_values("CAGR", ascending=False).iloc[0]
    return is_best, unc


def neighbours(df: pd.DataFrame, s: Spec) -> pd.DataFrame:
    """A rácson belüli szomszédok: egyetlen dimenzióban térnek el a kiválasztottól."""
    dims = ("top_n", "sizing", "stop", "sig", "reg")
    g = df[(df["sector"] == s.sector) & (df["pool"] == s.pool) & (df["cooldown"] == s.cooldown)
           & (df["rot"] == s.rot) & (df["corr"] == s.corr) & (df["cost"] == s.cost)]
    m = sum((g[d].astype(str) != str(getattr(s, d))).astype(int) for d in dims)
    return g[m <= 1]


COLS = ("CAGR", "Sharpe", "MaxDD", "IS_CAGR", "IS_MaxDD", "OOS_CAGR", "OOS_Sharpe", "OOS_MaxDD", "CAGR_05",
        "dotcom 2000-02 ret", "GFC 2007-09 ret", "Covid 2020 ret", "2022 bear ret", "min_wealth")


def show(df: pd.DataFrame, title: str, n=None):
    print(f"\n=== {title}")
    d = df if n is None else df.head(n)
    print(hc.table(d.to_dict("records"), cols=COLS))
    print(d.set_index("name")[["entries_yr", "stops_yr", "turnover_yr", "cost_drag_yr", "avg_hold_days",
                               "avg_expo"]].round(3).to_string())


def _dd_info(eq: pd.Series) -> str:
    dd = eq / eq.cummax() - 1
    tr = dd.idxmin()
    pk = eq.loc[:tr].idxmax()
    rec = eq.loc[tr:][eq.loc[tr:] >= eq.loc[pk]]
    return (f"{dd.min():+.1%}: csúcs {pk.date()}, mélypont {tr.date()}, "
            f"visszatérés {rec.index[0].date() if len(rec) else 'még nem'}")


def diag(P, s: Spec):
    """Éves hozamok, a visszaesések dátumai és a nyereség koncentrációja (mennyit adott a legjobb néhány ügylet)."""
    res = run_spec(P, s)
    eq = res["equity"]
    print(f"\n##### {s.name()}")
    yr = eq.resample("YE").last()
    yr = pd.concat([eq.iloc[:1], yr]).pct_change().dropna()
    print("éves hozamok: " + "  ".join(f"{d.year}:{v:+.0%}" for d, v in yr.items()))
    print(f"vesztes évek: {(yr < 0).sum()} / {len(yr)}")
    print("max. visszaesés teljes: " + _dd_info(eq))
    for lab, (a, b) in (("IS", hc.IS_PERIOD), ("OOS", hc.OOS_PERIOD)):
        print(f"max. visszaesés {lab}: " + _dd_info(eq.loc[a:b]))
    cl = pd.DataFrame([x for x in res["trades"] if x[2] in ("STOP", "EXIT")],
                      columns=["date", "sym", "kind", "ret", "hold", "pnl", "eq0"])
    cl["contrib"] = np.log1p(cl["pnl"] / cl["eq0"])
    yrs = (len(eq) - 1) / 252.0
    tot = float(np.log(eq.iloc[-1] / eq.iloc[0]))
    print(f"lezárt ügyletek: {len(cl)}, nyerő arány {(cl['pnl'] > 0).mean():.0%}, "
          f"átlagos tartás {cl['hold'].mean():.0f} nap; log-hozam összesen {tot:.2f}, ügyletekből {cl['contrib'].sum():.2f}")
    srt = cl.sort_values("contrib", ascending=False)
    for k in (1, 5, 10, 20):
        x = tot - srt["contrib"].head(k).sum()
        print(f"  CAGR a legjobb {k} ügylet nélkül: {np.exp(x / yrs) - 1:+.1%}")
    by = cl.groupby("sym")["contrib"].sum().sort_values(ascending=False)
    print("legtöbbet hozó papírok (log-hozzájárulás): " + ", ".join(f"{k} {v:+.2f}" for k, v in by.head(10).items()))
    print("legrosszabb ügyletek: " + ", ".join(f"{r.sym} {r.date.date()} {r.ret:+.0%}" for r in
                                                  cl.sort_values("contrib").head(5).itertuples()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cfg", nargs="*", help="csak ezek a konfigurációk")
    ap.add_argument("--diag", action="store_true", help="a --cfg konfigurációk részletes diagnosztikája")
    ap.add_argument("--fresh", action="store_true", help="a korábbi CSV figyelmen kívül hagyása")
    a = ap.parse_args()
    t_all = time.time()
    P = hc.panel()
    print(f"panel betöltve ({time.time() - t_all:.0f} mp)", flush=True)
    if a.cfg:
        rows = [evaluate(P, Spec.parse(n)) for n in a.cfg]
        df = pd.DataFrame(rows)
        show(df, "megadott konfigurációk")
        print(hc.table([hc.report("lendulet (pit_backtest.Sim)", hc.lendulet_curve(P))], cols=COLS))
        if a.diag:
            for n in a.cfg:
                diag(P, Spec.parse(n))
        return
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    done = {}
    if CSV.exists() and not a.fresh:
        old = pd.read_csv(CSV)
        done = {r["name"]: r for r in old.to_dict("records")}
    rows = []

    def add(s: Spec, tag: str):
        nm = s.name()
        if nm in done:
            r = dict(done[nm])
        else:
            r = evaluate(P, s)
        r["set"] = tag if "set" not in r or pd.isna(r.get("set")) else r["set"]
        rows.append(r)
        done[nm] = r
        if len(rows) % 20 == 0:
            pd.DataFrame(rows).to_csv(CSV, index=False)
            print(f"  {len(rows)} konfiguráció kész ({time.time() - t_all:.0f} mp)", flush=True)
        return r

    # összehasonlítási alap: a 'lendulet' profil eredeti szimulátorral és ezzel a motorral
    base = hc.report("lendulet (pit_backtest.Sim)", hc.lendulet_curve(P))
    G = grid()
    for s in G:
        add(s, "grid")
    df = pd.DataFrame(rows)
    df.to_csv(CSV, index=False)
    is_best, unc = select(df)
    seen = set(df["name"])
    for pick in [x for x in (is_best, unc) if x is not None]:
        for v in variants(Spec.parse(pick["name"])):
            if v.name() not in seen:
                add(v, "robust")
                seen.add(v.name())
    df = pd.DataFrame(rows)
    df.to_csv(CSV, index=False)
    n_grid = int((df["set"] == "grid").sum())
    n_rob = int((df["set"] == "robust").sum())
    print(f"\nkonfigurációk: rács {n_grid}, robusztusság {n_rob}, összesen {len(df)} "
          f"({time.time() - t_all:.0f} mp)")

    print("\n=== összehasonlítás")
    print(hc.table([base], cols=COLS))
    g = df[df["set"] == "grid"]
    show(g.sort_values("IS_CAGR", ascending=False), "rács: legjobb 15 IS CAGR szerint (korlát nélkül)", 15)
    ok = g[g["IS_MaxDD"] > MAXDD_LIMIT].sort_values("IS_CAGR", ascending=False)
    show(ok, f"rács: legjobb 15 IS CAGR szerint, IS MaxDD > {MAXDD_LIMIT:.0%}", 15)
    show(g.sort_values("CAGR", ascending=False), "rács: legjobb 10 teljes CAGR szerint (túlillesztett)", 10)
    # dimenziónkénti átlag / medián a rácson
    for d in ("top_n", "sizing", "stop", "sig", "reg"):
        print(f"\n--- {d} szerint (medián):")
        print(g.groupby(d)[["CAGR", "IS_CAGR", "OOS_CAGR", "MaxDD", "IS_MaxDD", "Sharpe", "turnover_yr",
                            "cost_drag_yr", "entries_yr"]].median().round(3).to_string())
    is_best, unc = select(g)
    for lab, pick in (("IS-kiválasztott", is_best), ("korlát nélküli max. CAGR", unc)):
        if pick is None:
            print(f"\n{lab}: nincs ilyen")
            continue
        s = Spec.parse(pick["name"])
        show(neighbours(g, s).sort_values("IS_CAGR", ascending=False), f"{lab}: {s.name()} - rácsszomszédok")
        vv = [v.name() for v in variants(s)]
        show(df[df["name"].isin(vv + [s.name()])].sort_values("IS_CAGR", ascending=False),
             f"{lab}: {s.name()} - érzékenység")
    summ = {lab: (None if p is None else {k: (v if not isinstance(v, (np.floating, np.integer)) else v.item())
                                         for k, v in p.items()})
            for lab, p in (("is_best", is_best), ("unconstrained", unc))}
    print("\nJSON " + json.dumps(summ, default=str))


if __name__ == "__main__":
    main()
