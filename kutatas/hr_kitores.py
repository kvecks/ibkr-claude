"""C család: kinetikus "micro-trend" / forgalmi kitörés az időpont-helyes S&P 500 részvényein.

Jel az i. nap zárásán (csak az akkori indextagok, likvid papírok: ár >= 5 USD és 20 napos dollárforgalom a szerver
küszöbe felett):
  - kitörés: záró_i > az előző N nap legmagasabb (osztalékkal korrigált) napi csúcsa, N in {10, 20, 55};
  - forgalmi ugrás: dollárforgalom_i / az előző 50 nap átlagos dollárforgalma >= v, v in {1.5, 2, 3}
    (a napi dollárforgalom a panel.npz 'dv' tömbje: split-korrigált záró × forgalom);
  - opcionálisan: 12-1 hónapos momentum a likvid tagok felső 20%-ában (mom) és/vagy SPY > SMA200 (reg; regx: rossz
    rezsimben az összes pozíciót is zárja).
Rangsor az aznapi jelöltek között: kitörés ereje (záró / N napos csúcs, 'str') vagy forgalmi arány ('vol').
Legfeljebb K pozíció, egyenlő súly (belépéskor a számla 1/K-ja, a szabad készpénzig), végrehajtás az (i+1). nap
záróárán. Kiszállás: csúszó ATR-stop (stop = max(előző stop, belépés óta legmagasabb záró - k*ATR), a zárón frissül,
másnaptól él, napon belül min(nyitó, stop) áron teljesül), N/2 napos mélypont-csatorna (záró < az előző N/2 nap
legkisebb napi mélypontja -> zárás holnap a záróáron), időstop (T kereskedési nap után holnap zár), indexből kiesés /
adatvesztés (zárás az utolsó áron). Költség oldalanként 6 bp minden forgalmazott összegre.
Paraméterválasztás csak 1997-2011-en (IS): a legnagyobb IS CAGR, ha az IS MaxDD jobb, mint -80%.

Használat:
  python kutatas/hr_kitores.py               # teljes rács (folytatja a CSV-t) -> kutatas/hr_eredmenyek/kitores.csv
  python kutatas/hr_kitores.py --fresh       # a korábbi CSV figyelmen kívül hagyásával
  python kutatas/hr_kitores.py --cfg N20_v2_K3_mom_t2_c1_ts0_str   # csak a megadott konfiguráció(k), részletes sor
"""
import argparse
import dataclasses
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hr_common as hc  # noqa: E402
import pit_adat  # noqa: E402

OUT_DIR = HERE / "hr_eredmenyek"
CSV = OUT_DIR / "kitores.csv"
MAXDD_LIMIT = -0.80
START = "1997-01-02"
MIN_PRICE = 5.0


# ---------------------------------------------------------------- konfiguráció
@dataclasses.dataclass(frozen=True)
class Spec:
    N: int = 20               # kitörési ablak (nap)
    v: float = 2.0            # forgalmi arány küszöbe (ma / előző 50 nap átlaga)
    K: int = 5                # max. pozíciószám
    filt: str = "none"        # none | mom | reg | momreg | regx | momregx
    trail: float = 2.0        # csúszó ATR-stop szorzója (0 = nincs)
    chan: bool = True         # N/2 napos mélypont-csatorna kiszállás
    tstop: int = 0            # időstop napban (0 = nincs)
    rank: str = "str"         # str (záró / N napos csúcs) | vol (forgalmi arány)
    cost: float = hc.STOCK_COST_BPS

    def name(self) -> str:
        s = f"N{self.N}_v{self.v:g}_K{self.K}_{self.filt}_t{self.trail:g}_c{int(self.chan)}_ts{self.tstop}_{self.rank}"
        if self.cost != hc.STOCK_COST_BPS:
            s += f"+cost{self.cost:g}"
        return s

    @staticmethod
    def parse(name: str) -> "Spec":
        base, *ext = name.split("+")
        n, v, k, f, t, c, ts, r = base.split("_")
        cost = hc.STOCK_COST_BPS
        for e in ext:
            if e.startswith("cost"):
                cost = float(e[4:])
        return Spec(int(n[1:]), float(v[1:]), int(k[1:]), f, float(t[1:]), c == "c1", int(ts[2:]), r, cost)


# ---------------------------------------------------------------- előszámítás (egyszer)
class Feat:
    """A jelekhez szükséges tömbök (dátum × papír), egyszer számolva."""

    def __init__(self, P):
        self.P = P
        z = np.load(pit_adat.data_dir(hc.DATA) / "panel.npz", allow_pickle=False)
        dv = z["dv"]                                   # napi dollárforgalom (nem átlag)
        dvf = pd.DataFrame(dv)
        avg50 = dvf.shift(1).rolling(50, min_periods=40).mean().to_numpy()
        with np.errstate(divide="ignore", invalid="ignore"):
            self.VR = np.where(avg50 > 0, dv / avg50, np.nan)
        del dv, dvf, avg50
        H = pd.DataFrame(P.H)
        L = pd.DataFrame(P.L)
        self.HN = {n: H.shift(1).rolling(n, min_periods=n - 1).max().to_numpy() for n in (10, 20, 55)}
        self.LN = {m: L.shift(1).rolling(m, min_periods=m - 1).min().to_numpy() for m in (5, 10, 27)}
        base = P.member.copy()
        base[:, P.ci["SPY"]] = False
        with np.errstate(invalid="ignore"):
            base &= np.isfinite(P.C0) & (P.raw >= MIN_PRICE) & (P.DV20 >= P.dv_thr[:, None])
        self.base = base
        mom = np.where(base & np.isfinite(P.MOM), P.MOM, np.nan)
        self.momrank = pd.DataFrame(mom).rank(axis=1, pct=True).to_numpy()
        self.reg = P.regime.astype(bool)

    def signal(self, s: Spec):
        P = self.P
        with np.errstate(invalid="ignore"):
            hn = self.HN[s.N]
            sig = self.base & (P.C0 > hn) & (self.VR >= s.v)
            if "mom" in s.filt:
                sig &= self.momrank >= 0.8
            if "reg" in s.filt:
                sig &= self.reg[:, None]
            key = P.C0 / hn - 1 if s.rank == "str" else self.VR
        return sig, np.where(sig, key, -np.inf)


# ---------------------------------------------------------------- szimuláció
def simulate(F: Feat, s: Spec, start=START, end=""):
    P = F.P
    dates = P.dates
    t0 = int(dates.searchsorted(pd.Timestamp(start)))
    t1 = int(dates.searchsorted(pd.Timestamp(end))) if end else len(dates) - 1
    sig, key = F.signal(s)
    LN = F.LN[max(5, s.N // 2)] if s.chan else None
    regx = s.filt.endswith("regx")
    cost = s.cost / 1e4
    cash = 1.0
    pos = {}                     # j -> {sh, entry, t, stop, hi}
    pend_exit, pend_buy = set(), []
    eq = np.full(len(dates), np.nan)
    expo = np.full(len(dates), np.nan)
    traded = 0.0                 # forgalmazott összeg / aktuális vagyon, összegezve
    trades = []                  # (belépés, kilépés, hozam, napok, ok)

    def close(j, px, t, why):
        nonlocal cash, traded
        p = pos.pop(j)
        v = p["sh"] * px
        cash += v * (1 - cost)
        traded += v / max(eq_prev, 1e-12)
        trades.append((p["t"], t, px / p["entry"] - 1, t - p["t"], why))

    eq_prev = 1.0
    pend_why = {}
    for t in range(t0, t1 + 1):
        # 1) napon belüli stopok (a belépés napja után)
        if s.trail > 0:
            for j in [j for j, p in pos.items() if t > p["t"]]:
                lo = P.L[t, j]
                if np.isfinite(lo) and lo <= pos[j]["stop"]:
                    op = P.O[t, j]
                    st = pos[j]["stop"]
                    close(j, min(op, st) if np.isfinite(op) else st, t, "stop")
                    pend_exit.discard(j)
        # 2) tegnapi döntések: előbb zárás (utolsó ismert áron), aztán vétel a mai záróáron
        for j in pend_exit:
            if j in pos:
                close(j, P.last[t, j], t, pend_why.get(j, "exit"))
        pend_exit = set()
        for j, target in pend_buy:
            px = P.C0[t, j]
            if not np.isfinite(px) or px <= 0 or j in pos:
                continue
            val = min(target, cash / (1 + cost))
            if val <= 1e-9:
                continue
            cash -= val * (1 + cost)
            traded += val / max(eq_prev, 1e-12)
            a = P.ATR[t, j]
            a = a if np.isfinite(a) else 0.02 * px
            pos[j] = {"sh": val / px, "entry": px, "t": t, "hi": px,
                      "stop": px - s.trail * a if s.trail > 0 else -np.inf}
        pend_buy = []
        # 3) értékelés
        hv = sum(p["sh"] * P.last[t, j] for j, p in pos.items())
        e = cash + hv
        eq[t] = e
        expo[t] = hv / e if e > 0 else 0.0
        eq_prev = e
        if t >= t1:
            break
        # 4) döntések a mai záró alapján (végrehajtás holnap)
        pend_why = {}
        reg_ok = bool(F.reg[t])
        for j, p in pos.items():
            c = P.Cf[t, j]
            why = None
            if not P.member[t, j] or not np.isfinite(c):
                why = "univerzum"
            elif regx and not reg_ok:
                why = "rezsim"
            elif s.tstop and t - p["t"] >= s.tstop:
                why = "ido"
            elif LN is not None and t > p["t"] and np.isfinite(LN[t, j]) and c < LN[t, j]:
                why = "csatorna"
            if why:
                pend_exit.add(j)
                pend_why[j] = why
            if s.trail > 0 and np.isfinite(c):
                p["hi"] = max(p["hi"], c)
                a = P.ATR[t, j]
                if np.isfinite(a):
                    p["stop"] = max(p["stop"], p["hi"] - s.trail * a)
        free = s.K - (len(pos) - len(pend_exit))
        if free > 0 and not (regx and not reg_ok):
            cand = np.flatnonzero(sig[t])
            if len(cand):
                cand = cand[np.argsort(-key[t, cand], kind="stable")]
                tgt = e / s.K
                for j in cand:
                    if free <= 0:
                        break
                    j = int(j)
                    if j in pos:
                        continue
                    pend_buy.append((j, tgt))
                    free -= 1
    sl = slice(t0, t1 + 1)
    return {"equity": pd.Series(eq[sl], index=dates[sl]), "expo": pd.Series(expo[sl], index=dates[sl]),
            "trades": trades, "traded": traded}


def stats(F, s: Spec, res) -> dict:
    eqs = res["equity"]
    row = hc.report(s.name(), eqs, START)
    row.update(dataclasses.asdict(s))
    yrs = len(eqs) / 252.0
    tr = res["trades"]
    rets = np.array([x[2] for x in tr]) if tr else np.array([np.nan])
    row["trades"] = len(tr)
    row["trades_per_year"] = len(tr) / yrs
    row["win_rate"] = float(np.mean(rets > 0)) if tr else np.nan
    row["avg_trade"] = float(np.nanmean(rets))
    row["avg_hold_days"] = float(np.mean([x[3] for x in tr])) if tr else np.nan
    row["turnover_x_per_year"] = res["traded"] / yrs
    row["avg_expo"] = float(res["expo"].mean())
    for why in ("stop", "csatorna", "ido", "rezsim", "univerzum"):
        row[f"exit_{why}"] = sum(1 for x in tr if x[4] == why)
    return row


# ---------------------------------------------------------------- rács
def grid1():
    """1. szakasz: belépési paraméterek × szűrők, rögzített kiszállással (2 ATR csúszó stop + N/2 csatorna)."""
    for N in (10, 20, 55):
        for v in (1.5, 2.0, 3.0):
            for K in (2, 3, 5, 10):
                for f in ("none", "mom", "reg", "momreg"):
                    yield Spec(N, v, K, f, 2.0, True, 0, "str")


def grid2(df: pd.DataFrame, top=6):
    """2. szakasz: az IS-ben legjobb (MaxDD-feltételt teljesítő) belépésekre a kiszállási változatok."""
    ok = df[(df.IS_MaxDD > MAXDD_LIMIT) & (df.trail == 2.0) & df.chan & (df.tstop == 0) & (df["rank"] == "str")]
    best = ok.sort_values("IS_CAGR", ascending=False).head(top)
    for _, r in best.iterrows():
        b = Spec(int(r.N), float(r.v), int(r.K), r.filt)
        for k in (0.0, 1.5, 2.0, 3.0):
            for ch in (True, False):
                for ts in (0, 10, 20, 40):
                    if k == 0 and not ch and ts == 0:
                        continue
                    yield dataclasses.replace(b, trail=k, chan=ch, tstop=ts)
        yield dataclasses.replace(b, rank="vol")
        yield dataclasses.replace(b, filt=b.filt.replace("reg", "") + "regx" if "reg" in b.filt
                                  else (b.filt if b.filt != "none" else "") + "regx")


def grid3(df: pd.DataFrame):
    """3. szakasz: robusztusság a nyertes körül (szomszédos paraméterek, költség)."""
    w = pick_is(df)
    s = Spec.parse(w["name"])
    out = []
    for N in (10, 20, 55):
        out.append(dataclasses.replace(s, N=N))
    for v in (1.5, 2.0, 3.0):
        out.append(dataclasses.replace(s, v=v))
    for K in (2, 3, 5, 10):
        out.append(dataclasses.replace(s, K=K))
    for c in (15.0, 30.0):
        out.append(dataclasses.replace(s, cost=c))
    u = df.sort_values("CAGR", ascending=False).iloc[0]
    out.append(dataclasses.replace(Spec.parse(u["name"]), cost=15.0))
    return out


def pick_is(df):
    ok = df[(df.IS_MaxDD > MAXDD_LIMIT) & (df.cost == hc.STOCK_COST_BPS)]
    return ok.sort_values("IS_CAGR", ascending=False).iloc[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--cfg", nargs="*")
    a = ap.parse_args()
    OUT_DIR.mkdir(exist_ok=True)
    t = time.time()
    P = hc.panel()
    F = Feat(P)
    print(f"panel + jellemzők: {time.time() - t:.0f} mp", file=sys.stderr)
    if a.cfg:
        rows = []
        for n in a.cfg:
            s = Spec.parse(n)
            rows.append(stats(F, s, simulate(F, s)))
        print(hc.table(rows))
        print(pd.DataFrame(rows).set_index("name")[["trades_per_year", "win_rate", "avg_hold_days",
                                                     "turnover_x_per_year", "avg_expo", "min_wealth",
                                                     "dotcom 2000-02 dd", "GFC 2007-09 dd"]].to_string())
        return
    df = pd.read_csv(CSV) if CSV.exists() and not a.fresh else pd.DataFrame()
    done = set(df["name"]) if len(df) else set()

    def run(specs):
        nonlocal df
        new = []
        for s in specs:
            if s.name() in done:
                continue
            tt = time.time()
            new.append(stats(F, s, simulate(F, s)))
            done.add(s.name())
            print(f"{s.name()}: CAGR {new[-1]['CAGR']:+.1%} IS {new[-1]['IS_CAGR']:+.1%} "
                  f"ISDD {new[-1]['IS_MaxDD']:+.0%} ({time.time() - tt:.1f} mp)", file=sys.stderr, flush=True)
            if len(new) % 10 == 0:
                pd.concat([df, pd.DataFrame(new)], ignore_index=True).to_csv(CSV, index=False)
        if new:
            df = pd.concat([df, pd.DataFrame(new)], ignore_index=True)
            df.to_csv(CSV, index=False)

    run(list(grid1()))
    run(list(grid2(df)))
    run(grid3(df))
    w = pick_is(df)
    u = df[df.cost == hc.STOCK_COST_BPS].sort_values("CAGR", ascending=False).iloc[0]
    print(f"\nkipróbált konfigurációk: {len(df)}")
    print("IS-választott (IS MaxDD > -80%):", w["name"])
    print("korlátozás nélküli max. CAGR (túlillesztett):", u["name"])
    show = pd.concat([df.sort_values("IS_CAGR", ascending=False).head(15),
                      df[df.name.isin([w["name"], u["name"]])]]).drop_duplicates("name")
    print(hc.table(show.to_dict("records")))


if __name__ == "__main__":
    main()
