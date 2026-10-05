# ARCHÍV MÁSOLAT (v5.3) - csak a kutatási szkriptekhez (kutatas/pit_backtest.py, hr_*.py): a v6.0-ban kivett profilok,
# a backtest-kapu, az ATR-stop és a Monte Carlo / Kelly ebben van meg. NE ezt indítsd szerverként: a szerver az ibkr_mcp_v5.py.
"""
IBKR Quant MCP szerver  -  v5.3  (egyesített, javított változat, kockázati és momentum-profilokkal, egyszerű parancsokkal)

A v2.0 kockázati/kvant magja + a v2.1 eszközei egy fájlban, az átnézés során talált hibák javításával.
Önállóan futó MCP szerver az Interactive Brokers (TWS / IB Gateway) mellé.

ALAPELVEK
  - Vétel csak két lépésben: prepare_order / prepare_proposal_order (ellenőrzés + egyszer használatos
    token)  ->  confirm_order(token, jelszó). A jelszót a FELHASZNÁLÓ gépeli be. Megerősítéskor a szerver
    élő adatokkal újra lefuttatja a teljes kockázati kaput.
  - A zárás (pozíció csökkentése) külön úton megy: a kill switch, a napi tradeszám és az elavult
    referenciaár nem akadályozza. A védő stopot a szerver törli vagy átméretezi, így nem nyílhat short.
  - Minden IB-hívás egyetlen munkaszálon, FIX clientId-vel fut, ezért a korábbi megbízások később is
    láthatók, törölhetők és módosíthatók.
  - A napi rutin a szerveren fut (adat -> rezsim -> rangsor -> backtest-kapu -> Monte Carlo/Kelly ->
    méretezés -> PDF). Nem vásárol, csak javaslatot ad.

FIGYELEM: nincs hozamgarancia. Először PAPER számlán futtasd, legalább néhány hétig.

VÁLTOZÁSOK a v2.0 / v2.1-hez képest (röviden)
  - Kapu: kötelező stop; kockázat/trade, összkitettség PIACI értéken + függő vételekkel, max pozíció, napi új
    pozíció, szektor- és korrelációs limit, spread, napi forgalom, gyorsjelentés, piaci órák, napi/heti
    veszteséglimit (IB napi P/L), csúcsról számolt drawdown -> automatikus kill switch.
  - Referenciaár: csak friss bid/ask/utolsó; soha nem a saját limitár és nem a tegnapi záró.
  - Megbízás-életciklus: fix clientId, reqAllOpenOrders, orderRef-alapú duplikáció-védelem, token-állapotgép,
    törlés a sorból időtúllépéskor, státusz-ellenőrzés; elutasított védő stopnál a vétel visszavonása.
  - Zárás: reduce-only kill switch, külön zárási út, a védő stop törlése/átméretezése (nincs véletlen short).
  - Állapot: New York-i kereskedési nap, fájlzár, sérült JSON félretétele óvatos móddal.
  - Adat/modell: csak lezárt napi gyertyák, Pacer alvás nélkül, 1 napos végrehajtási késleltetés a backtestben,
    paraméter-robusztusság, blokk-bootstrap Monte Carlo (a v2.1 kettős drift-hibája javítva), valódi ATR.
  - Napi rutin: a szerveren fut, a backtestelt stratégiából javasol; PDF ékezetes betűkkel, grafikonokkal.
  - v3.1: run_backtest eszköz (az elmúlt N hónap visszamérése: a jel és a szerver szabályai szerint),
    parancssorból is:  python ibkr_quant_server.py --backtest 1
  - v4.0: kockázati profilok (konzervativ / agressziv: ügyletenként a számla akár 50%-a), jelszavas váltással;
    opcióvásárlás (long call / put, max. veszteség = prémium) ötletekkel és zárással; kockázatos lehetőség-mutató
    (alulárazottság + potenciál pontszám, külön kockázati szint); valós minimumjutalék a méretezésben és a
    backtestben; zárási javaslatok a napi rutinban; profil szerinti backtest.
  - v4.1: egyszerű parancsok. Terminálból vagy dupla kattintással menü; rövid magyar parancsok:
    python ibkr_quant_server.py allapot | backtest [12 500 agressziv] | rutin | lehetosegek | opcio NVDA |
    profil [agressziv] | jovahagy | veszfek [ki] | segitseg.  Claude Desktopban: parancsok eszköz, a + menüben
    választható parancsok, jóváhagyás token nélkül, „Zárd az NVDA-t” opcióra is, egylépéses opció-előkészítés.
  - v5.0: stratégia-vizsgálat (2022-10 -> 2026-10, mintán belül és kívül tesztelve) alapján három új profil:
    'momentum' (5 papír, nyers 12-1 hónapos momentum, abszolút-momentum szűrő, 25%-os vészstop, SPY-rezsimszűrő,
    SMA200-szűrő, Monte Carlo-szűrő és backtest-kapu nélkül, egyenlő súly), 'mag' (ugyanez a számla felén, a másik
    fele egy kézzel vett S&P 500 UCITS ETF, pl. CSPX vagy VUAA) és 'lendulet' (3 papír). Új beállítások:
    IBKR_SIGNAL (ram|mom), IBKR_REGIME_FILTER, IBKR_TREND_FILTER, IBKR_ABS_MOM, IBKR_STOP_MODE (atr|pct),
    IBKR_STOP_PCT, IBKR_MC_FILTER, IBKR_CORE_SYMBOLS. A konzervativ és az agressziv profil viselkedése változatlan.
  - v5.1: hosszú távú teszt (1989-2026, a 2000-02-es, 2008-as, 2020-as és 2022-es medvepiaccal) alapján a három
    momentum-profilban: 45%-os vészstop a 25% helyett (a szorosabb stop a válságokban a mélyponton adott el);
    havi forduló (a hónap első 7 napján a rangsor első N helyéről kieső papírra is zárást javasol, utána a top-2N
    puffer számít); piaci szűrő félméretben: ha a SPY a 200 napos átlaga alatt van, az ÚJ pozíciók fél méretűek (nem
    tilt, a meglévőket nem zárja), és amikor a SPY ismét az átlaga fölé kerül, a napi rutin javasolja a fél méretben
    vett pozíciók feltöltését (state/half_positions.json). Új beállítások: IBKR_REGIME_HALF, IBKR_ROTATION_DAYS.
    A backtest legfeljebb 46 hónapra fut (eddig 24).
  - v5.2: dinamikus univerzum. A fix 49 papíros lista helyett az aktuális S&P 500 (Wikipédia, tartalékként annak
    GitHubon tárolt CSV-másolata), GICS-szektorokkal a szektorlimithez; naponta egyszer tölt le, a listát a
    state/universe_cache.json-ba menti dátumbélyeggel, és aznap abból dolgozik. Ha a letöltés nem sikerül, a legutóbbi
    (legfeljebb 30 napos) listát, ennek híján a régi 49 papíros FALLBACK_UNIVERSE-t használja; a napi rutin nem áll le.
    Az S&P 500-ból kikerült, de még tartott papírra zárást javasol. A backtest-jegyzetekben és a PDF-ben kifejezett
    figyelmeztetés: a backtest a mai komponenseken fut (túlélési torzítás). Új beállítás: IBKR_UNIVERSE_SOURCE.
  - v5.3: két kísérleti, nagy kockázatú profil, CSAK PAPER számlán (éles porton a kapu minden vételt tilt):
    'agressziv_alpha' (a számla fele 3x félvezető-ETF SOXL, ha a SPY és a SOXX SMA50-e is az SMA200 fölött van a hét
    utolsó záróárán, egyébként TLT; a másik fele 3 momentum-papír a 'lendulet' szabályaival) és 'tokeattetes_mag' (a
    számla 70%-a 3x S&P 500 ETF UPRO a SPY heti SMA50/200 jelével és napi volatilitás-fékkel, egyébként TLT; 30% 3 papír).
    A napi rutin javasolja az ETF-váltást és a visszaigazítást, a run_backtest a valódi ETF-árfolyamokkal számol.
    Kutatás: kutatas/HIGH_RISK.md (tőkeáttételes ETF-ek, koncentrált Kelly + szűk ATR-stop, volumen-kitörés).

Függőségek:
  pip install "mcp>=1.10" ib_async yfinance numpy pandas matplotlib reportlab tzdata lxml
  (lxml: a Wikipédia-táblázat olvasásához - nélküle a GitHub-másolatból tölt, az is a pandas-szal)
  (ib_insync is működik az ib_async helyett; a tzdata Windows alatt kell az amerikai időzónához,
   nélküle beépített tartalék-számítás működik)

Fontosabb környezeti változók (mind opcionális):
  IBKR_HOST, IBKR_PORT (7497 TWS paper, 7496 TWS éles, 4002 Gateway paper, 4001 Gateway éles),
  IBKR_CLIENT_ID (fix, alap: 7311), IBKR_ACCOUNT (több számla esetén kötelező),
  IBKR_ALLOW_LIVE=YES (éles engedélyezés), IBKR_CONFIRM_PHRASE (a megerősítő jelszó),
  IBKR_MARKET_DATA_TYPE (1 = élő, 3 = késleltetett), IBKR_DATA_SOURCE (auto|ib|yahoo),
  IBKR_OUT_DIR, IBKR_UNIVERSE=AAPL,MSFT,... (kézi univerzum), IBKR_UNIVERSE_SOURCE (sp500 = dinamikus S&P 500, alap |
  fix = a régi 49 papíros lista), IBKR_RISK_PROFILE (konzervativ|agressziv|momentum|mag|lendulet|agressziv_alpha|tokeattetes_mag - alapérték; menet közben a
  set_risk_profile eszközzel, jelszóval váltható), IBKR_PRICING (fixed|tiered - a jutalékszámításhoz)
  -  a kockázati limitek: lásd a Config osztályt és a RISK_PROFILES táblát.
  v5.0: IBKR_SIGNAL (ram = volatilitással korrigált 12-1 momentum, mom = nyers 12-1 momentum),
  IBKR_REGIME_FILTER / IBKR_TREND_FILTER (1 = be, 0 = ki), IBKR_ABS_MOM (1 = csak pozitív 12 havi hozamú papír),
  IBKR_STOP_MODE (atr | pct), IBKR_STOP_PCT (pl. 0.25), IBKR_MC_FILTER (1 = a negatív MC-várható értékűt kihagyja),
  IBKR_CORE_SYMBOLS (az ETF-mag szimbólumai, ezekre nem kér védő stopot). A profilok felülírják ezeket.
"""
import asyncio
import csv
import dataclasses
import datetime as dt
import functools
import html
import io
import json
import logging
import math
import os
import re
import sys
import threading
import time
import traceback
import unicodedata
import urllib.request
import uuid
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")                             # nincs GUI: háttérszálból is biztonságos
from matplotlib.figure import Figure

try:                                              # mcp >= 2.0
    from mcp.server.mcpserver import MCPServer
except ImportError:                               # mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer

VERSION = "5.3"
SERVER_INSTRUCTIONS = (
    "IBKR kvant szerver v5.3. Vételi megbízás csak két lépésben adható: a prepare_order, prepare_proposal_order vagy "
    "prepare_option_order ad egy tokent, majd a confirm_order(token, phrase) küldi be. A jelszót (phrase) mindig a "
    "felhasználónak kell begépelnie a chatbe; soha ne töltsd ki helyette, és ne találd ki. Ugyanez a jelszó kell a "
    "kockázati profil váltásához (set_risk_profile) is. Pozíció zárása: prepare_close_position, majd confirm_order. "
    "A napi rutin és a lehetőség-mutató (opportunity_scan) csak javaslatot ad, nem vásárol. Ha a felhasználó azt "
    "kérdezi, mit mondhat, használd a parancsok eszközt. A confirm_order token nélkül a legutóbb előkészített "
    "megbízásra vonatkozik."
)
try:
    mcp = MCPServer("IBKR_Auto_Trader_HedgeFund", instructions=SERVER_INSTRUCTIONS)
except TypeError:
    mcp = MCPServer("IBKR_Auto_Trader_HedgeFund")

# =====================================================================================
# 1. KONFIGURÁCIÓ  (minden érték felülírható környezeti változóval)
# =====================================================================================


def _ef(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return float(default)


def _envf(name: str, default: float):
    return field(default_factory=lambda: _ef(name, default))


def _envi(name: str, default: int):
    return field(default_factory=lambda: int(_ef(name, default)))


def _envs(name: str, default: str):
    return field(default_factory=lambda: os.environ.get(name, default).strip())


@dataclass
class Config:
    # kapcsolat
    host: str = _envs("IBKR_HOST", "127.0.0.1")
    port: int = _envi("IBKR_PORT", 7497)                        # 7497 = TWS paper, 7496 = TWS éles
    client_id: int = _envi("IBKR_CLIENT_ID", 7311)              # FIX: a megbízások később is kezelhetők
    account: str = _envs("IBKR_ACCOUNT", "")
    market_data_type: int = _envi("IBKR_MARKET_DATA_TYPE", 3)   # 3 = késleltetett, ha nincs élő előfizetés
    data_source: str = field(default_factory=lambda: os.environ.get("IBKR_DATA_SOURCE", "auto").strip().lower())
    confirm_phrase: str = _envs("IBKR_CONFIRM_PHRASE", "MEHET A VÁSÁRLÁS")
    outside_rth: bool = field(default_factory=lambda: os.environ.get("IBKR_OUTSIDE_RTH", "0") == "1")
    # kockázati keret
    max_position_pct: float = _envf("IBKR_MAX_POSITION_PCT", 0.05)
    risk_per_trade_pct: float = _envf("IBKR_RISK_PER_TRADE_PCT", 0.005)
    max_total_exposure_pct: float = _envf("IBKR_MAX_EXPOSURE_PCT", 0.25)
    max_positions: int = _envi("IBKR_MAX_POSITIONS", 5)
    max_new_per_day: int = _envi("IBKR_MAX_NEW_PER_DAY", 3)
    max_per_sector: int = _envi("IBKR_MAX_PER_SECTOR", 2)
    max_daily_loss_pct: float = _envf("IBKR_MAX_DAILY_LOSS_PCT", 0.02)
    max_weekly_loss_pct: float = _envf("IBKR_MAX_WEEKLY_LOSS_PCT", 0.04)
    max_drawdown_pct: float = _envf("IBKR_MAX_DRAWDOWN_PCT", 0.10)   # csúcsról: automatikus kill switch
    max_trades_per_day: int = _envi("IBKR_MAX_TRADES_PER_DAY", 6)
    max_order_value_usd: float = _envf("IBKR_MAX_ORDER_VALUE_USD", 10000)
    limit_tolerance: float = _envf("IBKR_LIMIT_TOLERANCE", 0.02)
    max_spread_pct: float = _envf("IBKR_MAX_SPREAD_PCT", 0.005)
    max_adv_pct: float = _envf("IBKR_MAX_ADV_PCT", 0.01)            # a megbízás max. a napi forgalom 1%-a
    close_slippage_pct: float = _envf("IBKR_CLOSE_SLIPPAGE_PCT", 0.01)
    earnings_block_days: int = _envi("IBKR_EARNINGS_BLOCK_DAYS", 5)
    kelly_fraction: float = _envf("IBKR_KELLY_FRACTION", 0.25)
    atr_stop_mult: float = _envf("IBKR_ATR_STOP_MULT", 2.0)
    corr_max: float = _envf("IBKR_CORR_MAX", 0.80)
    # költségek
    cost_bps_side: float = _envf("IBKR_COST_BPS_SIDE", 6.0)        # csúszás + jutalék-közelítés oldalanként
    slippage_bps_side: float = _envf("IBKR_SLIPPAGE_BPS", 5.0)
    commission_per_share: float = 0.005
    commission_min: float = 1.0
    commission_max_pct: float = 0.01
    # modell
    top_n: int = _envi("IBKR_TOP_N", 5)
    rebalance_days: int = 21
    horizon_days: int = 21
    sims: int = _envi("IBKR_SIMS", 5000)
    mu_prior: float = _envf("IBKR_MU_PRIOR", 0.07)        # várható éves hozam (előzetes feltevés)
    drift_weight: float = 0.25                            # a saját történeti átlag súlya a driftben
    block_len: int = _envi("IBKR_MC_BLOCK", 5)            # blokk-bootstrap hossza (napokban)
    exec_lag_days: int = _envi("IBKR_EXEC_LAG", 1)        # backtest: jel a zárón, végrehajtás N nappal később
    min_price: float = 5.0
    min_dollar_vol: float = 20e6
    require_gate: bool = field(default_factory=lambda: os.environ.get("IBKR_REQUIRE_GATE", "1") != "0")
    # időkorlátok
    token_ttl_min: int = 15
    proposal_ttl_h: int = 12
    ib_wait_sec: float = _envf("IBKR_WAIT_SEC", 40.0)
    routine_wait_sec: float = 40.0
    # kockázati profil, opciók, díjszabás
    risk_profile: str = _envs("IBKR_RISK_PROFILE", "konzervativ")
    kelly_cap: bool = True                                # False: a Kelly csak tájékoztató, nem korlát
    options_enabled: bool = False                         # opcióvásárlás (csak long call / long put)
    max_option_premium_pct: float = 0.0                   # egy opciós ügylet max. prémiuma a számla arányában
    max_total_option_pct: float = 0.0                     # az összes opciós prémium felső korlátja
    option_min_dte: int = 14                              # ennél rövidebb lejáratot nem vesz
    option_max_spread_pct: float = 0.15                   # bid-ask szórás a középár arányában
    option_min_oi: int = 50                               # minimális nyitott kontraktusszám (ha ismert)
    option_close_slippage_pct: float = 0.05               # záráskor a bid alatt ennyivel (piacképes limit)
    pricing: str = field(default_factory=lambda: os.environ.get("IBKR_PRICING", "fixed").strip().lower())
    # stratégia (v5.0): jel, szűrők, stop, ETF-mag
    signal: str = field(default_factory=lambda: os.environ.get("IBKR_SIGNAL", "ram").strip().lower())   # ram | mom
    regime_filter: bool = field(default_factory=lambda: os.environ.get("IBKR_REGIME_FILTER", "1") != "0")
    trend_filter: bool = field(default_factory=lambda: os.environ.get("IBKR_TREND_FILTER", "1") != "0")
    abs_mom_filter: bool = field(default_factory=lambda: os.environ.get("IBKR_ABS_MOM", "0") == "1")
    stop_mode: str = field(default_factory=lambda: os.environ.get("IBKR_STOP_MODE", "atr").strip().lower())  # atr | pct
    stop_pct: float = _envf("IBKR_STOP_PCT", 0.25)
    mc_filter: bool = field(default_factory=lambda: os.environ.get("IBKR_MC_FILTER", "1") != "0")
    regime_half: bool = field(default_factory=lambda: os.environ.get("IBKR_REGIME_HALF", "0") == "1")  # SPY < SMA200: félméret
    rotation_days: int = _envi("IBKR_ROTATION_DAYS", 0)   # a hónap első N napján a top-N-ből kieső papírra is zárást javasol
    core_frac: float = 0.0                                # ETF-mag aránya (csak a 'mag' profilban; a backtest ezzel számol)
    core_symbols: str = field(default_factory=lambda: os.environ.get(
        "IBKR_CORE_SYMBOLS", "CSPX,VUAA,SXR8,VUSA,IUSA").strip().upper())
    # v5.3: tőkeáttételes ETF-rész (csak az 'agressziv_alpha' és a 'tokeattetes_mag' profilban; lev_frac = 0: nincs)
    lev_frac: float = 0.0                                 # a számla ekkora része megy a tőkeáttételes rezsim-ETF-be
    lev_on: str = ""                                      # risk-on: 3x long ETF (pl. SOXL, UPRO)
    lev_off: str = ""                                     # risk-off: kötvény-ETF (pl. TLT)
    lev_signal: str = "SPY"                               # risk-on, ha MINDEGYIK SMA50-e az SMA200 fölött (heti)
    lev_underlying: str = "SPY"                           # a volatilitás-fék alapja
    lev_vol_brake: float = 0.0                            # 20 napos vol > k × a 3 éves mediánja -> risk-off (0 = nincs)
    lev_rebal_band: float = 0.10                          # a rész ennyi ponttal térhet el a céltól (a hónap elején 0.03)
    paper_only: bool = False                              # True: éles számlán (7496/4001) nem vásárol


CFG = Config()
_BASE_CFG = dataclasses.replace(CFG)                      # a környezeti változókból kapott alapértékek

# Kockázati profilok. A profil a felsorolt mezőket felülírja (a környezeti változókét is).
RISK_PROFILES: Dict[str, Dict[str, Any]] = {
    "konzervativ": {},
    "agressziv": {                                        # kis számlához, tudatosan magas kockázattal
        "max_position_pct": 0.50,          # egy részvény max. a számla 50%-a: ha 0-ra esik, a veszteség akkor is <= 50%
        "risk_per_trade_pct": 0.50,        # egy ügylet max. vesztesége (a stopig, opciónál a prémium): a számla 50%-a
        "max_total_exposure_pct": 1.00,    # tőkeáttétel nélkül
        "max_positions": 3, "top_n": 3, "max_new_per_day": 3, "max_per_sector": 2, "max_trades_per_day": 6,
        "max_daily_loss_pct": 0.30, "max_weekly_loss_pct": 0.50, "max_drawdown_pct": 0.75,
        "kelly_fraction": 1.0, "kelly_cap": False, "atr_stop_mult": 3.0,
        "max_spread_pct": 0.01, "earnings_block_days": 0, "corr_max": 0.90,
        "options_enabled": True, "max_option_premium_pct": 0.50, "max_total_option_pct": 1.00,
    },
    # v5.0/v5.1 - a stratégia-vizsgálat alapján. Közös: nyers 12-1 hónapos momentum, csak pozitív 12 havi hozamú papír
    # (abszolút momentum), egyenlő súly, 45%-os vészstop a belépési ártól, havi forduló; nincs SMA200-szűrő papír-
    # szinten, Monte Carlo-szűrő, Kelly-korlát és backtest-kapu. Piaci szűrő félméretben: SPY < SMA200 esetén az új
    # pozíciók fél méretűek, és a rezsim javulásakor teljes méretre töltjük fel őket. A 25%-os stop és a teljes tiltás
    # (készpénzbe menekülés) az 1989-2026-os tesztben rontott az eredményen.
    "momentum": {                                         # kiegyensúlyozott: 5 papír, a teljes számla
        "signal": "mom", "regime_filter": True, "regime_half": True, "trend_filter": False, "abs_mom_filter": True,
        "require_gate": False, "mc_filter": False, "kelly_cap": False, "kelly_fraction": 1.0,
        "stop_mode": "pct", "stop_pct": 0.45, "rotation_days": 7,
        "top_n": 5, "max_positions": 5, "max_position_pct": 0.20, "max_total_exposure_pct": 1.00,
        "risk_per_trade_pct": 0.10, "max_new_per_day": 5, "max_trades_per_day": 10, "max_per_sector": 2,
        "corr_max": 0.90, "earnings_block_days": 0,
        "max_daily_loss_pct": 0.06, "max_weekly_loss_pct": 0.12, "max_drawdown_pct": 0.35,
    },
    "mag": {                                              # óvatos: a számla fele ETF-mag (kézzel), a fele 5 momentum-papír
        "signal": "mom", "regime_filter": True, "regime_half": True, "trend_filter": False, "abs_mom_filter": True,
        "require_gate": False, "mc_filter": False, "kelly_cap": False, "kelly_fraction": 1.0,
        "stop_mode": "pct", "stop_pct": 0.45, "rotation_days": 7,
        "top_n": 5, "max_positions": 6, "max_position_pct": 0.10, "max_total_exposure_pct": 1.00,
        "risk_per_trade_pct": 0.055, "max_new_per_day": 5, "max_trades_per_day": 10, "max_per_sector": 2,
        "corr_max": 0.90, "earnings_block_days": 0, "core_frac": 0.50,
        "max_daily_loss_pct": 0.05, "max_weekly_loss_pct": 0.10, "max_drawdown_pct": 0.30,
    },
    "lendulet": {                                         # lendületes: 3 papír, a teljes számla
        "signal": "mom", "regime_filter": True, "regime_half": True, "trend_filter": False, "abs_mom_filter": True,
        "require_gate": False, "mc_filter": False, "kelly_cap": False, "kelly_fraction": 1.0,
        "stop_mode": "pct", "stop_pct": 0.45, "rotation_days": 7,
        "top_n": 3, "max_positions": 3, "max_position_pct": 0.34, "max_total_exposure_pct": 1.00,
        "risk_per_trade_pct": 0.16, "max_new_per_day": 3, "max_trades_per_day": 6, "max_per_sector": 2,
        "corr_max": 0.90, "earnings_block_days": 0,
        "max_daily_loss_pct": 0.10, "max_weekly_loss_pct": 0.20, "max_drawdown_pct": 0.45,
    },
    # v5.3 - nagy kockázatú kísérleti profilok (csak PAPER számlán). Két rész: (1) tőkeáttételes rezsim-ETF: risk-on idején
    # 3x long ETF, egyébként kötvény-ETF; a jel heti (a hét utolsó kereskedési napjának záróárán), stop: a profil 45%-os
    # vészstopja; (2) a maradék a 'lendulet' szabályaival (3 papír, nyers 12-1 momentum, félméret-mód, havi forduló).
    # Időpont-helyes S&P 500 + szintetikus 3x ETF, 1997-2026 (kutatas/HIGH_RISK.md): agressziv_alpha évi ~27%, max.
    # visszaesés ~-60%; tokeattetes_mag évi ~22%, max. visszaesés ~-42% (a 'lendulet' ugyanitt ~21% / -66%).
    "agressziv_alpha": {                                  # a számla fele 3x félvezető-ETF (SOXL) / TLT, a fele 3 papír
        "signal": "mom", "regime_filter": True, "regime_half": True, "trend_filter": False, "abs_mom_filter": True,
        "require_gate": False, "mc_filter": False, "kelly_cap": False, "kelly_fraction": 1.0,
        "stop_mode": "pct", "stop_pct": 0.45, "rotation_days": 7,
        "top_n": 3, "max_positions": 5, "max_position_pct": 0.50, "max_total_exposure_pct": 1.00,
        "risk_per_trade_pct": 0.25, "max_new_per_day": 4, "max_trades_per_day": 8, "max_per_sector": 2,
        "corr_max": 0.90, "earnings_block_days": 0,
        "max_daily_loss_pct": 0.25, "max_weekly_loss_pct": 0.40, "max_drawdown_pct": 0.70,
        "lev_frac": 0.50, "lev_on": "SOXL", "lev_off": "TLT", "lev_signal": "SPY,SOXX", "lev_underlying": "SOXX",
        "lev_vol_brake": 0.0, "paper_only": True,
    },
    "tokeattetes_mag": {                                  # a számla 70%-a 3x S&P 500 ETF (UPRO) / TLT volatilitás-fékkel, 30% 3 papír
        "signal": "mom", "regime_filter": True, "regime_half": True, "trend_filter": False, "abs_mom_filter": True,
        "require_gate": False, "mc_filter": False, "kelly_cap": False, "kelly_fraction": 1.0,
        "stop_mode": "pct", "stop_pct": 0.45, "rotation_days": 7,
        "top_n": 3, "max_positions": 5, "max_position_pct": 0.70, "max_total_exposure_pct": 1.00,
        "risk_per_trade_pct": 0.33, "max_new_per_day": 4, "max_trades_per_day": 8, "max_per_sector": 2,
        "corr_max": 0.90, "earnings_block_days": 0,
        "max_daily_loss_pct": 0.18, "max_weekly_loss_pct": 0.30, "max_drawdown_pct": 0.55,
        "lev_frac": 0.70, "lev_on": "UPRO", "lev_off": "TLT", "lev_signal": "SPY", "lev_underlying": "SPY",
        "lev_vol_brake": 2.0, "paper_only": True,
    },
}
PROFILE_NAMES = ("konzervativ", "agressziv", "momentum", "mag", "lendulet", "agressziv_alpha", "tokeattetes_mag")
PROFILE_BLURB = {
    "konzervativ": "alap, kis kockázat: max. 25% kitettség, 2×ATR stop, rezsimszűrő és backtest-kapu",
    "agressziv": "3 papír, papíronként a számla akár 50%-a, 3×ATR stop, opció is",
    "momentum": "5 papír, nyers 12-1 momentum, egyenlő súly, 45%-os vészstop, havi forduló, SMA200 alatt fél pozícióméret",
    "mag": "a számla fele ETF-mag (kézzel), a fele 5 momentum-papír, SMA200 alatt fél pozícióméret",
    "lendulet": "3 momentum-papír, papíronként a számla harmada, 45%-os vészstop, havi forduló, SMA200 alatt fél "
                "pozícióméret; a legnagyobb hozam és a legnagyobb visszaesés",
    "agressziv_alpha": "KÍSÉRLETI, csak paper: a számla fele 3x félvezető-ETF (SOXL; risk-off: TLT) heti SPY+SOXX "
                       "trendjellel, a fele 3 momentum-papír; a teszten évi ~27%, max. visszaesés ~-60%",
    "tokeattetes_mag": "KÍSÉRLETI, csak paper: a számla 70%-a 3x S&P 500 ETF (UPRO; risk-off: TLT) heti trendjellel és "
                       "volatilitás-fékkel, 30% 3 momentum-papír; a teszten évi ~22%, max. visszaesés ~-42%",
}


def _norm_profile(name: str) -> Optional[str]:
    s = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().strip().lower()
    if s in ("konzervativ", "conservative", "alap", "default", "normal", "biztonsagos", "ovatos"):
        return "konzervativ"
    if s in ("agressziv", "agresziv", "aggressive", "aggressziv", "agressive", "magas", "kockazatos", "high"):
        return "agressziv"
    if s in ("momentum", "kiegyensulyozott", "balanced", "mom", "momentum5"):
        return "momentum"
    if s in ("mag", "etf-mag", "etfmag", "etf", "mag+momentum", "mag+szatellit", "core", "core-satellite", "szatellit"):
        return "mag"
    if s in ("lendulet", "lenduletes", "momentum3", "lendulet3"):
        return "lendulet"
    if s in ("agressziv_alpha", "agressziv-alpha", "agresszivalpha", "alpha", "high-alpha", "high_alpha", "highalpha",
             "agressziv alpha", "aggressive_alpha"):
        return "agressziv_alpha"
    if s in ("tokeattetes_mag", "tokeattetes-mag", "tokeattetesmag", "tokeattetes", "tokeattetes mag", "leveraged",
             "leverage", "tokeattetel"):
        return "tokeattetes_mag"
    return None


def profile_cfg(name: str) -> "Config":
    """Egy profil teljes beállítása (a globális CFG módosítása nélkül) - pl. a backtesthez."""
    key = _norm_profile(name) or "konzervativ"
    c = dataclasses.replace(_BASE_CFG)
    for k, v in RISK_PROFILES[key].items():
        setattr(c, k, v)
    c.risk_profile = key
    return c


def stop_text(c: Optional["Config"] = None) -> str:
    c = c or CFG
    if c.stop_mode == "pct":
        return f"{c.stop_pct * 100:.0f}%-os vészstop a belépési ártól"
    return f"{c.atr_stop_mult:g}×ATR"


def default_stop(price: float, atr_value, c: Optional["Config"] = None) -> float:
    """A profil szerinti védő stop: ATR-alapú (alap) vagy fix százalékos vészstop (legfeljebb 50%-kal az ár alatt)."""
    c = c or CFG
    if c.stop_mode == "pct":
        return max(float(price) * (1.0 - float(c.stop_pct)), 0.5 * float(price))
    return max(price - c.atr_stop_mult * atr_value, 0.5 * price)


def core_symbol_set(c: Optional["Config"] = None) -> set:
    c = c or CFG
    return {x.strip().upper() for x in (c.core_symbols or "").split(",") if x.strip()}


def strategy_text(c: Optional["Config"] = None) -> str:
    c = c or CFG
    sig = "nyers 12-1 hónapos momentum" if c.signal == "mom" else "volatilitással korrigált 12-1 hónapos momentum"
    onoff = lambda b: "be" if b else "ki"
    regt = "félméret (SMA200 alatt fél pozícióméret)" if (c.regime_filter and c.regime_half) else onoff(c.regime_filter)
    return (f"{sig}, top-{c.top_n}; SPY-rezsimszűrő {regt}, SMA200-szűrő {onoff(c.trend_filter)}, "
            f"abszolút momentum {onoff(c.abs_mom_filter)}, Monte Carlo-szűrő {onoff(c.mc_filter)}, "
            f"backtest-kapu {onoff(c.require_gate)}; stop: {stop_text(c)}"
            + (f"; havi forduló: a hónap első {c.rotation_days} napján top-{c.top_n}" if c.rotation_days > 0 else "")
            + (f"; ETF-mag: a számla {c.core_frac * 100:.0f}%-a" if c.core_frac > 0 else "")
            + (f"; tőkeáttételes rész: a számla {c.lev_frac * 100:.0f}%-a {c.lev_on} (risk-on: {c.lev_signal} SMA50 > "
               f"SMA200, heti)" + (f", vol-fék {c.lev_vol_brake:g}× medián" if c.lev_vol_brake > 0 else "")
               + f", egyébként {c.lev_off}; a részvényrész a számla {(1 - c.lev_frac) * 100:.0f}%-a" if c.lev_frac > 0 else ""))


def lev_symbol_set(c: Optional["Config"] = None) -> set:
    """A tőkeáttételes rész ETF-jei (üres, ha a profilban nincs ilyen rész)."""
    c = c or CFG
    if c.lev_frac <= 0:
        return set()
    return {x for x in (c.lev_on.strip().upper(), c.lev_off.strip().upper()) if x}


def stock_sleeve_cfg(c: Optional["Config"] = None) -> "Config":
    """A részvényrész méretezése tőkeáttételes profilban: a top-N papír együtt a számla (1 - lev_frac) részét kapja,
    mintha egy kisebb számlán futna a 'lendulet' (papíronként (1 - lev_frac) / N). Más profilban változatlan."""
    c = c or CFG
    if c.lev_frac <= 0:
        return c
    part = (1.0 - c.lev_frac) * c.max_total_exposure_pct
    per = part / max(1, c.top_n)
    return dataclasses.replace(c, max_total_exposure_pct=part, max_position_pct=per + 0.002, max_positions=c.top_n,
                               risk_per_trade_pct=min(c.risk_per_trade_pct, c.stop_pct * per * 1.1 + 0.002))


def half_cfg(c: Optional["Config"] = None) -> "Config":
    """Piaci szűrő félméretben: ugyanaz a beállítás, fele akkora pozícióméreti felső korláttal."""
    c = c or CFG
    return dataclasses.replace(c, max_position_pct=c.max_position_pct * 0.5)


def exit_rank_limit(c: Optional["Config"] = None) -> Tuple[int, bool]:
    """Hányadik helyig tarthat meg egy papírt a stratégia: a havi forduló napjain top-N, egyébként top-2N (puffer)."""
    c = c or CFG
    if c.rotation_days > 0 and ny_today().day <= c.rotation_days:
        return c.top_n, True
    return c.top_n * 2, False


def profile_summary(c: Optional["Config"] = None) -> str:
    c = c or CFG
    opt = (f"engedélyezve (csak vétel), ügyletenként max. a számla {c.max_option_premium_pct * 100:.0f}%-a"
           if c.options_enabled else "tiltva")
    earn = f"{c.earnings_block_days} nappal előtte tiltva" if c.earnings_block_days > 0 else "nincs tiltás, csak figyelmeztetés"
    lines = [
        f"- stratégia: {strategy_text(c)}",
        f"- egy részvény max. a számla {c.max_position_pct * 100:.0f}%-a; összes kitettség max. {c.max_total_exposure_pct * 100:.0f}%",
        f"- egy ügylet max. vesztesége (a stopig, opciónál a teljes prémium): a számla {c.risk_per_trade_pct * 100:.1f}%-a",
        f"- max. {c.max_positions} pozíció, naponta max. {c.max_new_per_day} új, szektoronként max. {c.max_per_sector}",
        f"- veszteségfék: napi -{c.max_daily_loss_pct * 100:.0f}%, heti -{c.max_weekly_loss_pct * 100:.0f}%, "
        f"csúcsról -{c.max_drawdown_pct * 100:.0f}% -> automatikus kill switch",
        f"- méretezés: {c.kelly_fraction:g}×Kelly {'korlátként' if c.kelly_cap else 'csak tájékoztatásként'}, "
        f"védő stop {stop_text(c)}",
        f"- opciók: {opt}",
        f"- gyorsjelentés: {earn}",
        f"- költségszámítás: IBKR Pro {c.pricing} díjszabás"]
    if c.lev_frac > 0:
        lines.append(f"- tőkeáttételes rész: a számla {c.lev_frac * 100:.0f}%-a. Risk-on (a hét utolsó záróárán "
                     f"{' és '.join(x.strip() for x in c.lev_signal.split(','))} SMA50-e az SMA200 fölött"
                     + (f", és a {c.lev_underlying} 20 napos volatilitása legfeljebb a 3 éves mediánja {c.lev_vol_brake:g}-szerese"
                        if c.lev_vol_brake > 0 else "")
                     + f"): {c.lev_on} (3x tőkeáttételes ETF); risk-off: {c.lev_off}. A napi rutin javasolja a váltást és a "
                       "visszaigazítást; a részvényrész a maradékon a 'lendulet' szabályaival fut")
    if c.paper_only:
        lines.append("- KÍSÉRLETI PROFIL: éles számlán (7496 / 4001) nem enged vételt, csak paper számlán")
    if c.core_frac > 0:
        lines.append(f"- ETF-mag: a számla {c.core_frac * 100:.0f}%-át egy S&P 500 UCITS ETF-ben tartsd (pl. CSPX vagy VUAA), "
                     "ezt kézzel vedd meg a TWS-ben; a szerver a maradékon kereskedik, és az ETF-hez nem kér védő stopot")
    return "\n".join(lines)
LIVE_PORTS = {7496, 4001}
BENCH = "SPY"
SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")

# Tartalék univerzum: ha az S&P 500 lista nem tölthető le, és nincs használható gyorsítótár sem.
FALLBACK_UNIVERSE: Dict[str, str] = {
    "AAPL": "Tech", "MSFT": "Tech", "NVDA": "Tech", "AVGO": "Tech", "ORCL": "Tech", "CRM": "Tech",
    "ADBE": "Tech", "AMD": "Tech", "CSCO": "Tech", "QCOM": "Tech", "TXN": "Tech", "INTC": "Tech",
    "GOOGL": "Kommunikáció", "META": "Kommunikáció", "NFLX": "Kommunikáció", "DIS": "Kommunikáció",
    "T": "Kommunikáció", "VZ": "Kommunikáció",
    "AMZN": "Fogy. ciklikus", "TSLA": "Fogy. ciklikus", "HD": "Fogy. ciklikus", "LOW": "Fogy. ciklikus",
    "MCD": "Fogy. ciklikus", "NKE": "Fogy. ciklikus",
    "WMT": "Fogy. alap", "COST": "Fogy. alap", "PG": "Fogy. alap", "KO": "Fogy. alap", "PEP": "Fogy. alap",
    "JPM": "Pénzügy", "V": "Pénzügy", "MA": "Pénzügy", "GS": "Pénzügy", "BAC": "Pénzügy", "WFC": "Pénzügy",
    "UNH": "Egészségügy", "JNJ": "Egészségügy", "MRK": "Egészségügy", "ABBV": "Egészségügy", "LLY": "Egészségügy",
    "XOM": "Energia", "CVX": "Energia",
    "CAT": "Ipar", "DE": "Ipar", "GE": "Ipar", "HON": "Ipar", "BA": "Ipar",
    "LIN": "Anyag", "NEE": "Közmű",
}

# =====================================================================================
# 1/a. DINAMIKUS UNIVERZUM  (v5.2: az aktuális S&P 500 napi gyorsítótárral, tartalék a FALLBACK_UNIVERSE)
# =====================================================================================

# A GICS-szektorok a meglévő (magyar) szektorcímkékre, hogy a szektorlimit a tartaléklistával is egységesen számoljon.
GICS_SECTOR_HU: Dict[str, str] = {
    "Information Technology": "Tech", "Communication Services": "Kommunikáció",
    "Consumer Discretionary": "Fogy. ciklikus", "Consumer Staples": "Fogy. alap", "Financials": "Pénzügy",
    "Health Care": "Egészségügy", "Energy": "Energia", "Industrials": "Ipar", "Materials": "Anyag",
    "Utilities": "Közmű", "Real Estate": "Ingatlan",
}
SP500_WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
SP500_CSV_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
UNIVERSE_RETRY_SEC = 1800          # sikertelen letöltés után legközelebb fél óra múlva próbálja újra
UNIVERSE_MAX_STALE_DAYS = 30       # ennél régebbi gyorsítótárat már nem használ (inkább a tartaléklistát)
UNIVERSE_SEEN_DAYS = 400           # ennyi ideig emlékszik a listából kikerült papírokra (szektor, zárási javaslat)
SURVIVORSHIP_WARNING = (
    "A backtest az aktuális (mai) komponenseken fut. Mivel a múltban kiesett papírokat nem tartalmazza "
    "(Point-in-Time adatok hiányában), az eredmény túlélési torzítást tartalmaz, így a jövőbeli élő hozamok "
    "várhatóan alacsonyabbak lesznek.")
SURVIVORSHIP_DETAIL = (
    "A torzítás momentum-stratégiánál nagy: egy 1997-2026-os, időpont-helyes S&P 500 tagsággal végzett ellenőrzésben a "
    "'momentum' profil a mai tagokon évi ~37%-ot mutatott, a valós (akkori) tagokon ~19%-ot.")

_UNI_LOCK = threading.Lock()       # a memóriabeli állapot (rövid ideig fogjuk)
_UNI_DL_LOCK = threading.Lock()    # egyszerre csak egy letöltés
_UNI_MEM: Dict[str, Any] = {"day": None, "map": None, "src": "", "kind": "", "next_try": 0.0, "sectors": None,
                            "gone": {}}


def _universe_mode() -> str:
    """IBKR_UNIVERSE_SOURCE: sp500 (alap) = dinamikus S&P 500 | fix = a régi 49 papíros lista."""
    v = os.environ.get("IBKR_UNIVERSE_SOURCE", "sp500").strip().lower()
    return "fix" if v in ("fix", "fixed", "fallback", "static", "statikus", "regi", "49") else "sp500"


def _http_get(url: str, timeout: float = 15.0) -> str:
    # saját User-Agent: a Wikipédia az alapértelmezett (Python-urllib) azonosítót 403-mal elutasítja
    req = urllib.request.Request(url, headers={"User-Agent": f"Mozilla/5.0 (compatible; IBKR-Quant-MCP/{VERSION}; personal research)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode(r.headers.get_content_charset() or "utf-8", errors="replace")


def _parse_sp500(df: pd.DataFrame) -> Dict[str, str]:
    """{ticker: szektor} egy S&P 500 táblázatból (Symbol + GICS Sector oszlop). Osztályonként egy részvény (GOOGL/GOOG,
    FOXA/FOX, NWSA/NWS: a hosszabb tickert tartja meg). A pontot tartalmazó tickerek (BRK.B, BF.B) kimaradnak, mert
    az IB ('BRK B') és a Yahoo ('BRK-B') másképp jelöli őket. Szerkezeti hiba vagy gyanúsan rövid lista -> ValueError."""
    cols = {str(c).strip().lower(): c for c in df.columns}
    sym_c = next((cols[k] for k in ("symbol", "ticker", "ticker symbol") if k in cols), None)
    sec_c = next((cols[k] for k in ("gics sector", "sector") if k in cols), None)
    if sym_c is None or sec_c is None:
        raise ValueError(f"ismeretlen táblázat-szerkezet: {list(df.columns)[:8]}")
    cik_c = cols.get("cik")
    out: Dict[str, str] = {}
    by_cik: Dict[str, str] = {}
    for _, row in df.iterrows():
        s = str(row[sym_c]).strip().upper()
        if not SYMBOL_RE.match(s) or "." in s or "-" in s:
            continue
        sec = GICS_SECTOR_HU.get(str(row[sec_c]).strip(), "Ismeretlen")
        cik = str(row[cik_c]).strip().lstrip("0") if cik_c is not None and pd.notna(row[cik_c]) else ""
        if cik and cik in by_cik:
            prev = by_cik[cik]
            if len(s) <= len(prev):
                continue
            out.pop(prev, None)
        if cik:
            by_cik[cik] = s
        out[s] = sec
    if len(out) < 400 or len(set(out.values()) - {"Ismeretlen"}) < 8:
        raise ValueError(f"gyanús lista: {len(out)} papír, {len(set(out.values()))} szektor")
    return out


def _fetch_sp500_wikipedia() -> Dict[str, str]:
    """A Wikipédia 'List of S&P 500 companies' táblázata (pandas.read_html, lxml kell hozzá)."""
    page = _http_get(SP500_WIKI_URL)
    try:
        tables = pd.read_html(io.StringIO(page), attrs={"id": "constituents"})
    except (ValueError, ImportError):              # nincs ilyen azonosítójú tábla (a pandas ilyenkor a html5lib-et is
        # megpróbálja, ezért ImportError is jöhet): az első 'Symbol' oszlopot tartalmazó táblázat
        tables = pd.read_html(io.StringIO(page), match="Symbol")
    errs = []
    for t in tables:
        try:
            return _parse_sp500(t)
        except ValueError as e:
            errs.append(str(e))
    raise ValueError("nem találom az S&P 500 táblázatot: " + "; ".join(errs[:2]))


def _fetch_sp500_github() -> Dict[str, str]:
    """Tartalék forrás: a Wikipédia-táblázat GitHubon tárolt, rendszeresen frissített CSV-másolata."""
    return _parse_sp500(pd.read_csv(io.StringIO(_http_get(SP500_CSV_URL))))


SP500_SOURCES = (("Wikipédia", _fetch_sp500_wikipedia), ("GitHub-másolat", _fetch_sp500_github))


def _read_universe_cache() -> dict:
    d = _read_json(UNIVERSE_FILE, {})
    if not isinstance(d, dict) or not isinstance(d.get("universe"), dict):
        return {}
    uni = {str(k): str(v) for k, v in d["universe"].items() if SYMBOL_RE.match(str(k))}
    if len(uni) < 400:
        return {}
    d["universe"] = uni
    d["seen"] = d.get("seen") if isinstance(d.get("seen"), dict) else {}
    return d


def _cache_age_days(d: dict) -> Optional[int]:
    try:
        return (ny_today() - dt.date.fromisoformat(str(d.get("date")))).days
    except (TypeError, ValueError):
        return None


def _write_universe_cache(day: str, source: str, uni: Dict[str, str], old: dict) -> dict:
    """Mentés napi dátumbélyeggel. A 'seen' a korábban látott tagok szektorát és utolsó napját őrzi (a listából
    kikerült, de még tartott papírok szektorlimitjéhez és zárási javaslatához)."""
    seen = {k: v for k, v in (old.get("seen") or {}).items() if isinstance(v, list) and len(v) == 2}
    for s, sec in uni.items():
        seen[s] = [sec, day]
    cutoff = str(ny_today() - dt.timedelta(days=UNIVERSE_SEEN_DAYS))
    seen = {k: v for k, v in seen.items() if str(v[1]) >= cutoff}
    d = {"date": day, "source": source, "fetched": dt.datetime.now().isoformat(timespec="seconds"),
         "count": len(uni), "universe": uni, "seen": seen}
    try:
        _write_json(UNIVERSE_FILE, d)
    except Exception:
        log.exception("az univerzum-gyorsítótár mentése nem sikerült")
    return d


def _set_universe_mem(day: str, uni: Dict[str, str], src: str, kind: str, cache: dict) -> None:
    seen = cache.get("seen") or {}
    gone = {k: str(v[1]) for k, v in seen.items() if k not in uni and isinstance(v, list) and len(v) == 2}
    sectors = {**FALLBACK_UNIVERSE, **{k: v[0] for k, v in seen.items() if isinstance(v, list) and v}, **uni}
    with _UNI_LOCK:
        _UNI_MEM.update(day=day, map=dict(uni), src=src, kind=kind, sectors=sectors,
                        gone=gone if kind in ("live", "stale") else {})


def get_dynamic_universe(force: bool = False) -> Tuple[Dict[str, str], str]:
    """Az aktuális S&P 500 összetétele {TICKER: szektor} formában és a forrás leírása. Kivételt nem dob.
    Sorrend: memória (ma már betöltve) -> mai gyorsítótár (universe_cache.json) -> letöltés (Wikipédia, majd a
    GitHub-másolat) -> legfeljebb 30 napos gyorsítótár -> FALLBACK_UNIVERSE. Sikertelen letöltés után fél óráig nem
    próbálkozik újra, hogy a hálózat kiesése ne lassítsa a kockázati kaput és a napi rutint."""
    today = str(ny_today())
    with _UNI_LOCK:
        m = dict(_UNI_MEM)
    if not force and m["map"] and m["day"] == today and (m["kind"] == "live" or time.time() < m["next_try"]):
        return dict(m["map"]), m["src"]
    with _UNI_DL_LOCK:
        with _UNI_LOCK:
            m = dict(_UNI_MEM)
        if not force and m["map"] and m["day"] == today and (m["kind"] == "live" or time.time() < m["next_try"]):
            return dict(m["map"]), m["src"]
        try:
            cache = _read_universe_cache()
        except Exception:
            cache = {}
        if not force and cache.get("date") == today:
            uni = cache["universe"]
            src = f"S&P 500 ({cache.get('source', '?')}, {today}, {len(uni)} papír)"
            _set_universe_mem(today, uni, src, "live", cache)
            return dict(uni), src
        if force or time.time() >= m["next_try"]:
            for name, fn in SP500_SOURCES:
                try:
                    uni = fn()
                except Exception as e:                 # hálózati hiba, megváltozott oldal, hiányzó lxml...
                    log.warning("S&P 500 lista (%s) nem tölthető le: %s: %s", name, type(e).__name__, e)
                    continue
                cache = _write_universe_cache(today, name, uni, cache)
                src = f"S&P 500 ({name}, {today}, {len(uni)} papír)"
                _set_universe_mem(today, uni, src, "live", cache)
                with _UNI_LOCK:
                    _UNI_MEM["next_try"] = 0.0
                journal("UNIVERSE", source=name, n=len(uni))
                return dict(uni), src
            with _UNI_LOCK:
                _UNI_MEM["next_try"] = time.time() + UNIVERSE_RETRY_SEC
        age = _cache_age_days(cache) if cache else None
        if cache and age is not None and 0 <= age <= UNIVERSE_MAX_STALE_DAYS:
            uni = cache["universe"]
            src = f"S&P 500 (gyorsítótár: {cache.get('date')}, {len(uni)} papír; a mai letöltés nem sikerült)"
            _set_universe_mem(today, uni, src, "stale", cache)
            return dict(uni), src
        src = f"tartalék fix lista ({len(FALLBACK_UNIVERSE)} papír; az S&P 500 lista nem érhető el)"
        _set_universe_mem(today, FALLBACK_UNIVERSE, src, "fallback", cache or {})
        return dict(FALLBACK_UNIVERSE), src


def universe() -> Dict[str, str]:
    """Az univerzum {ticker: szektor}: elsődlegesen az aktuális S&P 500 (naponta egyszer letöltve, gyorsítótárral),
    ennek híján a FALLBACK_UNIVERSE. IBKR_UNIVERSE=AAPL,MSFT,... felülírja (a szektort ilyenkor is az S&P 500
    listából veszi, ha ismert); IBKR_UNIVERSE_SOURCE=fix a régi 49 papíros listát kéri."""
    env = os.environ.get("IBKR_UNIVERSE", "").strip()
    fix = _universe_mode() == "fix"
    if not env:
        return dict(FALLBACK_UNIVERSE) if fix else get_dynamic_universe()[0]
    if not fix:
        get_dynamic_universe()                     # a szektorokhoz (naponta egyszer, kivételt nem dob)
    secs = _sector_map()
    out = {}
    for s in env.split(","):
        s = s.strip().upper()
        if SYMBOL_RE.match(s):
            out[s] = secs.get(s, "Ismeretlen")
    return out or dict(FALLBACK_UNIVERSE)


def universe_source() -> str:
    """Az univerzum forrásának leírása a jelentésekhez (hálózati hívás nélkül)."""
    if os.environ.get("IBKR_UNIVERSE", "").strip():
        return "kézi lista (IBKR_UNIVERSE)"
    if _universe_mode() == "fix":
        return f"fix lista ({len(FALLBACK_UNIVERSE)} papír, IBKR_UNIVERSE_SOURCE=fix)"
    with _UNI_LOCK:
        src = _UNI_MEM.get("src")
    if src:
        return src
    d = _read_universe_cache()
    return (f"S&P 500 (gyorsítótár: {d.get('date')}, {len(d['universe'])} papír)" if d
            else "S&P 500 (még nincs letöltve)")


def _sector_map() -> Dict[str, str]:
    """{ticker: szektor} hálózati hívás nélkül: az aktuális lista, a korábban látott tagok és a tartaléklista."""
    with _UNI_LOCK:
        m = _UNI_MEM.get("sectors")
    if m is None:
        try:
            d = _read_universe_cache()
        except Exception:
            d = {}
        seen = {k: v[0] for k, v in (d.get("seen") or {}).items() if isinstance(v, list) and v}
        m = {**FALLBACK_UNIVERSE, **seen, **(d.get("universe") or {})}
        with _UNI_LOCK:
            if _UNI_MEM.get("sectors") is None:
                _UNI_MEM["sectors"] = m
    return m


def universe_dropouts() -> Dict[str, str]:
    """A dinamikus listából kikerült (korábban tag) papírok {ticker: utoljára látva}. A tartaléklistánál üres, hogy
    egy hálózati hiba miatt ne javasoljon zárást."""
    if os.environ.get("IBKR_UNIVERSE", "").strip() or _universe_mode() == "fix":
        return {}
    with _UNI_LOCK:
        return dict(_UNI_MEM.get("gone") or {})


def sector_of(sym: str) -> str:
    """Az ismeretlen papírok közös 'Ismeretlen' szektorba kerülnek (óvatos: rájuk is él a szektorlimit).
    Hálózati hívás nélkül dolgozik (a kockázati kapu ne várjon letöltésre)."""
    return _sector_map().get(sym, "Ismeretlen")

# =====================================================================================
# 2. KÖNYVTÁRAK, NAPLÓ, ÁLLAPOT  (fájlzár, sérült JSON kezelése)
# =====================================================================================


OUT_DIR = Path(os.environ.get("IBKR_OUT_DIR") or (Path.home() / "Desktop" / "IBKR_CLAUDE"))
STATE_DIR = OUT_DIR / "state"
CHART_DIR = OUT_DIR / "charts"
CACHE_DIR = STATE_DIR / "cache"
STATE_FILE = STATE_DIR / "state.json"
PENDING_FILE = STATE_DIR / "pending_orders.json"
PROPOSALS_FILE = STATE_DIR / "last_proposals.json"
HALF_FILE = STATE_DIR / "half_positions.json"            # félméret-mód: a fél méretben vett pozíciók
KILL_FILE = STATE_DIR / "KILL_SWITCH"
JOURNAL_FILE = STATE_DIR / "journal.csv"
LOCK_FILE = STATE_DIR / ".state.lock"
PROFILE_FILE = STATE_DIR / "profile.json"
UNIVERSE_FILE = STATE_DIR / "universe_cache.json"         # v5.2: a napi S&P 500 lista

log = logging.getLogger("ibkr_quant")


def ensure_dirs() -> None:
    for d in (OUT_DIR, STATE_DIR, CACHE_DIR, CHART_DIR):
        d.mkdir(parents=True, exist_ok=True)


def _setup_logging() -> None:
    if log.handlers:
        return
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(message)s")
    # FONTOS: stdout tilos (az MCP stdio protokoll azt használja), ezért stderr + fájl
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    log.addHandler(sh)
    try:
        ensure_dirs()
        fh = logging.FileHandler(STATE_DIR / "server.log", encoding="utf-8")
        fh.setFormatter(fmt)
        log.addHandler(fh)
    except Exception:
        pass


_setup_logging()

_state_lock = threading.RLock()
_tls = threading.local()
_CORRUPT = object()          # jelzőérték: a JSON-fájl sérült volt


class StateLockError(Exception):
    pass


def _acquire_file_lock(timeout: float = 10.0, stale: float = 30.0) -> None:
    """Folyamatok közötti zár (több szerverpéldány esetére). Az elhagyott zárat 30 mp után feloldja."""
    ensure_dirs()
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w") as f:
                f.write(f"{os.getpid()} {time.time():.0f}")
            return
        except FileExistsError:
            try:
                if time.time() - LOCK_FILE.stat().st_mtime > stale:
                    LOCK_FILE.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            except OSError:
                pass
            if time.monotonic() > deadline:
                raise StateLockError("Az állapotfájl zárolva van (fut egy másik szerverpéldány?). "
                                     f"Ha biztosan nem, töröld: {LOCK_FILE}") from None
            time.sleep(0.05)


def _release_file_lock() -> None:
    try:
        LOCK_FILE.unlink(missing_ok=True)
    except OSError:
        log.warning("a zárfájl törlése nem sikerült: %s", LOCK_FILE)


@contextmanager
def state_tx():
    """Szálon és folyamaton belül is kizárólagos állapot-tranzakció (újrahívható ugyanabból a szálból)."""
    with _state_lock:
        depth = getattr(_tls, "depth", 0)
        if depth == 0:
            _acquire_file_lock()
        _tls.depth = depth + 1
        try:
            yield
        finally:
            _tls.depth -= 1
            if _tls.depth == 0:
                _release_file_lock()


def _quarantine(path: Path) -> None:
    try:
        bad = path.with_name(f"{path.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}")
        os.replace(path, bad)
        log.error("Sérült állapotfájl félretéve: %s", bad)
    except OSError:
        log.exception("a sérült fájl félretétele nem sikerült")


def _read_json(path: Path, default):
    """Hiányzó fájl -> default. Sérült vagy rossz típusú fájl -> _CORRUPT (a fájl félrekerül)."""
    res = None
    for attempt in range(3):
        try:
            with open(path, "r", encoding="utf-8") as f:
                res = json.load(f)
            break
        except FileNotFoundError:
            return default
        except ValueError:
            _quarantine(path)
            return _CORRUPT
        except OSError:
            if attempt == 2:
                log.exception("állapotfájl olvasási hiba: %s", path)
                return _CORRUPT
            time.sleep(0.1)
    if not isinstance(res, type(default)):
        _quarantine(path)
        return _CORRUPT
    return res


def _write_json(path: Path, obj) -> None:
    ensure_dirs()
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=str)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:                   # Windows: a fájlt épp más olvassa
            if attempt == 4:
                raise
            time.sleep(0.1 * (attempt + 1))


def journal(event: str, **kw) -> None:
    try:
        ensure_dirs()
        with _state_lock:
            new = not JOURNAL_FILE.exists()
            with open(JOURNAL_FILE, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["ts", "event", "detail"])
                w.writerow([dt.datetime.now().isoformat(timespec="seconds"), event,
                            json.dumps(kw, ensure_ascii=False, default=str)])
    except Exception:
        log.exception("journal hiba")


def is_live() -> bool:
    return CFG.port in LIVE_PORTS


def mode_label() -> str:
    return "ÉLES" if is_live() else "PAPER"


def kill_active() -> bool:
    return KILL_FILE.exists()


def activate_kill_file(reason: str) -> None:
    ensure_dirs()
    KILL_FILE.write_text(f"{dt.datetime.now().isoformat(timespec='seconds')} {reason}\n", encoding="utf-8")
    journal("KILL_ON", reason=reason)
    log.warning("KILL SWITCH bekapcsolva: %s", reason)


def apply_profile(name: str) -> str:
    """A profil beállításait a globális CFG-re másolja (a többi modul ugyanazt az objektumot látja)."""
    c = profile_cfg(name)
    with _state_lock:
        for f in dataclasses.fields(Config):
            setattr(CFG, f.name, getattr(c, f.name))
    return c.risk_profile


def _startup_profile() -> str:
    """A felhasználó utolsó (jelszóval megerősített) választása, ennek híján az IBKR_RISK_PROFILE."""
    d = _read_json(PROFILE_FILE, {})
    for cand in ((d.get("profile", "") if isinstance(d, dict) else ""), _BASE_CFG.risk_profile):
        name = _norm_profile(cand)
        if name and not _paper_only_blocked(name, _BASE_CFG.port):
            return name
    return "konzervativ"


def _paper_only_blocked(name: str, port: int) -> bool:
    """v5.3: a kísérleti (csak paper) profil éles porton nem aktiválható, a profilfájlból sem."""
    if RISK_PROFILES.get(name, {}).get("paper_only") and port in LIVE_PORTS:
        log.warning("a(z) '%s' kísérleti profil csak paper számlán használható (port %s) - nem töltöm be", name, port)
        return True
    return False


def _fnum(x, default=None):
    try:
        v = float(x)
        return v if math.isfinite(v) and abs(v) < 1e300 else default
    except (TypeError, ValueError):
        return default


def _pos(x) -> Optional[float]:
    v = _fnum(x)
    return v if v is not None and v > 0 else None


def _px(x: float) -> float:
    """Árkerekítés (1 USD felett centre)."""
    return round(float(x), 2) if x >= 1 else round(float(x), 4)


def _px_down(x: float) -> float:
    return math.floor(float(x) * 100 + 1e-9) / 100 if x >= 1 else math.floor(float(x) * 1e4 + 1e-9) / 1e4


def _f(x, nd: int = 2) -> str:
    v = _fnum(x)
    return "n/a" if v is None else f"{v:,.{nd}f}".replace(",", " ")


def _pct(x, nd: int = 1, sign: bool = True) -> str:
    v = _fnum(x)
    if v is None:
        return "n/a"
    return f"{v * 100:+.{nd}f}%" if sign else f"{v * 100:.{nd}f}%"

# ---------------------------------------------------------------- New York-i idő, piaci órák

try:
    from zoneinfo import ZoneInfo
    _NY_TZ = ZoneInfo("America/New_York")
except Exception:                                 # Windows tzdata nélkül
    _NY_TZ = None


def _us_eastern_offset(utc_naive: dt.datetime) -> dt.timedelta:
    """Tartalék: amerikai nyári időszámítás (márc. 2. vasárnap - nov. 1. vasárnap)."""
    y = utc_naive.year
    mar1 = dt.datetime(y, 3, 1)
    start = mar1 + dt.timedelta(days=(6 - mar1.weekday()) % 7 + 7, hours=7)
    nov1 = dt.datetime(y, 11, 1)
    end = nov1 + dt.timedelta(days=(6 - nov1.weekday()) % 7, hours=6)
    return dt.timedelta(hours=-4 if start <= utc_naive < end else -5)


def ny_now() -> dt.datetime:
    """A New York-i helyi idő (naiv datetime). A kereskedési nap és a napi limitek ehhez igazodnak."""
    if _NY_TZ is not None:
        return dt.datetime.now(_NY_TZ).replace(tzinfo=None)
    u = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    return u + _us_eastern_offset(u)


def ny_today() -> dt.date:
    return ny_now().date()


def iso_week(d: dt.date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


# Tartalék ünnepnaplista (elsődleges forrás az IB 'liquidHours' mezője).
NYSE_HOLIDAYS = {dt.date(*x) for x in [
    (2026, 1, 1), (2026, 1, 19), (2026, 2, 16), (2026, 4, 3), (2026, 5, 25), (2026, 6, 19), (2026, 7, 3),
    (2026, 9, 7), (2026, 11, 26), (2026, 12, 25),
    (2027, 1, 1), (2027, 1, 18), (2027, 2, 15), (2027, 3, 26), (2027, 5, 31), (2027, 6, 18), (2027, 7, 5),
    (2027, 9, 6), (2027, 11, 25), (2027, 12, 24)]}


def market_open_clock(now: Optional[dt.datetime] = None, extended: bool = False) -> bool:
    n = now or ny_now()
    if n.weekday() >= 5 or n.date() in NYSE_HOLIDAYS:
        return False
    t = n.time()
    if extended:
        return dt.time(4, 0) <= t < dt.time(20, 0)
    return dt.time(9, 30) <= t < dt.time(16, 0)


_RANGE_RE = re.compile(r"(?:(\d{8}):)?(\d{4})-(?:(\d{8}):)?(\d{4})")


def parse_session_hours(spec: str, now: dt.datetime) -> Optional[bool]:
    """IB liquidHours/tradingHours: '20261005:0930-20261005:1600;20261010:CLOSED'.
    True/False = nyitva/zárva most; None = a mai napra nincs értelmezhető adat."""
    if not spec:
        return None
    today = now.strftime("%Y%m%d")
    seen_today = False
    for part in spec.split(";"):
        part = part.strip()
        if not part:
            continue
        if part.endswith("CLOSED"):
            if part.startswith(today):
                seen_today = True
            continue
        day0 = part[:8]
        for rng in part.split(","):
            m = _RANGE_RE.match(rng.strip())
            if not m:
                continue
            d1 = m.group(1) or day0
            d2 = m.group(3) or d1
            try:
                a = dt.datetime.strptime(d1 + m.group(2), "%Y%m%d%H%M")
                b = dt.datetime.strptime(d2 + m.group(4), "%Y%m%d%H%M")
            except ValueError:
                continue
            if a.date() <= now.date() <= b.date():
                seen_today = True
            if a <= now < b:
                return True
    return False if seen_today else None


def market_status(details=None) -> Tuple[bool, str]:
    now = ny_now()
    if details is not None:
        spec = getattr(details, "tradingHours" if CFG.outside_rth else "liquidHours", "") or ""
        v = parse_session_hours(spec, now)
        if v is not None:
            return v, f"IB kereskedési órák szerint {'nyitva' if v else 'zárva'}, NY {now:%H:%M}"
    v = market_open_clock(now, extended=CFG.outside_rth)
    return v, f"óra szerint {'nyitva' if v else 'zárva'}, NY {now:%a %H:%M}"

apply_profile(_startup_profile())
_PROFILE_MTIME: List[Optional[float]] = [None]


def _sync_profile_from_file() -> None:
    """Ha egy másik folyamat (pl. a parancssor) profilt váltott, a futó szerver is átveszi."""
    try:
        m = PROFILE_FILE.stat().st_mtime
    except OSError:
        return
    if _PROFILE_MTIME[0] == m:
        return
    _PROFILE_MTIME[0] = m
    d = _read_json(PROFILE_FILE, {})
    name = _norm_profile(d.get("profile", "")) if isinstance(d, dict) else None
    if name and name != CFG.risk_profile and not _paper_only_blocked(name, CFG.port):
        apply_profile(name)
        log.info("kockázati profil átvéve a profilfájlból: %s", name)


_sync_profile_from_file()

# =====================================================================================
# 3. IBKR KAPCSOLAT  (egyetlen munkaszál, fix clientId, minden hívás után disconnect)
# =====================================================================================


_IB_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ibkr")


class IBBusy(Exception):
    """A művelet el sem indult (törölve a sorból) - nyugodtan újrapróbálható."""


class IBStillRunning(Exception):
    """A művelet elindult, de nem végzett időben - NEM szabad újrapróbálni."""


def _ib_module():
    try:
        import ib_async as m
    except ImportError:
        import ib_insync as m
    return m


def _guard_live() -> None:
    if is_live() and os.environ.get("IBKR_ALLOW_LIVE") != "YES":
        raise RuntimeError("Éles port (7496/4001): csak IBKR_ALLOW_LIVE=YES környezeti változóval engedélyezett.")


def _connect(ib, timeout: float, readonly: bool) -> None:
    last: Optional[Exception] = None
    for attempt in range(2):
        try:
            ib.connect(CFG.host, CFG.port, clientId=CFG.client_id, timeout=timeout, readonly=readonly)
            return
        except ConnectionRefusedError:
            raise
        except Exception as e:                    # pl. 'client id already in use' egy épp záródó kapcsolat miatt
            last = e
            try:
                ib.disconnect()
            except Exception:
                pass
            if attempt == 0:
                time.sleep(1.5)
    raise last  # type: ignore[misc]


def ib_job(fn, wait: Optional[float] = None, connect_timeout: float = 10.0, readonly: bool = False):
    """fn(ib, ibm) -> eredmény. Az összes IB-hívás egyetlen munkaszálon, sorban fut.
    Időtúllépésnél: ha a feladat még a sorban áll, töröljük (IBBusy); ha már fut, IBStillRunning."""
    wait = CFG.ib_wait_sec if wait is None else wait

    def runner():
        _guard_live()
        ibm = _ib_module()
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        ib = ibm.IB()
        try:
            _connect(ib, connect_timeout, readonly)
            try:
                ib.reqMarketDataType(CFG.market_data_type)
            except Exception:
                pass
            return fn(ib, ibm)
        finally:
            try:
                if ib.isConnected():
                    ib.disconnect()
            except Exception:
                log.exception("disconnect hiba")
            finally:
                try:
                    loop.close()
                finally:
                    asyncio.set_event_loop(None)

    fut = _IB_POOL.submit(runner)
    try:
        return fut.result(timeout=wait)
    except FutTimeout:
        # Python 3.11+: a FutTimeout azonos a beépített TimeoutError-ral, tehát a feladat SAJÁT
        # időtúllépése (pl. TWS connect) is ide fut be. Ilyenkor a future már kész: a valódi hibát adjuk tovább.
        if fut.done():
            return fut.result()
        if fut.cancel():
            raise IBBusy(f"Az IBKR-munkaszál {wait:.0f} mp alatt nem szabadult fel (másik művelet fut, "
                         "pl. a napi rutin). A kérés NEM indult el.") from None
        raise IBStillRunning(f"A művelet elindult, de {wait:.0f} mp alatt nem fejeződött be; "
                             "a háttérben még befejeződhet.") from None


def _err(e: Exception) -> str:
    log.error("tool hiba: %s", "".join(traceback.format_exception_only(type(e), e)).strip())
    if isinstance(e, IBBusy):
        return f"Foglalt: {e} Semmi nem történt, egy perc múlva nyugodtan próbáld újra."
    if isinstance(e, IBStillRunning):
        return (f"Folyamatban: {e} NE indítsd újra ugyanazt a műveletet; nézd meg a status / order_status "
                "eszközzel, mi történt.")
    if isinstance(e, StateLockError):
        return f"Állapotzár: {e}"
    msg = str(e)
    if isinstance(e, (ConnectionRefusedError, TimeoutError, asyncio.TimeoutError, ConnectionError)) \
            or "connect" in msg.lower() or "326" in msg:
        return (f"Nem érem el a TWS/IB Gateway-t ({CFG.host}:{CFG.port}, clientId {CFG.client_id}). Fut, be van "
                f"jelentkezve, és az API-socket engedélyezett (Global Configuration > API > Settings)? Ha a "
                f"clientId foglalt, állíts be másik IBKR_CLIENT_ID-t. Részlet: {type(e).__name__}: {msg}")
    if isinstance(e, ImportError):
        return f"Hiányzó csomag: {e}. Telepítés: pip install ib_async yfinance reportlab matplotlib"
    return f"Hiba: {type(e).__name__}: {msg}"

# =====================================================================================
# 4. SZÁMLA, POZÍCIÓK, NYITOTT MEGBÍZÁSOK, NAPI P/L
# =====================================================================================


ACTIVE_SKIP = {"Inactive", "PendingCancel", "Cancelled", "ApiCancelled", "Filled"}
OK_STATES = {"PreSubmitted", "Submitted", "Filled"}
BAD_STATES = {"Inactive", "Cancelled", "ApiCancelled"}
PROTECTIVE_TYPES = {"STP", "STP LMT", "TRAIL", "TRAIL LIMIT"}


def _accounts(ib) -> List[str]:
    try:
        return [a for a in ib.managedAccounts() if a]
    except Exception:
        return []


def get_account(ib) -> dict:
    """Számlaadatok alapdevizában és USD-ben (a részvényárak USD-ben vannak)."""
    ids = _accounts(ib)
    problem = None
    acc: Optional[str] = None
    if CFG.account:
        acc = CFG.account
        if ids and acc not in ids:
            problem = f"az IBKR_ACCOUNT={acc} nincs a bejelentkezett számlák között ({', '.join(ids)})"
    elif len(ids) == 1:
        acc = ids[0]
    elif len(ids) > 1:
        problem = f"több számla látszik ({', '.join(ids)}) - állítsd be az IBKR_ACCOUNT változót"
    want = {"NetLiquidation", "AvailableFunds", "BuyingPower", "TotalCashValue", "PreviousDayEquityWithLoanValue"}
    vals: Dict[str, float] = {}
    base = None
    try:
        summary = ib.accountSummary(acc) if acc else ib.accountSummary()
    except TypeError:
        summary = ib.accountSummary()
    for it in summary:
        if acc and getattr(it, "account", acc) not in (acc, "All", ""):
            continue
        if it.tag in want:
            v = _fnum(it.value)
            if v is not None:
                vals[it.tag] = v
            if it.tag == "NetLiquidation" and it.currency:
                base = it.currency
    rates: Dict[str, float] = {}
    try:
        for it in ib.accountValues():
            if it.tag == "ExchangeRate" and (not acc or getattr(it, "account", acc) == acc):
                r = _pos(it.value)
                if r:
                    rates[it.currency] = r          # 1 egység deviza = r egység alapdeviza
    except Exception:
        pass
    base = base or "USD"
    rates[base] = 1.0
    fx = rates.get("USD")

    def usd(v):
        return (v / fx) if (v is not None and fx) else None

    return {
        "account": acc, "account_ids": ids, "account_problem": problem,
        "base_ccy": base, "fx_base_per_usd": fx, "rates": rates,
        "net_liq_base": vals.get("NetLiquidation"),
        "prev_equity_base": vals.get("PreviousDayEquityWithLoanValue"),
        "equity_usd": usd(vals.get("NetLiquidation")),
        "avail_usd": usd(vals.get("AvailableFunds")),
        "buying_power_usd": usd(vals.get("BuyingPower")),
        "cash_usd": usd(vals.get("TotalCashValue")),
    }


def to_usd(value: Optional[float], ccy: str, acct: dict) -> Optional[float]:
    if value is None:
        return None
    if (ccy or "USD") == "USD":
        return value
    r, fx = (acct.get("rates") or {}).get(ccy), acct.get("fx_base_per_usd")
    return value * r / fx if (r and fx) else None


def _qualify(ib, ibm, sym: str, ccy: str = "USD"):
    try:
        q = [c for c in ib.qualifyContracts(ibm.Stock(sym, "SMART", ccy)) if c]
    except Exception as e:
        log.warning("qualify hiba %s: %s", sym, e)
        return None
    return q[0] if q else None


def get_quote(ib, contract) -> dict:
    out = {"bid": None, "ask": None, "last": None, "close": None, "mid": None, "spread": None,
           "fresh": False, "delayed": CFG.market_data_type in (3, 4), "delta": None, "iv": None, "und": None,
           "src": "IB"}
    try:
        t = ib.reqTickers(contract)
        tk = t[0] if t else None
    except Exception as e:
        log.warning("árlekérés hiba: %s", e)
        tk = None
    if tk is None:
        return out
    bid, ask, last, close = _pos(tk.bid), _pos(tk.ask), _pos(tk.last), _pos(tk.close)
    if bid and ask and ask < bid:                 # keresztezett / hibás jegyzés
        bid = ask = None
    mid = (bid + ask) / 2 if (bid and ask) else None
    out.update(bid=bid, ask=ask, last=last, close=close, mid=mid,
               spread=((ask - bid) / mid) if mid else None, fresh=bool(bid or ask or last))
    mg = getattr(tk, "modelGreeks", None)
    if mg is not None:                            # opcióknál: modell-delta, implied vol, alaptermék-ár
        out.update(delta=_fnum(getattr(mg, "delta", None)), iv=_pos(getattr(mg, "impliedVol", None)),
                   und=_pos(getattr(mg, "undPrice", None)))
    return out


def _exp_iso(s) -> str:
    t = str(s or "").replace("-", "")[:8]
    return f"{t[:4]}-{t[4:6]}-{t[6:8]}" if len(t) == 8 and t.isdigit() else str(s or "")


def _exp_ib(s) -> str:
    return str(s or "").replace("-", "")[:8]


def opt_key(sym: str, exp, strike, right) -> str:
    """Opciós pozíció azonosítója, pl. 'AAPL 2026-11-20 250C' (így kell megadni záráskor is)."""
    return f"{sym} {_exp_iso(exp)} {float(strike):g}{str(right or '').upper()[:1]}"


OPT_KEY_RE = re.compile(r"^\s*([A-Z][A-Z0-9.\-]{0,9})\s+(\d{4}-?\d{2}-?\d{2})\s+(\d+(?:\.\d+)?)\s*([CP])\s*$")


def parse_opt_key(s) -> Optional[Tuple[str, str, float, str]]:
    m = OPT_KEY_RE.match(str(s or "").upper())
    if not m:
        return None
    return m.group(1), _exp_iso(m.group(2)), float(m.group(3)), m.group(4)


def days_to_expiry(exp) -> Optional[int]:
    try:
        return (dt.date.fromisoformat(_exp_iso(exp)) - ny_today()).days
    except ValueError:
        return None


def _pos_row(c, qty: float, avg_cost: Optional[float], price: Optional[float], src: str) -> Tuple[str, dict]:
    """Pozíció-sor részvényhez és opcióhoz. Az opció ára részvényenkénti prémium; az érték = db × ár × szorzó."""
    sec = getattr(c, "secType", "")
    ccy = getattr(c, "currency", "USD") or "USD"
    if sec == "OPT":
        mult = _fnum(getattr(c, "multiplier", None), 100.0) or 100.0
        exp = _exp_iso(getattr(c, "lastTradeDateOrContractMonth", ""))
        key = opt_key(c.symbol, exp, c.strike, c.right)
        return key, {"symbol": c.symbol, "sec": "OPT", "ccy": ccy, "qty": qty, "mult": mult, "expiry": exp,
                     "strike": float(c.strike), "right": str(c.right)[:1].upper(),
                     "avg_cost": (avg_cost / mult) if avg_cost else None, "price": price, "src": src, "contract": c}
    key = c.symbol if ccy == "USD" else f"{c.symbol}.{ccy}"
    return key, {"symbol": c.symbol, "sec": "STK", "ccy": ccy, "qty": qty, "mult": 1.0, "avg_cost": avg_cost,
                 "price": price, "src": src, "contract": c}


def get_positions(ib, acct: dict, ibm=None) -> Dict[str, dict]:
    """Pozíciók PIACI értékkel (portfolio), tartalékként élő árral, végső esetben bekerülési árral (jelölve)."""
    acc = acct.get("account")
    rows: Dict[str, dict] = {}
    try:
        try:
            pf = ib.portfolio(acc) if acc else ib.portfolio()
        except TypeError:
            pf = ib.portfolio()
        for p in pf:
            if acc and getattr(p, "account", acc) != acc:
                continue
            c = p.contract
            if getattr(c, "secType", "") not in ("STK", "OPT") or not p.position:
                continue
            key, row = _pos_row(c, float(p.position), _fnum(p.averageCost), _pos(p.marketPrice), "portfolio")
            rows[key] = row
    except Exception as e:
        log.warning("portfolio hiba: %s", e)
    try:
        try:
            plist = ib.positions(acc) if acc else ib.positions()
        except TypeError:
            plist = ib.positions()
        for p in plist:
            if acc and getattr(p, "account", acc) != acc:
                continue
            c = p.contract
            if getattr(c, "secType", "") not in ("STK", "OPT") or not p.position:
                continue
            key, row = _pos_row(c, float(p.position), _fnum(p.avgCost), None, "position")
            if key not in rows:
                rows[key] = row
    except Exception as e:
        log.warning("positions hiba: %s", e)
    for r in rows.values():
        if r["price"] is None and ibm is not None:
            if r["sec"] == "OPT":
                c = r["contract"]
                if not getattr(c, "exchange", ""):
                    c.exchange = "SMART"
            else:
                c = _qualify(ib, ibm, r["symbol"], r["ccy"])
            if c is not None:
                q = get_quote(ib, c)
                px = q["mid"] or q["last"] or q["close"]
                if px:
                    r["price"], r["src"] = px, "ticker"
        if r["price"] is None and r["avg_cost"]:
            r["price"], r["src"] = r["avg_cost"], "bekerülési ár (BECSÜLT)"
        r["value_usd"] = to_usd(r["qty"] * r["price"] * r["mult"], r["ccy"], acct) if r["price"] else None
    return rows


def get_open_orders(ib, acct: Optional[dict] = None) -> List[dict]:
    """MINDEN nyitott megbízás (más clientId-k és a TWS kézi megbízásai is): reqAllOpenOrders."""
    try:
        ib.reqAllOpenOrders()
    except Exception as e:
        log.warning("reqAllOpenOrders hiba: %s", e)
    acc = (acct or {}).get("account")
    out, seen = [], set()
    for t in ib.openTrades():
        o, c, s = t.order, t.contract, t.orderStatus
        if s.status in ACTIVE_SKIP:
            continue
        if acc and getattr(o, "account", "") and o.account != acc:
            continue
        key = o.permId or (o.clientId, o.orderId)
        if key in seen:
            continue
        seen.add(key)
        filled, rem = _fnum(s.filled, 0.0), _fnum(s.remaining, 0.0)
        qty = rem if (rem > 0 or filled > 0) else (_fnum(o.totalQuantity, 0.0) or 0.0)
        sec = getattr(c, "secType", "")
        is_opt = sec == "OPT"
        out.append({"symbol": c.symbol, "sec": sec, "action": o.action, "type": o.orderType,
                    "mult": (_fnum(getattr(c, "multiplier", None), 100.0) or 100.0) if is_opt else 1.0,
                    "key": opt_key(c.symbol, c.lastTradeDateOrContractMonth, c.strike, c.right) if is_opt else c.symbol,
                    "qty": qty, "lmt": _pos(o.lmtPrice), "aux": _pos(o.auxPrice), "status": s.status,
                    "orderId": o.orderId, "clientId": o.clientId, "permId": o.permId, "parentId": o.parentId or 0,
                    "ref": getattr(o, "orderRef", "") or "", "tif": o.tif, "trade": t})
    return out


def get_daily_pnl(ib, account: Optional[str]) -> Optional[float]:
    """Az IB saját napi eredménye (alapdevizában), ha elérhető."""
    if not account:
        return None
    v = None
    try:
        p = ib.reqPnL(account)
        for _ in range(12):
            ib.sleep(0.25)
            v = _fnum(getattr(p, "dailyPnL", None))
            if v is not None:
                break
        try:
            ib.cancelPnL(account)
        except Exception:
            pass
    except Exception as e:
        log.info("reqPnL nem elérhető: %s", e)
    return v


def _paper_ok(acct: dict) -> bool:
    if os.environ.get("IBKR_ALLOW_LIVE") == "YES":
        return True
    ids = [acct["account"]] if acct.get("account") else (acct.get("account_ids") or [])
    return (not is_live()) and bool(ids) and all(str(a).upper().startswith("DU") for a in ids)

# =====================================================================================
# 5. NAPI ÁLLAPOT  (New York-i kereskedési nap, heti limit, csúcsról számolt drawdown)
# =====================================================================================


def _default_state(day: dt.date) -> dict:
    return {"day": day.isoformat(), "week": iso_week(day), "trades": 0, "new_syms": [], "equity_open": None,
            "equity_open_src": None, "equity_week_open": None, "peak_equity": None}


def load_state() -> dict:
    """A mai állapot. Sérült fájlnál óvatos mód: a mai napra nincs több új vétel (a zárás engedett)."""
    with state_tx():
        today = ny_today()
        raw = _read_json(STATE_FILE, {})
        if raw is _CORRUPT:
            st = _default_state(today)
            st["trades"] = CFG.max_trades_per_day
            st["note"] = "sérült állapotfájl - a mai napra óvatos mód (nincs több új vétel)"
            journal("STATE_CORRUPT")
            _write_json(STATE_FILE, st)
            return st
        if raw.get("day") != today.isoformat():
            st = _default_state(today)
            st["peak_equity"] = raw.get("peak_equity")
            if raw.get("week") == st["week"]:
                st["equity_week_open"] = raw.get("equity_week_open")
            _write_json(STATE_FILE, st)
            return st
        for k, v in _default_state(today).items():
            raw.setdefault(k, v)
        return raw


def update_equity_marks(net_liq: Optional[float], prev_equity: Optional[float]) -> dict:
    """Nyitó érték: az IB előző napi tőkéje (ha megadja), különben a nap első lekérdezése."""
    with state_tx():
        st = load_state()
        if net_liq:
            if st.get("equity_open") is None:
                st["equity_open"] = prev_equity or net_liq
                st["equity_open_src"] = "IB előző napi tőke" if prev_equity else "a nap első lekérdezése"
            if st.get("equity_week_open") is None:
                st["equity_week_open"] = st["equity_open"]
            st["peak_equity"] = max(float(st.get("peak_equity") or 0.0), float(net_liq))
        _write_json(STATE_FILE, st)
        return dict(st)


def record_trade(sym: str, is_new: bool) -> None:
    with state_tx():
        st = load_state()
        st["trades"] = int(st.get("trades", 0)) + 1
        if is_new and sym not in st["new_syms"]:
            st["new_syms"].append(sym)
        _write_json(STATE_FILE, st)


def loss_metrics(acct: dict, st: dict, daily_pnl: Optional[float]) -> dict:
    nl = acct.get("net_liq_base")
    out = {"net_liq": nl, "day_ret": None, "day_src": None, "week_ret": None, "dd": None,
           "peak": st.get("peak_equity")}
    if not nl:
        return out
    if daily_pnl is not None and nl - daily_pnl > 0:
        out["day_ret"], out["day_src"] = daily_pnl / (nl - daily_pnl), "IB napi P/L"
    elif st.get("equity_open"):
        out["day_ret"], out["day_src"] = nl / st["equity_open"] - 1, st.get("equity_open_src") or "nyitó érték"
    if st.get("equity_week_open"):
        out["week_ret"] = nl / st["equity_week_open"] - 1
    if st.get("peak_equity"):
        out["dd"] = nl / st["peak_equity"] - 1
    return out


def _maybe_auto_kill(risk: dict) -> None:
    dd = risk.get("dd")
    if dd is not None and dd <= -CFG.max_drawdown_pct and not kill_active():
        activate_kill_file(f"automatikus: drawdown a csúcsról {dd * 100:.1f}% (limit -{CFG.max_drawdown_pct * 100:.0f}%)")

# =====================================================================================
# 6. ÁRADATOK  (IB elsődleges, Yahoo tartalék, csak lezárt napi gyertyák a gyorsítótárban)
# =====================================================================================


class Throttled(Exception):
    pass


class Pacer:
    """IB historikus-adat limit: <= 60 kérés / 10 perc. A munkaszálon NEM alszik hosszan (az blokkolná a
    vészműveleteket): ha betelt a keret, Throttled -> a többi szimbólum Yahoo-ról jön."""

    def __init__(self, max_calls: int = 50, window: float = 600.0, min_gap: float = 0.5):
        self.max_calls, self.window, self.min_gap = max_calls, window, min_gap
        self.t: deque = deque()
        self.last = 0.0
        self.lock = threading.Lock()

    def _prune(self, now: float) -> None:
        while self.t and now - self.t[0] > self.window:
            self.t.popleft()

    def full(self) -> bool:
        with self.lock:
            self._prune(time.monotonic())
            return len(self.t) >= self.max_calls

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            self._prune(now)
            if len(self.t) >= self.max_calls:
                raise Throttled("IB historikus-adat keret betelt (10 perces ablak)")
            gap = self.min_gap - (now - self.last)
            if gap > 0:
                time.sleep(gap)
            self.last = time.monotonic()
            self.t.append(self.last)


PACER = Pacer()


def _drop_partial(d: pd.DataFrame) -> pd.DataFrame:
    """A még le nem zárt mai napi gyertya kidobása (különben egész nap egy félnapos ár lenne a 'záróár')."""
    if d is None or len(d) == 0:
        return d
    now = ny_now()
    if d.index[-1].date() >= now.date() and now.time() < dt.time(16, 20):
        return d.iloc[:-1]
    return d


def _norm_frame(df: Optional[pd.DataFrame]) -> Optional[pd.DataFrame]:
    if df is None or len(df) == 0:
        return None
    d = df.copy()
    d.columns = [str(c).lower() for c in d.columns]
    if "close" not in d.columns:
        return None
    for c in ("open", "high", "low"):
        if c not in d.columns:
            d[c] = d["close"]
    if "volume" not in d.columns:
        d["volume"] = 0.0
    d = d[["open", "high", "low", "close", "volume"]].apply(pd.to_numeric, errors="coerce")
    d.index = pd.to_datetime(d.index)
    if getattr(d.index, "tz", None) is not None:
        d.index = d.index.tz_localize(None)
    d.index = d.index.normalize()
    d = d[~d.index.duplicated(keep="last")].sort_index().dropna(subset=["close"])
    d = d[d["close"] > 0]
    d = _drop_partial(d)
    return d if len(d) >= 30 else None


def _asof_key() -> str:
    n = ny_now()
    return f"{n:%Y%m%d}{'C' if n.time() >= dt.time(16, 20) else 'O'}"


def _cache_path(sym: str) -> Path:
    return CACHE_DIR / f"{sym}_{_asof_key()}.csv"


def load_cached(sym: str) -> Optional[pd.DataFrame]:
    p = _cache_path(sym)
    if not p.exists():
        return None
    try:
        return _norm_frame(pd.read_csv(p, index_col=0, parse_dates=True))
    except Exception:
        return None


def save_cache(sym: str, df: pd.DataFrame) -> None:
    try:
        ensure_dirs()
        for old in CACHE_DIR.glob(f"{sym}_*.csv"):
            if old != _cache_path(sym):
                old.unlink(missing_ok=True)
        df.to_csv(_cache_path(sym))
    except Exception:
        log.exception("cache mentési hiba")


def fetch_ib_one(ib, ibm, sym: str, duration: str = "5 Y") -> Optional[pd.DataFrame]:
    try:
        c = _qualify(ib, ibm, sym)
        if c is None:
            return None
        bars = ib.reqHistoricalData(c, endDateTime="", durationStr=duration, barSizeSetting="1 day",
                                    whatToShow="ADJUSTED_LAST", useRTH=True, formatDate=1)
        if not bars:
            return None
        df = pd.DataFrame({
            "open": [b.open for b in bars], "high": [b.high for b in bars], "low": [b.low for b in bars],
            "close": [b.close for b in bars], "volume": [b.volume for b in bars]},
            index=pd.to_datetime([b.date for b in bars]))
        return _norm_frame(df)
    except Exception as e:
        log.warning("IB adat hiba %s: %s", sym, e)
        return None


def fetch_ib_chunk(ib, ibm, syms: List[str]) -> Dict[str, pd.DataFrame]:
    out: Dict[str, pd.DataFrame] = {}
    for s in syms:
        try:
            PACER.wait()
        except Throttled as e:
            log.warning("%s", e)
            break
        df = fetch_ib_one(ib, ibm, s)
        if df is not None:
            out[s] = df
    return out


def _yf():
    try:
        import yfinance as yf
        return yf
    except ImportError as e:
        raise ImportError("yfinance (pip install yfinance)") from e


def fetch_yahoo(symbols: List[str], period: str = "5y") -> Dict[str, pd.DataFrame]:
    """Egyetlen kötegelt letöltés (osztalékkal és splittel korrigált, mint az IB ADJUSTED_LAST)."""
    out: Dict[str, pd.DataFrame] = {}
    if not symbols:
        return out
    yf = _yf()
    raw = None
    for attempt in range(3):
        try:
            raw = yf.download(list(symbols), period=period, interval="1d", auto_adjust=True,
                              group_by="ticker", progress=False, threads=True)
            break
        except Exception as e:
            log.warning("Yahoo letöltési hiba (%s. próba): %s", attempt + 1, e)
            time.sleep(2 * (attempt + 1))
    if raw is None or len(raw) == 0:
        return out
    if isinstance(raw.columns, pd.MultiIndex):
        lvl0 = list(raw.columns.get_level_values(0))
        lvl1 = list(raw.columns.get_level_values(1))
        for s in symbols:
            sub = None
            if s in lvl0:
                sub = raw[s]
            elif s in lvl1:
                sub = raw.xs(s, axis=1, level=1)
            f = _norm_frame(sub.dropna(how="all")) if sub is not None else None
            if f is not None:
                out[s] = f
    else:
        f = _norm_frame(raw)
        if f is not None and len(symbols) == 1:
            out[symbols[0]] = f
    return out


YAHOO_CHUNK = 100          # v5.2: az S&P 500 univerzumot több kötegben töltjük le a Yahoo-ról


def load_prices(symbols: List[str], use_ib: bool = True, progress=None, chunk: int = 8
                ) -> Tuple[Dict[str, pd.DataFrame], Dict[str, str]]:
    """({szimbólum: DataFrame}, {szimbólum: forrás}). Az IB-letöltés kis adagokban fut, hogy közben más
    (pl. vész-) művelet is sorra kerülhessen a munkaszálon."""
    data: Dict[str, pd.DataFrame] = {}
    src: Dict[str, str] = {}
    missing: List[str] = []
    for s in dict.fromkeys(symbols):
        c = load_cached(s)
        if c is not None:
            data[s], src[s] = c, "cache"
        else:
            missing.append(s)
    if missing and use_ib and CFG.data_source in ("auto", "ib"):
        got_any = False
        for i in range(0, len(missing), chunk):
            part = missing[i:i + chunk]
            try:
                got = ib_job(lambda ib, ibm, p=part: fetch_ib_chunk(ib, ibm, p), wait=max(60.0, 12.0 * len(part)))
            except Exception as e:
                log.warning("IB adatletöltés megszakadt: %s", e)
                break
            for s, df in got.items():
                data[s], src[s] = df, "IBKR"
                save_cache(s, df)
            got_any = got_any or bool(got)
            if progress:
                progress(f"árfolyamok (IBKR): {min(i + chunk, len(missing))}/{len(missing)}")
            if (not got_any and CFG.data_source == "auto") or PACER.full():
                break
    rest = [s for s in missing if s not in data]
    if rest and CFG.data_source in ("auto", "yahoo"):
        if progress:
            progress(f"árfolyamok (Yahoo): {len(rest)} szimbólum")
        try:
            for i in range(0, len(rest), YAHOO_CHUNK):
                if i:
                    time.sleep(1.0)
                    if progress:
                        progress(f"árfolyamok (Yahoo): {i}/{len(rest)}")
                for s, df in fetch_yahoo(rest[i:i + YAHOO_CHUNK]).items():
                    data[s], src[s] = df, "Yahoo"
                    save_cache(s, df)
        except ImportError:
            if CFG.data_source == "yahoo" or not data:
                raise
            log.warning("yfinance nincs telepítve - %d szimbólum adat nélkül", len(rest))
    return data, src

# =====================================================================================
# 7. INDIKÁTOROK, JELZÉS, KORRELÁCIÓ
# =====================================================================================


def atr(df: pd.DataFrame, n: int = 14) -> float:
    """Valódi ATR (true range: a gap-eket is számolja)."""
    h, l, c = df["high"].values, df["low"].values, df["close"].values
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum.reduce([h - l, np.abs(h - pc), np.abs(l - pc)])
    return float(pd.Series(tr).ewm(alpha=1 / n, adjust=False).mean().iloc[-1])


def _ewma_var(x: np.ndarray, lam: float = 0.94) -> float:
    v = float(np.var(x[:20])) if len(x) >= 20 else float(np.var(x))
    for r in x:
        v = lam * v + (1 - lam) * r * r
    return v


def dollar_vol20(df: pd.DataFrame) -> float:
    return float((df["close"] * df["volume"]).tail(20).mean())


def momentum_metrics(close, skip: int = 21, lookback: int = 252) -> Optional[dict]:
    """12-1 hónapos momentum, éves volatilitás, kockázattal korrigált momentum, trend (SMA200)."""
    c = np.asarray(close, float)
    if len(c) < lookback + 8:
        return None
    mom = c[-1 - skip] / c[-1 - lookback] - 1.0
    lr = np.diff(np.log(c[-(lookback + 1):]))
    vol = float(lr.std(ddof=1) * math.sqrt(252))
    s200 = float(np.mean(c[-200:]))
    mom12 = c[-1] / c[-253] - 1.0 if len(c) >= 253 else float("nan")
    return {"mom": float(mom), "vol": vol, "ram": float(mom / vol) if vol > 0 else float("nan"),
            "sma200": s200, "trend_ok": bool(c[-1] > s200), "last": float(c[-1]), "mom12": float(mom12)}


def rank_universe(data: Dict[str, pd.DataFrame], sectors: Dict[str, str]) -> pd.DataFrame:
    """Mai rangsor: z-pontszám a profil szerinti jelre (ram: kockázattal korrigált, mom: nyers 12-1 momentum),
    CSAK a likvid papírok között."""
    cols = ["symbol", "sector", "price", "mom", "vol", "ram", "score", "mom12", "abs_ok", "trend_ok", "dollar_vol",
            "liquid", "z"]
    rows = []
    for s, df in data.items():
        if s == BENCH and s not in sectors:
            continue
        m = momentum_metrics(df["close"].values)
        if not m or not np.isfinite(m["ram"]):
            continue
        sc = m["mom"] if CFG.signal == "mom" else m["ram"]
        if not np.isfinite(sc):
            continue
        dv = dollar_vol20(df)
        rows.append({"symbol": s, "sector": sectors.get(s, "Ismeretlen"), "price": m["last"], "mom": m["mom"],
                     "vol": m["vol"], "ram": m["ram"], "score": sc, "mom12": m["mom12"],
                     "abs_ok": bool(np.isfinite(m["mom12"]) and m["mom12"] > 0), "trend_ok": m["trend_ok"],
                     "dollar_vol": dv, "liquid": bool(m["last"] >= CFG.min_price and dv >= CFG.min_dollar_vol)})
    if not rows:
        return pd.DataFrame(columns=cols)
    t = pd.DataFrame(rows)
    liq = t["liquid"].values.astype(bool)
    mu, sd = t.loc[liq, "score"].mean(), t.loc[liq, "score"].std(ddof=0)
    if sd and np.isfinite(sd) and sd > 0:
        t["z"] = np.where(liq, (t["score"] - mu) / sd, np.nan)
    else:
        t["z"] = np.where(liq, 0.0, np.nan)
    return t.sort_values("z", ascending=False, na_position="last").reset_index(drop=True)


def eligible_rank(rank: pd.DataFrame, c: Optional["Config"] = None) -> pd.DataFrame:
    """A vételre szóba jöhető papírok a profil szűrőivel: likvid, (ha be van kapcsolva) SMA200 felett és pozitív
    12 havi hozamú. A sorrend a rangsoré marad."""
    c = c or CFG
    if not len(rank):
        return rank
    ok = rank["liquid"].astype(bool) & rank["z"].notna()
    if c.trend_filter:
        ok &= rank["trend_ok"].astype(bool)
    if c.abs_mom_filter and "abs_ok" in rank.columns:
        ok &= rank["abs_ok"].astype(bool)
    return rank[ok]


def market_regime(data: Dict[str, pd.DataFrame]) -> dict:
    df = data.get(BENCH)
    if df is None or len(df) < 210:
        return {"ok": False, "known": False, "text": "A piaci index (SPY) adata nem elérhető - a modell nem javasol vételt."}
    c = df["close"].values
    s200 = float(np.mean(c[-200:]))
    ok = bool(c[-1] > s200)
    return {"ok": ok, "known": True, "spy": float(c[-1]), "sma200": s200,
            "text": f"SPY {c[-1]:.2f} {'>' if ok else '<='} SMA200 {s200:.2f} -> "
                    + ("kockázatvállalós (long engedett)" if ok else "védekező (nincs új vétel)")}


def _week_end_mask(idx: pd.DatetimeIndex) -> np.ndarray:
    """A hét utolsó kereskedési napja: a következő nap már másik hétre esik; a legutolsó napnál a péntek."""
    if not len(idx):
        return np.zeros(0, bool)
    wk = idx.to_period("W")
    out = np.r_[np.asarray(wk[1:] != wk[:-1]), False]
    d = idx[-1].date()
    rest = [d + dt.timedelta(days=k) for k in range(1, 5 - d.weekday())] if d.weekday() < 4 else []
    out[-1] = d.weekday() >= 4 or all(x in NYSE_HOLIDAYS for x in rest)   # pl. nagypéntek előtti csütörtök
    return out


def lev_state_series(data: Dict[str, pd.DataFrame], c: Optional["Config"] = None) -> Optional[pd.Series]:
    """A tőkeáttételes rész napi célállapota (True = risk-on ETF, False = risk-off ETF) a záróárakból, csak a t. napig
    ismert adattal: a trend a legutóbbi heti ellenőrzéskor (a hét utolsó kereskedési napján) az összes jelpapír
    SMA50 > SMA200 feltétele; a volatilitás-fék naponta él (20 napos vol > k × a 756 napos mediánja -> risk-off).
    None, ha nincs elég adat."""
    c = c or CFG
    sig = [x.strip().upper() for x in (c.lev_signal or "").split(",") if x.strip()]
    if not sig or any(x not in data or len(data[x]) < 210 for x in sig):
        return None
    closes = pd.DataFrame({x: data[x]["close"] for x in sig}).sort_index().ffill(limit=3).dropna()
    if len(closes) < 210:
        return None
    up = pd.Series(True, index=closes.index)
    for x in sig:
        s50, s200 = closes[x].rolling(50).mean(), closes[x].rolling(200).mean()
        up &= (s50 > s200) & s200.notna()
    we = _week_end_mask(closes.index)
    trend = up.where(we).ffill().fillna(False).astype(bool)        # az utolsó heti ellenőrzés állapota
    if c.lev_vol_brake > 0:
        u = c.lev_underlying.strip().upper()
        if u not in data:
            return None
        lr = np.log(data[u]["close"]).diff()
        v20 = lr.rolling(20, min_periods=20).std() * math.sqrt(252)
        med = v20.rolling(756, min_periods=180).median()
        brake = (v20 > c.lev_vol_brake * med).reindex(closes.index).fillna(False).astype(bool)
        trend = trend & ~brake
    return trend


def lev_status(data: Dict[str, pd.DataFrame], c: Optional["Config"] = None) -> dict:
    """A tőkeáttételes rész mai célja a legutolsó lezárt nap alapján, szöveges indoklással."""
    c = c or CFG
    st = lev_state_series(data, c)
    if st is None or not len(st):
        return {"known": False, "on": False, "target": None,
                "text": f"a jelhez kevés adat ({c.lev_signal}) - óvatosságból nincs új tőkeáttételes vétel"}
    on = bool(st.iloc[-1])
    sig = [x.strip().upper() for x in c.lev_signal.split(",") if x.strip()]
    parts = []
    for x in sig:
        cl = data[x]["close"]
        parts.append(f"{x} SMA50 {cl.tail(50).mean():.2f} {'>' if cl.tail(50).mean() > cl.tail(200).mean() else '<='} "
                     f"SMA200 {cl.tail(200).mean():.2f}")
    txt = (f"{'RISK-ON' if on else 'RISK-OFF'} ({st.index[-1].date()}): " + "; ".join(parts)
           + " (a trend a hét utolsó záróárán dől el)")
    if c.lev_vol_brake > 0 and c.lev_underlying in data:
        lr = np.log(data[c.lev_underlying]["close"]).diff()
        v20 = lr.rolling(20, min_periods=20).std() * math.sqrt(252)
        med = v20.rolling(756, min_periods=180).median()
        if np.isfinite(v20.iloc[-1]) and np.isfinite(med.iloc[-1]):
            txt += (f"; vol-fék: {c.lev_underlying} 20 napos vol {v20.iloc[-1] * 100:.0f}% vs. "
                    f"{c.lev_vol_brake:g}× medián {c.lev_vol_brake * med.iloc[-1] * 100:.0f}%")
    return {"known": True, "on": on, "target": c.lev_on if on else c.lev_off, "text": txt}


def max_correlation(sym: str, others: List[str], data: Dict[str, pd.DataFrame], window: int = 126
                    ) -> Tuple[Optional[float], Optional[str]]:
    """A jelölt legnagyobb korrelációja (napi log-hozam, ~6 hónap) a meglévő / tervezett pozíciókkal."""
    if sym not in data:
        return None, None
    r0 = np.log(data[sym]["close"]).diff()
    best: Tuple[Optional[float], Optional[str]] = (None, None)
    for o in dict.fromkeys(others):
        if o == sym or o not in data:
            continue
        j = pd.concat([r0, np.log(data[o]["close"]).diff()], axis=1, join="inner").dropna().tail(window)
        if len(j) < 40:
            continue
        c = float(j.iloc[:, 0].corr(j.iloc[:, 1]))
        if np.isfinite(c) and (best[0] is None or c > best[0]):
            best = (c, o)
    return best

# =====================================================================================
# 8. KÖLTSÉGEK
# =====================================================================================


def commission_usd(shares: float, price: float, cfg: Optional[Config] = None) -> float:
    """IBKR Pro részvényjutalék (közelítés). Fixed: 0.005 USD/db, min. 1 USD, max. a megbízás 1%-a.
    Tiered: 0.0035 USD/db, min. 0.35 USD, max. 1%, plusz becsült tőzsdei/klíring díj (~0.003 USD/db)."""
    c = cfg or CFG
    if shares <= 0:
        return 0.0
    if c.pricing == "tiered":
        return min(max(0.35, 0.0035 * shares), c.commission_max_pct * shares * price) + 0.003 * shares
    return min(max(c.commission_min, c.commission_per_share * shares), c.commission_max_pct * shares * price)


def option_commission_usd(contracts: float, premium: float) -> float:
    """IBKR Pro amerikai opció: 0.65 USD/kontraktus (prémium >= 0.10), 0.50 (0.05-0.10), 0.25 (< 0.05),
    min. 1 USD megbízásonként (a tőzsdei díjak nélkül)."""
    if contracts <= 0:
        return 0.0
    per = 0.65 if premium >= 0.10 else (0.50 if premium >= 0.05 else 0.25)
    return max(1.0, per * contracts)


def round_trip_cost_frac(price: float, shares: Optional[int] = None, cfg: Optional[Config] = None) -> float:
    """Körbejárási költség a pozícióérték arányában (csúszás + jutalék). Kis pozíciónál a minimumjutalék dominál."""
    c = cfg or CFG
    slip = 2 * c.slippage_bps_side / 1e4
    if shares:
        return slip + 2 * commission_usd(shares, price, c) / (shares * price)
    return slip + 2 * (c.cost_bps_side - c.slippage_bps_side) / 1e4

# =====================================================================================
# 9. BACKTEST + KAPU  (1 napos végrehajtási késleltetés, paraméter-robusztusság)
# =====================================================================================


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def perf_metrics(r) -> dict:
    r = np.asarray(r, float)
    r = r[np.isfinite(r)]
    n = len(r)
    if n < 30 or np.std(r, ddof=1) == 0:
        return {"n": n, "sharpe": 0.0, "cagr": 0.0, "vol": 0.0, "maxdd": 0.0, "psr": 0.0, "skew": 0.0, "kurt": 3.0}
    mu, sd = r.mean(), r.std(ddof=1)
    sr_d = mu / sd
    eq = np.cumprod(1 + r)
    cagr = eq[-1] ** (252.0 / n) - 1
    dd = float((eq / np.maximum.accumulate(eq) - 1).min())
    z = (r - mu) / sd
    skew, kurt = float(np.mean(z ** 3)), float(np.mean(z ** 4))
    denom = 1 - skew * sr_d + (kurt - 1) / 4 * sr_d ** 2
    psr = _norm_cdf(sr_d * math.sqrt(n - 1) / math.sqrt(denom)) if denom > 0 else 0.0
    return {"n": n, "sharpe": float(sr_d * math.sqrt(252)), "cagr": float(cagr), "vol": float(sd * math.sqrt(252)),
            "maxdd": dd, "psr": float(psr), "skew": skew, "kurt": kurt}


def _bt_returns(closes: pd.DataFrame, rv: np.ndarray, reg_v: np.ndarray, top_n: int, skip: int, lookback: int,
                lag: int, cost: float, signal: str = "ram", trend_filter: bool = True,
                abs_mom: bool = False) -> Tuple[np.ndarray, List[float]]:
    """A jel az i. nap záróárán születik, a pozíció az (i+lag). nap záróárán nyílik."""
    lr = np.log(closes).diff()
    mom = closes.shift(skip) / closes.shift(lookback) - 1
    vol = lr.rolling(lookback).std() * math.sqrt(252)
    ram = (mom / vol).replace([np.inf, -np.inf], np.nan).values
    if signal == "mom":
        ram = mom.replace([np.inf, -np.inf], np.nan).values
    trend = (closes > closes.rolling(200).mean()).values if trend_filter else np.ones(closes.shape, bool)
    if abs_mom:
        trend = trend & ((closes / closes.shift(252) - 1) > 0).values
    n, m = closes.shape
    port = np.full(n, np.nan)
    w_prev = np.zeros(m)
    turns: List[float] = []
    reb = CFG.rebalance_days
    for i in range(lookback + 1, n - 1 - lag, reb):
        target = np.zeros(m)
        if reg_v[i]:
            row = ram[i]
            idx = np.flatnonzero(trend[i] & np.isfinite(row))
            if idx.size:
                picks = idx[np.argsort(-row[idx], kind="stable")[:top_n]]
                target[picks] = 1.0 / top_n
        a, b = i + lag + 1, min(i + lag + 1 + reb, n)
        daily = rv[a:b] @ target
        turn = float(np.abs(target - w_prev).sum())
        turns.append(turn)
        if daily.size:
            daily[0] -= turn * cost
        port[a:b] = daily
        w_prev = target
    return port, turns


def backtest_momentum(data: Dict[str, pd.DataFrame], sectors: Dict[str, str], top_n: Optional[int] = None,
                      skip: int = 21, lookback: int = 252, lag: Optional[int] = None, robustness: bool = True,
                      cfg: Optional[Config] = None) -> dict:
    """Havi újrasúlyozású top-N momentum, nettó költséggel, késleltetett végrehajtással.
    A kapu a JEL minőségét ellenőrzi (100%-ban befektetett portfólió); az élő méretezés ennél óvatosabb.
    A jel és a szűrők a profil szerintiek (cfg, alapból az aktív profil)."""
    c = cfg or CFG
    top_n = int(top_n or c.top_n)
    lag = c.exec_lag_days if lag is None else int(lag)
    sigkw = dict(signal=c.signal, trend_filter=c.trend_filter, abs_mom=c.abs_mom_filter)
    syms = [s for s in data if s in sectors and s != BENCH]
    if len(syms) < 12:
        return {"ok": False, "reason": f"kevés szimbólum a backtesthez ({len(syms)} < 12)"}
    closes = pd.DataFrame({s: data[s]["close"] for s in syms}).sort_index().ffill(limit=3).dropna(how="all")
    need = lookback + 21 * 12 + 5
    if len(closes) < need:
        return {"ok": False, "reason": f"kevés történeti adat ({len(closes)} nap, kell >= {need})"}
    rets = closes.pct_change()
    rv = np.nan_to_num(rets.values)
    if BENCH in data and c.regime_filter and not c.regime_half:
        sp = data[BENCH]["close"].reindex(closes.index).ffill()
        reg_v = (sp > sp.rolling(200).mean()).values.astype(bool)
    else:
        reg_v = np.ones(len(closes), bool)
    cost = c.cost_bps_side / 1e4
    port, turns = _bt_returns(closes, rv, reg_v, top_n, skip, lookback, lag, cost, **sigkw)
    idx = np.where(np.isfinite(port))[0]
    if len(idx) < 250:
        return {"ok": False, "reason": "túl rövid teszt-időszak"}
    sl = slice(idx[0], idx[-1] + 1)
    strat = np.nan_to_num(port[sl])
    ew = np.nan_to_num(rets.mean(axis=1).values[sl])       # napi újrasúlyozott, költség nélküli: szigorú viszonyítás
    spy_r = None
    if BENCH in data:
        spy_r = np.nan_to_num(data[BENCH]["close"].reindex(closes.index).ffill().pct_change().values[sl])
    dates = closes.index[sl]
    ms, me = perf_metrics(strat), perf_metrics(ew)
    msp = perf_metrics(spy_r) if spy_r is not None else None
    roll = pd.Series(np.log1p(strat) - np.log1p(ew)).rolling(252).sum().dropna()
    pos_share = float((roll > 0).mean()) if len(roll) else 0.0
    excess_cagr = ms["cagr"] - me["cagr"]
    grid: List[dict] = []
    robust = None
    if robustness:
        for tn in (3, 5, 8, 10):
            for sk in (10, 21, 30):
                pr, _ = _bt_returns(closes, rv, reg_v, tn, sk, lookback, lag, cost, **sigkw)
                pm = perf_metrics(np.nan_to_num(pr[sl]))
                grid.append({"top_n": tn, "skip": sk, "sharpe": pm["sharpe"], "excess": pm["cagr"] - me["cagr"]})
        robust = float(np.mean([(g["sharpe"] >= 0.3 and g["excess"] > 0) for g in grid]))
    checks = [
        ("Elég hosszú teszt (>= 500 nap)", ms["n"] >= 500, f"{ms['n']} nap"),
        ("Nettó Sharpe >= 0.5", ms["sharpe"] >= 0.5, f"{ms['sharpe']:.2f}"),
        ("Valószínűségi Sharpe (PSR) >= 0.90", ms["psr"] >= 0.90, f"{ms['psr']:.2f}"),
        ("Többlethozam > 0 az egyenlő súlyú univerzumhoz képest", excess_cagr > 0, f"{excess_cagr * 100:+.1f} %/év"),
        ("Pozitív gördülő 1 éves ablakok aránya >= 60%", pos_share >= 0.60, f"{pos_share * 100:.0f}%"),
        ("Max drawdown jobb, mint -35%", ms["maxdd"] > -0.35, f"{ms['maxdd'] * 100:.1f}%"),
    ]
    if robust is not None:
        checks.append(("Paraméter-robusztusság: a 12 szomszédos beállítás >= 67%-a jó (Sharpe >= 0.3 és többlethozam > 0)",
                       robust >= 0.67, f"{robust * 100:.0f}%"))
    curves = {"Stratégia (nettó)": pd.Series(np.cumprod(1 + strat), index=dates),
              "Egyenlő súlyú univerzum": pd.Series(np.cumprod(1 + ew), index=dates)}
    if spy_r is not None:
        curves["SPY"] = pd.Series(np.cumprod(1 + spy_r), index=dates)
    notes = [
        SURVIVORSHIP_WARNING,
        SURVIVORSHIP_DETAIL,
        f"Univerzum: {universe_source()}; a tesztben {len(syms)} papír.",
        f"Végrehajtás {lag} nap késleltetéssel a jel után; költség {c.cost_bps_side:.0f} bp/oldal.",
        f"A teszt 100%-ban befektetett top-{top_n} portfóliót mér. Élesben egy pozíció max. "
        f"{c.max_position_pct * 100:.0f}%, összesen max. {c.max_total_exposure_pct * 100:.0f}%, stop: {stop_text(c)}: "
        "a kapu a JEL minőségét ellenőrzi, nem a méretezést.",
    ]
    return {"ok": True, "strategy": ms, "equal_weight": me, "spy": msp, "pos_share": pos_share, "excess_cagr": excess_cagr,
            "checks": checks, "passed": all(c[1] for c in checks), "curves": curves, "grid": grid, "robust": robust,
            "avg_turnover": float(np.mean(turns)) if turns else 0.0, "n_symbols": len(syms), "lag": lag,
            "notes": notes, "start": str(dates[0].date()), "end": str(dates[-1].date())}

# =====================================================================================
# 10. MONTE CARLO (blokk-bootstrap) + KELLY + MÉRETEZÉS
# =====================================================================================


def kelly_from_returns(ret: np.ndarray, f_max: float = 1.0) -> Tuple[float, float]:
    """Folytonos Kelly a szimulált nettó hozameloszlásból: f* = argmax E[log(1 + f·r)]."""
    ret = np.asarray(ret, float)
    fs = np.linspace(0.0, f_max, 201)
    g = np.log1p(np.clip(np.outer(fs, ret), -0.999999, None)).mean(axis=1)
    k = int(np.argmax(g))
    return (float(fs[k]), float(g[k])) if g[k] > 0 else (0.0, 0.0)


def monte_carlo(close, atr_value: float, days: Optional[int] = None, sims: Optional[int] = None,
                stop_mult: Optional[float] = None, seed: Optional[int] = None, cost_rt: Optional[float] = None,
                block: Optional[int] = None, return_final: bool = False) -> dict:
    """Blokk-bootstrap Monte Carlo log-hozamokból (a blokkok megőrzik a rövid távú vol-klasztereket).
    A drift a saját 1 éves átlag (25%) és egy mérsékelt előzetes feltevés (75%) keveréke; a -0.5σ² tag
    egyszer szerepel. FIGYELEM: így a méretezést főleg a volatilitás hajtja, nem a momentum-jel."""
    days = int(days or CFG.horizon_days)
    sims = int(sims or CFG.sims)
    explicit_stop = stop_mult is not None
    stop_mult = CFG.atr_stop_mult if stop_mult is None else stop_mult
    c = np.asarray(close, float)
    c = c[np.isfinite(c) & (c > 0)]
    if len(c) < 60:
        raise ValueError("kevés adat a szimulációhoz (< 60 nap)")
    s0 = float(c[-1])
    lr = np.diff(np.log(c))[-252:]
    n = len(lr)
    m, s = float(lr.mean()), float(lr.std(ddof=1))
    sig = math.sqrt(0.5 * _ewma_var(lr) + 0.5 * s * s)          # vol-előrejelzés: EWMA + 1 éves minta
    resid = (lr - m) / s * sig if s > 0 else np.zeros(n)
    prior = CFG.mu_prior / 252.0 - 0.5 * sig * sig
    m_used = CFG.drift_weight * m + (1 - CFG.drift_weight) * prior
    rng = np.random.default_rng(seed)
    bl = max(1, min(int(block or CFG.block_len), n // 4))
    nb = -(-days // bl)
    starts = rng.integers(0, n - bl + 1, size=(sims, nb))
    idx = (starts[:, :, None] + np.arange(bl)[None, None, :]).reshape(sims, nb * bl)[:, :days]
    incr = resid[idx] + m_used
    paths = np.empty((sims, days + 1))
    paths[:, 0] = s0
    paths[:, 1:] = s0 * np.exp(np.cumsum(incr, axis=1))
    a = _fnum(atr_value)
    if not a or a <= 0:
        a = s0 * sig                                              # tartalék: 1 napi szórás
    stop = max(s0 - stop_mult * a, 0.5 * s0)
    if not explicit_stop and CFG.stop_mode == "pct":
        stop = default_stop(s0, a)
    below = paths[:, 1:] <= stop
    hit = below.any(axis=1)
    first = below.argmax(axis=1)
    exit_px = np.where(hit, paths[np.arange(sims), first + 1], paths[:, -1])   # óvatos: a záróár-áttörésen
    cost = round_trip_cost_frac(s0) if cost_rt is None else cost_rt
    ret = exit_px / s0 - 1.0 - cost
    final = paths[:, -1]
    fr = final / s0 - 1.0
    k_full, k_growth = kelly_from_returns(ret)
    wins, losses = ret[ret > 0], ret[ret <= 0]
    var5 = float(np.percentile(fr, 5))
    es95 = float(fr[fr <= var5].mean()) if (fr <= var5).any() else var5
    out = {
        "s0": s0, "stop": float(stop), "atr": float(a), "days": days, "sims": sims, "block": bl,
        "sigma_ann": float(sig * math.sqrt(252)), "drift_ann_used": float(m_used * 252), "drift_ann_sample": float(m * 252),
        "p_up": float((final > s0).mean()), "mean_ret": float(fr.mean()), "median_ret": float(np.median(fr)),
        "var5": var5, "es95": es95, "p_stop": float(hit.mean()),
        "exp_net": float(ret.mean()), "p_win_net": float((ret > 0).mean()),
        "avg_win": float(wins.mean()) if len(wins) else 0.0, "avg_loss": float(losses.mean()) if len(losses) else 0.0,
        "kelly_full": k_full, "kelly_growth": k_growth, "cost_rt": float(cost),
        "final_pct": {q: float(np.percentile(final, q)) for q in (2.5, 16, 50, 84, 97.5)},
        "bands": {q: np.percentile(paths, q, axis=0) for q in (5, 25, 50, 75, 95)},
        "sample": paths[:60],
        "p_gain50": float((final >= 1.5 * s0).mean()), "p_loss30": float((final <= 0.7 * s0).mean()),
        "q95": float(np.percentile(fr, 95)), "q05": float(np.percentile(fr, 5)),
    }
    if return_final:
        out["final"] = final
    return out


def size_position(equity_usd: Optional[float], price: float, stop: float, kelly_full: float,
                  exposure_usd: float = 0.0, avail_usd: Optional[float] = None, cfg: Optional[Config] = None) -> dict:
    """A legszigorúbb korlát nyer: Kelly (ha a profilban korlát), kockázat/trade (a jutalékkal együtt), max pozíció,
    egyenlő súly, összkitettség, fedezet, megbízásonkénti USD-limit. Az exposure_usd a meglévő + függő kitettség."""
    c = cfg or CFG
    if not equity_usd or equity_usd <= 0 or not price or price <= 0:
        return {"shares": 0, "value": 0.0, "frac": 0.0, "risk_usd": 0.0, "commission": 0.0,
                "binding": "érvénytelen tőke/ár", "constraints": {}}
    risk_ps = max(price - (stop or 0.0), 0.0)
    cap_risk = c.risk_per_trade_pct * equity_usd
    cands: Dict[str, float] = {}
    if c.kelly_cap:
        cands[f"{c.kelly_fraction:g}×Kelly"] = c.kelly_fraction * kelly_full
    cands.update({
        "kockázat/trade szabály": (c.risk_per_trade_pct * price / risk_ps) if risk_ps > 0 else 0.0,
        "max pozícióméret": c.max_position_pct,
        "egyenlő súly (top-N)": c.max_total_exposure_pct / max(1, c.top_n),
        "összkitettség-keret": max(0.0, c.max_total_exposure_pct - exposure_usd / equity_usd),
        "elérhető fedezet": (max(0.0, avail_usd) / equity_usd) if avail_usd is not None else float("inf"),
        "megbízásonkénti USD-limit": c.max_order_value_usd / equity_usd,
    })
    binding = min(cands, key=cands.get)
    frac = max(0.0, cands[binding])
    shares = int(math.floor(frac * equity_usd / price + 1e-9))

    def too_big(sh: int) -> bool:
        com = commission_usd(sh, price, c)
        return (sh * risk_ps + 2 * com > cap_risk * 1.0001 or sh * price > c.max_order_value_usd
                or (avail_usd is not None and sh * price + com > avail_usd + 1e-9))

    while shares > 0 and too_big(shares):
        shares -= 1
    value = shares * price
    com = commission_usd(shares, price, c)
    if shares == 0 and frac > 0 and price > frac * equity_usd:
        binding = f"{binding}: egy darab ({price:.2f} USD) drágább a keretnél ({frac * equity_usd:.0f} USD)"
    return {"shares": shares, "value": value, "frac": value / equity_usd,
            "risk_usd": shares * risk_ps + 2 * com if shares else 0.0, "commission": com,
            "binding": binding, "constraints": cands, "kelly_info": c.kelly_fraction * kelly_full}

# =====================================================================================
# 11. OPCIÓS VOLATILITÁSI PRÉMIUM, HÍREK, ELEMZŐI CÉLÁR, GYORSJELENTÉS (Yahoo - tájékoztató)
# =====================================================================================


def realized_vol_forecast(close) -> float:
    c = np.asarray(close, float)
    lr = np.diff(np.log(c))
    ew = math.sqrt(_ewma_var(lr[-252:])) * math.sqrt(252)
    hv60 = float(np.std(lr[-60:], ddof=1) * math.sqrt(252))
    return 0.5 * ew + 0.5 * hv60


def _atm_iv(calls: pd.DataFrame, puts: pd.DataFrame, spot: float) -> Optional[float]:
    vals = []
    for df in (calls, puts):
        if df is None or len(df) == 0:
            continue
        d = df[(df["impliedVolatility"] > 0.05) & (df["impliedVolatility"] < 5.0)]
        if "bid" in d.columns and "ask" in d.columns:
            d = d[(d["bid"] > 0) & (d["ask"] > 0)]
        if d.empty:
            continue
        row = d.iloc[(d["strike"] - spot).abs().argsort().iloc[:1]]
        vals.append(float(row["impliedVolatility"].iloc[0]))
    return float(np.mean(vals)) if vals else None


def vol_premium(symbol: str, close) -> dict:
    """30 napos ATM implied vol (két lejárat között interpolálva) vs. várható realizált vol.
    A pozitív különbség a szokásos 'biztosítási prémium' - NEM kockázatmentes edge."""
    out: Dict[str, Any] = {"ok": False, "note": ""}
    try:
        c = np.asarray(close, float)
        yf = _yf()
        tk = yf.Ticker(symbol)
        exps = list(tk.options or [])
        if not exps:
            out["note"] = "nincs opciós lánc"
            return out
        today = dt.date.today()
        cand = []
        for e in exps:
            try:
                d = (dt.date.fromisoformat(e) - today).days
            except ValueError:
                continue
            if d >= 7:
                cand.append((d, e))
        if not cand:
            out["note"] = "nincs >= 7 napos lejárat"
            return out
        spot = float(c[-1])
        lower = [x for x in cand if x[0] <= 30]
        upper = [x for x in cand if x[0] > 30]
        picks = ([max(lower)] if lower else []) + ([min(upper)] if upper else [])
        ivs = []
        for d, e in picks:
            ch = tk.option_chain(e)
            iv = _atm_iv(ch.calls, ch.puts, spot)
            if iv:
                ivs.append((d, iv))
        if not ivs:
            out["note"] = "az implied vol nem megbízható (piac zárva / nincs jegyzés)"
            return out
        if len(ivs) == 2 and ivs[1][0] != ivs[0][0]:
            (t1, v1), (t2, v2) = ivs
            var30 = v1 ** 2 * t1 + (v2 ** 2 * t2 - v1 ** 2 * t1) * (30 - t1) / (t2 - t1)
            iv30 = math.sqrt(max(var30, 1e-8) / 30)
        else:
            iv30 = ivs[0][1]
        rv = realized_vol_forecast(c)
        lr = np.diff(np.log(c))
        out.update({"ok": True, "iv30": iv30, "rv_forecast": rv, "hv60": float(np.std(lr[-60:], ddof=1) * math.sqrt(252)),
                    "premium": iv30 - rv, "ratio": iv30 / rv if rv > 0 else None})
        return out
    except Exception as e:
        out["note"] = f"nem elérhető: {type(e).__name__}"
        return out


def news_items(symbol: str, n: int = 3) -> List[str]:
    try:
        items = _yf().Ticker(symbol).news or []
    except Exception:
        return []
    out = []
    for it in items[: n * 2]:
        if not isinstance(it, dict):
            continue
        c = it.get("content") if isinstance(it.get("content"), dict) else None
        if c:                                           # új yfinance szerkezet
            title = c.get("title")
            pub = (c.get("provider") or {}).get("displayName") if isinstance(c.get("provider"), dict) else None
        else:                                           # régi szerkezet
            title, pub = it.get("title"), it.get("publisher")
        if title:
            out.append(f"{title}" + (f" ({pub})" if pub else ""))
        if len(out) >= n:
            break
    return out


def analyst_info(symbol: str) -> dict:
    try:
        info = _yf().Ticker(symbol).info or {}
    except Exception:
        return {}
    cur = _fnum(info.get("currentPrice")) or _fnum(info.get("regularMarketPrice")) or 0.0
    tgt = _fnum(info.get("targetMeanPrice")) or 0.0
    return {"upside": ((tgt - cur) / cur * 100) if cur > 0 and tgt > 0 else None, "price": cur or None,
            "target": tgt or None, "n_analysts": info.get("numberOfAnalystOpinions"), "sector": info.get("sector")}


_EARN_CACHE: Dict[str, Tuple[str, Optional[dt.date]]] = {}


def next_earnings(sym: str) -> Optional[dt.date]:
    """A következő gyorsjelentés dátuma (Yahoo, legjobb tudás szerint; None = nem ismert)."""
    key = ny_today().isoformat()
    hit = _EARN_CACHE.get(sym)
    if hit and hit[0] == key:
        return hit[1]
    res = None
    try:
        cal = _yf().Ticker(sym).calendar
        vals: list = []
        if isinstance(cal, dict):
            v = cal.get("Earnings Date")
            vals = list(v) if isinstance(v, (list, tuple)) else ([v] if v is not None else [])
        elif cal is not None and hasattr(cal, "loc"):
            try:
                vals = list(cal.loc["Earnings Date"].values)
            except Exception:
                vals = []
        today = ny_today()
        ds = []
        for v in vals:
            try:
                d = pd.Timestamp(v).date()
            except Exception:
                continue
            if d >= today:
                ds.append(d)
        res = min(ds) if ds else None
    except Exception:
        res = None
    _EARN_CACHE[sym] = (key, res)
    return res

# =====================================================================================
# 12. GRAFIKONOK ÉS PDF
# =====================================================================================


def _safe_name(name: str, default: str = "Jelentes") -> str:
    s = re.sub(r"[^\w\-]+", "_", str(name or "")).strip("._")[:80]
    return s or default


def chart_mc(sym: str, mc: dict) -> Optional[str]:
    try:
        ensure_dirs()
        fig = Figure(figsize=(9, 5))
        ax = fig.add_subplot(111)
        x = np.arange(mc["days"] + 1)
        for p in mc["sample"][:60]:
            ax.plot(x, p, lw=0.6, alpha=0.25, color="#8896ab")
        b = mc["bands"]
        ax.fill_between(x, b[5], b[95], alpha=0.12, color="#2b6cb0", label="5-95% sáv")
        ax.fill_between(x, b[25], b[75], alpha=0.22, color="#2b6cb0", label="25-75% sáv")
        ax.plot(x, b[50], color="#1a365d", lw=2, label="medián")
        ax.axhline(mc["stop"], color="#c53030", ls="--", lw=1.2, label=f"stop {mc['stop']:.2f}")
        ax.axhline(mc["s0"], color="#4a5568", ls=":", lw=1)
        ax.set_title(f"{sym} Monte Carlo ({mc['days']} nap, {mc['sims']} pálya, {mc['block']} napos blokkok)")
        ax.set_xlabel("kereskedési nap")
        ax.set_ylabel("ár (USD)")
        ax.grid(alpha=0.3)
        ax.legend(loc="upper left", fontsize=8)
        fig.tight_layout()
        path = CHART_DIR / f"{_safe_name(sym)}_monte_carlo_{ny_today():%Y%m%d}.png"
        fig.savefig(path, dpi=110)
        return str(path)
    except Exception:
        log.exception("Monte Carlo grafikon hiba")
        return None


def chart_backtest(curves: Dict[str, pd.Series]) -> Optional[str]:
    try:
        ensure_dirs()
        fig = Figure(figsize=(9, 4.5))
        ax = fig.add_subplot(111)
        for (name, s), col in zip(curves.items(), ("#1a365d", "#718096", "#c05621"), strict=False):
            ax.plot(s.index, s.values, label=name, lw=1.6 if name.startswith("Strat") else 1.1, color=col)
        ax.set_yscale("log")
        ax.set_title("Backtest: nettó vagyongörbe (log skála)")
        ax.grid(alpha=0.3, which="both")
        ax.legend(fontsize=8)
        fig.tight_layout()
        path = CHART_DIR / f"backtest_{ny_today():%Y%m%d}.png"
        fig.savefig(path, dpi=110)
        return str(path)
    except Exception:
        log.exception("backtest grafikon hiba")
        return None


_PDF_FONTS: Optional[Tuple[str, str]] = None


def _pdf_fonts() -> Tuple[str, str]:
    """Unicode TTF betűtípus (a Helvetica nem tud ő/ű betűt). A matplotlib saját DejaVu fontja mindig megvan."""
    global _PDF_FONTS
    if _PDF_FONTS:
        return _PDF_FONTS
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    win = os.environ.get("WINDIR", "C:/Windows")
    cands = [(f"{win}/Fonts/arial.ttf", f"{win}/Fonts/arialbd.ttf"),
             ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
             ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf")]
    try:
        mdir = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        cands.append((str(mdir / "DejaVuSans.ttf"), str(mdir / "DejaVuSans-Bold.ttf")))
    except Exception:
        pass
    for reg, bold in cands:
        if os.path.exists(reg):
            try:
                pdfmetrics.registerFont(TTFont("IBKRSans", reg))
                pdfmetrics.registerFont(TTFont("IBKRSans-Bold", bold if os.path.exists(bold) else reg))
                _PDF_FONTS = ("IBKRSans", "IBKRSans-Bold")
                return _PDF_FONTS
            except Exception:
                continue
    _PDF_FONTS = ("Helvetica", "Helvetica-Bold")
    return _PDF_FONTS


def build_pdf(path: Path, title: str, blocks: List[tuple]) -> str:
    """blocks: ("h", szöveg) | ("p", szöveg) | ("li", szöveg) | ("img", útvonal[, szélesség_cm]) |
    ("table", sorok) | ("space", pt) | ("pagebreak",)"""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    reg, bold = _pdf_fonts()
    esc = html.escape
    st_body = ParagraphStyle("b", fontName=reg, fontSize=9.5, leading=13)
    st_h1 = ParagraphStyle("h1", fontName=bold, fontSize=16, leading=20, spaceAfter=4)
    st_h2 = ParagraphStyle("h2", fontName=bold, fontSize=12, leading=16, spaceBefore=10, spaceAfter=4)
    st_small = ParagraphStyle("s", fontName=reg, fontSize=8, leading=10, textColor=colors.grey)
    st_cell = ParagraphStyle("c", fontName=reg, fontSize=7.5, leading=9.5)
    st_li = ParagraphStyle("li", parent=st_body, leftIndent=12, bulletIndent=2)
    story: list = [Paragraph(esc(title), st_h1),
                   Paragraph(esc(f"Készült: {dt.datetime.now():%Y-%m-%d %H:%M} | {mode_label()} | v{VERSION}"), st_small),
                   Spacer(1, 8)]
    def _img(path_, width_cm):
        img = Image(path_)
        w = width_cm * cm
        img.drawHeight = w * img.imageHeight / float(img.imageWidth)
        img.drawWidth = w
        return img

    skip = False
    for i, b in enumerate(blocks):
        if skip:
            skip = False
            continue
        kind = b[0]
        nxt = blocks[i + 1] if i + 1 < len(blocks) else None
        if kind == "h" and nxt and nxt[0] == "img" and nxt[1] and os.path.exists(nxt[1]):
            story.append(KeepTogether([Paragraph(esc(b[1]), st_h2), _img(nxt[1], nxt[2] if len(nxt) > 2 else 16.5)]))
            skip = True
        elif kind == "h":
            story.append(Paragraph(esc(b[1]), st_h2))
        elif kind == "p":
            story.append(Paragraph(esc(b[1]).replace("\n", "<br/>"), st_body))
        elif kind == "li":
            story.append(Paragraph(esc(b[1]), st_li, bulletText="•"))
        elif kind == "img":
            if b[1] and os.path.exists(b[1]):
                story.append(_img(b[1], b[2] if len(b) > 2 else 16.5))
        elif kind == "table" and b[1]:
            rows = [[Paragraph(esc(str(c)), st_cell) for c in r] for r in b[1]]
            t = Table(rows, repeatRows=1, hAlign="LEFT")
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                                   ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf2f7")),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story.append(t)
        elif kind == "space":
            story.append(Spacer(1, b[1] if len(b) > 1 else 6))
        elif kind == "pagebreak":
            story.append(PageBreak())
    ensure_dirs()
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                            topMargin=1.4 * cm, bottomMargin=1.4 * cm, title=title)
    doc.build(story)
    return str(path)

# =====================================================================================
# 13. KOCKÁZATI KAPU (vétel), ZÁRÁSI TERV, VÉDELEM-ELLENŐRZÉS
# =====================================================================================


def build_context(ib, ibm, symbol: Optional[str] = None, need_pnl: bool = True) -> dict:
    """Élő adatok a kapuhoz: számla, pozíciók piaci értéken, MINDEN nyitott megbízás, napi P/L, ár, piaci órák."""
    acct = get_account(ib)
    positions = get_positions(ib, acct, ibm)
    orders = get_open_orders(ib, acct)
    pnl = get_daily_pnl(ib, acct.get("account")) if need_pnl else None
    st = update_equity_marks(acct.get("net_liq_base"), acct.get("prev_equity_base"))
    risk = loss_metrics(acct, st, pnl)
    _maybe_auto_kill(risk)
    ctx: Dict[str, Any] = {"acct": acct, "positions": positions, "orders": orders, "state": st, "risk": risk,
                           "daily_pnl": pnl, "kill": kill_active(), "paper_ok": _paper_ok(acct)}
    if symbol:
        c = _qualify(ib, ibm, symbol)
        ctx["contract"] = c
        ctx["quote"] = get_quote(ib, c) if c is not None else {}
        details = None
        if c is not None:
            try:
                cds = ib.reqContractDetails(c)
                details = cds[0] if cds else None
            except Exception:
                details = None
        ctx["market_open"], ctx["market_note"] = market_status(details)
    return ctx


def exposure_info(ctx: dict) -> dict:
    """Kitettség piaci értéken (részvény + opciós prémium) és a függő vételi megbízások értéke."""
    held = {k: v for k, v in ctx["positions"].items() if v["qty"] != 0}
    held_usd, opt_usd, unknown = 0.0, 0.0, []
    for k, p in held.items():
        if p.get("value_usd") is None:
            unknown.append(k)
            continue
        held_usd += abs(p["value_usd"])
        if p.get("sec") == "OPT":
            opt_usd += abs(p["value_usd"])
    pend_usd, pend_opt_usd, pend_by_sym = 0.0, 0.0, {}
    for o in ctx["orders"]:
        if o["action"] != "BUY" or o["sec"] not in ("STK", "OPT"):
            continue
        px = o["lmt"] or o["aux"] or next((p["price"] for p in held.values() if p["symbol"] == o["symbol"]
                                           and p.get("sec") == o["sec"]), None) or 0.0
        if not px:
            unknown.append(f"{o['key'] if o.get('key') else o['symbol']} (függő BUY ár nélkül)")
        v = o["qty"] * px * (o.get("mult") or 1.0)
        pend_usd += v
        if o["sec"] == "OPT":
            pend_opt_usd += v
        pend_by_sym[o["symbol"]] = pend_by_sym.get(o["symbol"], 0.0) + v
    return {"held_usd": held_usd, "pending_usd": pend_usd, "pending_by_sym": pend_by_sym,
            "option_usd": opt_usd, "pending_option_usd": pend_opt_usd,
            "held_syms": {p["symbol"] for p in held.values()}, "pending_syms": set(pend_by_sym), "unknown": unknown}


def _account_checks(ctx: dict, sym: str, notional: float, risk_usd: float, r: List[str], w: List[str]) -> Optional[dict]:
    """Számlaszintű ellenőrzések vételhez (részvény és opció közös része). None = a számlaérték ismeretlen."""
    acct = ctx.get("acct") or {}
    eq = acct.get("equity_usd")
    if not eq or eq <= 0:
        r.append("a számlaérték (USD) nem ismert - nem lehet kockázatot számolni")
        return None
    st = ctx.get("state") or {}
    risk = ctx.get("risk") or {}
    if risk.get("day_ret") is None:
        r.append("a napi eredmény nem ismert - a veszteséglimit nem ellenőrizhető")
    elif risk["day_ret"] <= -CFG.max_daily_loss_pct:
        r.append(f"napi veszteséglimit elérve ({risk['day_ret'] * 100:.2f}% <= -{CFG.max_daily_loss_pct * 100:.1f}%)")
    if risk.get("week_ret") is not None and risk["week_ret"] <= -CFG.max_weekly_loss_pct:
        r.append(f"heti veszteséglimit elérve ({risk['week_ret'] * 100:.2f}% <= -{CFG.max_weekly_loss_pct * 100:.1f}%)")
    if risk.get("dd") is not None and risk["dd"] <= -CFG.max_drawdown_pct:
        r.append(f"drawdown a csúcsról {risk['dd'] * 100:.1f}% (limit -{CFG.max_drawdown_pct * 100:.0f}%)")
    if int(st.get("trades", 0)) >= CFG.max_trades_per_day:
        r.append(f"napi tradeszám-limit elérve ({CFG.max_trades_per_day})")
    ex = exposure_info(ctx)
    for k in ex["unknown"]:
        w.append(f"{k}: az érték nem ismert, a kitettség alulbecsült lehet")
    is_new = sym not in ex["held_syms"] and sym not in ex["pending_syms"]
    if is_new and len(st.get("new_syms") or []) >= CFG.max_new_per_day:
        r.append(f"ma már {len(st.get('new_syms') or [])} új pozíció nyílt (limit {CFG.max_new_per_day})")
    if notional > CFG.max_order_value_usd:
        r.append(f"a megbízás értéke {_f(notional, 0)} USD > {_f(CFG.max_order_value_usd, 0)} USD (egyedi limit)")
    if risk_usd > CFG.risk_per_trade_pct * eq * 1.0001:
        r.append(f"a lehetséges veszteség {_f(risk_usd, 0)} USD = a számla {risk_usd / eq * 100:.1f}%-a > "
                 f"{CFG.risk_per_trade_pct * 100:.1f}% (kockázat/trade szabály, a jutalékkal együtt)")
    cur = sum(p["value_usd"] for p in ctx["positions"].values() if p["symbol"] == sym and p.get("value_usd"))
    cur += ex["pending_by_sym"].get(sym, 0.0)
    if cur + notional > CFG.max_position_pct * eq * 1.0001:
        r.append(f"a(z) {sym} kitettség (meglévő + függő + új) a számla {(cur + notional) / eq * 100:.1f}%-a lenne, "
                 f"a maximum {CFG.max_position_pct * 100:.0f}%")
    tot = ex["held_usd"] + ex["pending_usd"] + notional
    if tot > CFG.max_total_exposure_pct * eq * 1.0001:
        r.append(f"az összkitettség (piaci érték + függő vételek + új) {tot / eq * 100:.1f}% lenne, a maximum "
                 f"{CFG.max_total_exposure_pct * 100:.0f}%")
    names = ex["held_syms"] | ex["pending_syms"] | {sym}
    if len(names) > CFG.max_positions:
        r.append(f"maximum {CFG.max_positions} pozíció engedett (a függő vételekkel együtt {len(names)} lenne)")
    sec = sector_of(sym)
    same = sorted(s for s in names if sector_of(s) == sec)
    if len(same) > CFG.max_per_sector:
        r.append(f"szektorlimit: '{sec}' szektorban {len(same)} papír lenne ({', '.join(same)}), max {CFG.max_per_sector}")
    avail = acct.get("avail_usd")
    if avail is None:
        w.append("az elérhető fedezet nem ismert")
    elif notional + ex["pending_usd"] > avail:
        r.append(f"nincs elég fedezet ({_f(avail, 0)} USD elérhető, függő vételekkel {_f(notional + ex['pending_usd'], 0)} USD kellene)")
    return ex


def _basic_checks(ctx: dict, sym: str, r: List[str]) -> None:
    acct = ctx.get("acct") or {}
    if ctx.get("kill"):
        r.append("KILL SWITCH aktív - új vétel tiltva (zárás továbbra is engedett)")
    if not SYMBOL_RE.match(sym):
        r.append(f"érvénytelen szimbólum: {sym!r}")
    if not ctx.get("paper_ok"):
        r.append("nem paper számla, és az éles kereskedés nincs engedélyezve (IBKR_ALLOW_LIVE=YES)")
    if CFG.paper_only:                               # v5.3: a kísérleti profilok élesben semmit nem vesznek
        ids = [acct["account"]] if acct.get("account") else list(acct.get("account_ids") or [])
        if is_live() or not ids or not all(str(a).upper().startswith("DU") for a in ids):
            r.append(f"a(z) '{CFG.risk_profile}' kísérleti profil csak PAPER számlán (DU... azonosító, paper port) "
                     f"vásárolhat (port {CFG.port}, számla {', '.join(map(str, ids)) or 'ismeretlen'})")
    if acct.get("account_problem"):
        r.append(acct["account_problem"])


def risk_check_buy(order: dict, ctx: dict, checks: Optional[dict] = None) -> Tuple[List[str], List[str]]:
    """Részvényvétel kapuja: (blokkoló okok, figyelmeztetések). Üres okok-lista = átment. Tiszta függvény."""
    r: List[str] = []
    w: List[str] = []
    checks = checks or {}
    sym = str(order.get("symbol", "")).upper().strip()
    qty, lim, stop = order.get("qty"), _fnum(order.get("limit")), (_fnum(order.get("stop"), 0.0) or 0.0)
    _basic_checks(ctx, sym, r)
    if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
        r.append("a darabszám pozitív egész kell legyen")
    if lim is None or lim <= 0:
        r.append("érvénytelen limitár")
    if r:
        return r, w
    if not (0 < stop < lim):
        r.append("védő stop kötelező: 0 < stop < limitár")
    elif stop < 0.5 * lim:
        r.append("a stop több mint 50%-kal a limitár alatt van")
    if ctx.get("contract") is None:
        r.append(f"ismeretlen szimbólum az IB-nél: {sym}")
        return r, w
    if not ctx.get("market_open"):
        r.append(f"a piac most zárva ({ctx.get('market_note', '')}) - új vétel csak kereskedési időben "
                 "(különben a DAY limit a nyitásig elavult áron várna)")
    q = ctx.get("quote") or {}
    ref = q.get("ask") or q.get("last")
    if not q.get("fresh") or not ref:
        r.append("nincs friss ár (csak előző záró) - a limitár nem ellenőrizhető")
    else:
        if abs(lim / ref - 1.0) > CFG.limit_tolerance:
            r.append(f"a limitár {lim:.2f} több mint {CFG.limit_tolerance * 100:.0f}%-kal eltér az aktuális ártól ({ref:.2f})")
        if q.get("spread") is not None and q["spread"] > CFG.max_spread_pct:
            r.append(f"túl széles bid-ask spread ({q['spread'] * 100:.2f}% > {CFG.max_spread_pct * 100:.2f}%)")
    if q.get("delayed"):
        w.append("késleltetett (15-20 perces) piaci adat alapján ellenőrizve")
    notional = qty * lim
    risk_usd = qty * max(lim - stop, 0.0) + 2 * commission_usd(qty, lim)
    if _account_checks(ctx, sym, notional, risk_usd, r, w) is None:
        return r, w
    c, other = checks.get("corr") or (None, None)
    if c is not None and c >= CFG.corr_max:
        r.append(f"túl magas korreláció: {c:.2f} a(z) {other} papírral (limit {CFG.corr_max:.2f})")
    adv = checks.get("adv_usd")
    if adv:
        if notional > CFG.max_adv_pct * adv:
            r.append(f"a megbízás a napi átlagforgalom {notional / adv * 100:.2f}%-a (limit {CFG.max_adv_pct * 100:.1f}%)")
    else:
        w.append("az átlagos napi forgalom nem ismert")
    e = checks.get("earnings")
    if e:
        try:
            days = (dt.date.fromisoformat(str(e)) - ny_today()).days
            if 0 <= days <= CFG.earnings_block_days:
                r.append(f"gyorsjelentés {e} ({days} nap múlva) - a gap átugorhatja a stopot")
            elif 0 <= days <= 7:
                w.append(f"gyorsjelentés {e} ({days} nap múlva): a gap átugorhatja a stopot")
        except ValueError:
            pass
    elif "earnings" in checks:
        w.append("a következő gyorsjelentés dátuma nem ismert")
    com = commission_usd(qty, lim)
    if notional > 0 and 2 * com / notional > 0.01:
        w.append(f"a jutalék oda-vissza a pozíció {2 * com / notional * 100:.1f}%-a (kis megbízás)")
    return r, w


def risk_check_option(order: dict, ctx: dict) -> Tuple[List[str], List[str]]:
    """Opcióvétel kapuja (csak long call / long put). A maximális veszteség a teljes prémium + jutalék."""
    r: List[str] = []
    w: List[str] = []
    sym = str(order.get("symbol", "")).upper().strip()
    n, lim = order.get("contracts"), _fnum(order.get("limit"))
    right, exp = str(order.get("right", "")).upper(), order.get("expiry")
    _basic_checks(ctx, sym, r)
    if not CFG.options_enabled:
        r.append(f"az opcióvásárlás a(z) '{CFG.risk_profile}' profilban tiltva (set_risk_profile('agressziv') kell hozzá)")
    if right not in ("C", "P"):
        r.append("a típus csak C (call) vagy P (put) lehet")
    if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
        r.append("a kontraktusszám pozitív egész kell legyen")
    if lim is None or lim <= 0:
        r.append("érvénytelen limitár")
    d = days_to_expiry(exp)
    if d is None:
        r.append(f"érvénytelen lejárat: {exp!r}")
    elif d < CFG.option_min_dte:
        r.append(f"a lejárat {d} nap múlva van (min. {CFG.option_min_dte}) - a lejárat közeli opció értéke gyorsan elolvad")
    if r:
        return r, w
    if ctx.get("contract") is None:
        r.append(f"az IB nem ismeri ezt az opciót: {opt_key(sym, exp, order.get('strike'), right)}")
        return r, w
    if not ctx.get("market_open"):
        r.append(f"a piac most zárva ({ctx.get('market_note', '')}) - opciót csak kereskedési időben veszünk")
    q = ctx.get("quote") or {}
    mult = float(ctx.get("mult") or 100.0)
    if not q.get("ask") or not q.get("bid"):
        r.append("nincs friss bid/ask az opcióra (opciós piaci adat kell az IB-ben) - a limitár nem ellenőrizhető")
    else:
        if lim > q["ask"] * (1 + CFG.limit_tolerance) + 0.011:
            r.append(f"a limitár {lim:.2f} a kínálati ár ({q['ask']:.2f}) fölött van - túlfizetés")
        if q.get("spread") is not None and q["spread"] > CFG.option_max_spread_pct:
            r.append(f"túl széles bid-ask spread az opción ({q['spread'] * 100:.0f}% > {CFG.option_max_spread_pct * 100:.0f}%)")
        if lim < q["bid"] * 0.9:
            w.append("a limitár jóval a bid alatt van - valószínűleg nem teljesül")
    if q.get("src") == "Yahoo":
        w.append("az opció ára a Yahoo-ról jön (késleltetett lehet)")
    oi = ctx.get("open_interest")
    if oi is not None and oi < CFG.option_min_oi:
        r.append(f"kevés nyitott kontraktus ({oi:g} < {CFG.option_min_oi}) - nehéz lehet kiszállni")
    premium = n * lim * mult
    com = option_commission_usd(n, lim)
    if _account_checks(ctx, sym, premium, premium + 2 * com, r, w) is None:
        return r, w
    eq = ctx["acct"]["equity_usd"]
    if premium + com > CFG.max_option_premium_pct * eq * 1.0001:
        r.append(f"a prémium {_f(premium + com, 0)} USD = a számla {(premium + com) / eq * 100:.1f}%-a > "
                 f"{CFG.max_option_premium_pct * 100:.0f}% (opció/ügylet)")
    ex = exposure_info(ctx)
    tot_opt = ex["option_usd"] + ex["pending_option_usd"] + premium
    if tot_opt > CFG.max_total_option_pct * eq * 1.0001:
        r.append(f"az összes opciós prémium a számla {tot_opt / eq * 100:.0f}%-a lenne (max {CFG.max_total_option_pct * 100:.0f}%)")
    w.append(f"a teljes befizetett prémium ({_f(premium + com, 0)} USD) elveszhet, ha az opció értéktelenül jár le")
    if 2 * com / premium > 0.02:
        w.append(f"a jutalék oda-vissza a prémium {2 * com / premium * 100:.1f}%-a")
    return r, w


def data_checks(sym: str, others: List[str]) -> dict:
    """Adat-alapú ellenőrzések a kapuhoz (előkészítéskor számolva): korreláció, forgalom, gyorsjelentés, ATR."""
    out: Dict[str, Any] = {"corr": (None, None), "adv_usd": None, "earnings": None, "atr": None, "close": None}
    try:
        data, _ = load_prices([sym] + [o for o in others if o != sym])
    except Exception as e:
        log.warning("adatletöltés a kapuhoz: %s", e)
        data = {}
    if sym in data:
        out["adv_usd"] = dollar_vol20(data[sym])
        out["atr"] = atr(data[sym])
        out["close"] = float(data[sym]["close"].iloc[-1])
    out["corr"] = max_correlation(sym, others, data)
    e = next_earnings(sym)
    out["earnings"] = e.isoformat() if e else None
    return out


def protective_orders(sym: str, orders: List[dict]) -> List[dict]:
    """Az élő védő (SELL stop) megbízások. A még nem teljesült bracket-szülő gyerekeit nem számoljuk."""
    open_ids = {(o["clientId"], o["orderId"]) for o in orders}
    out = []
    for o in orders:
        if o["symbol"] != sym or o["sec"] != "STK" or o["action"] != "SELL" or o["type"] not in PROTECTIVE_TYPES:
            continue
        if o["parentId"] and (o["clientId"], o["parentId"]) in open_ids:
            continue
        out.append(o)
    return out


def protection_report(ctx: dict) -> Tuple[List[str], Dict[str, float]]:
    issues: List[str] = []
    prot: Dict[str, float] = {}
    held = set()
    for key, p in ctx["positions"].items():
        sym = p["symbol"]
        if p.get("sec") == "OPT":
            d = days_to_expiry(p.get("expiry"))
            if p["qty"] < 0:
                issues.append(f"{key}: SHORT opció ({p['qty']:g} kontraktus) - ezt a rendszer nem nyitja, ellenőrizd TWS-ben!")
            elif d is not None and d <= 7:
                issues.append(f"{key}: {d} nap múlva lejár. Zárd le, vagy számolj vele, hogy értéktelenül jár le, illetve "
                              f"pénzben lévő opciónál lehívás jön ({p['mult']:g} db részvény/kontraktus), amire a számlán "
                              "valószínűleg nincs fedezet - ilyenkor az IBKR maga is lezárhatja.")
            continue
        if p["qty"] < 0:
            issues.append(f"{sym}: SHORT pozíció ({p['qty']:g} db) - ezt a rendszer nem nyitja, ellenőrizd TWS-ben!")
            continue
        if p.get("ccy", "USD") != "USD":
            continue
        held.add(sym)
        if sym in core_symbol_set():
            continue                                  # ETF-mag: hosszú távú tartás, nem kér védő stopot
        q = sum(o["qty"] for o in protective_orders(sym, ctx["orders"]))
        prot[sym] = q
        if q < p["qty"] - 1e-9:
            issues.append(f"{sym}: {p['qty'] - q:g} db VÉDETLEN (nincs mögötte stop)")
        elif q > p["qty"] + 1e-9:
            issues.append(f"{sym}: a stopok {q:g} db-ot adnának el, a pozíció csak {p['qty']:g} db - SHORT-kockázat")
    for o in ctx["orders"]:
        if o["sec"] == "STK" and o["action"] == "SELL" and o["type"] in PROTECTIVE_TYPES and o["symbol"] not in held \
                and o in protective_orders(o["symbol"], ctx["orders"]):
            issues.append(f"{o['symbol']}: árva SELL stop ({o['qty']:g} db, #{o['orderId']}) pozíció nélkül - "
                          "ha aktiválódik, SHORT-ot nyit")
    return issues, prot


def plan_close(sym: str, req_qty: int, ctx: dict) -> dict:
    """Zárási terv (csak csökkentés). A kill switch, a napi tradeszám és a vételi limitek NEM akadályozzák."""
    r: List[str] = []
    if not ctx.get("paper_ok"):
        r.append("nem paper számla, és az éles kereskedés nincs engedélyezve (IBKR_ALLOW_LIVE=YES)")
    if (ctx.get("acct") or {}).get("account_problem"):
        r.append(ctx["acct"]["account_problem"])
    pos = sum(p["qty"] for p in ctx["positions"].values()
              if p["symbol"] == sym and p.get("sec", "STK") == "STK" and p.get("ccy", "USD") == "USD")
    if pos <= 0:
        return {"reasons": r + [f"nincs long részvénypozíció: {sym} (opciót a pozíció teljes nevével zárj, "
                                f"pl. '{sym} 2026-11-20 250C')"]}
    qty = int(pos) if not req_qty else int(req_qty)
    if qty <= 0 or qty > pos:
        r.append(f"a záró darabszám 1 és {pos:g} között lehet")
    other = [o for o in ctx["orders"] if o["symbol"] == sym and o["sec"] == "STK" and o["action"] == "SELL"
             and o["type"] not in PROTECTIVE_TYPES]
    committed = sum(o["qty"] for o in other)
    if committed > 0 and committed + qty > pos:
        r.append(f"már van {committed:g} db-os nyitott SELL megbízás - előbb azt töröld, vagy várd meg")
    if ctx.get("contract") is None:
        r.append(f"ismeretlen szimbólum az IB-nél: {sym}")
    if not ctx.get("market_open"):
        r.append(f"a piac zárva ({ctx.get('market_note', '')}). A védő stop él; zárni kereskedési időben lehet.")
    q = ctx.get("quote") or {}
    ref = q.get("bid") or q.get("last")
    if not ref:
        r.append("nincs friss bid/utolsó ár a záró limit kiszámításához")
    stops = protective_orders(sym, ctx["orders"])
    remaining = pos - qty
    actions: List[tuple] = []
    foreign: List[dict] = []
    excess = sum(o["qty"] for o in stops) - remaining
    for o in sorted(stops, key=lambda o: (o["clientId"] != CFG.client_id, -o["qty"])):
        if excess <= 0:
            break
        if o["clientId"] != CFG.client_id:
            foreign.append(o)
            continue
        if o["qty"] <= excess:
            actions.append(("cancel", o, 0))
            excess -= o["qty"]
        else:
            actions.append(("resize", o, int(o["qty"] - excess)))
            excess = 0
    if excess > 0:
        r.append("van olyan védő stop, amelyet nem ez a szerver adott be (más clientId / TWS), így nem módosíthatja: "
                 + ", ".join(f"#{o['orderId']} {o['qty']:g} db @ {_f(o['aux'])}" for o in foreign)
                 + ". Töröld vagy méretezd át TWS-ben, utána próbáld újra (különben a zárás után short nyílhatna).")
    limit = _px_down(ref * (1 - CFG.close_slippage_pct)) if ref else None
    return {"reasons": r, "qty": qty, "pos": pos, "remaining": remaining, "limit": limit, "ref": ref,
            "actions": actions, "stops": stops}

# =====================================================================================
# 13/a. OPCIÓK  (csak vétel: long call / long put - a maximális veszteség a kifizetett prémium)
# =====================================================================================


def _option_tick(price: float, increments: Optional[List[Tuple[float, float]]] = None) -> float:
    """Minimális ár-lépésköz. Elsődlegesen az IB piaci szabálya (marketRule), különben a szokásos penny-szabály."""
    if increments:
        inc = sorted(increments)[0][1]
        for low, step in sorted(increments):
            if price >= low - 1e-12:
                inc = step
        return inc
    return 0.01 if price < 3 else 0.05


def _round_tick(price: float, tick: float, mode: str = "down") -> float:
    q = price / tick
    n = math.floor(q + 1e-9) if mode == "down" else (math.ceil(q - 1e-9) if mode == "up" else round(q))
    return round(n * tick, 4)


def _market_rule(ib, details) -> Optional[List[Tuple[float, float]]]:
    try:
        rid = int(str(getattr(details, "marketRuleIds", "") or "").split(",")[0])
        return [(float(x.lowEdge), float(x.increment)) for x in ib.reqMarketRule(rid)] or None
    except Exception:
        return None


def build_option_context(ib, ibm, sym: str, exp: str, strike: float, right: str) -> dict:
    """Élő adatok egy opciós ügylethez: számla, pozíciók, megbízások + az opció szerződése, jegyzése, órák, tick."""
    ctx = build_context(ib, ibm)
    c = None
    try:
        q = [x for x in ib.qualifyContracts(ibm.Option(sym, _exp_ib(exp), float(strike), right, "SMART", currency="USD")) if x]
        c = q[0] if q else None
    except Exception as e:
        log.warning("opció azonosítási hiba %s: %s", opt_key(sym, exp, strike, right), e)
    ctx["contract"] = c
    ctx["mult"] = (_fnum(getattr(c, "multiplier", None), 100.0) or 100.0) if c is not None else 100.0
    ctx["quote"] = get_quote(ib, c) if c is not None else {}
    details = None
    if c is not None:
        try:
            cds = ib.reqContractDetails(c)
            details = cds[0] if cds else None
        except Exception:
            details = None
    ctx["market_open"], ctx["market_note"] = market_status(details)
    ctx["increments"] = _market_rule(ib, details) if details is not None else None
    return ctx


def yahoo_option_quote(sym: str, exp: str, strike: float, right: str) -> Optional[dict]:
    """Tartalék opciós jegyzés a Yahoo-ról (késleltetett lehet), nyitott kontraktusszámmal."""
    try:
        ch = _yf().Ticker(sym).option_chain(_exp_iso(exp))
        df = ch.calls if right == "C" else ch.puts
        row = df[(df["strike"].astype(float) - float(strike)).abs() < 1e-6]
        if row.empty:
            return None
        r0 = row.iloc[0]
        bid, ask = _pos(r0.get("bid")), _pos(r0.get("ask"))
        mid = (bid + ask) / 2 if (bid and ask and ask >= bid) else None
        return {"bid": bid, "ask": ask, "last": _pos(r0.get("lastPrice")), "close": None, "mid": mid,
                "spread": ((ask - bid) / mid) if mid else None, "fresh": bool(bid or ask), "delayed": True,
                "delta": None, "iv": _pos(r0.get("impliedVolatility")), "und": None, "src": "Yahoo",
                "oi": _fnum(r0.get("openInterest"))}
    except Exception as e:
        log.info("Yahoo opciós jegyzés nem elérhető (%s): %s", sym, e)
        return None


def _ib_chain_rows(ib, ibm, sym: str, right: str, spot: Optional[float], dte_min: int, dte_max: int) -> List[dict]:
    stk = _qualify(ib, ibm, sym)
    if stk is None:
        return []
    chains = ib.reqSecDefOptParams(sym, "", "STK", stk.conId)
    ch = next((x for x in chains if x.exchange == "SMART"), chains[0] if chains else None)
    if ch is None:
        return []
    if not spot:
        q = get_quote(ib, stk)
        spot = q["last"] or q["mid"] or q["close"]
    if not spot:
        return []
    exps = [e for e in ch.expirations if dte_min <= (days_to_expiry(e) or -1) <= dte_max]
    exps = sorted(exps, key=lambda e: abs((days_to_expiry(e) or 0) - 45))[:2]
    lo, hi, tgt = (0.90, 1.30, 1.03) if right == "C" else (0.70, 1.10, 0.97)
    strikes = sorted((k for k in ch.strikes if lo * spot <= k <= hi * spot), key=lambda k: abs(k / spot - tgt))[:8]
    cons = [ibm.Option(sym, e, k, right, "SMART", tradingClass=ch.tradingClass, multiplier=ch.multiplier, currency="USD")
            for e in exps for k in strikes]
    qc = [x for x in ib.qualifyContracts(*cons) if x] if cons else []
    rows = []
    for tk in (ib.reqTickers(*qc) if qc else []):
        c = tk.contract
        mg = getattr(tk, "modelGreeks", None)
        rows.append({"expiry": _exp_iso(c.lastTradeDateOrContractMonth), "strike": float(c.strike), "right": right,
                     "bid": _pos(tk.bid), "ask": _pos(tk.ask), "last": _pos(tk.last),
                     "iv": _pos(getattr(mg, "impliedVol", None)) if mg is not None else None,
                     "delta": _fnum(getattr(mg, "delta", None)) if mg is not None else None, "oi": None,
                     "mult": _fnum(getattr(c, "multiplier", None), 100.0) or 100.0})
    return rows


def _yahoo_chain_rows(sym: str, right: str, spot: float, dte_min: int, dte_max: int) -> List[dict]:
    rows: List[dict] = []
    try:
        tk = _yf().Ticker(sym)
        exps = [e for e in (tk.options or []) if dte_min <= (days_to_expiry(e) or -1) <= dte_max]
        exps = sorted(exps, key=lambda e: abs((days_to_expiry(e) or 0) - 45))[:2]
        lo, hi = (0.90, 1.30) if right == "C" else (0.70, 1.10)
        for e in exps:
            ch = tk.option_chain(e)
            df = ch.calls if right == "C" else ch.puts
            df = df[(df["strike"] >= lo * spot) & (df["strike"] <= hi * spot)]
            for _, x in df.iterrows():
                rows.append({"expiry": _exp_iso(e), "strike": float(x["strike"]), "right": right,
                             "bid": _pos(x.get("bid")), "ask": _pos(x.get("ask")), "last": _pos(x.get("lastPrice")),
                             "iv": _pos(x.get("impliedVolatility")), "delta": None, "oi": _fnum(x.get("openInterest")),
                             "mult": 100.0})
    except Exception as e:
        log.info("Yahoo opciós lánc nem elérhető (%s): %s", sym, e)
    return rows


def option_chain_rows(sym: str, right: str, spot: float, dte_min: int, dte_max: int, use_ib: bool = True
                      ) -> Tuple[List[dict], str]:
    """Jelölt kontraktusok: IB (ha van opciós piaci adat), különben Yahoo."""
    rows: List[dict] = []
    if use_ib:
        try:
            rows = ib_job(lambda ib, ibm: _ib_chain_rows(ib, ibm, sym, right, spot, dte_min, dte_max), wait=60)
        except Exception as e:
            log.info("IB opciós lánc nem elérhető (%s): %s", sym, e)
    if rows and any(r["bid"] and r["ask"] for r in rows):
        return rows, "IB"
    return _yahoo_chain_rows(sym, right, spot, dte_min, dte_max), "Yahoo"


def option_idea(sym: str, right: str, close, atr_v: float, budget_usd: float, rows: List[dict], src: str) -> dict:
    """A keretbe férő, elég likvid kontraktus kiválasztása (delta ~0.45, ennek híján enyhén OTM), Monte Carlo
    értékeléssel. A MC feltevése a részvény driftjéről ugyanaz, mint máshol (ezért optimista is lehet)."""
    c = np.asarray(close, float)
    spot = float(c[-1])
    cands = []
    for r in rows:
        bid, ask = r.get("bid"), r.get("ask")
        if not bid or not ask or ask < bid:
            continue
        mid = (bid + ask) / 2
        spread = (ask - bid) / mid
        d = days_to_expiry(r["expiry"])
        if spread > CFG.option_max_spread_pct or d is None or d < CFG.option_min_dte:
            continue
        if r.get("oi") is not None and r["oi"] < CFG.option_min_oi:
            continue
        n = int(budget_usd // (ask * r["mult"])) if ask > 0 else 0
        while n > 0 and n * ask * r["mult"] + option_commission_usd(n, ask) > budget_usd:
            n -= 1
        if n < 1:
            continue
        score = abs(abs(r["delta"]) - 0.45) if r.get("delta") is not None else \
            abs(r["strike"] / spot - (1.03 if right == "C" else 0.97))
        cands.append((score, d, r, n, mid, spread))
    if not cands:
        cheapest = min((r["ask"] * r["mult"] for r in rows if r.get("ask")), default=None)
        return {"ok": False, "note": "nincs a keretbe férő, elég likvid kontraktus"
                + (f" (a legolcsóbb jelölt {cheapest:.0f} USD, a keret {budget_usd:.0f} USD)" if cheapest else "")}
    _, d, r, n, mid, spread = min(cands, key=lambda x: (x[0], x[1]))
    k, ask, mult = r["strike"], r["ask"], r["mult"]
    tdays = max(5, min(int(round(d * 252 / 365)), 252))
    mc = monte_carlo(c, atr_v, days=tdays, sims=4000, stop_mult=1e9, seed=_seed(sym + right), return_final=True)
    st = mc["final"]
    payoff = np.maximum(st - k, 0.0) if right == "C" else np.maximum(k - st, 0.0)
    pnl = payoff - ask
    be = k + ask if right == "C" else k - ask
    iv = r.get("iv")
    p_mkt = None
    if iv and be > 0:
        t = d / 365.0
        z = (math.log(spot / be) - 0.5 * iv * iv * t) / (iv * math.sqrt(t))
        p_mkt = _norm_cdf(z) if right == "C" else 1 - _norm_cdf(z)
    prem = n * ask * mult + option_commission_usd(n, ask)
    return {"ok": True, "symbol": sym, "expiry": r["expiry"], "strike": k, "right": right, "bid": r["bid"], "ask": ask,
            "mid": mid, "spread": spread, "dte": d, "contracts": n, "mult": mult, "premium_usd": prem,
            "breakeven": be, "be_move": be / spot - 1, "spot": spot, "iv": iv, "delta": r.get("delta"), "src": src,
            "p_profit_mc": float((pnl > 0).mean()), "p_double_mc": float((payoff >= 2 * ask).mean()),
            "exp_ret_mc": float(pnl.mean() / ask), "p_mkt": p_mkt}


def option_idea_text(idea: dict, equity: Optional[float]) -> str:
    if not idea.get("ok"):
        return f"opció-ötlet: {idea.get('note')}"
    eqs = f" = a számla {idea['premium_usd'] / equity * 100:.0f}%-a" if equity else ""
    lim = _round_tick(idea["ask"], _option_tick(idea["ask"]), "up")
    return (f"opció-ötlet: {idea['contracts']} × {opt_key(idea['symbol'], idea['expiry'], idea['strike'], idea['right'])} "
            f"@ ~{idea['ask']:.2f} (ask, forrás: {idea['src']}) | prémium = max. veszteség {idea['premium_usd']:.0f} USD{eqs} | "
            f"break-even {idea['breakeven']:.2f} ({idea['be_move'] * 100:+.1f}%), {idea['dte']} nap"
            + (f", delta {idea['delta']:.2f}" if idea.get("delta") is not None else "")
            + (f", IV {idea['iv'] * 100:.0f}%" if idea.get("iv") else "")
            + f" | MC: nyereség esélye {idea['p_profit_mc'] * 100:.0f}%, duplázás esélye {idea['p_double_mc'] * 100:.0f}%"
            + (f", a piaci árazás szerint {idea['p_mkt'] * 100:.0f}%" if idea.get("p_mkt") is not None else "")
            + f"\n   előkészítés: prepare_option_order(\"{idea['symbol']}\", \"{idea['expiry']}\", {idea['strike']:g}, "
            f"\"{idea['right']}\", {idea['contracts']}, {lim:.2f})")


def plan_close_option(key: str, req_qty: int, ctx: dict) -> dict:
    """Opciós pozíció zárása (SELL to close), piacképes limittel a bid alatt."""
    r: List[str] = []
    if not ctx.get("paper_ok"):
        r.append("nem paper számla, és az éles kereskedés nincs engedélyezve (IBKR_ALLOW_LIVE=YES)")
    if (ctx.get("acct") or {}).get("account_problem"):
        r.append(ctx["acct"]["account_problem"])
    p = ctx["positions"].get(key)
    if not p or p.get("sec") != "OPT" or p["qty"] <= 0:
        return {"reasons": r + [f"nincs long opciós pozíció: {key}"]}
    pos = p["qty"]
    qty = int(pos) if not req_qty else int(req_qty)
    if qty <= 0 or qty > pos:
        r.append(f"a záró kontraktusszám 1 és {pos:g} között lehet")
    committed = sum(o["qty"] for o in ctx["orders"] if o.get("key") == key and o["action"] == "SELL")
    if committed > 0 and committed + qty > pos:
        r.append(f"már van {committed:g} kontraktusos nyitott SELL megbízás erre az opcióra")
    if ctx.get("contract") is None:
        r.append(f"az IB nem ismeri ezt az opciót: {key}")
    if not ctx.get("market_open"):
        r.append(f"a piac zárva ({ctx.get('market_note', '')}) - opciót kereskedési időben lehet eladni")
    q = ctx.get("quote") or {}
    bid = q.get("bid")
    if not bid:
        r.append("nincs vételi ajánlat (bid) az opcióra - most nem adható el (lejáratkor értéktelen lehet)")
    limit = None
    if bid:
        tick = _option_tick(bid, ctx.get("increments"))
        limit = max(_round_tick(bid * (1 - CFG.option_close_slippage_pct), tick, "down"), tick)
    return {"reasons": r, "qty": qty, "pos": pos, "limit": limit, "ref": bid, "mult": p["mult"], "position": p}

# =====================================================================================
# 13/b. IDŐABLAKOS BACKTEST  ("mit hozott volna az elmúlt N hónapban")
# =====================================================================================


def _ranked_at(i: int, ram: pd.DataFrame, ok_mask: pd.DataFrame, regime: np.ndarray) -> List[str]:
    """Rangsor az i. nap záróárán, CSAK az addig ismert adatokból: likvid, SMA200 feletti papírok kockázattal
    korrigált 12-1 momentum szerint csökkenő sorrendben. Védekező piaci rezsimben üres."""
    if i < 0 or not regime[i]:
        return []
    row = ram.iloc[i]
    ok = ok_mask.iloc[i].values.astype(bool) & row.notna().values
    return list(row[ok].sort_values(ascending=False, kind="stable").index)


def _live_period(data: Dict[str, pd.DataFrame], sectors: Dict[str, str], closes: pd.DataFrame, opens: pd.DataFrame,
                 lows: pd.DataFrame, i: int, a: int, b: int, ranked: List[str], gate_ok: bool, eq: float,
                 cfg: Optional[Config] = None, carry: Optional[Dict[str, float]] = None, new_scale: float = 1.0) -> dict:
    """Egy periódus a szerver szabályaival (az adott profil szerint): szektor- és korrelációs limit, méretezés,
    ATR-alapú védő stop a napi open/low alapján, csúszás + valós (minimum)jutalék. Félméret-módban new_scale az új
    pozíciók méretaránya (0.5 = fél méret), carry az előző periódusból megtartott papíroké (azok nem változnak)."""
    cf = cfg or CFG
    carry = carry or {}
    idx = closes.index
    slip = cf.slippage_bps_side / 1e4
    positions: List[dict] = []
    skipped: List[Tuple[str, str]] = []
    exposure = cf.core_frac * eq if cf.core_frac > 0 else 0.0     # az ETF-mag a kitettségi keret része
    max_pos = cf.max_positions - (1 if cf.core_frac > 0 else 0)   # az ETF-mag is pozíciónak számít
    if gate_ok and ranked:
        # ugyanaz a sorrend, mint a napi rutinban: a rangsor első 3×N helyéről, a szektor- és korrelációs limitet és a
        # méretezést is figyelembe véve (ami 0 db-ot adna, azt átugorja)
        for s in ranked[: 3 * cf.top_n]:
            if len(positions) >= max_pos:
                break
            held = [q["symbol"] for q in positions]
            sec = sectors.get(s, "Ismeretlen")
            if sum(1 for x in held if sectors.get(x, "Ismeretlen") == sec) >= cf.max_per_sector:
                skipped.append((s, "szektorlimit"))
                continue
            sub = {x: data[x].loc[:idx[i]] for x in held + [s]}
            c, other = max_correlation(s, held, sub)
            if c is not None and c >= cf.corr_max:
                skipped.append((s, f"korreláció {c:.2f} ({other})"))
                continue
            entry = _pos(closes[s].iloc[a])
            if not entry:
                skipped.append((s, "nincs belépési ár"))
                continue
            df_i = data[s].loc[:idx[i]]
            a_atr = atr(df_i)
            scale = float(carry.get(s, new_scale))
            cfs = cf if scale >= 1.0 else half_cfg(cf)
            tgt_val = min(cfs.max_position_pct, cfs.max_total_exposure_pct / max(1, cfs.top_n)) * eq
            sh_est = max(1, int(tgt_val // entry))
            stop = default_stop(entry, a_atr, cf)
            smult = cf.atr_stop_mult
            if cf.stop_mode == "pct":
                smult = max((entry - stop) / a_atr, 0.1) if a_atr and np.isfinite(a_atr) and a_atr > 0 else 10.0
            mc = monte_carlo(df_i["close"].values, a_atr, sims=2000, stop_mult=smult,
                             seed=zlib.crc32(f"{s}|{idx[i]}".encode()), cost_rt=round_trip_cost_frac(entry, sh_est, cf))
            if cf.mc_filter and mc["exp_net"] <= 0:
                skipped.append((s, "negatív várható hozam (MC)"))
                continue
            sz = size_position(eq, entry, stop, mc["kelly_full"], exposure, eq - exposure, cfg=cfs)
            if sz["shares"] <= 0:
                skipped.append((s, f"0 db ({sz['binding']})"))
                continue
            exposure += sz["value"]
            exit_px, exit_day, stopped = float(closes[s].iloc[b]), idx[b], False
            for t in range(a + 1, b + 1):
                lo, op = lows[s].iloc[t], opens[s].iloc[t]
                if np.isfinite(lo) and lo <= stop:                 # a stop napon belül aktiválódik
                    exit_px = float(min(op, stop)) if np.isfinite(op) else float(stop)   # gap esetén a nyitóáron
                    exit_day, stopped = idx[t], True
                    break
            sh = sz["shares"]
            fees = commission_usd(sh, entry, cf) + commission_usd(sh, exit_px, cf)
            pnl = sh * (exit_px - entry) - slip * sh * (entry + exit_px) - fees
            positions.append({"symbol": s, "sector": sec, "shares": sh, "weight": sz["value"] / eq,
                              "entry": entry, "stop": stop, "exit": exit_px, "ret": exit_px / entry - 1, "stopped": stopped,
                              "exit_day": str(exit_day.date()), "pnl": pnl, "fees": fees, "binding": sz["binding"],
                              "scale": scale})
    pnl_total = float(sum(p["pnl"] for p in positions))
    return {"positions": positions, "skipped": skipped, "ret": pnl_total / eq if eq else 0.0, "pnl": pnl_total,
            "fees": float(sum(p["fees"] for p in positions)), "exposure": exposure / eq if eq else 0.0}


def lev_sleeve_returns(data: Dict[str, pd.DataFrame], c: "Config", idx: pd.DatetimeIndex, lag: int = 1,
                       start: int = 0) -> Optional[np.ndarray]:
    """A tőkeáttételes rész napi hozama az idx napjain: a t. záróáron eldöntött ETF-et a (t+lag). záróáron veszi meg, és
    onnan tartja; váltáskor oldalanként 5 bp költséggel. A vészstopot nem szimulálja (a kutatásban a 45%-os stop alig
    változtatott). None, ha valamelyik szükséges sor az idx[start] napja után kezdődik (rövid előzmény)."""
    st = lev_state_series(data, c)
    on_s, off_s = c.lev_on.strip().upper(), c.lev_off.strip().upper()
    if st is None or on_s not in data or off_s not in data:
        return None
    need = [on_s, off_s] + [x.strip().upper() for x in c.lev_signal.split(",") if x.strip()]
    if c.lev_vol_brake > 0:
        need.append(c.lev_underlying.strip().upper())
    t_need = idx[max(0, start - 1)]
    if any(x not in data or data[x]["close"].first_valid_index() is None or data[x]["close"].first_valid_index() > t_need
           for x in need) or st.first_valid_index() > t_need:
        return None
    st = st.reindex(idx).ffill().fillna(False).astype(bool).to_numpy()
    r_on = data[on_s]["close"].reindex(idx).ffill().pct_change().fillna(0.0).to_numpy()
    r_off = data[off_s]["close"].reindex(idx).ffill().pct_change().fillna(0.0).to_numpy()
    out = np.zeros(len(idx))
    for t in range(1, len(idx)):
        k = t - 1 - lag                              # ennyi nappal korábbi döntés szerinti ETF-et tartja a t. napon
        if k < 0:
            continue
        out[t] = r_on[t] if st[k] else r_off[t]
        if k >= 1 and st[k] != st[k - 1]:
            out[t] -= 2 * 5e-4
    return out


def window_backtest(data: Dict[str, pd.DataFrame], sectors: Dict[str, str], months: int = 1,
                    equity_usd: float = 100_000.0, lag: Optional[int] = None, context: bool = True,
                    _gate_cache: Optional[dict] = None, cfg: Optional[Config] = None) -> dict:
    """Az elmúlt N hónap (N × 21 kereskedési nap) visszamérése a legutolsó lezárt napig, két változatban:
      1) 'jel': a backtest-kapu szabálya (top-N egyenlő súllyal, 100%-ban befektetve, havi újrasúlyozás);
      2) 'szerver': a szerver szabályaival (piaci rezsim és backtest-kapu a jelnapon, ha a profilban be vannak
         kapcsolva, szektor- és korrelációs limit, méretezés, a profil szerinti stop, költségek) a megadott számlamérettel.
    A jel az i. nap záróárán születik, a belépés az (i+lag). nap záróárán, a kilépés a következő újrasúlyozáskor
    (az utolsó periódusban a legutolsó lezárt napon). Minden döntés csak az adott napig ismert adatot használja."""
    cf = cfg or CFG
    lag = cf.exec_lag_days if lag is None else int(lag)
    months = int(max(1, min(int(months), 46)))
    reb = cf.rebalance_days
    gate_cache = {} if _gate_cache is None else _gate_cache
    syms = [s for s in data if s in sectors and s != BENCH and s not in lev_symbol_set(cf)]
    if len(syms) < 12:
        return {"ok": False, "reason": f"kevés szimbólum ({len(syms)} < 12)"}
    if BENCH not in data:
        return {"ok": False, "reason": "nincs SPY-adat a piaci rezsimhez"}
    cfs = stock_sleeve_cfg(cf)                       # tőkeáttételes profilban a részvényrész a maradékon fut
    closes = pd.DataFrame({s: data[s]["close"] for s in syms}).sort_index().ffill(limit=3)
    idx = closes.index
    opens = pd.DataFrame({s: data[s]["open"] for s in syms}).reindex(idx)
    lows = pd.DataFrame({s: data[s]["low"] for s in syms}).reindex(idx)
    vols = pd.DataFrame({s: data[s]["volume"] for s in syms}).reindex(idx)
    T = len(idx) - 1
    first_sig = T - lag - reb * months
    lev_r = None
    if cf.lev_frac > 0:
        lev_r = lev_sleeve_returns(data, cf, idx, lag=lag, start=max(0, first_sig))
        if lev_r is None:
            return {"ok": False, "reason": f"nincs elég adat a tőkeáttételes részhez ({cf.lev_on}, {cf.lev_off}, "
                                           f"{cf.lev_signal}) ehhez az ablakhoz"}
    if first_sig < 253:
        return {"ok": False, "reason": f"kevés történeti adat ({len(idx)} nap) egy {months} hónapos ablakhoz"}
    lr = np.log(closes).diff()
    mom_ = closes.shift(21) / closes.shift(252) - 1
    ram = (mom_ / (lr.rolling(252).std() * math.sqrt(252))).replace([np.inf, -np.inf], np.nan)
    if cf.signal == "mom":
        ram = mom_.replace([np.inf, -np.inf], np.nan)
    ok_mask = (closes >= cf.min_price) & ((closes * vols).rolling(20).mean() >= cf.min_dollar_vol)
    if cf.trend_filter:
        ok_mask = ok_mask & (closes > closes.rolling(200).mean())
    if cf.abs_mom_filter:
        ok_mask = ok_mask & ((closes / closes.shift(252) - 1) > 0)
    spy = data[BENCH]["close"].reindex(idx).ffill()
    regime = (spy > spy.rolling(200).mean()).values.astype(bool)
    if not cf.regime_filter:
        regime = np.ones(len(idx), bool)
    half_mode = bool(cf.regime_filter and cf.regime_half)
    rank_regime = np.ones(len(idx), bool) if half_mode else regime    # félméret-módban a rangsor nem ürül ki
    rets = closes.pct_change()
    cost = cf.cost_bps_side / 1e4
    top = cf.top_n
    prev = _ranked_at(first_sig - reb, ram, ok_mask, rank_regime)[:top] if first_sig - reb >= 253 else []
    sig_days: List[float] = []
    periods: List[dict] = []
    carry: Dict[str, float] = {}           # félméret-mód: a megtartott papírok méretaránya (mint élesben)
    eq = float(equity_usd)
    for k in range(months):
        i = first_sig + reb * k
        a, b = i + lag, min(i + lag + reb, T)
        ranked = _ranked_at(i, ram, ok_mask, rank_regime)
        picks = ranked[:top]
        # 1) jel: egyenlő súly, napi újrasúlyozással (mint a backtest-kapuban)
        turn = len(set(picks) ^ set(prev)) / top
        d = (rets.iloc[a + 1:b + 1][picks].fillna(0.0).sum(axis=1).values / top) if picks else np.zeros(b - a)
        if len(d):
            d[0] -= turn * cost
        sig_days.extend(d.tolist())
        prev = picks
        # 2) szerver: kapu a jelnapig ismert adatokból
        if cf.require_gate:
            gkey = (i, top)
            if gkey not in gate_cache:
                g = backtest_momentum({s: df.loc[:idx[i]] for s, df in data.items()}, sectors, top_n=top, cfg=cf)
                gate_cache[gkey] = (bool(g.get("ok") and g.get("passed")),
                                    "átment" if g.get("passed") else ("NEM ment át" + (f": {g.get('reason')}" if not g.get("ok") else "")))
            gate_ok, gate_note = gate_cache[gkey]
        else:
            gate_ok, gate_note = True, "kikapcsolva"
        if half_mode:
            # mint élesben: védekező rezsimben csak az ÚJ pozíció fél méretű, a megtartott papír a korábbi méretén marad;
            # jó rezsimben minden pozíció teljes méretű (élesben a napi rutin ilyenkor javasolja a feltöltést)
            live = _live_period(data, sectors, closes, opens, lows, i, a, b, ranked, gate_ok, eq, cfg=cfs,
                                carry=None if regime[i] else carry, new_scale=1.0 if regime[i] else 0.5)
            carry = {q["symbol"]: q["scale"] for q in live["positions"] if not q["stopped"]}
        else:
            live = _live_period(data, sectors, closes, opens, lows, i, a, b, ranked if regime[i] else [], gate_ok, eq, cfg=cfs)
        if cf.core_frac > 0:                           # ETF-mag (a SPY-jal közelítve), egyszeri vétel, költség nélkül
            core_r = float(spy.iloc[b] / spy.iloc[a] - 1)
            live["ret"] += cf.core_frac * core_r
            live["core_ret"] = core_r
        if lev_r is not None:                          # tőkeáttételes rész: periódusonként a cél arányra igazítva
            live["stock_ret"] = live["ret"]
            lev_ret = float(np.prod(1 + lev_r[a + 1:b + 1]) - 1)
            live["ret"] += cf.lev_frac * lev_ret
            live["lev_ret"] = lev_ret
        eq *= 1 + live["ret"]
        periods.append({"signal_date": str(idx[i].date()), "entry_date": str(idx[a].date()), "exit_date": str(idx[b].date()),
                        "regime_ok": bool(regime[i]), "half": half_mode, "gate": gate_note, "picks": picks,
                        "pick_rets": {s: float(closes[s].iloc[b] / closes[s].iloc[a] - 1) for s in picks},
                        "sig_ret": float(np.prod(1 + d) - 1), "live": live})
    a0 = first_sig + lag
    path = np.cumprod(1 + np.asarray(sig_days)) if sig_days else np.ones(1)
    out = {"ok": True, "months": months, "lag": lag, "equity": float(equity_usd), "days": T - a0,
           "profile": cf.risk_profile, "top_n": top, "fees": float(sum(p["live"]["fees"] for p in periods)),
           "settings": strategy_text(cf), "core_frac": cf.core_frac, "lev_frac": cf.lev_frac,
           "lev_total": float(np.prod(1 + lev_r[a0 + 1:T + 1]) - 1) if lev_r is not None else None,
           "lev_syms": f"{cf.lev_on} / {cf.lev_off}" if cf.lev_frac > 0 else "",
           "signal_date": str(idx[first_sig].date()), "start": str(idx[a0].date()), "end": str(idx[T].date()),
           "sig_total": float(path[-1] - 1), "sig_maxdd": float((path / np.maximum.accumulate(path) - 1).min()),
           "live_total": eq / float(equity_usd) - 1, "live_pnl": eq - float(equity_usd),
           "spy": float(spy.iloc[T] / spy.iloc[a0] - 1),
           "ew": float(np.nanmean(closes.iloc[T].values / closes.iloc[a0].values - 1)),
           "periods": periods, "context": []}
    if context:
        for m in (3, 6, 12):
            if m > months:
                r = window_backtest(data, sectors, months=m, equity_usd=equity_usd, lag=lag, context=False,
                                    _gate_cache=gate_cache, cfg=cf)
                if r.get("ok"):
                    out["context"].append({k: r[k] for k in ("months", "start", "end", "sig_total", "live_total", "spy", "ew")})
    return out


def _backtest_text(r: dict, src_note: str, eq_src: str) -> str:
    L = [f"--- BACKTEST: az elmúlt {r['months']} hónap ({r['days']} kereskedési nap: {r['start']} -> {r['end']}), "
         f"profil: {r['profile']} ---",
         f"Adat: {src_note}. Első jel a {r['signal_date']} záróárán, végrehajtás {r['lag']} nappal később.",
         f"Univerzum: {universe_source()}",
         f"Stratégia: {r.get('settings', '')}",
         f"1) A stratégia jele (top-{r['top_n']} egyenlő súllyal, 100%-ban befektetve): {r['sig_total'] * 100:+.2f}% "
         f"(legnagyobb visszaesés közben: {r['sig_maxdd'] * 100:.1f}%)",
         f"2) A szerver szabályaival, {_f(r['equity'], 0)} USD számlával ({eq_src}): {r['live_total'] * 100:+.2f}% a "
         f"számlára = {'+' if r['live_pnl'] >= 0 else '-'}{_f(abs(r['live_pnl']), 0)} USD (ebből jutalék: "
         f"{r['fees']:.2f} USD)",
         f"   Ugyanebben az időszakban: SPY {r['spy'] * 100:+.2f}%, egyenlő súlyú univerzum {r['ew'] * 100:+.2f}%",
         "Periódusonként:"]
    for p in r["periods"]:
        lv = p["live"]
        head = (f"- jel {p['signal_date']} (belépés {p['entry_date']}, kilépés {p['exit_date']}): "
                f"rezsim {'long engedett' if p['regime_ok'] else ('VÉDEKEZŐ, az új pozíciók fél méretűek' if p.get('half') else 'VÉDEKEZŐ, nincs vétel')}, "
                f"kapu {p['gate']}")
        L.append(head)
        if p["picks"]:
            L.append("  jel: " + ", ".join(f"{s} {p['pick_rets'][s] * 100:+.1f}%" for s in p["picks"])
                     + f" -> {p['sig_ret'] * 100:+.2f}%")
        if lv["positions"]:
            L.append(f"  szerver ({lv['exposure'] * 100:.0f}% befektetve): " + ", ".join(
                f"{q['symbol']} {q['shares']} db ({q['weight'] * 100:.1f}%{', fél méret' if q.get('scale', 1.0) < 1.0 else ''}) "
                f"{q['ret'] * 100:+.1f}%"
                + (f" STOP {q['exit_day']}" if q["stopped"] else "") for q in lv["positions"])
                + f" -> {lv.get('stock_ret', lv['ret']) * 100:+.2f}% a számlára")
        elif p["regime_ok"]:
            L.append("  szerver: nem vásárolt volna (" + ("a backtest-kapu nem engedte" if p["gate"].startswith("NEM")
                                                         else "a limitek / a méretezés miatt") + ")")
        if lv.get("lev_ret") is not None:
            L.append(f"  tőkeáttételes rész ({r['lev_syms']}): {lv['lev_ret'] * 100:+.1f}% -> "
                     f"{lv['lev_ret'] * r['lev_frac'] * 100:+.2f}% a számlára; a periódus összesen {lv['ret'] * 100:+.2f}%")
        if lv["skipped"]:
            L.append("  kimaradt: " + ", ".join(f"{s} ({w})" for s, w in lv["skipped"][:6]))
    if r["context"]:
        L.append("Hosszabb ablakok, ugyanígy számolva:")
        for c in r["context"]:
            L.append(f"- {c['months']} hónap ({c['start']} -> {c['end']}): jel {c['sig_total'] * 100:+.1f}%, szerver "
                     f"{c['live_total'] * 100:+.1f}%, SPY {c['spy'] * 100:+.1f}%, egyenlő súlyú {c['ew'] * 100:+.1f}%")
    L += ["Fontos:",
          f"- FIGYELEM: {SURVIVORSHIP_WARNING}",
          f"- {SURVIVORSHIP_DETAIL}",
          "- 1 hónap = 1 újrasúlyozás: ekkora ablakban a véletlen dominál, a stratégia minőségéről nem mond semmit.",
          "- A szimuláció havi rotációt feltételez. Élesben a napi rutin javasolja a zárást (havi forduló: a hónap első "
          "napjain); a zárást neked kell jóváhagynod (prepare_close_position, majd a jelszó).",
          "- Félméret-mód: védekező rezsimben az új pozíció fél méretű, a megtartott változatlan; a rezsim javulásakor a "
          "szimuláció a következő fordulón teljes méretre tölti fel (élesben ezt a napi rutin javasolja).",
          "- Nincs benne: gyorsjelentés-tiltás, napi/heti veszteséglimit, napi max. 3 új pozíció (a vételek több napra "
          "oszolhatnak), valamint a tényleges kitöltési árak eltérése."]
    if r.get("core_frac"):
        L.append(f"- Az ETF-mag ({r['core_frac'] * 100:.0f}%) hozamát a SPY közelíti; egy UCITS S&P 500 ETF ettől kissé eltérhet.")
    if r.get("lev_frac"):
        L.append(f"- A tőkeáttételes rész ({r['lev_frac'] * 100:.0f}%, {r['lev_syms']}) a valódi ETF-árfolyamokból, heti jellel "
                 f"számolva: {r['lev_total'] * 100:+.1f}% az egész időszakban (a 45%-os vészstop és a havi visszaigazítás "
                 "közti eltérés nélkül). Az 1) pont csak a részvényjelet mutatja.")
    return "\n".join(L)

# =====================================================================================
# 13/c. KOCKÁZATOS LEHETŐSÉG-MUTATÓ  (alulárazottság + növekedés + potenciál + lendület; külön kockázati szint)
# =====================================================================================


FUND_FIELDS = ("shortName", "sector", "marketCap", "forwardPE", "trailingPE", "enterpriseToEbitda", "freeCashflow",
               "priceToSalesTrailing12Months", "revenueGrowth", "earningsGrowth", "profitMargins", "returnOnEquity",
               "debtToEquity", "targetMeanPrice", "numberOfAnalystOpinions", "recommendationMean",
               "shortPercentOfFloat", "beta")
SCAN_WEIGHTS = {"value": 0.35, "growth": 0.20, "upside": 0.30, "momentum": 0.15}


def fetch_fundamentals(symbols: List[str], progress=None) -> Dict[str, dict]:
    """Fundamentumok a Yahoo-ról (párhuzamosan), napi gyorsítótárral."""
    ensure_dirs()
    path = CACHE_DIR / f"fund_{ny_today():%Y%m%d}.json"
    with state_tx():
        cache = _read_json(path, {})
    if cache is _CORRUPT or not isinstance(cache, dict):
        cache = {}
    missing = [x for x in dict.fromkeys(symbols) if x not in cache]
    if missing:
        yf = _yf()

        def one(sym: str):
            for attempt in range(2):
                try:
                    info = yf.Ticker(sym).info or {}
                    return sym, {k: info.get(k) for k in FUND_FIELDS}
                except Exception:
                    time.sleep(1.0 + attempt)
            return sym, None

        if progress:
            progress(f"fundamentumok (Yahoo): {len(missing)} papír")
        with ThreadPoolExecutor(max_workers=6, thread_name_prefix="fund") as ex:
            for sym, d in ex.map(one, missing):
                if d is not None:
                    cache[sym] = d
        with state_tx():
            for old in CACHE_DIR.glob("fund_*.json"):
                if old != path:
                    old.unlink(missing_ok=True)
            _write_json(path, cache)
    return {x: cache[x] for x in symbols if x in cache}


def _price_metrics(df: pd.DataFrame, sym: str) -> Optional[dict]:
    c = df["close"].values.astype(float)
    if len(c) < 60:
        return None
    lr = np.diff(np.log(c))
    last = c[-252:]
    mm = momentum_metrics(c)
    mc = monte_carlo(c, atr(df), days=63, sims=2000, stop_mult=1e9, seed=_seed(sym + "|scan"))
    return {"price": float(c[-1]), "vol": float(np.std(lr[-252:], ddof=1) * math.sqrt(252)),
            "dist_high": float(1 - c[-1] / np.max(last)), "maxdd": float((last / np.maximum.accumulate(last) - 1).min()),
            "mom": mm["mom"] if mm else None, "ret3m": float(c[-1] / c[-64] - 1) if len(c) > 64 else None,
            "above200": bool(c[-1] > np.mean(c[-200:])) if len(c) >= 200 else None,
            "q95": mc["q95"], "p_loss30": mc["p_loss30"], "p_gain50": mc["p_gain50"], "dollar_vol": dollar_vol20(df)}


def _rank(x: pd.Series, higher: bool = True) -> pd.Series:
    return x.astype(float).rank(pct=True, ascending=higher) * 100


def _sector_rank(df: pd.DataFrame, col: str, higher: bool = True) -> pd.Series:
    """Szektoron belüli percentilis, ha a szektorban legalább 4 papír van (különben a teljes mintához képest)."""
    out = pd.Series(np.nan, index=df.index)
    for _, idx in df.groupby("sector").groups.items():
        if len(idx) >= 4 and df.loc[idx, col].notna().sum() >= 3:
            out.loc[idx] = _rank(df.loc[idx, col], higher)
    return out.fillna(_rank(df[col], higher))


def _avg_score(parts: List[pd.Series]) -> pd.Series:
    return pd.concat(parts, axis=1).mean(axis=1, skipna=True).fillna(50.0)


def build_opportunities(symbols: List[str], data: Dict[str, pd.DataFrame], fund: Dict[str, dict],
                        sectors: Dict[str, str]) -> pd.DataFrame:
    rows = []
    for s in dict.fromkeys(symbols):
        if s not in data or s == BENCH:
            continue
        pm = _price_metrics(data[s], s)
        if pm is None:
            continue
        f = fund.get(s) or {}
        px = pm["price"]
        fpe, tpe = _fnum(f.get("forwardPE")), _fnum(f.get("trailingPE"))
        pe = fpe if fpe is not None else tpe
        mcap, fcf = _fnum(f.get("marketCap")), _fnum(f.get("freeCashflow"))
        eve, ps = _fnum(f.get("enterpriseToEbitda")), _fnum(f.get("priceToSalesTrailing12Months"))
        tgt, n_an = _fnum(f.get("targetMeanPrice")), _fnum(f.get("numberOfAnalystOpinions"))
        cov = sum(1 for k in ("forwardPE", "freeCashflow", "enterpriseToEbitda", "revenueGrowth", "targetMeanPrice")
                  if _fnum(f.get(k)) is not None)
        rows.append({
            "symbol": s, "name": f.get("shortName") or s, "sector": sectors.get(s) or f.get("sector") or "Ismeretlen",
            "price": px, "pe": pe, "earn_yield": (1.0 / pe) if pe else None,
            "fcf_yield": (fcf / mcap) if (fcf is not None and mcap) else None,
            "ebitda_ev": (1.0 / eve) if eve else None, "sales_yield": (1.0 / ps) if ps and ps > 0 else None,
            "rev_growth": _fnum(f.get("revenueGrowth")), "eps_growth": _fnum(f.get("earningsGrowth")),
            "margin": _fnum(f.get("profitMargins")), "roe": _fnum(f.get("returnOnEquity")),
            "d2e": _fnum(f.get("debtToEquity")),
            "upside": (tgt / px - 1) if (tgt and px and n_an and n_an >= 3) else None, "n_analysts": n_an,
            "short_pct": _fnum(f.get("shortPercentOfFloat")), "beta": _fnum(f.get("beta")), "fund_cov": cov, **pm})
    if not rows:
        return pd.DataFrame()
    d = pd.DataFrame(rows).set_index("symbol")
    d["value"] = _avg_score([_sector_rank(d, "earn_yield"), _sector_rank(d, "fcf_yield"),
                             _sector_rank(d, "ebitda_ev"), _sector_rank(d, "sales_yield")])
    d["growth"] = _avg_score([_rank(d["rev_growth"]), _rank(d["eps_growth"]), _rank(d["margin"]), _rank(d["roe"]),
                              _rank(d["d2e"], higher=False)])
    d["upside_s"] = _avg_score([_rank(d["upside"]), _rank(d["dist_high"]), _rank(d["q95"])])
    d["momentum"] = _avg_score([_rank(d["mom"]), _rank(d["ret3m"])])
    d["score"] = (SCAN_WEIGHTS["value"] * d["value"] + SCAN_WEIGHTS["growth"] * d["growth"]
                  + SCAN_WEIGHTS["upside"] * d["upside_s"] + SCAN_WEIGHTS["momentum"] * d["momentum"])
    d["risk_s"] = _avg_score([_rank(d["vol"]), _rank(-d["maxdd"]), _rank(d["p_loss30"]), _rank(d["short_pct"]),
                              _rank(d["beta"])])
    d["risk_level"] = pd.cut(d["vol"], [-1, 0.25, 0.40, 0.60, 99], labels=["alacsony", "közepes", "MAGAS", "EXTRÉM"]).astype(str)
    med_pe = d[d["pe"] > 0].groupby("sector")["pe"].median()
    d["sector_pe"] = d["sector"].map(med_pe)
    flags = []
    for _, r in d.iterrows():
        fl = []
        ab = r["above200"]
        below200 = ab is not None and not (isinstance(ab, float) and np.isnan(ab)) and not bool(ab)
        if r["ret3m"] is not None and np.isfinite(r["ret3m"]) and r["ret3m"] < -0.25 and below200:
            fl.append("zuhanó kés (3 hónap alatt >25% esés, SMA200 alatt)")
        if (r["pe"] is None or not np.isfinite(r["pe"]) or r["pe"] <= 0) and r["margin"] is not None \
                and np.isfinite(r["margin"]) and r["margin"] < 0:
            fl.append("veszteséges")
        if r["short_pct"] is not None and np.isfinite(r["short_pct"]) and r["short_pct"] > 0.15:
            fl.append(f"magas short ({r['short_pct'] * 100:.0f}%)")
        if r["n_analysts"] is None or not np.isfinite(r["n_analysts"]) or r["n_analysts"] < 3:
            fl.append("kevés elemző")
        if r["fund_cov"] < 3:
            fl.append("kevés fundamentális adat")
        if r["dollar_vol"] < 5e6:
            fl.append("alacsony forgalom")
        flags.append(fl)
    d["flags"] = flags
    return d.sort_values("score", ascending=False)


def _scanner_symbols(ib, ibm, codes: Tuple[str, ...]) -> List[str]:
    out: List[str] = []
    for code in codes:
        try:
            sub = ibm.ScannerSubscription(instrument="STK", locationCode="STK.US.MAJOR", scanCode=code,
                                          abovePrice=2.0, aboveVolume=300000, numberOfRows=25)
            out += [x.contractDetails.contract.symbol for x in (ib.reqScannerData(sub) or [])]
        except Exception as e:
            log.info("szkenner %s: %s", code, e)
    return list(dict.fromkeys(out))


def run_opportunity_scan(tickers: List[str], top: int = 10, include_scanner: bool = True, progress=lambda m: None) -> dict:
    uni = universe()
    # a jelöltek legfeljebb 90 papír: a teljes S&P 500 helyett (abból csak az ábécé eleje férne bele, a szkenner
    # találatai pedig kimaradnának) a nagy, likvid tartaléklista ma is indextag papírjai, mellé az IB szkennerek
    base = list(uni) if len(uni) <= 60 else [s for s in FALLBACK_UNIVERSE if s in uni]
    cands = list(dict.fromkeys(tickers)) if tickers else base
    scanned: List[str] = []
    if include_scanner and not tickers:
        progress("IB szkennerek (52 hetes mélypont közelében, élénk forgalom)")
        try:
            scanned = ib_job(lambda ib, ibm: _scanner_symbols(ib, ibm, ("LOW_VS_52W_HL", "HOT_BY_VOLUME", "MOST_ACTIVE")),
                             wait=60)
        except Exception as e:
            log.info("szkenner nem elérhető: %s", e)
        cands += [x for x in scanned if x not in cands and SYMBOL_RE.match(x)]
    cands = [x for x in cands if SYMBOL_RE.match(x)][:90]
    progress(f"árfolyamok: {len(cands)} papír")
    data, _ = load_prices(cands, progress=progress)
    fund: Dict[str, dict] = {}
    fund_note = ""
    try:
        fund = fetch_fundamentals([x for x in cands if x in data], progress)
    except ImportError:
        fund_note = "a yfinance nincs telepítve: csak árfolyam-alapú pontozás"
    progress("pontozás")
    df = build_opportunities(cands, data, fund, uni)
    eq = None
    try:
        eq = ib_job(lambda ib, ibm: get_account(ib), wait=20).get("equity_usd")
    except Exception:
        eq = None
    ideas: Dict[str, dict] = {}
    earn: Dict[str, Optional[dt.date]] = {}
    head = df.head(int(top)) if len(df) else df
    for s in head.index:
        earn[s] = next_earnings(s)
    if CFG.options_enabled and len(head):
        budget = CFG.max_option_premium_pct * (eq or 500.0)
        for s in list(head.index)[:3]:
            progress(f"opció-ötlet: {s}")
            try:
                rows, src = option_chain_rows(s, "C", float(head.loc[s, "price"]), CFG.option_min_dte, 120)
                ideas[s] = option_idea(s, "C", data[s]["close"].values, atr(data[s]), budget, rows, src)
            except Exception as e:
                ideas[s] = {"ok": False, "note": f"nem elérhető ({type(e).__name__})"}
    return {"df": df, "top": int(top), "ideas": ideas, "earn": earn, "equity": eq, "n": len(cands),
            "n_scored": len(df), "scanned": scanned, "fund_cov": len(fund), "fund_note": fund_note}


def opportunity_text(res: dict) -> str:
    df, top, eq = res["df"], res["top"], res["equity"]
    L = [f"--- KOCKÁZATOS LEHETŐSÉG-MUTATÓ ({ny_today()}, {res['n_scored']}/{res['n']} papír pontozva"
         + (f", ebből {len(res['scanned'])} az IB szkennerekből" if res["scanned"] else "") + ") ---",
         "Pontszám (0-100, a vizsgált papírokhoz képest): 35% alulárazottság + 20% növekedés/minőség + 30% potenciál + "
         "15% lendület. A kockázati szint ettől külön áll."]
    if res.get("fund_note"):
        L.append(f"FIGYELEM: {res['fund_note']}")
    if df is None or not len(df):
        L.append("Nincs pontozható papír (hiányzó adatok).")
        return "\n".join(L)
    budget = CFG.max_position_pct * eq if eq else None
    for i, (s, r) in enumerate(df.head(top).iterrows(), 1):
        def g(x, fmt):
            return fmt.format(x) if (x is not None and np.isfinite(x)) else "n/a"
        val = []
        if r["pe"] is not None and np.isfinite(r["pe"]):
            val.append(f"P/E {r['pe']:.1f}" + (f" (szektor medián {r['sector_pe']:.1f})"
                                               if r["sector_pe"] is not None and np.isfinite(r["sector_pe"]) else ""))
        if r["fcf_yield"] is not None and np.isfinite(r["fcf_yield"]):
            val.append(f"FCF-hozam {r['fcf_yield'] * 100:.1f}%")
        if r["rev_growth"] is not None and np.isfinite(r["rev_growth"]):
            val.append(f"árbevétel-növekedés {r['rev_growth'] * 100:+.0f}%")
        if r["upside"] is not None and np.isfinite(r["upside"]):
            val.append(f"elemzői célár {r['upside'] * 100:+.0f}% ({r['n_analysts']:.0f} elemző)")
        val.append(f"52 hetes csúcs alatt {r['dist_high'] * 100:.0f}%")
        fl = list(r["flags"])
        e = res["earn"].get(s)
        if e and 0 <= (e - ny_today()).days <= 14:
            fl.append(f"gyorsjelentés {e} ({(e - ny_today()).days} nap)")
        afford = ""
        if budget:
            afford = (" | 1 darab drágább, mint a pozíciókeret" if r["price"] > budget
                      else f" | a profil szerint max. ~{int(budget // r['price'])} db")
        L.append(f"{i}. {s} - {str(r['name'])[:28]} ({r['sector']}) | pontszám {r['score']:.0f} | KOCKÁZAT: {r['risk_level']} "
                 f"(vol {r['vol'] * 100:.0f}%, 1 éves max. esés {r['maxdd'] * 100:.0f}%)")
        L.append(f"   érték {r['value']:.0f} · növekedés {r['growth']:.0f} · potenciál {r['upside_s']:.0f} · lendület "
                 f"{r['momentum']:.0f} | {' · '.join(val)}")
        L.append(f"   ár {r['price']:.2f} USD{afford} | MC 3 hónap: +50% esélye {g(r['p_gain50'] * 100, '{:.0f}')}%, "
                 f"-30% esélye {g(r['p_loss30'] * 100, '{:.0f}')}%" + (f" | jelzők: {', '.join(fl)}" if fl else ""))
        if s in res["ideas"]:
            L.append("   " + option_idea_text(res["ideas"][s], eq))
    L += ["Hogyan olvasd: ez szűrő, nem jóslat. Az 'olcsó' papír sokszor okkal olcsó (értékcsapda); az elemzői célárak "
          "jellemzően túl optimisták; a Yahoo-adat hiányos vagy késleltetett lehet. A pontozás NINCS backtestelve "
          "(a múltbeli fundamentumok nem érhetők el), ezért ezek nem a validált stratégia javaslatai.",
          "Vételhez: prepare_order (részvény, kötelező stoppal) vagy prepare_option_order (opció); a profil limitjei érvényesek."]
    return "\n".join(L)


_SCAN_LOCK = threading.Lock()
_SCAN: Dict[str, Any] = {"state": "idle"}


def _scan_thread(params: tuple) -> None:
    def prog(m: str) -> None:
        with _SCAN_LOCK:
            _SCAN["step"] = m
    try:
        res = run_opportunity_scan(list(params[0]), params[1], params[2], progress=prog)
        txt = opportunity_text(res)
        with _SCAN_LOCK:
            _SCAN.update(state="done", result=txt, finished=time.time())
        journal("SCAN", top=list(res["df"].head(params[1]).index) if len(res["df"]) else [])
    except Exception as e:
        log.exception("lehetőség-szűrő hiba")
        with _SCAN_LOCK:
            _SCAN.update(state="error", error=_err(e), finished=time.time())

# =====================================================================================
# 14. VÉGREHAJTÁS  (vétel bracket-tel, zárás stop-kezeléssel, duplikáció-védelem)
# =====================================================================================


def _await(ib, trades: list, timeout: float = 8.0, until_filled: bool = False) -> List[str]:
    """Megvárja, amíg a státuszok véglegesek (vagy teljesülnek). Az ib.sleep közben feldolgozza az eseményeket."""
    t0 = time.monotonic()
    while True:
        sts = [t.orderStatus.status for t in trades]
        if any(s in BAD_STATES for s in sts):
            break
        if until_filled and all(s == "Filled" for s in sts):
            break
        if not until_filled and all(s in OK_STATES for s in sts):
            break
        if time.monotonic() - t0 >= timeout:
            break
        ib.sleep(0.25)
    return [t.orderStatus.status for t in trades]


CANCELLED_STATES = ("PendingCancel", "Cancelled", "ApiCancelled")


def _await_cancel(ib, trades: list, timeout: float = 4.0) -> List[str]:
    """Megvárja, amíg a törlés visszaigazolódik (vagy a megbízás közben teljesül)."""
    t0 = time.monotonic()
    while True:
        sts = [t.orderStatus.status for t in trades]
        if all(s in CANCELLED_STATES or s in ("Filled", "Inactive") for s in sts) or time.monotonic() - t0 >= timeout:
            return sts
        ib.sleep(0.25)


def _trade_msgs(t) -> str:
    msgs = [getattr(e, "message", "") for e in (getattr(t, "log", None) or [])]
    return "; ".join(dict.fromkeys(m for m in msgs if m))[:400]


def _ref_seen(ib, orders: List[dict], ref: str) -> bool:
    """Volt-e már ilyen orderRef-fel megbízás (nyitott, teljesült vagy ma végrehajtott)."""
    if any(o["ref"] == ref for o in orders):
        return True
    try:
        for t in ib.trades():
            if getattr(t.order, "orderRef", "") == ref:
                if t.orderStatus.status not in BAD_STATES or (_fnum(t.orderStatus.filled, 0.0) or 0.0) > 0:
                    return True
    except Exception:
        pass
    try:
        for f in ib.fills():
            if getattr(f.execution, "orderRef", "") == ref:
                return True
    except Exception:
        pass
    return False


def execute_buy(ib, ibm, tok: str, rec: dict) -> str:
    """Kapu (élő adatokkal) -> limit vétel (szülő, DAY) + védő stop (gyerek, GTC), státusz-ellenőrzéssel."""
    p = rec["params"]
    sym, qty, lim, stop = p["symbol"], int(p["qty"]), _px(p["limit"]), _px(p["stop"])
    ref = rec["ref"]
    ctx = build_context(ib, ibm, sym)
    if _ref_seen(ib, ctx["orders"], ref):
        return f"A(z) {ref} megbízás már be van küldve - nem küldöm újra. Részletek: order_status('{tok}')."
    reasons, warns = risk_check_buy({"symbol": sym, "qty": qty, "limit": lim, "stop": stop}, ctx, rec.get("checks"))
    if reasons:
        journal("BLOCKED", token=tok, order=p, reasons=reasons)
        return "ELUTASÍTVA a kockázati kapun (megerősítéskor, élő adatokkal):\n" + "\n".join(f"- {x}" for x in reasons)
    ex = exposure_info(ctx)
    is_new = sym not in ex["held_syms"] and sym not in ex["pending_syms"]
    acc = ctx["acct"].get("account") or ""
    c = ctx["contract"]
    parent = ibm.LimitOrder("BUY", qty, lim, tif="DAY", outsideRth=CFG.outside_rth, orderRef=ref, account=acc)
    parent.orderId = ib.client.getReqId()
    parent.transmit = False
    child = ibm.StopOrder("SELL", qty, stop, tif="GTC", parentId=parent.orderId, orderRef=ref, account=acc)
    child.orderId = ib.client.getReqId()
    child.transmit = True
    token_update(tok, submitted=True)
    tp = ib.placeOrder(c, parent)
    tc = ib.placeOrder(c, child)
    sp, sc = _await(ib, [tp, tc])
    journal("PLACED", token=tok, order=p, status=[sp, sc], quote=ctx.get("quote"), mode=mode_label())
    if sp in BAD_STATES:
        return f"Az IB ELUTASÍTOTTA a vételt ({sp}): {_trade_msgs(tp) or 'nincs részlet'}. Nem nyílt pozíció."
    if p.get("half"):
        half_positions_update(add=sym)               # jó rezsimben a napi rutin feltöltést javasol rá
    elif p.get("topup"):
        half_positions_update(remove=sym)
    head = f"BEKÜLDVE ({mode_label()}): BUY {qty} {sym} @ {lim:.2f} limit (DAY) | státusz: {sp}"
    if sc in BAD_STATES:
        filled = _fnum(tp.orderStatus.filled, 0.0) or 0.0
        if filled <= 0:
            ib.cancelOrder(parent)
            _await_cancel(ib, [tp])
            journal("PROTECT_FAIL_CANCEL", token=tok, msg=_trade_msgs(tc))
            return (f"A védő stopot az IB elutasította ({_trade_msgs(tc) or sc}), ezért a vételt VISSZAVONTAM "
                    f"(státusz: {tp.orderStatus.status}). Nem nyílt pozíció.")
        s2 = ibm.StopOrder("SELL", int(filled), stop, tif="GTC", orderRef=ref + "-P", account=acc)
        t2 = ib.placeOrder(c, s2)
        st2 = _await(ib, [t2])[0]
        record_trade(sym, is_new)
        journal("PROTECT_REPLACED", token=tok, filled=filled, status=st2)
        return (head + f"\nFIGYELEM: az eredeti védő stopot az IB elutasította, de már {filled:g} db teljesült. "
                f"Új önálló stop: SELL {int(filled)} @ {stop:.2f} | státusz: {st2}."
                + ("" if st2 in OK_STATES else " A VÉDELEM NEM IGAZOLT - azonnal ellenőrizd TWS-ben!"))
    record_trade(sym, is_new)
    txt = head + f"\nVédő stop: SELL {qty} {sym} @ {stop:.2f} (GTC, kereskedési időben aktiválódik) | státusz: {sc}"
    if sp not in OK_STATES or sc not in OK_STATES:
        txt += f"\nA státusz még nem végleges - pár perc múlva ellenőrizd: order_status('{tok}')."
    if warns:
        txt += "\nMegjegyzés: " + "; ".join(warns)
    return txt


def execute_close(ib, ibm, tok: str, rec: dict) -> str:
    """Zárás: előbb a védő stop(ok) törlése / átméretezése (ne nyílhasson short), aztán piacképes SELL limit."""
    p = rec["params"]
    sym, ref = p["symbol"], rec["ref"]
    ctx = build_context(ib, ibm, sym, need_pnl=False)
    if _ref_seen(ib, ctx["orders"], ref):
        return f"A(z) {ref} záró megbízás már be van küldve - nem küldöm újra. Részletek: order_status('{tok}')."
    plan = plan_close(sym, int(p.get("qty") or 0), ctx)
    if plan["reasons"]:
        journal("CLOSE_BLOCKED", token=tok, reasons=plan["reasons"])
        return "A zárás most nem indítható:\n" + "\n".join(f"- {x}" for x in plan["reasons"])
    c = ctx["contract"]
    acc = ctx["acct"].get("account") or ""
    stop_px = max([o["aux"] or 0.0 for o in plan["stops"]] or [0.0])
    changed = []
    for kind, o, newq in plan["actions"]:
        t = o["trade"]
        if kind == "cancel":
            ib.cancelOrder(t.order)
        else:
            t.order.totalQuantity = newq
            ib.placeOrder(t.contract, t.order)
        changed.append((kind, o, newq, t))
    if changed:
        cancels = [t for k, _, _, t in changed if k == "cancel"]
        if cancels:
            _await_cancel(ib, cancels)
        else:
            ib.sleep(0.5)
        hit = [o for k, o, _, t in changed if t.orderStatus.status == "Filled"]
        if hit:
            journal("CLOSE_ABORT_STOP_FILLED", token=tok, orders=[o["orderId"] for o in hit])
            return ("A védő stop közben teljesült (" + ", ".join(f"#{o['orderId']}" for o in hit) + "), a pozíció "
                    "(részben) már zárult - záró megbízást NEM küldtem (különben short nyílhatna). Nézd meg: status.")
        bad = [o for k, o, _, t in changed if k == "cancel" and t.orderStatus.status not in CANCELLED_STATES]
        if bad:
            journal("CLOSE_ABORT_STOP", token=tok, orders=[o["orderId"] for o in bad])
            return ("A védő stop törlését az IB nem igazolta vissza (" + ", ".join(f"#{o['orderId']}" for o in bad)
                    + "), ezért a záró megbízást NEM küldtem be (különben short nyílhatna). Ellenőrizd TWS-ben.")
    token_update(tok, submitted=True)
    order = ibm.LimitOrder("SELL", int(plan["qty"]), plan["limit"], tif="DAY", outsideRth=CFG.outside_rth,
                           orderRef=ref, account=acc)
    t = ib.placeOrder(c, order)
    st = _await(ib, [t], timeout=10.0, until_filled=True)[0]
    filled = _fnum(t.orderStatus.filled, 0.0) or 0.0
    journal("CLOSE", token=tok, symbol=sym, qty=plan["qty"], limit=plan["limit"], status=st, filled=filled,
            stop_actions=[(k, o["orderId"], n) for k, o, n, _ in changed], mode=mode_label())
    lines = [f"ZÁRÁS ({mode_label()}): SELL {plan['qty']} {sym} @ {plan['limit']:.2f} limit "
             f"(ár {plan['ref']:.2f} - {CFG.close_slippage_pct * 100:.1f}%) | státusz: {st}, teljesült: {filled:g} db"]
    for kind, o, newq, _ in changed:
        lines.append(f"Védő stop #{o['orderId']}: " + ("törölve" if kind == "cancel" else f"átméretezve {o['qty']:g} -> {newq} db"))
    if st in BAD_STATES and filled <= 0:
        msg = _trade_msgs(t) or st
        if changed and stop_px > 0:
            rp = ibm.StopOrder("SELL", int(plan["qty"]), _px(stop_px), tif="GTC", orderRef=ref + "-RP", account=acc)
            rt = ib.placeOrder(c, rp)
            rs = _await(ib, [rt])[0]
            lines.append(f"A záró megbízást az IB elutasította ({msg}). A védelmet visszaállítottam: SELL "
                         f"{plan['qty']} @ {stop_px:.2f} stop | státusz: {rs}"
                         + ("" if rs in OK_STATES else " - NEM IGAZOLT, ellenőrizd TWS-ben!"))
        else:
            lines.append(f"A záró megbízást az IB elutasította ({msg}). A pozíció változatlan.")
        return "\n".join(lines)
    if filled < plan["qty"]:
        lines.append("A záró megbízás még nem teljesült teljesen; DAY limitként tovább dolgozik. Amíg nem teljesül, "
                     "erre a részre nincs stop. Ellenőrizd pár perc múlva: status.")
    return "\n".join(lines)


def cancel_buy_orders(ib, ibm) -> Tuple[List[str], List[str]]:
    """A saját függő VÉTELI megbízások törlése (a bracket-gyerek stopok velük együtt törlődnek).
    A meglévő pozíciók védő stopjai érintetlenek maradnak."""
    acct = get_account(ib)
    orders = get_open_orders(ib, acct)
    done, foreign = [], []
    for o in orders:
        if o["action"] != "BUY":
            continue
        desc = f"#{o['orderId']} BUY {o['qty']:g} {o.get('key') or o['symbol']} {o['type']} {_f(o['lmt'])} ({o['status']})"
        if o["clientId"] != CFG.client_id:
            foreign.append(desc + f" [clientId {o['clientId']}]")
            continue
        ib.cancelOrder(o["trade"].order)
        done.append(desc)
    if done:
        ib.sleep(1.0)
    journal("CANCEL_BUYS", done=done, foreign=foreign)
    return done, foreign


def _option_ctx_with_fallback(ib, ibm, p: dict) -> dict:
    ctx = build_option_context(ib, ibm, p["symbol"], p["expiry"], p["strike"], p["right"])
    q = ctx.get("quote") or {}
    if ctx.get("contract") is not None and not (q.get("bid") and q.get("ask")):
        yq = yahoo_option_quote(p["symbol"], p["expiry"], p["strike"], p["right"])
        if yq and yq.get("bid") and yq.get("ask"):
            ctx["quote"], ctx["open_interest"] = yq, yq.get("oi")
    return ctx


def execute_option_buy(ib, ibm, tok: str, rec: dict) -> str:
    """Opcióvétel: kapu élő adatokkal -> limit BUY (DAY). Stop nincs: a kockázat a kifizetett prémium."""
    p = rec["params"]
    ref = rec["ref"]
    ctx = _option_ctx_with_fallback(ib, ibm, p)
    if _ref_seen(ib, ctx["orders"], ref):
        return f"A(z) {ref} megbízás már be van küldve - nem küldöm újra. Részletek: order_status('{tok}')."
    reasons, warns = risk_check_option(p, ctx)
    if reasons:
        journal("BLOCKED", token=tok, order=p, reasons=reasons)
        return "ELUTASÍTVA a kockázati kapun (megerősítéskor, élő adatokkal):\n" + "\n".join(f"- {x}" for x in reasons)
    ex = exposure_info(ctx)
    is_new = p["symbol"] not in ex["held_syms"] and p["symbol"] not in ex["pending_syms"]
    lim = _round_tick(float(p["limit"]), _option_tick(float(p["limit"]), ctx.get("increments")), "down")
    key = opt_key(p["symbol"], p["expiry"], p["strike"], p["right"])
    order = ibm.LimitOrder("BUY", int(p["contracts"]), lim, tif="DAY", orderRef=ref,
                           account=ctx["acct"].get("account") or "")
    token_update(tok, submitted=True)
    t = ib.placeOrder(ctx["contract"], order)
    st = _await(ib, [t])[0]
    journal("PLACED_OPT", token=tok, order=p, status=st, quote=ctx.get("quote"), mode=mode_label())
    if st in BAD_STATES:
        return f"Az IB ELUTASÍTOTTA az opcióvételt ({st}): {_trade_msgs(t) or 'nincs részlet'}. Nem nyílt pozíció."
    record_trade(p["symbol"], is_new)
    prem = int(p["contracts"]) * lim * float(ctx.get("mult") or 100)
    txt = (f"BEKÜLDVE ({mode_label()}): BUY {p['contracts']} × {key} @ {lim:.2f} limit (DAY) | státusz: {st}\n"
           f"Max. veszteség: a teljes prémium, kb. {prem + option_commission_usd(int(p['contracts']), lim):.0f} USD. "
           "Stop nincs; zárás: prepare_close_position(\"" + key + "\").")
    if st not in OK_STATES:
        txt += f"\nA státusz még nem végleges - pár perc múlva ellenőrizd: order_status('{tok}')."
    if warns:
        txt += "\nMegjegyzés: " + "; ".join(warns)
    return txt


def execute_option_close(ib, ibm, tok: str, rec: dict) -> str:
    p = rec["params"]
    key, ref = p["key"], rec["ref"]
    sym, exp, strike, right = parse_opt_key(key)
    ctx = _option_ctx_with_fallback(ib, ibm, {"symbol": sym, "expiry": exp, "strike": strike, "right": right})
    if _ref_seen(ib, ctx["orders"], ref):
        return f"A(z) {ref} záró megbízás már be van küldve - nem küldöm újra. Részletek: order_status('{tok}')."
    plan = plan_close_option(key, int(p.get("qty") or 0), ctx)
    if plan["reasons"]:
        journal("CLOSE_BLOCKED", token=tok, reasons=plan["reasons"])
        return "Az opció zárása most nem indítható:\n" + "\n".join(f"- {x}" for x in plan["reasons"])
    token_update(tok, submitted=True)
    order = ibm.LimitOrder("SELL", int(plan["qty"]), plan["limit"], tif="DAY", orderRef=ref,
                           account=ctx["acct"].get("account") or "")
    t = ib.placeOrder(ctx["contract"], order)
    st = _await(ib, [t], timeout=10.0, until_filled=True)[0]
    filled = _fnum(t.orderStatus.filled, 0.0) or 0.0
    journal("CLOSE_OPT", token=tok, key=key, qty=plan["qty"], limit=plan["limit"], status=st, filled=filled)
    txt = (f"OPCIÓ ZÁRÁSA ({mode_label()}): SELL {plan['qty']} × {key} @ {plan['limit']:.2f} limit (bid {plan['ref']:.2f}) | "
           f"státusz: {st}, teljesült: {filled:g}")
    if st in BAD_STATES and filled <= 0:
        txt += f"\nAz IB elutasította: {_trade_msgs(t) or st}. A pozíció változatlan."
    elif filled < plan["qty"]:
        txt += "\nMég nem teljesült teljesen; DAY limitként tovább dolgozik. Ellenőrizd pár perc múlva: status."
    return txt

# =====================================================================================
# 15. EGYSZER HASZNÁLATOS TOKENEK  (állapotgép: pending -> executing -> done / unknown)
# =====================================================================================


def half_positions() -> Dict[str, dict]:
    """A védekező piaci rezsimben fél méretben vett pozíciók (jó rezsimben a napi rutin feltöltést javasol rájuk)."""
    with state_tx():
        d = _read_json(HALF_FILE, {})
    return d if isinstance(d, dict) else {}


def half_positions_update(add: Optional[str] = None, remove: Optional[str] = None, keep: Optional[set] = None) -> None:
    with state_tx():
        d = _read_json(HALF_FILE, {})
        d = d if isinstance(d, dict) else {}
        if add:
            d[add] = {"since": str(ny_today())}
        if remove:
            d.pop(remove, None)
        if keep is not None:
            d = {k: v for k, v in d.items() if k in keep}
        _write_json(HALF_FILE, d)


def topup_proposals(ctx: dict, data: Dict[str, pd.DataFrame], reg: dict, exits: List[Tuple[str, str]],
                    proposals: List[dict], gate_ok: bool = True) -> List[dict]:
    """Félméret-mód: ha a piaci rezsim ismét jó, a fél méretben vett (és a stratégia szerint továbbra is tartandó)
    pozíciókra feltöltést javasol teljes méretre. A lezárt / nem teljesült félméretes vételeket törli a listából."""
    hp = half_positions()
    ex = exposure_info(ctx)
    live = set(ex["held_syms"]) | set(ex["pending_syms"])
    if any(s not in live for s in hp):
        half_positions_update(keep=live)
        hp = {s: v for s, v in hp.items() if s in live}
    st = ctx.get("state") or {}
    if (not hp or not reg.get("known") or not reg.get("ok") or ctx.get("kill") or (CFG.require_gate and not gate_ok)
            or int(st.get("trades", 0)) >= CFG.max_trades_per_day):
        return []
    acct = ctx.get("acct") or {}
    eqv = acct.get("equity_usd") or 0.0
    if eqv <= 0:
        return []
    used = sum(float(p.get("value_hint") or 0.0) for p in proposals if p.get("kind") != "tőkeáttétel")
    expo = ex["held_usd"] + ex["pending_usd"] + used - lev_sleeve_value(ctx)     # tőkeáttételes profilban csak a részvényrész
    avail = acct.get("avail_usd")
    avail = (avail - ex["pending_usd"] - used) if avail is not None else None
    exit_syms = {k for k, _ in exits}
    out: List[dict] = []
    for s in sorted(hp):
        if s in exit_syms or s in ex["pending_syms"] or s not in data:
            continue
        held = int(sum(p["qty"] for p in ctx["positions"].values()
                       if p["symbol"] == s and p.get("sec", "STK") == "STK" and p["qty"] > 0))
        if held <= 0:
            continue
        df = data[s]
        px = float(df["close"].iloc[-1])
        a = atr(df)
        stop = default_stop(px, a)
        tgt = size_position(eqv, px, stop, 1.0, expo - held * px, None, cfg=stock_sleeve_cfg())
        add = int(tgt["shares"]) - held
        if add <= 0:
            half_positions_update(remove=s)              # az árfolyam-emelkedéssel már elérte a teljes méretet
            continue
        if avail is not None:
            add = min(add, int(max(0.0, avail - 2.0) // px))
        if add <= 0:
            continue
        expo += add * px
        if avail is not None:
            avail -= add * px
        out.append({"no": len(proposals) + len(out) + 1, "kind": "feltöltés", "symbol": s, "sector": sector_of(s),
                    "price": px, "atr": a, "stop": stop, "stop_dist": px - stop, "qty_hint": add, "value_hint": add * px,
                    "risk_hint": add * (px - stop), "binding": f"feltöltés {held} -> {held + add} db", "kelly_full": 1.0,
                    "exp_net": 0.0, "p_win": 0.0, "p_stop": 0.0, "var5": 0.0, "z": 0.0, "mom": 0.0, "corr": [None, None],
                    "adv_usd": None, "earnings": None, "chart": None, "news": [], "size_scale": 1.0, "held_qty": held})
    return out


def lev_sleeve_value(ctx: dict, c: Optional["Config"] = None) -> float:
    """A tőkeáttételes rész ETF-jeinek piaci értéke + függő vételei (USD). Más profilban 0."""
    ls = lev_symbol_set(c)
    if not ls:
        return 0.0
    val = sum(abs(p.get("value_usd") or 0.0) for p in ctx["positions"].values()
              if p["symbol"] in ls and p.get("sec", "STK") == "STK" and p["qty"] > 0)
    pend = exposure_info(ctx)["pending_by_sym"]
    return val + sum(pend.get(x, 0.0) for x in ls)


def lev_sleeve_plan(ctx: dict, data: Dict[str, pd.DataFrame], status_: dict, proposals: List[dict]
                    ) -> Tuple[List[dict], List[Tuple[str, str]]]:
    """A tőkeáttételes rész napi terve: (vételi javaslatok, zárási / csökkentési javaslatok). A cél a számla lev_frac
    része a mai célállapot ETF-jében (risk-on: lev_on, risk-off: lev_off), a másik ETF zárandó. Visszaigazítás, ha a
    rész a céltól több mint lev_rebal_band ponttal (a hónap első napjain 3 ponttal) eltér."""
    c = CFG
    ls = lev_symbol_set(c)
    if not ls or not status_.get("known"):
        return [], []
    target = status_["target"].strip().upper()
    acct = ctx.get("acct") or {}
    eqv = acct.get("equity_usd") or 0.0
    if eqv <= 0:
        return [], []
    held: Dict[str, Tuple[int, float]] = {}
    for p in ctx["positions"].values():
        if p["symbol"] in ls and p.get("sec", "STK") == "STK" and p["qty"] > 0:
            q, v = held.get(p["symbol"], (0, 0.0))
            held[p["symbol"]] = (q + int(p["qty"]), v + abs(p.get("value_usd") or 0.0))
    ex = exposure_info(ctx)
    exits: List[Tuple[str, str]] = []
    others = {str(v.get(k, "")).strip().upper() for v in RISK_PROFILES.values() for k in ("lev_on", "lev_off")} - ls - {""}
    for p in ctx["positions"].values():             # egy korábbi tőkeáttételes profil ETF-je maradt a számlán
        if p["symbol"] in others and p.get("sec", "STK") == "STK" and p["qty"] > 0 \
                and all(k != p["symbol"] for k, _ in exits):
            exits.append((p["symbol"], f"egy korábbi profil tőkeáttételes ETF-je; az aktív profil ({c.risk_profile}) "
                                       f"nem használja - zárd"))
    freed = 0.0
    for sym, (q, v) in held.items():
        if sym != target:
            exits.append((sym, f"tőkeáttételes rész: {'RISK-ON' if status_['on'] else 'RISK-OFF'}, a cél most {target} "
                               f"(előbb ezt zárd, utána vedd meg a(z) {target}-t)"))
            freed += v
    q_t, v_t = held.get(target, (0, 0.0))
    cur = v_t + ex["pending_by_sym"].get(target, 0.0)
    tgt_val = c.lev_frac * eqv
    band = 0.03 if (c.rotation_days > 0 and ny_today().day <= c.rotation_days) else c.lev_rebal_band
    items: List[dict] = []
    if target not in data:
        return items, exits
    px = float(data[target]["close"].iloc[-1])
    if cur > tgt_val + band * eqv and q_t > 0:
        n = min(q_t, int((cur - tgt_val) // px))
        if n > 0:
            exits.append((target, f"visszaigazítás: a tőkeáttételes rész a számla {cur / eqv * 100:.0f}%-a (cél "
                                  f"{c.lev_frac * 100:.0f}%) - CSAK RÉSZBEN: prepare_close_position(\"{target}\", {n})"))
        return items, exits
    if ctx.get("kill") or tgt_val - cur <= band * eqv:
        return items, exits
    avail = acct.get("avail_usd")
    used = sum(float(p.get("value_hint") or 0.0) for p in proposals)
    room = tgt_val - cur
    if avail is not None:
        room = min(room, max(0.0, avail - ex["pending_usd"] - used + freed - 2.0))
    a = atr(data[target])
    stop = default_stop(px, a)
    add = min(int(room // px), int(c.max_order_value_usd // px))   # egy megbízás legfeljebb a megbízáslimit
    if add <= 0:
        return items, exits
    items.append({"kind": "tőkeáttétel", "symbol": target, "sector": "ETF", "price": px, "atr": a, "stop": stop,
                  "stop_dist": px - stop, "qty_hint": add, "value_hint": add * px, "risk_hint": add * (px - stop),
                  "binding": f"tőkeáttételes rész: cél a számla {c.lev_frac * 100:.0f}%-a ({'risk-on' if status_['on'] else 'risk-off'})",
                  "kelly_full": 1.0, "exp_net": 0.0, "p_win": 0.0, "p_stop": 0.0, "var5": 0.0, "z": 0.0, "mom": 0.0,
                  "corr": [None, None], "adv_usd": dollar_vol20(data[target]), "earnings": None, "chart": None,
                  "news": [], "size_scale": 1.0, "held_qty": q_t})
    return items, exits


TOKEN_KEEP_H = 72


def _tokens_load() -> dict:
    d = _read_json(PENDING_FILE, {})
    if d is _CORRUPT:
        journal("TOKENS_CORRUPT")
        return {}
    now = time.time()
    ttl = CFG.token_ttl_min * 60
    out = {}
    for k, v in d.items():
        if not isinstance(v, dict):
            continue
        age = now - float(v.get("created", 0))
        if v.get("state") == "pending" and age > ttl:
            continue
        if age > TOKEN_KEEP_H * 3600:
            continue
        out[k] = v
    return out


def create_token(kind: str, params: dict, checks: dict, summary: str) -> str:
    with state_tx():
        d = _tokens_load()
        tok = uuid.uuid4().hex[:8].upper()
        while tok in d:
            tok = uuid.uuid4().hex[:8].upper()
        d[tok] = {"kind": kind, "params": params, "checks": checks, "summary": summary, "created": time.time(),
                  "state": "pending", "ref": f"MCP-{tok}", "attempts": 0}
        _write_json(PENDING_FILE, d)
    journal("TOKEN", token=tok, kind=kind, params=params)
    return tok


def token_get(tok: str) -> Optional[dict]:
    with state_tx():
        v = _tokens_load().get((tok or "").strip().upper())
        return dict(v) if v else None


def token_update(tok: str, **kw) -> Optional[dict]:
    with state_tx():
        d = _tokens_load()
        rec = d.get(tok)
        if rec is None:
            return None
        rec.update(kw)
        _write_json(PENDING_FILE, d)
        return dict(rec)


def token_claim(tok: str) -> Tuple[Optional[dict], str]:
    """Atomikus átváltás pending -> executing. Csak egyszer sikerülhet."""
    with state_tx():
        d = _tokens_load()
        rec = d.get(tok)
        if rec is None:
            return None, "ismeretlen vagy lejárt token"
        if rec.get("state") != "pending":
            return None, f"a token állapota '{rec.get('state')}' - nem küldöm újra"
        rec["state"], rec["claimed"] = "executing", time.time()
        _write_json(PENDING_FILE, d)
        return dict(rec), ""


def pending_tokens() -> List[Tuple[str, dict]]:
    """A még jóváhagyásra váró (és le nem járt) tokenek, a legújabb elöl."""
    with state_tx():
        d = _tokens_load()
    items = [(k, v) for k, v in d.items() if v.get("state") == "pending"]
    return sorted(items, key=lambda kv: -float(kv[1].get("created", 0)))


def _check_phrase(s: str) -> bool:
    return bool(s) and s.strip().upper() == CFG.confirm_phrase.strip().upper()

# =====================================================================================
# 16. NAPI RUTIN  (háttérszálon; csak javaslatot ad)
# =====================================================================================


_ROUTINE_LOCK = threading.Lock()
_ROUTINE: Dict[str, Any] = {"state": "idle"}


def _rset(**kw) -> None:
    with _ROUTINE_LOCK:
        _ROUTINE.update(kw)


def _seed(sym: str) -> int:
    return zlib.crc32(f"{sym}|{ny_today()}".encode())


def run_daily_routine(progress=lambda m: None) -> str:
    uni = universe()
    syms = [BENCH] + [s for s in uni if s != BENCH]          # a SPY kell a rezsimhez: elsőként töltjük le
    levset = lev_symbol_set()
    if levset:                                               # tőkeáttételes rész: a jelpapírok és az ETF-ek is kellenek
        syms += [x for x in dict.fromkeys(sorted(levset) + [y.strip().upper() for y in CFG.lev_signal.split(",")]
                                          + [CFG.lev_underlying.strip().upper()]) if x and x not in syms]
    progress("árfolyamok letöltése")
    data, src = load_prices(syms, use_ib=True, progress=progress)
    missing = [s for s in syms if s not in data]
    cnt: Dict[str, int] = {}
    for v in src.values():
        cnt[v] = cnt.get(v, 0) + 1
    progress("rezsim, rangsor, backtest")
    reg = market_regime(data)
    lstat = lev_status(data) if levset else None
    rank = rank_universe({s: d for s, d in data.items() if s in uni}, uni)
    bt = backtest_momentum(data, uni)
    gate_ok = bool(bt.get("ok") and bt.get("passed"))
    progress("számla és pozíciók")
    ctx, ctx_err = None, None
    try:
        ctx = ib_job(lambda ib, ibm: build_context(ib, ibm), wait=120)
    except Exception as e:
        ctx_err = _err(e)
    blockers: List[str] = []
    half_now = bool(CFG.regime_filter and CFG.regime_half and not reg.get("ok"))   # ismeretlen rezsimben is óvatos
    if CFG.regime_filter and not CFG.regime_half and not reg["ok"]:
        blockers.append(reg["text"])
    if CFG.require_gate and not gate_ok:
        blockers.append("a backtest-kapu nem ment át" + (f" ({bt.get('reason')})" if not bt.get("ok") else ""))
    if ctx is None:
        blockers.append(f"a számla nem érhető el: {ctx_err}")
    elif ctx["kill"]:
        blockers.append("KILL SWITCH aktív")
    proposals: List[dict] = []
    skipped: List[Tuple[str, str]] = []
    issues: List[str] = []
    exits: List[Tuple[str, str]] = []
    if ctx is not None:
        issues, _ = protection_report(ctx)
        exits = exit_suggestions(ctx, rank, reg, uni)
    progress("jelöltek, Monte Carlo, méretezés")
    if ctx is not None and not blockers:
        ex = exposure_info(ctx)
        st = ctx["state"]
        acct = ctx["acct"]
        names = set(ex["held_syms"]) | set(ex["pending_syms"])
        slots = min(CFG.max_positions - len(names), CFG.max_new_per_day - len(st.get("new_syms") or []),
                    CFG.max_trades_per_day - int(st.get("trades", 0)))
        if CFG.core_frac > 0:                       # mag-profil: legfeljebb top_n momentum-papír az ETF-mag mellett
            slots = min(slots, CFG.top_n - len(names - core_symbol_set()))
        if levset:                                  # tőkeáttételes profil: top_n papír az ETF-rész mellett
            slots = min(slots, CFG.top_n - len(names - levset))
        if slots <= 0:
            blockers.append("nincs szabad hely (pozíciószám / napi új pozíció / napi tradeszám limit)")
        scfg = stock_sleeve_cfg()                   # tőkeáttételes profilban a részvényrész méretezése (máshol: CFG)
        exposure = ex["held_usd"] + ex["pending_usd"] - lev_sleeve_value(ctx)
        avail = acct.get("avail_usd")
        avail = (avail - ex["pending_usd"]) if avail is not None else None
        chosen: List[str] = []
        cand = eligible_rank(rank)
        for _, row in cand.head(3 * CFG.top_n).iterrows():          # csak a rangsor első 3×N helyéről
            if len(chosen) >= max(slots, 0):
                break
            s = row["symbol"]
            if s in names:
                continue
            sec = sector_of(s)
            if sum(1 for x in names | set(chosen) if sector_of(x) == sec) >= CFG.max_per_sector:
                skipped.append((s, f"szektorlimit ({sec})"))
                continue
            corr, other = max_correlation(s, list(names - levset) + chosen, data)
            if corr is not None and corr >= CFG.corr_max:
                skipped.append((s, f"korreláció {corr:.2f} ({other})"))
                continue
            e = next_earnings(s)
            if e and 0 <= (e - ny_today()).days <= CFG.earnings_block_days:
                skipped.append((s, f"gyorsjelentés {e}"))
                continue
            df = data[s]
            a = atr(df)
            px = float(df["close"].iloc[-1])
            tgt_val = min(scfg.max_position_pct, scfg.max_total_exposure_pct / max(1, scfg.top_n)) * (acct.get("equity_usd") or 0)
            sh_est = max(1, int(tgt_val // px)) if tgt_val else None
            mc = monte_carlo(df["close"].values, a, seed=_seed(s), cost_rt=round_trip_cost_frac(px, sh_est))
            if CFG.mc_filter and mc["exp_net"] <= 0:        # Kelly-korlát nélkül is: negatív várható értékűt nem javasol
                skipped.append((s, f"a MC szerint negatív a várható nettó hozam ({mc['exp_net'] * 100:+.2f}%)"))
                continue
            sz = size_position(acct.get("equity_usd"), px, mc["stop"], mc["kelly_full"], exposure, avail,
                               cfg=half_cfg(scfg) if half_now else scfg)
            if sz["shares"] <= 0:
                skipped.append((s, f"a méretezés 0 db-ot ad ({sz['binding']})"))
                continue
            exposure += sz["value"]
            avail = (avail - sz["value"]) if avail is not None else None
            chosen.append(s)
            proposals.append({
                "no": len(proposals) + 1, "symbol": s, "sector": sec, "price": px, "atr": a, "stop": mc["stop"],
                "stop_dist": px - mc["stop"], "qty_hint": sz["shares"], "value_hint": sz["value"], "risk_hint": sz["risk_usd"],
                "binding": sz["binding"], "kelly_full": mc["kelly_full"], "exp_net": mc["exp_net"], "p_win": mc["p_win_net"],
                "p_stop": mc["p_stop"], "var5": mc["var5"], "z": float(row["z"]), "mom": float(row["mom"]),
                "corr": [corr, other], "adv_usd": float(row["dollar_vol"]), "earnings": e.isoformat() if e else None,
                "chart": chart_mc(s, mc), "news": news_items(s, 2), "size_scale": 0.5 if half_now else 1.0})
    if ctx is not None and CFG.regime_filter and CFG.regime_half:
        try:
            proposals += topup_proposals(ctx, data, reg, exits, proposals, gate_ok)
        except Exception:
            log.exception("feltöltési javaslat")
    if ctx is not None and levset:                  # tőkeáttételes rész: váltás / visszaigazítás / vétel
        try:
            lev_items, lev_exits = lev_sleeve_plan(ctx, data, lstat or {}, proposals)
            exits += lev_exits
            for it in lev_items:
                it["no"] = len(proposals) + 1
                proposals.append(it)
        except Exception:
            log.exception("tőkeáttételes rész")
    payload = {"created": time.time(), "asof": _asof_key(), "items": proposals, "blockers": blockers}
    with state_tx():
        _write_json(PROPOSALS_FILE, payload)
    journal("ROUTINE", proposals=[p["symbol"] for p in proposals], blockers=blockers, exits=exits)
    opp = None
    if CFG.risk_profile == "agressziv":
        progress("kockázatos lehetőségek")
        try:
            opp = run_opportunity_scan([], top=5, include_scanner=True, progress=progress)
        except Exception as e:
            log.warning("lehetőség-szűrő a rutinban: %s", e)
    progress("PDF jelentés")
    pdf = None
    try:
        pdf = _routine_pdf(reg, bt, rank, proposals, skipped, blockers, ctx, issues, cnt, missing, exits, opp, lstat)
    except Exception:
        log.exception("PDF hiba")
    # ---- összefoglaló szöveg
    L = [f"NAPI RUTIN - {ny_today()} ({mode_label()}, v{VERSION}, profil: {CFG.risk_profile})",
         f"Univerzum: {universe_source()}",
         f"Adat: {len(data)}/{len(syms)} szimbólum (" + ", ".join(f"{k}: {v}" for k, v in cnt.items()) + ")"
         + (f" | hiányzik: {', '.join(missing[:8])}" if missing else ""),
         "Piaci rezsim: " + (reg["text"].replace("védekező (nincs új vétel)", "védekező (az új pozíciók fél méretűek)")
                             .replace("a modell nem javasol vételt", "óvatosságból az új pozíciók fél méretűek")
                             if half_now else reg["text"])
         + ("" if CFG.regime_filter else " (ebben a profilban nem tiltja a vételt)"),
         f"Stratégia: {strategy_text()}"]
    if lstat is not None:
        L.append(f"Tőkeáttételes rész ({CFG.lev_frac * 100:.0f}%): {lstat['text']}"
                 + (f" -> cél: {lstat['target']}" if lstat.get("known") else ""))
    if CFG.paper_only:
        L.append("KÍSÉRLETI PROFIL: csak PAPER számlán enged vételt" + (" - EZ ÉLES PORT, a vételek tiltva!" if is_live() else ""))
    if CFG.rotation_days > 0:
        lim, strict = exit_rank_limit()
        L.append("Havi forduló: " + (f"MA ÉRVÉNYES - a rangsor első {lim} helyéről kieső papírokra is zárást javaslok"
                                      if strict else f"a hónap első {CFG.rotation_days} napján; ma a top-{lim} puffer számít"))
    if bt.get("ok"):
        failed = [c[0] for c in bt["checks"] if not c[1]]
        L.append(f"Backtest-kapu ({bt['start']} - {bt['end']}, {bt['lag']} napos késleltetés): "
                 + ("ÁTMENT" if bt["passed"] else "NEM MENT ÁT - " + "; ".join(failed))
                 + f" | Sharpe {bt['strategy']['sharpe']:.2f}, PSR {bt['strategy']['psr']:.2f}, többlethozam {bt['excess_cagr'] * 100:+.1f}%/év"
                 + ("" if CFG.require_gate else " (ebben a profilban nem kötelező)")
                 + " | túlélési torzítás: a mai tagokon mérve, a valós hozam várhatóan kisebb")
    else:
        L.append(f"Backtest: nem futott ({bt.get('reason')})")
    if ctx is not None:
        a = ctx["acct"]
        L.append(f"Számla: {_f(a.get('equity_usd'), 0)} USD | napi eredmény {_pct(ctx['risk'].get('day_ret'), 2)} | "
                 f"kill switch: {'BE' if ctx['kill'] else 'ki'}")
        if CFG.core_frac > 0:
            L.append(core_note(ctx))
    if issues:
        L.append("VÉDELMI PROBLÉMÁK: " + " | ".join(issues))
    if exits:
        L.append("ZÁRÁSI JAVASLATOK (a stratégia szabálya szerint; nem automatikus):")
        L += [f"- {k}: {why}" + ("" if "prepare_close_position(" in why else f" -> prepare_close_position(\"{k}\")")
              for k, why in exits]
    if blockers:
        L.append(("Új pozícióra nincs javaslat: " if proposals else "Nincs vételi javaslat: ") + "; ".join(blockers))
    if proposals:
        L.append("JAVASLATOK (ez még NEM vásárlás):")
        for p in proposals:
            if p.get("kind") == "tőkeáttétel":
                L.append(f"{p['no']}. {p['symbol']} TŐKEÁTTÉTELES RÉSZ: ~{p['qty_hint']} db @ ~{p['price']:.2f} (tegnapi záró), "
                         f"~{_f(p['value_hint'], 0)} USD | stop ~{p['stop']:.2f} ({stop_text()}) | {p['binding']}"
                         + (f" | már tartott: {p['held_qty']} db" if p.get("held_qty") else ""))
                continue
            if p.get("kind") == "feltöltés":
                L.append(f"{p['no']}. {p['symbol']} FELTÖLTÉS ({p['sector']}): +{p['qty_hint']} db @ ~{p['price']:.2f} (tegnapi "
                         f"záró) -> {p['held_qty'] + p['qty_hint']} db = teljes méret (a védekező rezsimben fél méretben vetted, "
                         f"a rezsim azóta javult) | az új darabok stopja ~{p['stop']:.2f} ({stop_text()})")
                continue
            L.append(f"{p['no']}. {p['symbol']} ({p['sector']}): ~{p['qty_hint']} db @ ~{p['price']:.2f} (tegnapi záró), stop ~{p['stop']:.2f} "
                     f"({stop_text()}) | kockázat ~{_f(p['risk_hint'], 0)} USD | MC {CFG.horizon_days} nap: várható nettó "
                     f"{p['exp_net'] * 100:+.2f}%, stop esélye {p['p_stop'] * 100:.0f}% | korlát: {p['binding']}"
                     + (" | FÉL MÉRET (védekező piaci rezsim)" if float(p.get("size_scale", 1.0)) < 1.0 else ""))
        L.append("Vételhez: prepare_proposal_order(<sorszám>) élő árral újraszámol, majd a felhasználó maga írja be a jelszót "
                 "(confirm_order).")
    if skipped:
        L.append("Kihagyva: " + ", ".join(f"{s} ({why})" for s, why in skipped[:10]))
    if opp is not None:
        L.append("")
        L.append(opportunity_text(opp))
    if pdf:
        L.append(f"PDF jelentés: {pdf}")
    return "\n".join(L)


def core_note(ctx: dict) -> str:
    """Az ETF-mag állapota a 'mag' profilhoz (a magot a felhasználó kézzel veszi meg és tartja)."""
    cs = core_symbol_set()
    eqv = (ctx.get("acct") or {}).get("equity_usd") or 0.0
    val = sum(abs(p.get("value_usd") or 0.0) for p in ctx["positions"].values()
              if p["symbol"] in cs and p.get("sec", "STK") == "STK")
    if eqv <= 0:
        return "ETF-mag: a számlaérték nem ismert."
    if val <= 0:
        return (f"ETF-mag: nincs. A profil szerint a számla {CFG.core_frac * 100:.0f}%-a (~{_f(CFG.core_frac * eqv, 0)} USD) "
                "egy S&P 500 UCITS ETF-ben lenne (pl. CSPX vagy VUAA); ezt kézzel vedd meg a TWS-ben.")
    share = val / eqv
    return (f"ETF-mag: a számla {share * 100:.0f}%-a (cél {CFG.core_frac * 100:.0f}%)"
            + (" - érdemes visszaigazítani a célhoz" if abs(share - CFG.core_frac) > 0.10 else ""))


def exit_suggestions(ctx: dict, rank: pd.DataFrame, reg: dict, uni: Dict[str, str]) -> List[Tuple[str, str]]:
    """Mely pozíciókat zárná a stratégia: SMA200 alá esett, kiesett a rangsor első 2×N helyéről (puffer a felesleges
    forgás ellen; a havi forduló napjain az első N helyről), védekező piaci rezsim, kikerült a dinamikus univerzumból
    (S&P 500); opciónál a közeli lejárat."""
    out: List[Tuple[str, str]] = []
    ok = eligible_rank(rank)
    lim, strict = exit_rank_limit()
    top_set = set(ok["symbol"].head(lim)) if len(ok) else set()
    gone = universe_dropouts()                      # v5.2: a dinamikus listából (S&P 500) kikerült papírok
    for key, p in ctx["positions"].items():
        if p["qty"] <= 0:
            continue
        if p.get("sec") == "OPT":
            d = days_to_expiry(p.get("expiry"))
            if d is not None and d <= 7:
                out.append((key, f"{d} nap múlva lejár"))
            continue
        s = p["symbol"]
        why = []
        if CFG.regime_filter and not CFG.regime_half and reg.get("known") and not reg.get("ok"):
            why.append("védekező piaci rezsim (SPY az SMA200 alatt)")
        if s in uni and len(rank):
            row = rank[rank["symbol"] == s]
            if row.empty or (CFG.trend_filter and not bool(row.iloc[0]["trend_ok"])):
                why.append("a saját SMA200-a alá esett" if CFG.trend_filter else "nincs friss rangsor-adat a papírhoz")
            elif CFG.abs_mom_filter and not bool(row.iloc[0].get("abs_ok", True)):
                why.append("negatív lett a 12 havi hozama (abszolút momentum)")
            elif s not in top_set:
                why.append(f"kiesett a momentum-rangsor első {lim} helyéről" + (" (havi forduló)" if strict else ""))
        elif s in gone and s not in uni and s not in core_symbol_set():
            why.append(f"kikerült az univerzumból (S&P 500; utoljára a {gone[s]}-i listán szerepelt)")
        if why:
            out.append((s, "; ".join(why)))
    return out


def _routine_pdf(reg, bt, rank, proposals, skipped, blockers, ctx, issues, cnt, missing, exits=None, opp=None,
                 lstat=None) -> str:
    B: List[tuple] = [("h", "Összefoglaló")]
    B.append(("p", f"Piaci rezsim: {reg['text']}"))
    if lstat is not None:
        B.append(("p", f"Tőkeáttételes rész ({CFG.lev_frac * 100:.0f}%, {CFG.lev_on} / {CFG.lev_off}): {lstat['text']}"))
    if CFG.paper_only:
        B.append(("p", "KÍSÉRLETI PROFIL - csak PAPER számlán. A 3x ETF egy rossz napon 20-35%-ot is eshet; a teszten a "
                       "legnagyobb visszaesés -42...-60% volt."))
    B.append(("p", "Adatforrás: " + ", ".join(f"{k}: {v}" for k, v in cnt.items())
              + (f"; hiányzik: {', '.join(missing)}" if missing else "")))
    for b in blockers:
        B.append(("li", f"Nincs vételi javaslat: {b}"))
    if ctx is not None:
        a, rk = ctx["acct"], ctx["risk"]
        B.append(("p", f"Számla: {_f(a.get('equity_usd'), 0)} USD (alapdeviza {a.get('base_ccy')}), elérhető "
                       f"{_f(a.get('avail_usd'), 0)} USD | napi {_pct(rk.get('day_ret'), 2)}, heti {_pct(rk.get('week_ret'), 2)}, "
                       f"csúcstól {_pct(rk.get('dd'), 2)} | kill switch: {'BE' if ctx['kill'] else 'ki'}"))
    B.append(("p", f"Univerzum: {universe_source()}"))
    B.append(("h", "Backtest-kapu"))
    B.append(("p", f"FIGYELEM: {SURVIVORSHIP_WARNING}"))
    if bt.get("ok"):
        B.append(("p", f"Időszak: {bt['start']} - {bt['end']}, {bt['n_symbols']} papír, átl. forgás {bt['avg_turnover']:.2f}/újrasúlyozás"))
        B.append(("table", [["Ellenőrzés", "Eredmény", "Érték"]] + [[c[0], "OK" if c[1] else "BUKOTT", c[2]] for c in bt["checks"]]))
        img = chart_backtest(bt["curves"])
        if img:
            B.append(("img", img))
        if bt.get("grid"):
            B.append(("table", [["top_n", "skip", "Sharpe", "többlethozam/év"]]
                      + [[g["top_n"], g["skip"], f"{g['sharpe']:.2f}", f"{g['excess'] * 100:+.1f}%"] for g in bt["grid"]]))
        for n in bt["notes"]:
            if n != SURVIVORSHIP_WARNING:            # fent már kiemelve szerepel
                B.append(("li", n))
    else:
        B.append(("p", f"Nem futott: {bt.get('reason')}"))
    B.append(("h", "Momentum-rangsor (top 15, likvid papírok)"))
    if len(rank):
        rows = [["#", "Papír", "Szektor", "Ár", "12-1 mom.", "Vol", "z", "Trend"]]
        for i, r in rank.head(15).iterrows():
            rows.append([i + 1, r["symbol"], r["sector"], f"{r['price']:.2f}", f"{r['mom'] * 100:+.1f}%",
                         f"{r['vol'] * 100:.0f}%", "n/a" if pd.isna(r["z"]) else f"{r['z']:+.2f}", "igen" if r["trend_ok"] else "nem"])
        B.append(("table", rows))
    B.append(("h", "Javaslatok (nem megbízás)"))
    if proposals:
        rows = [["#", "Papír", "db", "Ár", "Stop", "Kockázat", "MC várható", "Stop esély", "Korlát"]]
        for p in proposals:
            tu = p.get("kind") in ("feltöltés", "tőkeáttétel")
            rows.append([p["no"], p["symbol"] + (f" ({p['kind']})" if tu else ""), p["qty_hint"], f"{p['price']:.2f}", f"{p['stop']:.2f}",
                         f"{_f(p['risk_hint'], 0)} USD", "-" if tu else f"{p['exp_net'] * 100:+.2f}%",
                         "-" if tu else f"{p['p_stop'] * 100:.0f}%", p["binding"]])
        B.append(("table", rows))
        for p in proposals:
            B.append(("h", f"{p['no']}. {p['symbol']}"))
            if p.get("chart"):
                B.append(("img", p["chart"], 15))
            for n in p.get("news") or []:
                B.append(("li", n))
    else:
        B.append(("p", "Ma nincs vételi javaslat."))
    if skipped:
        B.append(("p", "Kihagyva: " + ", ".join(f"{s} ({w})" for s, w in skipped)))
    if ctx is not None:
        B.append(("h", "Pozíciók és védelem"))
        rows = [["Pozíció", "db / kontraktus", "Ár", "Érték (USD)", "Forrás"]]
        for k, p in ctx["positions"].items():
            rows.append([k, f"{p['qty']:g}", _f(p["price"]), _f(p["value_usd"], 0), p["src"]])
        if len(rows) > 1:
            B.append(("table", rows))
        default_note = "Minden long részvénypozíció mögött van stop." if ctx["positions"] else "Nincs nyitott pozíció."
        for i in issues or [default_note]:
            B.append(("li", i))
        if exits:
            B.append(("h", "Zárási javaslatok (a stratégia szabálya szerint)"))
            for k, why in exits:
                B.append(("li", f"{k}: {why}"))
    if opp is not None:
        B.append(("h", "Kockázatos lehetőségek (szűrő, nem validált stratégia)"))
        df = opp["df"]
        if df is not None and len(df):
            rows = [["#", "Papír", "Pontszám", "Érték", "Növ.", "Potenciál", "Lendület", "Kockázat", "Ár", "Jelzők"]]
            for i, (sym, r) in enumerate(df.head(opp["top"]).iterrows(), 1):
                rows.append([i, sym, f"{r['score']:.0f}", f"{r['value']:.0f}", f"{r['growth']:.0f}", f"{r['upside_s']:.0f}",
                             f"{r['momentum']:.0f}", f"{r['risk_level']} ({r['vol'] * 100:.0f}%)", f"{r['price']:.2f}",
                             ", ".join(r["flags"]) or "-"])
            B.append(("table", rows))
            for sym, idea in opp["ideas"].items():
                B.append(("li", f"{sym} " + option_idea_text(idea, opp["equity"]).split("\n")[0]))
        else:
            B.append(("p", "Nincs pontozható papír."))
    B.append(("p", "Ez a jelentés nem befektetési tanács. " + SURVIVORSHIP_WARNING + " A Monte Carlo "
                   "feltevéseken alapul, a vételi döntés és a felelősség a felhasználóé."))
    path = OUT_DIR / f"Napi_Jelentes_{ny_today():%Y%m%d}.pdf"
    return build_pdf(path, "IBKR Quant - Napi jelentés", B)


def _routine_thread() -> None:
    try:
        txt = run_daily_routine(lambda m: _rset(step=m))
        _rset(state="done", result=txt, finished=time.time())
    except Exception as e:
        log.exception("napi rutin hiba")
        _rset(state="error", error=_err(e), finished=time.time())


def _routine_text(prefix: str = "") -> str:
    with _ROUTINE_LOCK:
        r = dict(_ROUTINE)
    if r["state"] == "running":
        el = time.time() - r.get("started", time.time())
        return prefix + f"A napi rutin fut ({el:.0f} mp), jelenleg: {r.get('step', '?')}. Kérdezd le később: daily_routine_status."
    if r["state"] == "done":
        return prefix + r.get("result", "")
    if r["state"] == "error":
        return prefix + f"A napi rutin hibával állt le: {r.get('error')}"
    return prefix + "A napi rutin ebben a szerver-munkamenetben még nem futott. Indítás: start_daily_routine."

# =====================================================================================
# 17. MCP ESZKÖZÖK
# =====================================================================================


def _tool(fn):
    """Minden eszköz hibája olvasható szövegként jut vissza (nem nyers kivételként)."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            _sync_profile_from_file()
            return fn(*args, **kwargs)
        except Exception as e:
            return _err(e)
    return mcp.tool()(wrapper)


def _sym(s: str) -> str:
    v = (s or "").strip().upper()
    if not SYMBOL_RE.match(v):
        raise ValueError(f"érvénytelen szimbólum: {s!r}")
    return v


def _buy_text(order: dict, ctx: dict, warns: List[str], tok: str, extra: str = "") -> str:
    eq = ctx["acct"]["equity_usd"]
    qty, lim, stop = order["qty"], order["limit"], order["stop"]
    com = commission_usd(qty, lim)
    notional, risk = qty * lim, qty * (lim - stop) + 2 * com
    return (f"VÉTEL ELŐKÉSZÍTVE ({mode_label()}, profil: {CFG.risk_profile}) - még NINCS beküldve\n"
            f"BUY {qty} {order['symbol']} @ {lim:.2f} limit (DAY) + védő stop {stop:.2f} (GTC)\n"
            f"Érték: {_f(notional, 0)} USD ({notional / eq * 100:.1f}% a számlából) | kockázat a stopig a jutalékkal: "
            f"{_f(risk, 0)} USD ({risk / eq * 100:.2f}%) | jutalék oldalanként ~{com:.2f} USD\n" + extra
            + (f"Megjegyzés: {'; '.join(warns)}\n" if warns else "")
            + f"Token: {tok} (érvényes {CFG.token_ttl_min} percig)\n"
            "Beküldés: a felhasználó írja be a jelszót, utána confirm_order(token, phrase). "
            "Claude: a jelszót kérd a felhasználótól, ne töltsd ki helyette.")


@_tool
def status() -> str:
    """Teljes állapot: számla, napi/heti eredmény, drawdown, limitek, pozíciók piaci értéken, védő stopok,
    nyitott megbízások, figyelmeztetések, kill switch, napi rutin."""
    ctx = ib_job(lambda ib, ibm: build_context(ib, ibm))
    a, rk, st = ctx["acct"], ctx["risk"], ctx["state"]
    ex = exposure_info(ctx)
    issues, prot = protection_report(ctx)
    eq = a.get("equity_usd") or 0.0
    L = [f"=== IBKR ÁLLAPOT ({mode_label()}, v{VERSION}, clientId {CFG.client_id}, profil: {CFG.risk_profile}) ===",
         f"Számla: {a.get('account') or '?'} | nettó vagyon {_f(a.get('net_liq_base'), 0)} {a.get('base_ccy')} "
         f"(~{_f(a.get('equity_usd'), 0)} USD) | elérhető {_f(a.get('avail_usd'), 0)} USD",
         f"NY kereskedési nap {st['day']}: eredmény {_pct(rk.get('day_ret'), 2)} ({rk.get('day_src') or 'n/a'}) | "
         f"hét {_pct(rk.get('week_ret'), 2)} | csúcstól {_pct(rk.get('dd'), 2)} (limitek: -{CFG.max_daily_loss_pct * 100:.0f}% / "
         f"-{CFG.max_weekly_loss_pct * 100:.0f}% / -{CFG.max_drawdown_pct * 100:.0f}%)",
         f"Ma: {st.get('trades', 0)}/{CFG.max_trades_per_day} vétel, {len(st.get('new_syms') or [])}/{CFG.max_new_per_day} új pozíció | "
         f"KILL SWITCH: {'BE - ' + KILL_FILE.read_text(encoding='utf-8').strip() if ctx['kill'] else 'ki'}"]
    if st.get("note"):
        L.append(f"FIGYELEM: {st['note']}")
    if a.get("account_problem"):
        L.append(f"FIGYELEM: {a['account_problem']}")
    if eq:
        L.append(f"Kitettség: {(ex['held_usd'] + ex['pending_usd']) / eq * 100:.1f}% (pozíciók {ex['held_usd'] / eq * 100:.1f}% + "
                 f"függő vételek {ex['pending_usd'] / eq * 100:.1f}%), limit {CFG.max_total_exposure_pct * 100:.0f}%")
    L.append("Pozíciók:" if ctx["positions"] else "Pozíciók: nincs")
    for key, p in ctx["positions"].items():
        pct = f" ({p['value_usd'] / eq * 100:.1f}%)" if (eq and p.get("value_usd")) else ""
        if p.get("sec") == "OPT":
            pnl = ""
            if p.get("avg_cost") and p.get("price"):
                pnl = f" | eredmény {(p['price'] / p['avg_cost'] - 1) * 100:+.0f}%"
            L.append(f"- {key}: {p['qty']:g} kontraktus @ {_f(p['price'])} = {_f(p['value_usd'], 0)} USD{pct} [{p['src']}] | "
                     f"lejárat {days_to_expiry(p.get('expiry'))} nap múlva{pnl}")
        else:
            L.append(f"- {p['symbol']} {p['qty']:g} db @ {_f(p['price'])} = {_f(p['value_usd'], 0)} USD{pct} [{p['src']}] | "
                     f"stop alatt: {prot.get(p['symbol'], 0):g} db")
    L.append("Nyitott megbízások:" if ctx["orders"] else "Nyitott megbízások: nincs")
    for o in ctx["orders"]:
        px = _f(o["lmt"]) if o["lmt"] else _f(o["aux"])
        own = "" if o["clientId"] == CFG.client_id else f" [idegen, clientId {o['clientId']}]"
        L.append(f"- #{o['orderId']} {o['action']} {o['type']} {o['qty']:g} {o.get('key') or o['symbol']} @ {px} {o['tif']} ({o['status']})"
                 + (f" [{o['ref']}]" if o["ref"] else "") + own)
    if issues:
        L.append("VÉDELMI FIGYELMEZTETÉSEK:")
        L.extend(f"- {i}" for i in issues)
    with _ROUTINE_LOCK:
        rs = _ROUTINE.get("state")
    L.append(f"Napi rutin: {rs} | univerzum: {universe_source()}")
    return "\n".join(L)


@_tool
def check_balance() -> str:
    """Számlaegyenleg és vásárlóerő (alapdevizában és USD-ben)."""
    ac = ib_job(lambda ib, ibm: get_account(ib))
    return (f"Számla adatok ({mode_label()}):\n- Számla: {ac.get('account') or ', '.join(ac.get('account_ids') or []) or '?'}\n"
            f"- Alapdeviza: {ac['base_ccy']}\n- Nettó vagyon: {_f(ac['net_liq_base'], 0)} {ac['base_ccy']} (~{_f(ac['equity_usd'], 0)} USD)\n"
            f"- Elérhető fedezet: {_f(ac['avail_usd'], 0)} USD\n- Vásárlóerő: {_f(ac['buying_power_usd'], 0)} USD\n"
            f"- Készpénz: {_f(ac['cash_usd'], 0)} USD" + (f"\nFIGYELEM: {ac['account_problem']}" if ac.get("account_problem") else ""))


@_tool
def get_stock_price(ticker: str) -> str:
    """Egy amerikai részvény aktuális jegyzése (bid/ask/utolsó/előző záró) és a piac nyitvatartása."""
    sym = _sym(ticker)

    def job(ib, ibm):
        c = _qualify(ib, ibm, sym)
        if c is None:
            return None, None, None
        q = get_quote(ib, c)
        try:
            cds = ib.reqContractDetails(c)
            det = cds[0] if cds else None
        except Exception:
            det = None
        return c, q, market_status(det)

    c, q, ms = ib_job(job)
    if c is None:
        return f"Nincs ilyen szimbólum: {sym}"
    return (f"{sym}: bid {_f(q['bid'])} | ask {_f(q['ask'])} | utolsó {_f(q['last'])} | előző záró {_f(q['close'])} USD"
            + (f" | spread {q['spread'] * 100:.2f}%" if q.get("spread") is not None else "")
            + f"\nPiac: {ms[1]}" + ("\n(Késleltetett adat, 15-20 perc.)" if q["delayed"] else ""))


SCAN_CODES = {"MOST_ACTIVE", "TOP_PERC_GAIN", "TOP_PERC_LOSE", "HOT_BY_VOLUME", "HIGH_OPEN_GAP", "LOW_OPEN_GAP",
              "TOP_TRADE_COUNT", "HIGH_VS_52W_HL", "LOW_VS_52W_HL"}


@_tool
def scan_market(scan_type: str = "MOST_ACTIVE") -> str:
    """IB piaci szkenner (amerikai részvények, ár >= 5 USD). Típusok: MOST_ACTIVE, TOP_PERC_GAIN, TOP_PERC_LOSE,
    HOT_BY_VOLUME, HIGH_OPEN_GAP, LOW_OPEN_GAP, TOP_TRADE_COUNT, HIGH_VS_52W_HL, LOW_VS_52W_HL."""
    code = (scan_type or "").strip().upper()
    if code not in SCAN_CODES:
        return f"Ismeretlen szkenner-típus: {scan_type}. Választható: {', '.join(sorted(SCAN_CODES))}"

    def job(ib, ibm):
        sub = ibm.ScannerSubscription(instrument="STK", locationCode="STK.US.MAJOR", scanCode=code,
                                      abovePrice=CFG.min_price, aboveVolume=200000, numberOfRows=25)
        return [d.contractDetails.contract.symbol for d in (ib.reqScannerData(sub) or [])]

    syms = ib_job(job)
    if not syms:
        return "Nincs találat (zárt piacon a szkenner gyakran üres)."
    return (f"{code} (rang szerint): " + ", ".join(syms[:25])
            + "\nEz forgalmi/árfolyam-lista, nem vételi jelzés; a modell csak a napi rutin javaslatait tekinti jelnek.")


@_tool
def analyze_upside_for_tickers(tickers_comma_separated: str) -> str:
    """Elemzői átlagos célár vs. aktuális ár (Yahoo, max 15 papír). Csak tájékoztató."""
    syms = [s for s in dict.fromkeys(x.strip().upper() for x in (tickers_comma_separated or "").split(",")) if SYMBOL_RE.match(s)][:15]
    if not syms:
        return "Adj meg legalább egy érvényes tickert (pl. AAPL,MSFT)."
    rows = []
    for s in syms:
        a = analyst_info(s)
        if a.get("upside") is not None:
            rows.append((s, a))
    if not rows:
        return "Egyik papírhoz sincs elemzői célár (vagy a Yahoo nem elérhető)."
    rows.sort(key=lambda x: x[1]["upside"], reverse=True)
    out = ["--- ELEMZŐI CÉLÁR (tájékoztató) ---"]
    for s, a in rows:
        out.append(f"- {s}: ár {_f(a['price'])} | célár {_f(a['target'])} | felértékelődési tér {a['upside']:+.1f}%"
                   + (f" | {a['n_analysts']} elemző" if a.get("n_analysts") else ""))
    out.append("Az elemzői célár gyenge előrejelző (jellemzően felfelé torzított); a modell nem használja vételi jelként.")
    return "\n".join(out)


@_tool
def market_news(tickers: str = "") -> str:
    """Friss hírcímek (Yahoo). Üresen hagyva a legutóbbi napi javaslatok papírjaihoz, ezek híján a SPY-hoz."""
    syms = [s for s in dict.fromkeys(x.strip().upper() for x in (tickers or "").split(",")) if SYMBOL_RE.match(s)]
    if not syms:
        d = _read_json(PROPOSALS_FILE, {})
        syms = [p["symbol"] for p in (d.get("items") or [])] if isinstance(d, dict) else []
        syms = syms or [BENCH]
    out = ["--- HÍREK (tájékoztató, nem jelzés) ---"]
    for s in syms[:10]:
        items = news_items(s, 3)
        out.append(f"{s}:" + ("" if items else " nincs elérhető hír"))
        out.extend(f"  - {t}" for t in items)
    return "\n".join(out)


@_tool
def run_monte_carlo(ticker: str, days_ahead: int = 21, simulations: int = 5000) -> str:
    """Blokk-bootstrap Monte Carlo ATR-stoppal: esélyek, VaR/ES, Kelly; grafikon mentése PNG-be."""
    sym = _sym(ticker)
    days = int(min(max(int(days_ahead), 5), 252))
    sims = int(min(max(int(simulations), 500), 20000))
    data, src = load_prices([sym])
    if sym not in data:
        return f"Nincs árfolyamadat ehhez: {sym}"
    df = data[sym]
    mc = monte_carlo(df["close"].values, atr(df), days=days, sims=sims, seed=_seed(sym))
    chart = chart_mc(sym, mc)
    return (f"--- {sym} MONTE CARLO ({days} nap, {sims} pálya, {mc['block']} napos blokkok, adat: {src.get(sym)}) ---\n"
            f"Utolsó záró: {mc['s0']:.2f} USD | stop ({stop_text()}): {mc['stop']:.2f} | éves vol: {mc['sigma_ann'] * 100:.1f}%\n"
            f"Feltett éves drift: {mc['drift_ann_used'] * 100:+.1f}% (minta: {mc['drift_ann_sample'] * 100:+.1f}%, 25% súllyal)\n"
            f"Esély, hogy a végén magasabb: {mc['p_up'] * 100:.1f}% | stop aktiválódása: {mc['p_stop'] * 100:.1f}%\n"
            f"Várható nettó hozam (stoppal, költséggel): {mc['exp_net'] * 100:+.2f}% | nyerő arány: {mc['p_win_net'] * 100:.1f}%\n"
            f"VaR 5% (stop nélkül): {mc['var5'] * 100:.2f}% | ES 95%: {mc['es95'] * 100:.2f}%\n"
            f"Teljes Kelly: {mc['kelly_full'] * 100:.1f}% | a profil szerinti {CFG.kelly_fraction:g}×Kelly: "
            f"{CFG.kelly_fraction * mc['kelly_full'] * 100:.1f}% ({'korlát' if CFG.kelly_cap else 'csak tájékoztató'})\n"
            f"Grafikon: {chart or 'nem készült'}\n"
            "Feltevés: a drift 75%-a előzetes piaci feltevés, ezért az eredményt főleg a volatilitás hajtja.")


@_tool
def find_mispricing(ticker: str) -> str:
    """Opciós volatilitási prémium: 30 napos ATM implied vol vs. várható realizált vol (tájékoztató)."""
    sym = _sym(ticker)
    data, _ = load_prices([sym])
    if sym not in data:
        return f"Nincs árfolyamadat ehhez: {sym}"
    vp = vol_premium(sym, data[sym]["close"].values)
    if not vp["ok"]:
        return f"{sym}: a volatilitási prémium nem számolható ({vp['note']})."
    e = next_earnings(sym)
    lines = [f"--- {sym} VOLATILITÁSI PRÉMIUM ---",
             f"Implied vol (30 nap, ATM): {vp['iv30'] * 100:.1f}%",
             f"Várható realizált vol: {vp['rv_forecast'] * 100:.1f}% | 60 napos historikus: {vp['hv60'] * 100:.1f}%",
             f"Különbség: {vp['premium'] * 100:+.1f} pont" + (f" (IV/RV = {vp['ratio']:.2f})" if vp.get("ratio") else "")]
    if e and 0 <= (e - ny_today()).days <= 30:
        lines.append(f"FIGYELEM: gyorsjelentés {e} - az implied vol emiatt magasabb, a 'prémium' nagy része ez lehet.")
    lines.append("Az IV > RV a legtöbb részvénynél szinte mindig fennáll (biztosítási prémium). Ez nem félreárazás; "
                 "opcióeladásnál farokkockázattal jár. A Yahoo opciós adata késleltetett lehet.")
    return "\n".join(lines)


@_tool
def calculate_position_size(ticker: str, stop_price: float = 0.0) -> str:
    """Pozícióméret élő számlaadatokkal, az aktív profil szerint: Kelly (Monte Carlo), kockázat/trade, max pozíció, összkitettség
    (a függő vételekkel együtt), fedezet, megbízás-limit. stop_price=0 esetén ATR-alapú stop. Nem ad megbízást."""
    sym = _sym(ticker)
    data, _ = load_prices([sym])
    if sym not in data:
        return f"Nincs árfolyamadat ehhez: {sym}"
    df = data[sym]
    a = atr(df)
    ctx = ib_job(lambda ib, ibm: build_context(ib, ibm, sym, need_pnl=False))
    q = ctx.get("quote") or {}
    price = q.get("ask") or q.get("last") or float(df["close"].iloc[-1])
    sp = _fnum(stop_price, 0.0) or 0.0
    stop = sp if 0 < sp < price else default_stop(price, a)
    acct = ctx["acct"]
    tgt_val = min(CFG.max_position_pct, CFG.max_total_exposure_pct / max(1, CFG.top_n)) * (acct.get("equity_usd") or 0)
    mc = monte_carlo(df["close"].values, a, stop_mult=max((price - stop) / a, 0.1) if a > 0 else None, seed=_seed(sym),
                     cost_rt=round_trip_cost_frac(price, max(1, int(tgt_val // price)) if tgt_val else None))
    ex = exposure_info(ctx)
    avail = acct.get("avail_usd")
    sz = size_position(acct.get("equity_usd"), price, stop, mc["kelly_full"], ex["held_usd"] + ex["pending_usd"],
                       (avail - ex["pending_usd"]) if avail is not None else None)
    eq = acct.get("equity_usd") or 0.0
    lines = [f"--- POZÍCIÓMÉRETEZÉS: {sym} (profil: {CFG.risk_profile}) ---",
             f"Ár: {price:.2f} | stop: {stop:.2f} ({'megadott' if 0 < sp < price else stop_text()}) | "
             f"teljes Kelly: {mc['kelly_full'] * 100:.1f}%",
             f"Javasolt: {sz['shares']} db = {_f(sz['value'], 0)} USD ({sz['frac'] * 100:.1f}% a számlából), kockázat a stopig "
             f"a jutalékkal együtt {_f(sz['risk_usd'], 0)} USD" + (f" ({sz['risk_usd'] / eq * 100:.2f}%)" if eq else "")
             + (f" | jutalék oldalanként ~{sz['commission']:.2f} USD" if sz["shares"] else ""),
             f"Korlátozó tényező: {sz['binding']}"]
    for k, v in (sz.get("constraints") or {}).items():
        lines.append(f"  - {k}: {'nincs' if not np.isfinite(v) else f'{v * 100:.2f}%'}")
    lines.append("Ez nem megbízás. Vételhez: prepare_order.")
    return "\n".join(lines)


@_tool
def start_daily_routine() -> str:
    """Elindítja a napi kvant rutint a háttérben: adatletöltés, piaci rezsim, momentum-rangsor, backtest-kapu,
    Monte Carlo + Kelly, méretezés élő számlaadatokkal, PDF jelentés. Nem vásárol, csak javaslatot ad.
    Ha ~40 mp alatt nem végez, a daily_routine_status eszközzel kérdezhető le."""
    with _ROUTINE_LOCK:
        already = _ROUTINE.get("state") == "running"
        if not already:
            th = threading.Thread(target=_routine_thread, name="daily-routine", daemon=True)
            _ROUTINE.clear()
            _ROUTINE.update(state="running", step="indul", started=time.time(), thread=th)
            th.start()
        th = _ROUTINE.get("thread")
    if th is not None:
        th.join(timeout=CFG.routine_wait_sec)
    return _routine_text("A napi rutin már futott, amikor indítottad.\n" if already else "")


@_tool
def daily_routine_status() -> str:
    """A napi rutin állapota, illetve kész eredménye (javaslatok, PDF útvonala)."""
    return _routine_text()


@_tool
def prepare_proposal_order(proposal_no: int) -> str:
    """A napi rutin N. javaslatából vételi tokent készít: élő árral újraszámolja a limitet, a stopot és a
    darabszámot, és lefuttatja a kockázati kaput. Nem küld be semmit."""
    d = _read_json(PROPOSALS_FILE, {})
    if d is _CORRUPT or not isinstance(d, dict) or not d.get("items"):
        return "Nincs érvényes javaslat. Futtasd: start_daily_routine."
    age_h = (time.time() - float(d.get("created", 0))) / 3600
    if age_h > CFG.proposal_ttl_h:
        return f"A javaslatok {age_h:.1f} órásak (limit {CFG.proposal_ttl_h} óra). Futtasd újra a napi rutint."
    item = next((x for x in d["items"] if int(x["no"]) == int(proposal_no)), None)
    if item is None:
        return f"Nincs {proposal_no}. sorszámú javaslat (van: {', '.join(str(x['no']) for x in d['items'])})."
    sym = item["symbol"]
    ctx = ib_job(lambda ib, ibm: build_context(ib, ibm, sym))
    q = ctx.get("quote") or {}
    ref = q.get("ask") or q.get("last")
    if not ref or not q.get("fresh"):
        return f"{sym}: nincs friss ár (zárt piac / nincs adat), most nem készíthető megbízás."
    limit = _px(ref * 1.001)
    if CFG.stop_mode == "pct":                       # a vészstop az élő limitárból számol, nem a tegnapi záróból
        stop = _px(default_stop(limit, None))
    else:
        stop = _px(limit - float(item["stop_dist"]))
    ex = exposure_info(ctx)
    acct = ctx["acct"]
    avail = acct.get("avail_usd")
    topup = item.get("kind") == "feltöltés"
    levbuy = item.get("kind") == "tőkeáttétel"
    lev_val = lev_sleeve_value(ctx)                  # tőkeáttételes profilban a részvényrész ettől függetlenül méreteződik
    if topup:                                        # fél méretben vett pozíció feltöltése teljes méretre, élő árral
        held = int(sum(p["qty"] for p in ctx["positions"].values()
                       if p["symbol"] == sym and p.get("sec", "STK") == "STK" and p["qty"] > 0))
        if held <= 0:
            return f"{sym}: már nincs ilyen pozíció, nincs mit feltölteni."
        tgt = size_position(acct.get("equity_usd"), limit, stop, 1.0,
                            ex["held_usd"] + ex["pending_usd"] - lev_val - held * limit, None, cfg=stock_sleeve_cfg())
        add = int(tgt["shares"]) - held
        if avail is not None:
            add = min(add, int(max(0.0, avail - ex["pending_usd"] - 2.0) // limit))
        sz = {"shares": max(add, 0), "binding": f"feltöltés {held} -> {held + max(add, 0)} db (teljes méret)"}
    elif levbuy:                                     # tőkeáttételes rész: a cél a számla lev_frac része ebben az ETF-ben
        if sym not in lev_symbol_set():
            return f"{sym}: az aktív profilban ez nem a tőkeáttételes rész ETF-je. Futtasd újra a napi rutint."
        held = int(sum(p["qty"] for p in ctx["positions"].values()
                       if p["symbol"] == sym and p.get("sec", "STK") == "STK" and p["qty"] > 0))
        held_val = held * limit + ex["pending_by_sym"].get(sym, 0.0)
        lcfg = dataclasses.replace(CFG, max_position_pct=CFG.lev_frac, top_n=1, kelly_cap=False,
                                   risk_per_trade_pct=1.0, max_order_value_usd=float("inf"))   # a teljes cél
        tgt = size_position(acct.get("equity_usd"), limit, stop, 1.0, ex["held_usd"] + ex["pending_usd"] - held_val,
                            None, cfg=lcfg)
        add = min(int(tgt["shares"]) - int(held_val // limit), int(CFG.max_order_value_usd // limit))
        if avail is not None:
            add = min(add, int(max(0.0, avail - ex["pending_usd"] - 2.0) // limit))
        sz = {"shares": max(add, 0), "binding": f"tőkeáttételes rész: {held} -> {held + max(add, 0)} db "
                                                f"(cél a számla {CFG.lev_frac * 100:.0f}%-a; {tgt['binding']})"}
    else:
        scfg = stock_sleeve_cfg()
        sz = size_position(acct.get("equity_usd"), limit, stop, float(item["kelly_full"]),
                           ex["held_usd"] + ex["pending_usd"] - lev_val,
                           (avail - ex["pending_usd"]) if avail is not None else None,
                           cfg=half_cfg(scfg) if float(item.get("size_scale", 1.0)) < 1.0 else scfg)
    if sz["shares"] <= 0:
        return f"{sym}: a méretezés most 0 db-ot ad ({sz['binding']}), nincs mit beküldeni."
    order = {"symbol": sym, "qty": int(sz["shares"]), "limit": limit, "stop": stop}
    if topup:
        order["topup"] = True
    elif float(item.get("size_scale", 1.0)) < 1.0:
        order["half"] = True                         # jó rezsimben a napi rutin ezt feltöltésre javasolja
    # a korreláció a rész saját papírjai között számít (mint a napi rutinban): a tőkeáttételes ETF-et nem vetjük össze
    # a részvényekkel; más profilban a lista változatlan
    peers = [] if levbuy else sorted((ex["held_syms"] | ex["pending_syms"]) - lev_symbol_set())
    checks = data_checks(sym, peers)
    reasons, warns = risk_check_buy(order, ctx, checks)
    if reasons:
        return f"A kockázati kapu most nem engedné a(z) {sym} vételét:\n" + "\n".join(f"- {x}" for x in reasons)
    extra = (f"Alap: {item['no']}. javaslat (" + ("feltöltés teljes méretre" if topup else "tőkeáttételes rész" if levbuy else
                                                 f"MC várható nettó {item['exp_net'] * 100:+.2f}%, stop esélye {item['p_stop'] * 100:.0f}%")
             + f"); korlát: {sz['binding']}" + ("; FÉL MÉRET (védekező piaci rezsim)" if order.get("half") else "") + "\n")
    summary = f"BUY {order['qty']} {sym} @ {limit:.2f}, stop {stop:.2f}"
    tok = create_token("BUY", order, checks, summary)
    return _buy_text(order, ctx, warns, tok, extra)


@_tool
def prepare_order(symbol: str, qty: int, limit: float, stop: float) -> str:
    """Kézi vételi megbízás előkészítése (limitár + kötelező védő stop). Lefuttatja a teljes kockázati kaput
    élő adatokkal, és ha átmegy, egyszer használatos tokent ad. Nem küld be semmit."""
    sym = _sym(symbol)
    try:
        q_int = int(qty)
    except (TypeError, ValueError):
        return "A darabszám egész szám kell legyen."
    if q_int != qty or q_int <= 0:
        return "A darabszám pozitív egész szám kell legyen."
    order = {"symbol": sym, "qty": q_int, "limit": _px(float(limit)), "stop": _px(float(stop))}
    ctx = ib_job(lambda ib, ibm: build_context(ib, ibm, sym))
    ex = exposure_info(ctx)
    checks = data_checks(sym, sorted(ex["held_syms"] | ex["pending_syms"]))
    reasons, warns = risk_check_buy(order, ctx, checks)
    if reasons:
        journal("BLOCKED_PREPARE", order=order, reasons=reasons)
        return "ELUTASÍTVA (előzetes ellenőrzés):\n" + "\n".join(f"- {x}" for x in reasons)
    tok = create_token("BUY", order, checks, f"BUY {q_int} {sym} @ {order['limit']:.2f}, stop {order['stop']:.2f}")
    return _buy_text(order, ctx, warns, tok)


@_tool
def prepare_close_position(symbol: str, qty: int = 0) -> str:
    """Pozíció zárásának előkészítése (qty=0: a teljes pozíció). Részvénynél a ticker (pl. 'AAPL'), opciónál a
    pozíció teljes neve, ahogy a status mutatja (pl. 'AAPL 2026-11-20 250C'). Csak csökkentés: a kill switch,
    a napi limit és az elavult referenciaár nem akadályozza. Részvénynél a védő stopot a szerver törli /
    átméretezi. Nem küld be semmit."""
    po = parse_opt_key(symbol)
    if po:
        key = opt_key(*po)
        ctx = ib_job(lambda ib, ibm: _option_ctx_with_fallback(
            ib, ibm, {"symbol": po[0], "expiry": po[1], "strike": po[2], "right": po[3]}))
        plan = plan_close_option(key, int(qty or 0), ctx)
        if plan["reasons"]:
            return "Az opció zárása most nem indítható:\n" + "\n".join(f"- {x}" for x in plan["reasons"])
        tok = create_token("OPT_CLOSE", {"key": key, "qty": int(plan["qty"])}, {}, f"SELL {plan['qty']} × {key} (zárás)")
        pos = plan["position"]
        return (f"OPCIÓ ZÁRÁSA ELŐKÉSZÍTVE ({mode_label()}) - még NINCS beküldve\n"
                f"SELL {plan['qty']} / {plan['pos']:g} × {key} | várható limit ~{plan['limit']:.2f} "
                f"(bid {plan['ref']:.2f} - {CFG.option_close_slippage_pct * 100:.0f}%), kb. "
                f"{plan['qty'] * plan['limit'] * plan['mult']:.0f} USD"
                + (f" (bekerülés kb. {plan['qty'] * pos['avg_cost'] * plan['mult']:.0f} USD)" if pos.get("avg_cost") else "")
                + f"\nToken: {tok} (érvényes {CFG.token_ttl_min} percig)\n"
                "Beküldés: a felhasználó írja be a jelszót, utána confirm_order(token, phrase).")
    sym = _sym(symbol)
    ctx = ib_job(lambda ib, ibm: build_context(ib, ibm, sym, need_pnl=False))
    has_stock = any(p["symbol"] == sym and p.get("sec") == "STK" and p["qty"] > 0 for p in ctx["positions"].values())
    opts = [k for k, p in ctx["positions"].items() if p.get("sec") == "OPT" and p["symbol"] == sym and p["qty"] > 0]
    if not has_stock and len(opts) == 1:
        return prepare_close_position(opts[0], qty)                 # 'Zárd az NVDA-t' -> az egyetlen NVDA-opció
    if not has_stock and len(opts) > 1:
        return f"Több {sym} opciós pozíció is van - melyiket zárjam?\n" + "\n".join(f"- {k}" for k in opts)
    plan = plan_close(sym, int(qty or 0), ctx)
    if plan["reasons"]:
        return "A zárás most nem indítható:\n" + "\n".join(f"- {x}" for x in plan["reasons"])
    acts = [("törlés" if k == "cancel" else f"átméretezés {o['qty']:g} -> {n} db") + f" (#{o['orderId']})"
            for k, o, n in plan["actions"]]
    tok = create_token("CLOSE", {"symbol": sym, "qty": int(plan["qty"])}, {}, f"SELL {plan['qty']} {sym} (zárás)")
    return (f"ZÁRÁS ELŐKÉSZÍTVE ({mode_label()}) - még NINCS beküldve\n"
            f"SELL {plan['qty']} / {plan['pos']:g} db {sym} | várható limit ~{plan['limit']:.2f} (ár - "
            f"{CFG.close_slippage_pct * 100:.1f}%, megerősítéskor újraszámolva)\n"
            f"Védő stop: {', '.join(acts) if acts else 'nem kell módosítani'}\n"
            f"Token: {tok} (érvényes {CFG.token_ttl_min} percig)\n"
            "Beküldés: a felhasználó írja be a jelszót, utána confirm_order(token, phrase).")


@_tool
def set_risk_profile(profile: str, phrase: str) -> str:
    """Kockázati profil váltása: 'konzervativ' (alap), 'agressziv' (kis számlához, tudatosan magas kockázattal:
    max. 3 pozíció, egy részvény max. a számla 50%-a, opcióvásárlás engedélyezve), 'momentum' (5 papír, nyers 12-1
    momentum, egyenlő súly, 45%-os vészstop, SMA200 alatt fél pozícióméret), 'mag' (a számla fele kézzel vett S&P 500
    UCITS ETF, a fele 5 momentum-papír), 'lendulet' (3 momentum-papír; a legnagyobb hozam és visszaesés), vagy a
    kísérleti, csak paper számlán használható 'agressziv_alpha' (a számla fele 3x félvezető-ETF / TLT rezsim szerint, a
    fele 3 momentum-papír) és 'tokeattetes_mag' (70% 3x S&P 500 ETF / TLT volatilitás-fékkel, 30% 3 papír).
    A felhasználó által begépelt megerősítő jelszót kéri."""
    name = _norm_profile(profile)
    if not name:
        return f"Ismeretlen profil: {profile!r}. Választható: {', '.join(PROFILE_NAMES)}."
    if RISK_PROFILES[name].get("paper_only") and is_live():
        return (f"A(z) '{name}' kísérleti profil csak PAPER számlán használható (most éles port: {CFG.port}). "
                "A profil nem változott.")
    if not _check_phrase(phrase):
        journal("BAD_PHRASE_PROFILE", profile=name)
        return "Hibás megerősítő jelszó - a profil nem változott. A jelszót a felhasználónak kell begépelnie."
    old = CFG.risk_profile
    apply_profile(name)
    with state_tx():
        _write_json(PROFILE_FILE, {"profile": name, "set_at": dt.datetime.now().isoformat(timespec="seconds")})
        try:
            _PROFILE_MTIME[0] = PROFILE_FILE.stat().st_mtime
        except OSError:
            pass
    journal("PROFILE", old=old, new=name)
    warn = {
        "agressziv": "\nFIGYELEM: ebben a profilban egyetlen ügylet a számla felét is elviheti, két rossz ügylet után a "
                     "számla negyede maradhat. Először paper számlán próbáld ki.",
        "momentum": "\nFIGYELEM: a teljes számla 5 papírban van. Az 1989-2026-os tesztben a legnagyobb visszaesés kb. "
                    "-40...-50% volt (2000-02), a legrosszabb év kb. -30...-45%. A csúcsról számolt -35%-os veszteségfék egy "
                    "ilyen esésben bekapcsol: új vételt csak a jelszavas kikapcsolás után enged. Először paper számlán próbáld ki.",
        "mag": "\nTEENDŐ: a számla felét egy S&P 500 UCITS ETF-ben tartsd (pl. CSPX vagy VUAA); ezt kézzel vedd meg a "
               "TWS-ben. A szerver a maradékon kereskedik, és a napi rutinban jelzi, ha a mag eltér a céltól. Az "
               "1989-2026-os tesztben a legnagyobb visszaesés kb. -45...-50% volt; a -30%-os veszteségfék ilyenkor bekapcsol.",
        "lendulet": "\nFIGYELEM: 3 papír, papíronként a számla harmada. Ez hozta a legtöbbet az 1989-2026-os tesztben, de "
                    "a legnagyobb visszaesés kb. -50...-65% volt (2000-02), a legrosszabb hónap kb. -30%, és az eredmény "
                    "nagyrészt néhány papíron múlt. A -45%-os veszteségfék egy ilyen esésben bekapcsol. Először paper "
                    "számlán próbáld ki.",
        "agressziv_alpha": "\nKÍSÉRLETI, CSAK PAPER: a számla fele 3x félvezető-ETF (SOXL). Ez egy rossz napon 20-35%-ot, "
                           "egy rossz hónapban 50-70%-ot is eshet. Az 1997-2026-os teszten (szintetikus 3x ETF, időpont-"
                           "helyes S&P 500) évi ~27%, a legnagyobb visszaesés ~-60% volt, de 2026 nélkül csak évi ~22%; a "
                           "2000-02-es félvezető-összeomlást a teszt csak közelítőleg tartalmazza, a valódi kockázat nagyobb "
                           "lehet. A -70%-os veszteségfék új vételt tilt. TEENDŐ: az IBKR_MAX_ORDER_VALUE_USD-t emeld a "
                           "számla feléig, különben a 10 000 USD-s megbízáslimit korlátozza az ETF-vételt; EU-s számlán a "
                           "SOXL / TLT (amerikai ETF) a PRIIPs-szabály miatt nem vehető.",
        "tokeattetes_mag": "\nKÍSÉRLETI, CSAK PAPER: a számla 70%-a 3x S&P 500 ETF (UPRO). Ez egy rossz napon 10-15%-ot is "
                           "eshet. A volatilitás-fék a teszten a válságok elején kiléptetett (Covid: -18%), de 2022-ben a "
                           "kötvények is estek (-23%). 1997-2026: évi ~22%, a legnagyobb visszaesés ~-42%. A -55%-os "
                           "veszteségfék új vételt tilt. TEENDŐ: az IBKR_MAX_ORDER_VALUE_USD-t emeld a számla 70%-áig; "
                           "EU-s számlán az UPRO / TLT a PRIIPs-szabály miatt nem vehető.",
    }.get(name, "")
    return f"Aktív kockázati profil: {name} (előtte: {old})\n" + profile_summary() + warn


@_tool
def show_risk_profile() -> str:
    """Az aktív kockázati profil részletei és a választható profilok rövid leírása."""
    others = "\n".join(f"- {n}: {PROFILE_BLURB[n]}" for n in PROFILE_NAMES if n != CFG.risk_profile)
    return (f"Aktív profil: {CFG.risk_profile}\n{profile_summary()}\n\nVálasztható profilok:\n{others}\n"
            "Összehasonlítás: run_backtest(months=24, profile=...). "
            "Váltás: set_risk_profile(profil, jelszó) - a jelszót a felhasználó írja be.")


@_tool
def option_ideas(ticker: str, right: str = "C", budget_pct: float = 0.0) -> str:
    """Opció-ötlet egy papírra (csak vétel): a keretbe férő, likvid kontraktus kb. 45 napos lejárattal, delta ~0.45.
    right: C (emelkedésre) vagy P (esésre). budget_pct: a számla hány %-a mehet rá (0 = a profil szerinti
    maximum). Megmutatja a max. veszteséget, a break-event és a Monte Carlo szerinti esélyeket. Nem ad megbízást."""
    sym = _sym(ticker)
    rt = (right or "C").strip().upper()[:1]
    if rt not in ("C", "P"):
        return "A right csak C (call) vagy P (put) lehet."
    data, _ = load_prices([sym])
    if sym not in data:
        return f"Nincs árfolyamadat ehhez: {sym}"
    df = data[sym]
    eq, eq_note = None, ""
    try:
        eq = ib_job(lambda ib, ibm: get_account(ib), wait=20).get("equity_usd")
    except Exception:
        eq = None
    pct = _fnum(budget_pct, 0.0) or 0.0
    pct = pct / 100 if pct > 1 else pct
    pct = pct or CFG.max_option_premium_pct or 0.5
    if not eq:
        eq, eq_note = 500.0, " (feltételezett 500 USD számla - az IB most nem elérhető)"
    budget = pct * eq
    rows, src = option_chain_rows(sym, rt, float(df["close"].iloc[-1]), CFG.option_min_dte, 120)
    idea = option_idea(sym, rt, df["close"].values, atr(df), budget, rows, src)
    head = f"--- {sym} {'CALL' if rt == 'C' else 'PUT'} OPCIÓ-ÖTLET (keret: {budget:.0f} USD = a számla {pct * 100:.0f}%-a{eq_note}) ---"
    lines = [head, option_idea_text(idea, eq)]
    if not CFG.options_enabled:
        lines.append(f"A(z) '{CFG.risk_profile}' profilban az opcióvásárlás tiltva; ehhez set_risk_profile('agressziv') kell.")
    lines.append("Az opció értéktelenül is lejárhat: ilyenkor a teljes prémium elvész. A MC a részvényre évi ~7%-os driftet "
                 "feltételez, ezért az esélyei inkább optimisták; a 'piaci árazás szerinti' esély semlegesebb.")
    return "\n".join(lines)


@_tool
def prepare_option_order(symbol: str, expiry: str, strike: float, right: str, contracts: int, limit: float) -> str:
    """Opcióvétel előkészítése (csak vásárlás: call vagy put; a max. veszteség a teljes prémium + jutalék).
    expiry: ÉÉÉÉ-HH-NN, right: C vagy P, limit: opciós ár részvényenként (1 kontraktus = 100 db). Csak az
    'agressziv' profilban engedett. Lefuttatja a kockázati kaput, és ha átmegy, tokent ad. Nem küld be semmit."""
    sym = _sym(symbol)
    rt = (right or "").strip().upper()[:1]
    exp = _exp_iso(expiry)
    try:
        n = int(contracts)
    except (TypeError, ValueError):
        return "A kontraktusszám egész szám kell legyen."
    if n != contracts or n <= 0:
        return "A kontraktusszám pozitív egész szám kell legyen."
    lim_in = _fnum(limit)
    if not lim_in or lim_in <= 0:
        return "Érvénytelen limitár."
    order = {"symbol": sym, "expiry": exp, "strike": float(strike), "right": rt, "contracts": n, "limit": lim_in}
    ctx = ib_job(lambda ib, ibm: _option_ctx_with_fallback(ib, ibm, order))
    order["limit"] = _round_tick(lim_in, _option_tick(lim_in, ctx.get("increments")), "down")
    reasons, warns = risk_check_option(order, ctx)
    key = opt_key(sym, exp, strike, rt)
    if reasons:
        journal("BLOCKED_PREPARE", order=order, reasons=reasons)
        return f"ELUTASÍTVA (előzetes ellenőrzés) - {key}:\n" + "\n".join(f"- {x}" for x in reasons)
    mult = float(ctx.get("mult") or 100)
    prem = n * order["limit"] * mult + option_commission_usd(n, order["limit"])
    eq = ctx["acct"]["equity_usd"]
    q = ctx.get("quote") or {}
    be = float(strike) + order["limit"] if rt == "C" else float(strike) - order["limit"]
    tok = create_token("OPT_BUY", order, {}, f"BUY {n} × {key} @ {order['limit']:.2f}")
    return (f"OPCIÓVÉTEL ELŐKÉSZÍTVE ({mode_label()}, profil: {CFG.risk_profile}) - még NINCS beküldve\n"
            f"BUY {n} × {key} @ {order['limit']:.2f} limit (DAY) | bid/ask {_f(q.get('bid'))}/{_f(q.get('ask'))} ({q.get('src', 'IB')})\n"
            f"Fizetendő prémium = max. veszteség: {prem:.0f} USD = a számla {prem / eq * 100:.1f}%-a | "
            f"break-even a lejáratkor: {be:.2f} | lejárat {days_to_expiry(exp)} nap múlva\n"
            + (f"Megjegyzés: {'; '.join(warns)}\n" if warns else "")
            + f"Token: {tok} (érvényes {CFG.token_ttl_min} percig)\n"
            "Beküldés: a felhasználó írja be a jelszót, utána confirm_order(token, phrase). "
            "Claude: a jelszót kérd a felhasználótól, ne töltsd ki helyette.")


@_tool
def opportunity_scan(tickers: str = "", top: int = 10, include_scanner: bool = True) -> str:
    """Kockázatos lehetőség-mutató: alulárazott, magas potenciálú papírok keresése. Pontszám (0-100) = 35%
    alulárazottság (P/E, FCF-hozam, EV/EBITDA, árbevétel-arányos ár, szektoron belül) + 20% növekedés/minőség +
    30% potenciál (elemzői célár, távolság a 52 hetes csúcstól, Monte Carlo felső farok) + 15% lendület. Mellé
    külön kockázati szint, figyelmeztető jelzők (zuhanó kés, veszteséges, magas short...), agresszív profilban
    opció-ötlet is. Jelöltek: a megadott tickerek, vagy az univerzum + IB szkennerek. Ha ~40 mp alatt nem végez,
    kérdezd le újra ugyanígy. Csak tájékoztató, nem vételi jel."""
    syms = [x for x in dict.fromkeys(t.strip().upper() for t in (tickers or "").split(",")) if SYMBOL_RE.match(x)]
    params = (tuple(syms), int(max(1, min(int(top), 30))), bool(include_scanner))
    with _SCAN_LOCK:
        state = _SCAN.get("state")
        if state == "running":
            if _SCAN.get("params") != params:
                return (f"Egy másik szűrés fut még ({time.time() - _SCAN.get('started', time.time()):.0f} mp, jelenleg: "
                        f"{_SCAN.get('step')}). Pár perc múlva próbáld újra.")
            th = _SCAN["thread"]
        elif state == "done" and _SCAN.get("params") == params and time.time() - _SCAN.get("finished", 0) < 3600:
            return _SCAN["result"] + f"\n(gyorsítótárból, {(time.time() - _SCAN['finished']) / 60:.0f} perce készült)"
        else:
            th = threading.Thread(target=_scan_thread, args=(params,), name="opportunity-scan", daemon=True)
            _SCAN.clear()
            _SCAN.update(state="running", params=params, started=time.time(), step="indul", thread=th)
            th.start()
    th.join(timeout=CFG.routine_wait_sec)
    with _SCAN_LOCK:
        r = dict(_SCAN)
    if r["state"] == "running":
        return (f"A szűrés fut ({time.time() - r['started']:.0f} mp), jelenleg: {r.get('step')}. "
                "Kérdezd le újra ugyanezzel a kéréssel (opportunity_scan).")
    if r["state"] == "error":
        return f"A szűrés hibával állt le: {r.get('error')}"
    return r.get("result", "")


@_tool
def prepare_option_auto(ticker: str, right: str = "C", budget_pct: float = 0.0) -> str:
    """Egy lépésben: megkeresi a keretbe férő, likvid opciót (kb. 45 napos lejárat, delta ~0.45), és előkészíti a
    vételét (tokent ad). right: C (emelkedésre) vagy P (esésre). budget_pct: a számla hány %-a mehet rá (0 = a profil
    szerinti maximum). Csak az 'agressziv' profilban. Nem küld be semmit; jóváhagyás: confirm_order a jelszóval."""
    sym = _sym(ticker)
    rt = (right or "C").strip().upper()[:1]
    if rt not in ("C", "P"):
        return "A right csak C (call) vagy P (put) lehet."
    if not CFG.options_enabled:
        return (f"A(z) '{CFG.risk_profile}' profilban az opcióvásárlás tiltva. Előbb kapcsolj agresszív profilra "
                "(set_risk_profile, jelszóval).")
    data, _ = load_prices([sym])
    if sym not in data:
        return f"Nincs árfolyamadat ehhez: {sym}"
    df = data[sym]
    eq = ib_job(lambda ib, ibm: get_account(ib), wait=20).get("equity_usd")
    if not eq:
        return "A számlaérték nem ismert (fut a TWS / IB Gateway?) - így nem tudok keretet számolni."
    pct = _fnum(budget_pct, 0.0) or 0.0
    pct = pct / 100 if pct > 1 else pct
    pct = min(pct or CFG.max_option_premium_pct, CFG.max_option_premium_pct)
    rows, src = option_chain_rows(sym, rt, float(df["close"].iloc[-1]), CFG.option_min_dte, 120)
    idea = option_idea(sym, rt, df["close"].values, atr(df), pct * eq, rows, src)
    if not idea.get("ok"):
        return f"{sym}: nincs megfelelő opció ({idea.get('note')})."
    lim = _round_tick(idea["ask"], _option_tick(idea["ask"]), "up")
    out = prepare_option_order(sym, idea["expiry"], idea["strike"], rt, idea["contracts"], lim)
    return out + "\nA választás alapja: " + option_idea_text(idea, eq).split("\n")[0]


CLI_HELP = """  python ibkr_quant_server.py                       menü (terminálból vagy dupla kattintással indítva)
  python ibkr_quant_server.py allapot               számla, pozíciók, figyelmeztetések
  python ibkr_quant_server.py backtest              elmúlt 1 hónap + 3/6/12 hónapos kép, az aktív profillal
  python ibkr_quant_server.py backtest 12 500 agressziv    hónap, számla (USD), profil - bármilyen sorrendben
  python ibkr_quant_server.py rutin                 napi rutin + PDF (nem vásárol)
  python ibkr_quant_server.py lehetosegek           kockázatos lehetőségek (csak ezek: lehetosegek NVDA,AMD)
  python ibkr_quant_server.py opcio NVDA            opció-ötlet (esésre: opcio NVDA put)
  python ibkr_quant_server.py profil                aktív profil (váltás: profil momentum / mag / lendulet /
                                                    agressziv / konzervativ / agressziv_alpha / tokeattetes_mag)
  python ibkr_quant_server.py jovahagy              előkészített megbízás jóváhagyása itt, a terminálban
  python ibkr_quant_server.py veszfek               kill switch be (kikapcsolás: veszfek ki)
  python ibkr_quant_server.py segitseg              ez a lista
  (ékezettel is működik: állapot, lehetőségek, opció, jóváhagy, vészfék, segítség)"""

COMMANDS_TEXT = """EGYSZERŰ PARANCSOK

Claude Desktopban elég ennyit mondani (vagy a + menüben az IBKR-parancsok közül választani):
- „Állapot” - számla, pozíciók, figyelmeztetések
- „Napi rutin” - elemzés, javaslatok, PDF (nem vásárol)
- „Backtest” - az elmúlt 1 hónap és a 3/6/12 hónapos kép, az aktív profillal
- „Backtest 12 hónap, 500 dollár, agresszív” - bármilyen sorrendben
- „Kockázatos lehetőségek” - alulárazott, magas potenciálú papírok
- „Opció-ötlet NVDA” - opció keresése; „Vegyél NVDA call opciót” - keresés + előkészítés egy lépésben
- „Vedd meg az 1. javaslatot” - a napi rutin javaslatából
- „Vegyél 3 KO-t 70.10-es limittel, 60-as stoppal” - kézi vétel
- „Zárd az NVDA-t” - részvény vagy (ha csak az van) opció zárása
- „Jóváhagyom: <jelszó>” - a legutóbb előkészített megbízás beküldése
- „Kapcsolj momentum profilra” / „mag profilra” / „lendület profilra” / „agresszívra” / „konzervatívra” - a jelszóval
  (momentum: 5 papír, a teljes számla; mag: a számla fele ETF, a fele 5 papír; lendület: 3 papír)
- „Backtest 24 hónap, 5000 dollár, momentum” - bármelyik profillal
- „Kapcsolj agressziv_alpha profilra” / „tokeattetes_mag profilra” - KÍSÉRLETI, csak paper számlán (3x ETF + 3 papír)
- „Vészfék” - új vételek tiltása, függő vételek törlése

Parancssorból, a fájl mappájában:
""" + CLI_HELP


@_tool
def parancsok() -> str:
    """Az egyszerű parancsok listája: mit lehet mondani Claude-nak, és milyen rövid parancsok vannak a parancssorban."""
    return COMMANDS_TEXT


@_tool
def confirm_order(token: str = "", phrase: str = "") -> str:
    """Egy előkészített (vételi vagy záró) megbízás beküldése. A phrase a felhasználó által a chatbe begépelt
    megerősítő jelszó - Claude soha ne töltse ki helyette. A token elhagyható: ilyenkor a legutóbb előkészített,
    még jóváhagyásra váró megbízásra vonatkozik (ha több is vár, felsorolja őket). A szerver beküldés előtt élő
    adatokkal újra ellenőriz."""
    if not (phrase or "").strip():
        return ("Hiányzik a megerősítő jelszó. Kérd el a felhasználótól (neki kell begépelnie), és úgy hívd újra. "
                "Semmi nem lett beküldve, és ez nem számít hibás próbálkozásnak.")
    tok = (token or "").strip().upper()
    if tok in ("", "UTOLSO", "UTOLSÓ", "LAST", "LEGUTOBBI", "LEGUTÓBBI"):
        waiting = pending_tokens()
        if not waiting:
            return "Nincs jóváhagyásra váró megbízás. Előbb készíts elő egyet (pl. prepare_order, prepare_option_auto)."
        if len(waiting) > 1:
            return ("Több megbízás vár jóváhagyásra - add meg, melyiket:\n"
                    + "\n".join(f"- {k}: {v.get('summary')}" for k, v in waiting))
        tok = waiting[0][0]
    rec = token_get(tok)
    if rec is None:
        return "Ismeretlen vagy lejárt token. Készíts újat (prepare_order / prepare_proposal_order / prepare_close_position)."
    if not _check_phrase(phrase):
        n = int(rec.get("attempts", 0)) + 1
        token_update(tok, attempts=n, **({"state": "invalidated"} if n >= 3 else {}))
        journal("BAD_PHRASE", token=tok, attempts=n)
        return "Hibás megerősítő jelszó." + (" A token 3 hibás próbálkozás miatt érvénytelen." if n >= 3 else
                                             " A jelszót a felhasználónak kell begépelnie.")
    rec, why = token_claim(tok)
    if rec is None:
        return f"Nem hajtom végre: {why}. Részletek: order_status('{tok}')."
    runner = {"BUY": execute_buy, "CLOSE": execute_close, "OPT_BUY": execute_option_buy,
              "OPT_CLOSE": execute_option_close}.get(rec["kind"])
    if runner is None:
        token_update(tok, state="invalidated")
        return f"Ismeretlen tokentípus: {rec['kind']}"

    def job(ib, ibm):
        try:
            txt = runner(ib, ibm, tok, rec)
            token_update(tok, state="done", result=txt, finished=time.time())
            return txt
        except Exception as e:
            cur = token_get(tok) or {}
            token_update(tok, state="unknown" if cur.get("submitted") else "pending", error=f"{type(e).__name__}: {e}")
            raise

    try:
        return ib_job(job)
    except IBBusy as e:
        token_update(tok, state="pending")
        return _err(e) + f" (A token {tok} továbbra is érvényes.)"
    except IBStillRunning:
        return (f"A(z) {tok} megbízás feldolgozása folyamatban van, de nem fejeződött be időben. NE próbáld újra - "
                f"pár perc múlva nézd meg: order_status('{tok}').")
    except Exception as e:
        cur = token_get(tok) or {}
        if cur.get("state") == "unknown":
            return (f"{_err(e)}\nA beküldés KÖZBEN szakadt meg: a megbízás állapota ismeretlen. NE próbáld újra; nézd meg: "
                    f"order_status('{tok}') vagy TWS.")
        return _err(e) + f"\nSemmi nem lett beküldve; a token ({tok}) még használható."


@_tool
def order_status(token: str = "") -> str:
    """Egy token (vagy token nélkül a legutóbbi 10) állapota, az IB-ben látható megbízásokkal és teljesülésekkel."""
    if not token:
        with state_tx():
            d = _tokens_load()
        if not d:
            return "Nincs nyilvántartott token."
        items = sorted(d.items(), key=lambda kv: -float(kv[1].get("created", 0)))[:10]
        return "\n".join(f"- {k}: {v.get('summary')} | {v.get('state')} | "
                         f"{dt.datetime.fromtimestamp(float(v.get('created', 0))):%m-%d %H:%M}" for k, v in items)
    tok = token.strip().upper()
    rec = token_get(tok)
    if rec is None:
        return "Ismeretlen vagy lejárt token."
    lines = [f"Token {tok}: {rec.get('summary')} | állapot: {rec.get('state')}"]
    if rec.get("result"):
        lines.append(f"Eredmény: {rec['result']}")
    if rec.get("error"):
        lines.append(f"Hiba: {rec['error']}")
    ref = rec["ref"]

    def job(ib, ibm):
        try:
            ib.reqAllOpenOrders()
        except Exception:
            pass
        out = []
        for t in ib.trades():
            r = getattr(t.order, "orderRef", "") or ""
            if r == ref or r.startswith(ref + "-"):
                out.append(f"- #{t.order.orderId} {t.order.action} {t.order.orderType} {_fnum(t.order.totalQuantity, 0):g} "
                           f"{t.contract.symbol}: {t.orderStatus.status}, teljesült {_fnum(t.orderStatus.filled, 0):g} db"
                           + (f" @ {_f(t.orderStatus.avgFillPrice)}" if _fnum(t.orderStatus.filled, 0) else ""))
        for f in ib.fills():
            if (getattr(f.execution, "orderRef", "") or "").startswith(ref):
                out.append(f"  végrehajtás: {f.execution.side} {f.execution.shares:g} @ {f.execution.price}")
        return out

    try:
        found = ib_job(job, wait=20)
        lines.append("IB-ben:" if found else "Az IB-ben ehhez a tokenhez most nem látszik megbízás.")
        lines.extend(found)
    except Exception as e:
        lines.append(f"Az IB most nem kérdezhető le: {_err(e)}")
    return "\n".join(lines)


@_tool
def cancel_order(order_id: int) -> str:
    """Egy nyitott megbízás törlése orderId alapján (csak ennek a szervernek a megbízásai). Élő pozíció védő
    stopját nem törli - zárni a prepare_close_position eszközzel lehet."""
    oid = int(order_id)

    def job(ib, ibm):
        ctx = build_context(ib, ibm, need_pnl=False)
        cands = [o for o in ctx["orders"] if o["orderId"] == oid]
        o = next((x for x in cands if x["clientId"] == CFG.client_id), None)
        if o is None:
            if cands:
                return f"A(z) #{oid} megbízást nem ez a szerver adta be (clientId {cands[0]['clientId']}) - töröld TWS-ben."
            return f"Nincs #{oid} nyitott megbízás."
        held = {p["symbol"] for p in ctx["positions"].values() if p["qty"] > 0}
        if o["action"] == "SELL" and o["type"] in PROTECTIVE_TYPES:
            if o["parentId"]:
                return "Ez egy függő vétel védő stopja: a vételi (szülő) megbízást töröld, a stop vele együtt törlődik."
            if o["symbol"] in held:
                return "Ez egy élő pozíció védő stopja - nem törlöm. Zárni a prepare_close_position eszközzel lehet."
        ib.cancelOrder(o["trade"].order)
        st = _await_cancel(ib, [o["trade"]])[0]
        journal("CANCEL", orderId=oid, status=st)
        return f"#{oid} {o['action']} {o['qty']:g} {o['symbol']}: törlés elküldve, státusz: {st}"

    return ib_job(job)


@_tool
def reconcile() -> str:
    """Egyeztetés: van-e védetlen pozíció, árva vagy túlméretezett stop, idegen megbízás, félbeszakadt token."""
    ctx = ib_job(lambda ib, ibm: build_context(ib, ibm, need_pnl=False))
    issues, prot = protection_report(ctx)
    foreign = [o for o in ctx["orders"] if o["clientId"] != CFG.client_id]
    with state_tx():
        toks = {k: v for k, v in _tokens_load().items() if v.get("state") in ("executing", "unknown")}
    L = ["--- EGYEZTETÉS ---"]
    L += [f"- {i}" for i in issues] or ["- Minden long pozíció mögött megfelelő méretű stop áll."]
    if foreign:
        L.append("Nem ettől a szervertől származó nyitott megbízások (a szerver ezeket nem módosíthatja):")
        L += [f"- #{o['orderId']} {o['action']} {o['type']} {o['qty']:g} {o['symbol']} (clientId {o['clientId']})" for o in foreign]
    if toks:
        L.append("Félbeszakadt / ismeretlen állapotú tokenek (nézd meg order_status-szal):")
        L += [f"- {k}: {v.get('summary')} | {v.get('state')}" for k, v in toks.items()]
    if kill_active():
        L.append("KILL SWITCH aktív.")
    return "\n".join(L)


@_tool
def activate_kill_switch(reason: str = "") -> str:
    """Vészfék: azonnal tiltja az új vételeket, és törli a szerver függő vételi megbízásait. A meglévő pozíciók
    védő stopjai megmaradnak, a zárás továbbra is engedett."""
    activate_kill_file(reason or "kézi bekapcsolás")
    lines = ["KILL SWITCH BEKAPCSOLVA: új vétel tiltva; zárás engedett; a védő stopok érintetlenek."]
    try:
        done, foreign = ib_job(cancel_buy_orders)
        lines.append("Törölt függő vételek: " + ("; ".join(done) if done else "nem volt"))
        if foreign:
            lines.append("NEM ettől a szervertől származó vételi megbízások (töröld TWS-ben): " + "; ".join(foreign))
    except Exception as e:
        lines.append(f"A függő vételek törlése most nem sikerült ({_err(e)}). Az új vételek így is tiltva vannak; "
                     "a nyitott vételi megbízásokat töröld TWS-ben.")
    return "\n".join(lines)


@_tool
def deactivate_kill_switch(phrase: str) -> str:
    """A kill switch kikapcsolása. A felhasználó által begépelt megerősítő jelszót kéri. A drawdown-csúcsot is
    nullázza (különben az automatikus kill azonnal visszakapcsolna)."""
    if not _check_phrase(phrase):
        journal("BAD_PHRASE_KILL_OFF")
        return "Hibás megerősítő jelszó - a kill switch aktív marad."
    if not kill_active():
        return "A kill switch nem volt aktív."
    KILL_FILE.unlink(missing_ok=True)
    with state_tx():
        st = load_state()
        st["peak_equity"] = None
        _write_json(STATE_FILE, st)
    journal("KILL_OFF")
    return "Kill switch kikapcsolva; a drawdown-csúcs a következő lekérdezéstől újraindul."


@_tool
def generate_pdf_report(filename: str, content: str) -> str:
    """Formázott PDF (ékezetes betűkkel) az IBKR_CLAUDE mappába. Egyszerű jelölés: '# ' cím, '## ' alcím,
    '- ' felsorolás, üres sor = térköz."""
    blocks: List[tuple] = []
    title = "IBKR Quant - Jelentés"
    for line in (content or "").splitlines():
        s = line.rstrip()
        if s.startswith("# "):
            if title == "IBKR Quant - Jelentés" and not blocks:
                title = s[2:].strip()
            else:
                blocks.append(("h", s[2:].strip()))
        elif s.startswith("## "):
            blocks.append(("h", s[3:].strip()))
        elif s.startswith(("- ", "* ")):
            blocks.append(("li", s[2:].strip()))
        elif not s.strip():
            blocks.append(("space", 6))
        else:
            blocks.append(("p", s))
    if "backtest" in (content or "").lower() and SURVIVORSHIP_WARNING not in (content or ""):
        blocks += [("h", "Figyelmeztetés"), ("p", SURVIVORSHIP_WARNING)]   # v5.2: backtestet tartalmazó jelentésben
    path = OUT_DIR / f"{_safe_name(filename)}.pdf"
    return f"PDF elkészült: {build_pdf(path, title, blocks)}"


@_tool
def run_backtest(months: int = 1, equity_usd: float = 0.0, profile: str = "") -> str:
    """Visszamérés az elmúlt N hónapra (alap: 1, max 46) a legutolsó lezárt kereskedési napig. Megmutatja, mit hozott
    volna (1) a stratégia jele 100%-ban befektetve, és (2) a szerver a saját szabályaival: kapu, rezsim, méretezés,
    szektor- és korrelációs limit, ATR-stop, valós minimumjutalék, a számla méretével (equity_usd=0: a valódi
    számlaérték, ha az IB elérhető). profile: konzervativ / agressziv / momentum / mag / lendulet (üres = az aktív) - így
    összehasonlítható, mit csinált volna a másik profil. Összehasonlításként a SPY-t és a hosszabb ablakokat is mutatja.
    Az opciós ügyleteket nem szimulálja (nincs múltbeli opciós ár)."""
    m = int(max(1, min(int(months), 46)))
    if profile and not _norm_profile(profile):
        return f"Ismeretlen profil: {profile!r}. Választható: {', '.join(PROFILE_NAMES)}."
    cf = profile_cfg(profile) if profile else CFG
    eq = _fnum(equity_usd, 0.0) or 0.0
    eq_src = "megadott"
    if eq <= 0:
        try:
            eq = ib_job(lambda ib, ibm: get_account(ib), wait=20).get("equity_usd") or 0.0
            eq_src = "a számlád nettó értéke"
        except Exception:
            eq = 0.0
        if eq <= 0:
            eq, eq_src = 100_000.0, "feltételezett, az IB most nem elérhető"
    uni = universe()
    extra = []
    if cf.lev_frac > 0:
        extra = [x for x in dict.fromkeys(sorted(lev_symbol_set(cf)) + [y.strip().upper() for y in cf.lev_signal.split(",")]
                                          + [cf.lev_underlying.strip().upper()]) if x and x not in uni and x != BENCH]
    data, src = load_prices([BENCH] + [s for s in uni if s != BENCH] + extra)
    cnt: Dict[str, int] = {}
    for v in src.values():
        cnt[v] = cnt.get(v, 0) + 1
    missing = [s for s in [BENCH] + list(uni) if s not in data]
    src_note = f"{len(data)} szimbólum (" + ", ".join(f"{k}: {v}" for k, v in cnt.items()) + ")" \
        + (f", hiányzik: {', '.join(missing[:8])}" if missing else "")
    r = window_backtest(data, uni, months=m, equity_usd=eq, cfg=cf)
    if not r.get("ok"):
        return f"A backtest nem futott: {r.get('reason')}"
    journal("WINDOW_BACKTEST", months=m, profile=cf.risk_profile, sig=r["sig_total"], live=r["live_total"], spy=r["spy"],
            end=r["end"])
    return _backtest_text(r, src_note, eq_src)


# =====================================================================================
# 18. EGYKATTINTÁSOS PARANCSOK CLAUDE DESKTOPHOZ (MCP promptok) ÉS PARANCSSOR / MENÜ
# =====================================================================================


def _prompt(name: str, title: str, description: str):
    def deco(fn):
        try:
            return mcp.prompt(name=name, title=title, description=description)(fn)
        except TypeError:                           # régebbi mcp: nincs 'title'
            return mcp.prompt(name=name, description=description)(fn)
    return deco


@_prompt("allapot", "Állapot", "Számla, pozíciók, figyelmeztetések")
def prompt_allapot() -> str:
    return "Futtasd a status eszközt, és foglald össze röviden magyarul: számla, pozíciók, figyelmeztetések."


@_prompt("napi_rutin", "Napi rutin", "Elemzés, javaslatok és PDF (nem vásárol)")
def prompt_napi_rutin() -> str:
    return ("Futtasd a start_daily_routine eszközt (ha még fut, kérdezd le a daily_routine_status-szal), majd foglald "
            "össze röviden magyarul a javaslatokat és a figyelmeztetéseket.")


@_prompt("backtest", "Backtest", "Visszamérés - hónap, számla (USD) és profil is elhagyható")
def prompt_backtest(honap: str = "", szamla: str = "", profil: str = "") -> str:
    parts = []
    if honap.strip():
        parts.append(f"months={honap.strip()}")
    if szamla.strip():
        parts.append(f"equity_usd={szamla.strip()}")
    if profil.strip():
        parts.append(f"profile='{profil.strip()}'")
    return (f"Futtasd a run_backtest eszközt{' ezekkel: ' + ', '.join(parts) if parts else ''}, és foglald össze "
            "röviden magyarul: mit hozott a jel, mit a szerver szabályai szerint, és mennyi volt a SPY.")


@_prompt("lehetosegek", "Kockázatos lehetőségek", "Alulárazott, magas potenciálú papírok kockázati szinttel")
def prompt_lehetosegek(tickerek: str = "") -> str:
    return ("Futtasd az opportunity_scan eszközt" + (f" ezekre: {tickerek}" if tickerek.strip() else "")
            + " (ha még fut, kérdezd le újra), és mutasd meg a listát a kockázati szintekkel és a jelzőkkel együtt.")


@_prompt("opcio", "Opció-ötlet", "Opció keresése egy papírra (csak vétel)")
def prompt_opcio(ticker: str, irany: str = "call") -> str:
    rt = "P" if irany.strip().lower().startswith("p") else "C"
    return (f"Futtasd az option_ideas eszközt erre: ticker='{ticker.strip().upper()}', right='{rt}', és magyarázd el "
            "röviden a maximális veszteséget, a break-event és az esélyeket.")


@_prompt("parancsok", "Parancsok", "Mit mondhatok Claude-nak?")
def prompt_parancsok() -> str:
    return "Futtasd a parancsok eszközt, és mutasd meg a listát."


def _cli_ascii(x) -> str:
    return unicodedata.normalize("NFKD", str(x or "")).encode("ascii", "ignore").decode().strip().lower()


CLI_CMDS = {
    "menu": "menu", "menü": "menu",
    "allapot": "allapot", "status": "allapot", "statusz": "allapot",
    "backtest": "backtest", "--backtest": "backtest", "teszt": "backtest",
    "rutin": "rutin", "napi": "rutin", "routine": "rutin",
    "lehetosegek": "lehetosegek", "lehetoseg": "lehetosegek", "scan": "lehetosegek", "szuro": "lehetosegek",
    "opcio": "opcio", "opciok": "opcio", "option": "opcio",
    "profil": "profil", "profile": "profil",
    "jovahagy": "jovahagy", "jovahagyas": "jovahagy", "megerosit": "jovahagy", "confirm": "jovahagy",
    "veszfek": "veszfek", "kill": "veszfek", "stop": "veszfek",
    "segitseg": "segitseg", "help": "segitseg", "-h": "segitseg", "--help": "segitseg", "parancsok": "segitseg",
}


def _cli_input(prompt: str) -> Optional[str]:
    try:
        return input(prompt)
    except EOFError:
        return None


def _cli_progress(m: str) -> None:
    print(f"  ... {m}", file=sys.stderr, flush=True)


def _cli_backtest_args(args: List[str]) -> Tuple[int, float, str]:
    """Bármilyen sorrend: 48 alatti egész szám = hónap, a többi szám = számla (USD), szó = profil."""
    months, equity, profile = None, 0.0, ""
    for a in args:
        if _norm_profile(a):
            profile = _norm_profile(a)
            continue
        num = re.sub(r"[^0-9.]", "", str(a).replace(",", "."))
        try:
            v = float(num)
        except ValueError:
            continue
        if months is None and v <= 48 and v == int(v) and not re.search(r"(usd|\$|dollar)", _cli_ascii(a)):
            months = int(v)
        else:
            equity = v
    return months or 1, equity, profile


def _cli_confirm() -> str:
    waiting = pending_tokens()
    if not waiting:
        return "Nincs jóváhagyásra váró megbízás. Előbb Claude-dal készíts elő egyet (pl. „Vedd meg az 1. javaslatot”)."
    if len(waiting) == 1:
        tok = waiting[0][0]
        print(f"Jóváhagyásra vár: {waiting[0][1].get('summary')}  (token {tok})")
    else:
        for i, (k, v) in enumerate(waiting, 1):
            print(f"  {i}) {v.get('summary')}  (token {k})")
        ch = (_cli_input("Melyiket hagyod jóvá? [1]: ") or "").strip() or "1"
        try:
            tok = waiting[int(ch) - 1][0]
        except (ValueError, IndexError):
            return "Érvénytelen választás."
    phrase = _cli_input("Megerősítő jelszó (üresen hagyva megszakítás): ") or ""
    if not phrase.strip():
        return "Megszakítva, semmi nem lett beküldve."
    return confirm_order(tok, phrase)


def _cli_run(cmd: str, args: List[str]) -> str:
    try:
        if cmd == "segitseg":
            return "IBKR Quant - egyszerű parancsok:\n" + CLI_HELP
        if cmd == "allapot":
            return status()
        if cmd == "backtest":
            m, eq, pr = _cli_backtest_args(args)
            return run_backtest(m, eq, pr)
        if cmd == "rutin":
            return run_daily_routine(_cli_progress)
        if cmd == "lehetosegek":
            ticks = [t.strip().upper() for a in args for t in a.split(",") if t.strip()]
            res = run_opportunity_scan(ticks, top=10, include_scanner=not ticks, progress=_cli_progress)
            return opportunity_text(res)
        if cmd == "opcio":
            if not args:
                return "Add meg a papírt is, pl.: opcio NVDA   (esésre: opcio NVDA put)"
            rt = "P" if any(_cli_ascii(a) in ("put", "p", "eses", "esesre", "le") for a in args[1:]) else "C"
            return option_ideas(args[0], rt)
        if cmd == "profil":
            if not args:
                return show_risk_profile()
            name = _norm_profile(args[0])
            if not name:
                return f"Ismeretlen profil: {args[0]} (választható: {', '.join(PROFILE_NAMES)})"
            if name == CFG.risk_profile:
                return f"Már ez az aktív profil: {name}"
            print(f"Váltás erre: {name}\n{profile_summary(profile_cfg(name))}")
            return set_risk_profile(name, _cli_input("Megerősítő jelszó: ") or "")
        if cmd == "jovahagy":
            return _cli_confirm()
        if cmd == "veszfek":
            if args and _cli_ascii(args[0]) in ("ki", "off", "kikapcs", "kikapcsol", "kikapcsolas"):
                return deactivate_kill_switch(_cli_input("Megerősítő jelszó a kikapcsoláshoz: ") or "")
            return activate_kill_switch("parancssorból")
    except Exception as e:
        return _err(e)
    return "IBKR Quant - egyszerű parancsok:\n" + CLI_HELP


MENU_ITEMS = [("1", "Állapot", "allapot"), ("2", "Backtest", "backtest"), ("3", "Napi rutin (+ PDF)", "rutin"),
              ("4", "Kockázatos lehetőségek", "lehetosegek"), ("5", "Opció-ötlet", "opcio"),
              ("6", "Megbízás jóváhagyása", "jovahagy"), ("7", "Kockázati profil", "profil"),
              ("8", "Vészfék (kill switch)", "veszfek"), ("9", "Parancsok listája", "segitseg"), ("0", "Kilépés", "")]


def _cli_menu() -> int:
    while True:
        _sync_profile_from_file()
        print(f"\n=== IBKR Quant v{VERSION} | {mode_label()} | profil: {CFG.risk_profile} | "
              f"kill switch: {'BE' if kill_active() else 'ki'} ===")
        for k, label, _ in MENU_ITEMS:
            print(f"  {k}) {label}")
        ch = _cli_input("Választás: ")
        if ch is None or ch.strip() == "0":
            return 0
        item = next((m for m in MENU_ITEMS if m[0] == ch.strip()), None)
        if item is None:
            continue
        cmd, args = item[2], []
        if cmd == "backtest":
            m = (_cli_input("Hány hónap? [Enter = 1 hónap + 3/6/12 hónapos kép]: ") or "").strip()
            eq = (_cli_input("Számla mérete USD-ben? [Enter = a valódi számla, ha fut a TWS]: ") or "").strip()
            pr = (_cli_input(f"Profil? [Enter = {CFG.risk_profile} | {' | '.join(PROFILE_NAMES)}]: ") or "").strip()
            try:
                months = int(float(m)) if m else 1
                equity = float(eq.replace(",", ".").replace("$", "")) if eq else 0.0
            except ValueError:
                print("Számot adj meg.")
                continue
            print(run_backtest(months, equity, pr))
        else:
            if cmd == "lehetosegek":
                t = (_cli_input("Tickerek vesszővel [Enter = univerzum + IB szkennerek]: ") or "").strip()
                args = [t] if t else []
            elif cmd == "opcio":
                t = (_cli_input("Papír (pl. NVDA): ") or "").strip()
                if not t:
                    continue
                d = (_cli_input("Irány: call (emelkedés) vagy put (esés)? [Enter = call]: ") or "").strip()
                args = [t] + ([d] if d else [])
            elif cmd == "profil":
                n = (_cli_input(f"Új profil? [Enter = csak megmutatja | {' | '.join(PROFILE_NAMES)}]: ") or "").strip()
                args = [n] if n else []
            elif cmd == "veszfek":
                a = _cli_ascii(_cli_input("Bekapcsolod (be) vagy kikapcsolod (ki)? [be]: ") or "be")
                if a.startswith("k"):
                    args = ["ki"]
                elif _cli_ascii(_cli_input("Biztosan bekapcsolod a vészféket? (i/n): ") or "n") not in ("i", "igen", "y", "yes"):
                    continue
            print(_cli_run(cmd, args))
        if _cli_input("\n[Enter] vissza a menübe ") is None:
            return 0


def cli_main(argv: List[str]) -> int:
    """Parancssor: python ibkr_quant_server.py <parancs> [...]; argumentum nélkül (terminálban) menü."""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    for h in log.handlers:                          # a terminálban csak a figyelmeztetések látszanak
        if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler):
            h.setLevel(logging.WARNING)
    cmd = CLI_CMDS.get(_cli_ascii(argv[0])) if argv else "menu"
    if cmd is None:
        print(f"Ismeretlen parancs: {argv[0]}\n\nIBKR Quant - egyszerű parancsok:\n{CLI_HELP}")
        return 2
    if cmd == "menu":
        return _cli_menu()
    print(_cli_run(cmd, argv[1:]))
    return 0


if __name__ == "__main__":
    # Claude Desktop csövön (nem terminálon) indítja -> MCP szerver. Terminálból / dupla kattintással -> menü vagy parancs.
    _argv = sys.argv[1:]
    _mcp_mode = (bool(_argv) and _cli_ascii(_argv[0]) in ("--mcp", "mcp", "szerver", "server")) or \
        (not _argv and not (sys.stdin.isatty() and sys.stdout.isatty()))
    if not _mcp_mode:
        try:
            sys.exit(cli_main(_argv))
        except KeyboardInterrupt:
            print("\nMegszakítva.")
            sys.exit(130)
    log.info("IBKR Quant MCP v%s indul (%s, %s:%s, clientId %s, adatforrás %s, profil %s)", VERSION, mode_label(),
             CFG.host, CFG.port, CFG.client_id, CFG.data_source, CFG.risk_profile)
    mcp.run()
