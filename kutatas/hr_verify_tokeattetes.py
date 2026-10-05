"""Független ellenőrzés: a 'tokeattetes' család IS-nyertese
HYB 70% [SOXX 3x | SPY ÉS SOXX SMA50>SMA200 | heti | risk-off TLT] + 30% lendulet, havi újrasúlyozás.

Saját, egyszerű napi ciklus (nem importálja a hr_tokeattetes kódját). Jel a t. zárón, kötés a (t+1). zárón,
hozam a (t+2). naptól. Költség 5 bp / oldal ETF-en, 6 bp a lendulet-lábon a havi újrasúlyozáskor.
Kiegészítő ellenőrzések: adathibák (legnagyobb napi mozgások), késleltetés-érzékenység, 2026 nélkül.

Használat: timeout 3000 python kutatas/hr_verify_tokeattetes.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import hr_common as hc  # noqa: E402

START = "1997-01-02"


def zaro(P, tk):
    """Osztalékkal korrigált záróár, csak valódi adat után előre kitöltve."""
    return pd.Series(P.C0[:, P.ci[tk]], index=P.dates).ffill()


def lev_sleeve(P, w_brake=None, lag=1, off="TLT", L=3.0, und="SOXX"):
    """A tőkeáttételes láb vagyongörbéje. lag: hány nappal a jel után kötünk (1 = helyes; 0 = jövőbelátó teszt)."""
    d = P.dates
    spy, sox, tlt = zaro(P, "SPY"), zaro(P, und), zaro(P, "TLT")
    rf = pd.Series(hc.rf_daily(d), index=d)
    # napi hozamok: L-szeres ETF-ek saját képlettel (nem a hc.leveraged-del, hogy ellenőrizzük azt is)
    def lev(s):
        r = s.pct_change()
        return (L * r + (1 - L) * rf - (L - 1) * hc.FIN_SPREAD / 252 - hc.FEE / 252).fillna(0.0).clip(lower=-0.999)
    r_spy3, r_sox3 = lev(spy), lev(sox)
    r_tlt = tlt.pct_change().fillna(0.0)
    n_sox = sox.notna().cumsum()
    sox_ok = n_sox >= 200
    s50s, s200s = spy.rolling(50).mean(), spy.rolling(200).mean()
    s50x, s200x = sox.rolling(50).mean(), sox.rolling(200).mean()
    trend_spy = s50s > s200s
    trend_sox = s50x > s200x
    # hét utolsó kereskedési napja
    wk = d.to_period("W")
    last_wd = pd.Series(np.r_[wk[1:] != wk[:-1], True], index=d)
    # vol-fék (opcionális)
    if w_brake:
        base = sox.where(sox_ok, spy)  # NB: egyszerűsítés, csak ha kell
        lr = np.log(sox).diff()
        v20 = lr.rolling(20).std()
        vr_sox = v20 / v20.rolling(756, min_periods=180).median()
        lr2 = np.log(spy).diff()
        v202 = lr2.rolling(20).std()
        vr_spy = v202 / v202.rolling(756, min_periods=180).median()
        vr = vr_sox.where(sox_ok, vr_spy)
    # célállapot naponta: 0 = cash, 1 = TLT, 2 = 3x SPY, 3 = 3x SOXX
    state_on = False
    tgt = np.zeros(len(d), int)
    for t in range(len(d)):
        if not np.isfinite(s200s.iloc[t]):
            state_on = False
        elif last_wd.iloc[t]:
            if sox_ok.iloc[t]:
                state_on = bool(trend_spy.iloc[t] and trend_sox.iloc[t])
            else:
                state_on = bool(trend_spy.iloc[t])
        on = state_on
        if w_brake and np.isfinite(vr.iloc[t]) and vr.iloc[t] > w_brake:
            on = False
        if on:
            tgt[t] = 3 if sox_ok.iloc[t] else 2
        else:
            tgt[t] = 1 if (off == "TLT" and tlt.notna().iloc[t]) else 0
    R = np.vstack([rf.to_numpy(), r_tlt.to_numpy(), r_spy3.to_numpy(), r_sox3.to_numpy()])
    t0 = int(d.searchsorted(pd.Timestamp(START)))
    eq = [1.0]
    pos = 0  # cash az indulásnál
    pending = []
    for t in range(t0 + 1, len(d)):
        # a t. nap hozama a (t-1). zárón tartott eszközön
        v = eq[-1] * (1 + R[pos, t])
        # kötés a t. zárón: a (t-lag). nap jele
        new = tgt[t - lag] if lag > 0 else tgt[t]
        if new != pos:
            legs = (pos != 0) + (new != 0)
            v *= 1 - legs * hc.COST_BPS / 1e4
            pos = new
        eq.append(v)
    if lag == 0:
        pass
    return pd.Series(eq, index=d[t0:]), tgt


def blend(a, b, w):
    idx = a.index.intersection(b.index)
    ra = a.reindex(idx).pct_change().fillna(0).to_numpy()
    rb = b.reindex(idx).pct_change().fillna(0).to_numpy()
    m = idx.month
    va, vb, out = w, 1 - w, []
    for i in range(len(idx)):
        if i:
            va *= 1 + ra[i]
            vb *= 1 + rb[i]
            if m[i] != m[i - 1]:      # hónap első kereskedési napja: vissza a célsúlyra
                tot = va + vb
                tr = abs(w * tot - va)
                tot -= tr * hc.COST_BPS / 1e4 + tr * hc.STOCK_COST_BPS / 1e4
                va, vb = w * tot, (1 - w) * tot
        out.append(va + vb)
    return pd.Series(out, index=idx)


def show(name, eq):
    r = hc.report(name, eq, START)
    ex26 = hc._m(eq.loc["2012-01-01":"2025-12-31"])["CAGR"]
    print(f"{name:55s} CAGR {r['CAGR']:+.4f} MaxDD {r['MaxDD']:+.4f} Sharpe {r['Sharpe']:.3f} "
          f"IS {r['IS_CAGR']:+.4f}/{r['IS_MaxDD']:+.4f} OOS {r['OOS_CAGR']:+.4f}/{r['OOS_MaxDD']:+.4f} "
          f"OOS12-25 {ex26:+.4f} covid {r['Covid 2020 ret']:+.3f} 2022 {r['2022 bear ret']:+.3f} "
          f"dot {r['dotcom 2000-02 ret']:+.3f} gfc {r['GFC 2007-09 ret']:+.3f}")
    return r


def main():
    P = hc.panel()
    # ---- adatminőség: legnagyobb napi mozgások
    for tk in ("SPY", "SOXX", "TLT"):
        s = zaro(P, tk)
        r = s.pct_change().dropna()
        print(tk, "első adat", s.first_valid_index().date(), "| legnagyobb napi mozgások:",
              {str(k.date()): round(v, 3) for k, v in r.abs().nlargest(5).items()})
        yr = s.resample("YE").last().pct_change()
        print("   éves hozam 2020-2026:", {k.year: round(v, 3) for k, v in yr.loc["2020":].items()})
    # nyers ár vs korrigált ár a SOXX 2024-es 3:1 splitjénél
    j = P.ci["SOXX"]
    w = (P.dates >= "2024-02-28") & (P.dates <= "2024-03-12")
    print("SOXX adj / raw 2024-03:", np.c_[P.C0[w, j], P.raw[w, j]].round(2).tolist())

    le = hc.lendulet_curve(P, START)
    show("lendulet", le)
    lev, tgt = lev_sleeve(P)
    show("lev sleeve SOXX3 both x50/200 W TLT", lev)
    hyb = blend(lev, le, 0.7)
    show("HYB 70/30 (ellenőrzés)", hyb)
    show("HYB 50/50 (ellenőrzés)", blend(lev, le, 0.5))
    levb, _ = lev_sleeve(P, w_brake=2.5)
    show("lev sleeve + vol-fék 2.5", levb)
    show("HYB 70/30 + vol-fék 2.5", blend(levb, le, 0.7))
    lev2, _ = lev_sleeve(P, lag=2)
    show("lev sleeve, +1 nap késés (lag 2)", lev2)
    show("HYB 70/30, +1 nap késés", blend(lev2, le, 0.7))
    lev0, _ = lev_sleeve(P, lag=0)
    show("lev sleeve JÖVŐBELÁTÓ (lag 0, csak teszt)", lev0)
    # költség-érzékenység: hyb 2026 nélkül
    show("HYB 70/30 2025 végéig", hyb.loc[:"2025-12-31"])
    # a legnagyobb hozzájáruló napok a hibridben
    r = hyb.pct_change().dropna()
    print("hibrid legnagyobb napi hozamai:", {str(k.date()): round(v, 3) for k, v in r.nlargest(8).items()})
    print("hibrid legrosszabb napi hozamai:", {str(k.date()): round(v, 3) for k, v in r.nsmallest(8).items()})
    ye = hyb.resample("YE").last()
    print("hibrid éves hozamok:", {k.year: round(v, 3) for k, v in ye.pct_change().fillna(ye.iloc[0] - 1).items()})
    yl = lev.resample("YE").last()
    print("tőkeáttételes láb éves hozamai:", {k.year: round(v, 3) for k, v in yl.pct_change().fillna(yl.iloc[0] - 1).items()})
    # váltások száma
    ser = pd.Series(tgt, index=P.dates).loc[START:]
    print("célváltások / év:", round((ser.diff().fillna(0) != 0).sum() / (len(ser) / 252), 2),
          "| időarány risk-on:", round(float((ser >= 2).mean()), 3))
    # top 10 éves hozzájárulás nélkül: 2026 kihagyva a CAGR-ből már fent


if __name__ == "__main__":
    main()
