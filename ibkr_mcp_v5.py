"""
IBKR Quant MCP szerver  -  v6.2  (momentum-profilok, válságvédelem, egyszerű magyar parancsok, opcionális Kronos)

Önállóan futó MCP szerver az Interactive Brokers (TWS / IB Gateway) mellé. A Claude Desktop ezt a fájlt indítja.

ALAPELVEK
  - Vétel csak két lépésben: prepare_order / prepare_proposal_order (ellenőrzés + egyszer használatos
    token)  ->  confirm_order(token, jelszó). A jelszót a FELHASZNÁLÓ gépeli be. Megerősítéskor a szerver
    élő adatokkal újra lefuttatja a teljes kockázati kaput.
  - A zárás (pozíció csökkentése) külön úton megy: a kill switch, a napi tradeszám és az elavult
    referenciaár nem akadályozza. A védő stopot a szerver törli vagy átméretezi, így nem nyílhat short.
  - Minden IB-hívás egyetlen munkaszálon, FIX clientId-vel fut, ezért a korábbi megbízások később is
    láthatók, törölhetők és módosíthatók.
  - A napi rutin a szerveren fut (adat -> piaci rezsim -> momentum-rangsor -> méretezés a profil limitjeiből ->
    zárási javaslatok -> PDF). Nem vásárol, csak javaslatot ad.

STRATÉGIA (mindhárom profilban): nyers 12-1 hónapos momentum az S&P 500 tagjai között, csak pozitív 12 havi hozamú
papír (abszolút momentum), egyenlő súly, 45%-os vészstop a belépési ártól (GTC), havi forduló (a hónap első 7 napján
a rangsor első N helyéről kieső papírra zárást javasol, utána a top-2N puffer számít), és csak a tartási határon belülről
vesz (forduló napján top-N, egyébként top-2N). Kétlépcsős piaci szabály: (1) ha a SPY a 200 napos átlaga alatt van,
az új pozíciók fél méretűek, fölötte a napi rutin feltöltést javasol; (2) válságvédelem (v6.2): ha a SPY 0,95 x SMA200
alá zár, KINT - minden momentum-pozícióra zárás a következő záróáron, nincs vétel -, és csak SMA200 fölötti zárásnál
BENT újra (hiszterézis, a teljes SPY-előzmény végigjátszásából). Részletek: kutatas/VALSAGVEDELEM.md.
  Profilok:  mag (alapértelmezett) - a számla fele kézzel vett S&P 500 UCITS ETF (pl. CSPX, VUAA), a fele 5 papír;
             momentum - 5 papír a teljes számlán;  lendulet - 3 papír, papíronként a számla harmada;
             kronos (kísérleti) - a lendulet szabályai; a Kronos előrejelző modell csak akkor vesz részt a vételi
             döntésben (szűrő: a 12-1 momentum első 30 jelöltjéből az előrejelzés szerinti alsó 30% kimarad), ha az
             előre rögzített értékelés átment (kutatas/KRONOS.md, kutatas/kronos_ertekeles.json); addig csak tájékoztat.

FIGYELEM: nincs hozamgarancia. Először PAPER számlán futtasd, legalább néhány hétig. A backtest túlélési torzítást
tartalmaz (a mai S&P 500 tagokon fut); az időpont-helyes vizsgálat: kutatas/EREDMENYEK.md.

VÁLTOZÁSOK
  - v2-v4: kockázati kapu (kötelező stop, kockázat/trade, kitettség piaci értéken + függő vételekkel, szektor- és
    korrelációs limit, spread, forgalom, gyorsjelentés, piaci órák, napi/heti veszteséglimit, csúcsról számolt
    drawdown -> automatikus kill switch); megbízás-életciklus fix clientId-vel, orderRef-alapú duplikáció-védelemmel,
    token-állapotgéppel; külön zárási út a stop törlésével / átméretezésével; run_backtest; egyszerű parancsok.
  - v5.0-5.1: momentum-profilok (momentum, mag, lendulet), 45%-os vészstop, havi forduló, félméret-mód feltöltéssel.
  - v5.2: dinamikus univerzum (az aktuális S&P 500, napi gyorsítótárral, tartalék: 49 papíros lista); a
    backtest-kimenetekben kifejezett figyelmeztetés a túlélési torzításról.
  - v5.3: kísérleti tőkeáttételes profilok (agressziv_alpha, tokeattetes_mag) - a v6.0 kivette őket.
  - v6.0 (tisztítás):
      * Csak a mag (alapértelmezett), a momentum és a lendulet profil maradt. Kikerült a konzervativ, az agressziv,
        az agressziv_alpha és a tokeattetes_mag, és minden, amit csak ezek használtak: a backtest-kapu, az ATR-stop,
        a volatilitással korrigált jel, az SMA200-szűrő papíronként, a Monte Carlo / Kelly, a tőkeáttételes rész és
        az opciónyitás. Ha a state/profile.json vagy az IBKR_RISK_PROFILE kivett profilt ír (vagy a szerver eddig a
        v5.3 alapprofilján, a konzervativ-on futott), a 'mag' profilra áll át, és ezt a naplóba és a status / rutin
        kimenetébe is kiírja. A kivett profilok ETF-jeire (SOXL, UPRO, TLT...) a napi rutin zárást javasol.
      * Kikerült eszközök: opportunity_scan, option_ideas, prepare_option_order, prepare_option_auto,
        find_mispricing, analyze_upside_for_tickers, scan_market, run_monte_carlo. A méretezés a profil limitjeiből
        számol. Meglévő opciós pozíció továbbra is zárható (prepare_close_position), a lejárati figyelmeztetés maradt.
      * Javítás: a napi rutin csak a tartási határon belülről vesz (a havi forduló napjain top-N, egyébként top-2N),
        nem a top-3N-ből. Korábban a megvett papír egy része másnap zárási javaslatot kapott (a zárások ~45%-a a
        vétel utáni 4 napon belül); a run_backtest is így számol. Zárás után (és hétvégén) futtatva a rutin a
        következő kereskedési napra számol (havi forduló).
      * Egyszerűbb parancsok („rutin”, „javaslatok”, „vétel 1”, „zárás NVDA”, „profil lendület”, „backtest 24”,
        „státusz”, „vészfék”), a profilnevek ékezettel és anélkül is működnek. Tesztek: tests/ (IB nélkül).
  - v6.1 (Kronos): a Kronos idősor-alapmodell (https://github.com/shiyu-coder/Kronos, MIT; a kód a kronos/ mappában,
    forrás és licenc: kronos/FORRAS.md, kronos/LICENSE). A súlyok első használatkor a Hugging Face-ről töltődnek le
    (state/kronos_modellek), az előrejelzések naponta gyorsítótárazva (state/kronos_cache). Új 'kronos' profil; új
    eszközök: kronos_elorejelzes („kronos NVDA”), kronos_rangsor („kronos rangsor”). A napi rutin és a PDF minden
    profilban mutatja a Kronos-oszlopokat (ha be van kapcsolva), de döntést csak a 'kronos' profilban befolyásolnak.
    Ha a torch / a modell hiányzik, a letöltés hibás vagy időtúllépés van, a szerver és a rutin változatlanul fut,
    és jelzi, hogy a Kronos nem érhető el. Eredmények és korlátok: kutatas/EREDMENYEK_KRONOS.md.
  - v6.2 (válságvédelem): a piaci szabály 2. lépcsője (market_exit_state; konfig: market_exit, market_exit_below = 0.95,
    market_reentry_above = 1.00; IBKR_MARKET_EXIT=0 kikapcsolja, IBKR_MARKET_EXIT_BELOW / IBKR_MARKET_REENTRY_ABOVE
    a küszöbök). KINT: zárási javaslat minden momentum-pozícióra („piaci kiszállás”),
    a vételi kapu tilt, nincs feltöltés, a napi rutin törli a szerver függő vételeit; állapotváltáskor naplóbejegyzés
    (MARKET_EXIT_ON / OFF) és state/market_exit.json. Látszik a status, a napi rutin, a PDF, a profil-leírások és a
    parancsok között; a run_backtest is modellezi. Időpont-helyes teszt 1997-2026 (lendulet): 20,7% / -66% helyett
    22,8% / -50% (kutatas/VALSAGVEDELEM.md).
  - Paper bot (bot/ibkr_bot.py, leírás: bot/BOT.md): minden kereskedési napon 15:40-kor (New York) automatikusan
    futtatja ezt a stratégiát, KIZÁRÓLAG paper számlán, ugyanazzal a kockázati kapuval; ehhez a napi rutin döntési
    része külön függvény lett (daily_plan), a vételi méretezés közös (proposal_order), a végrehajtás pedig más
    megbízástípust (LOC) is fogad.

Függőségek:
  pip install "mcp>=1.10" ib_async numpy pandas
  opcionális: yfinance (Yahoo-adat, hírek, gyorsjelentés), reportlab (PDF), lxml (Wikipédia-táblázat), tzdata
  (Windows alatt az amerikai időzónához; nélküle beépített tartalék-számítás működik). ib_insync is működik.
  Kronos (opcionális):  pip install torch einops "huggingface_hub>=0.33" safetensors
    Windows, csak CPU (kisebb letöltés):  pip install torch --index-url https://download.pytorch.org/whl/cpu
                                          pip install einops "huggingface_hub>=0.33" safetensors
    A modell első letöltése ~100 MB (small) / ~400 MB (base); CPU-n papíronként ~30 mp (small, 20 minta, 21 nap).

Fontosabb környezeti változók (mind opcionális):
  IBKR_HOST, IBKR_PORT (7497 TWS paper, 7496 TWS éles, 4002 Gateway paper, 4001 Gateway éles),
  IBKR_CLIENT_ID (fix, alap: 7311), IBKR_ACCOUNT (több számla esetén kötelező),
  IBKR_ALLOW_LIVE=YES (éles engedélyezés), IBKR_CONFIRM_PHRASE (a megerősítő jelszó),
  IBKR_MARKET_DATA_TYPE (1 = élő, 3 = késleltetett), IBKR_DATA_SOURCE (auto|ib|yahoo), IBKR_OUT_DIR,
  IBKR_UNIVERSE=AAPL,MSFT,... (kézi univerzum), IBKR_UNIVERSE_SOURCE (sp500 = dinamikus S&P 500, alap | fix = 49 papír),
  IBKR_RISK_PROFILE (mag | momentum | lendulet - alapérték; menet közben a set_risk_profile eszközzel, jelszóval
  váltható), IBKR_PRICING (fixed|tiered - a jutalékszámításhoz), IBKR_MAX_ORDER_VALUE_USD (megbízásonkénti limit),
  IBKR_CORE_SYMBOLS (az ETF-mag szimbólumai, ezekre nem kér védő stopot). A profilok a limiteket felülírják.
  Kronos: IBKR_KRONOS=1 (bekapcsolás minden profilban, tájékoztatásul; a 'kronos' profilban magától fut),
  IBKR_KRONOS_MODEL=small|base (alap: small), IBKR_KRONOS_DEVICE=auto|cpu|cuda, IBKR_KRONOS_SAMPLES (20),
  IBKR_KRONOS_HORIZON (20 nap), IBKR_KRONOS_TIMEOUT (900 mp). A v6.1-es Kronos-súlyozás, -zárás és inverz
  volatilitású méretezés a v6.2-ben kikerült a döntésből (IBKR_KRONOS_WEIGHT / _EXIT / _SIZING már nem hat).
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
from collections import deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

try:                                              # mcp >= 2.0
    from mcp.server.mcpserver import MCPServer
except ImportError:                               # mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer

VERSION = "6.2"
SERVER_INSTRUCTIONS = (
    "IBKR kvant szerver v6.2 (profilok: mag, momentum, lendulet, kronos). Vétel csak két lépésben: a prepare_proposal_order "
    "(a napi rutin javaslatából) vagy a prepare_order ad egy tokent, majd a confirm_order(token, phrase) küldi be. A "
    "jelszót (phrase) mindig a felhasználónak kell begépelnie a chatbe; soha ne töltsd ki helyette, és ne találd ki. "
    "Ugyanez a jelszó kell a profilváltáshoz (set_risk_profile) és a vészfék kikapcsolásához. Rövid parancsok: "
    "„rutin” = start_daily_routine; „javaslatok” = daily_routine_status; „vétel 1” = prepare_proposal_order(1); "
    "„zárás NVDA” = prepare_close_position('NVDA'); „profil lendület” = set_risk_profile('lendulet', jelszó); "
    "„backtest 24” = run_backtest(24); „státusz” = status; „vészfék” = activate_kill_switch; „kronos NVDA” = "
    "kronos_elorejelzes('NVDA'); „kronos rangsor” = kronos_rangsor. Piaci szabály: ha a SPY mélyen (alapból 5%-nál "
    "mélyebben) az SMA200 alá zár (KINT), minden momentum-pozícióra zárási javaslat jön, és vétel nincs, amíg a SPY "
    "az SMA200 fölé "
    "nem zár; a status és a napi rutin kiírja az állapotot. A Kronos-eszközök és a 'kronos' profil backtestje "
    "hosszan futhat: ha „Fut” választ adnak, pár perc múlva ugyanazzal a hívással kérdezd le. A napi rutin csak "
    "javasol, nem vásárol. A confirm_order token nélkül a legutóbb előkészített megbízásra vonatkozik. Ha a "
    "felhasználó azt kérdezi, mit mondhat, használd a parancsok eszközt."
)
try:
    mcp = MCPServer("IBKR_Auto_Trader_HedgeFund", instructions=SERVER_INSTRUCTIONS)
except TypeError:
    mcp = MCPServer("IBKR_Auto_Trader_HedgeFund")

# =====================================================================================
# 1. KONFIGURÁCIÓ  (minden érték felülírható környezeti változóval; a profil a limiteket felülírja)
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
    # kockázati keret (a profil felülírja; az itteni alapértékek a 'mag' profiléi)
    max_position_pct: float = _envf("IBKR_MAX_POSITION_PCT", 0.10)
    risk_per_trade_pct: float = _envf("IBKR_RISK_PER_TRADE_PCT", 0.055)
    max_total_exposure_pct: float = _envf("IBKR_MAX_EXPOSURE_PCT", 1.00)
    max_positions: int = _envi("IBKR_MAX_POSITIONS", 6)
    max_new_per_day: int = _envi("IBKR_MAX_NEW_PER_DAY", 5)
    max_per_sector: int = _envi("IBKR_MAX_PER_SECTOR", 2)
    max_daily_loss_pct: float = _envf("IBKR_MAX_DAILY_LOSS_PCT", 0.05)
    max_weekly_loss_pct: float = _envf("IBKR_MAX_WEEKLY_LOSS_PCT", 0.10)
    max_drawdown_pct: float = _envf("IBKR_MAX_DRAWDOWN_PCT", 0.30)   # csúcsról: automatikus kill switch
    max_trades_per_day: int = _envi("IBKR_MAX_TRADES_PER_DAY", 10)
    max_order_value_usd: float = _envf("IBKR_MAX_ORDER_VALUE_USD", 10000)
    limit_tolerance: float = _envf("IBKR_LIMIT_TOLERANCE", 0.02)
    max_spread_pct: float = _envf("IBKR_MAX_SPREAD_PCT", 0.005)
    max_adv_pct: float = _envf("IBKR_MAX_ADV_PCT", 0.01)            # a megbízás max. a napi forgalom 1%-a
    close_slippage_pct: float = _envf("IBKR_CLOSE_SLIPPAGE_PCT", 0.01)
    earnings_block_days: int = _envi("IBKR_EARNINGS_BLOCK_DAYS", 0)
    corr_max: float = _envf("IBKR_CORR_MAX", 0.90)
    # költségek
    cost_bps_side: float = _envf("IBKR_COST_BPS_SIDE", 6.0)        # csúszás + jutalék-közelítés oldalanként
    slippage_bps_side: float = _envf("IBKR_SLIPPAGE_BPS", 5.0)
    commission_per_share: float = 0.005
    commission_min: float = 1.0
    commission_max_pct: float = 0.01
    pricing: str = field(default_factory=lambda: os.environ.get("IBKR_PRICING", "fixed").strip().lower())
    # modell (nyers 12-1 momentum, abszolút momentum, félméretes SPY-szűrő, százalékos vészstop)
    top_n: int = _envi("IBKR_TOP_N", 5)
    rebalance_days: int = 21
    exec_lag_days: int = _envi("IBKR_EXEC_LAG", 1)        # backtest: jel a zárón, végrehajtás N nappal később
    min_price: float = 5.0
    min_dollar_vol: float = 20e6
    stop_pct: float = _envf("IBKR_STOP_PCT", 0.45)
    rotation_days: int = _envi("IBKR_ROTATION_DAYS", 7)   # a hónap első N napján a top-N-ből kieső papírra is zárást javasol
    core_frac: float = 0.0                                # ETF-mag aránya (csak a 'mag' profilban; a backtest ezzel számol)
    core_symbols: str = field(default_factory=lambda: os.environ.get(
        "IBKR_CORE_SYMBOLS", "CSPX,VUAA,SXR8,VUSA,IUSA").strip().upper())
    option_close_slippage_pct: float = 0.05               # meglévő opció zárásakor a bid alatt ennyivel (piacképes limit)
    # időkorlátok
    token_ttl_min: int = 15
    proposal_ttl_h: int = 12
    ib_wait_sec: float = _envf("IBKR_WAIT_SEC", 40.0)
    routine_wait_sec: float = 40.0
    risk_profile: str = _envs("IBKR_RISK_PROFILE", "mag")
    # Kronos (v6.1, opcionális): előrejelző modell; döntést csak a 'kronos' profilban befolyásol
    kronos_enabled: bool = field(default_factory=lambda: os.environ.get("IBKR_KRONOS", "0").strip() == "1")
    kronos_model: str = field(default_factory=lambda: os.environ.get("IBKR_KRONOS_MODEL", "small").strip().lower())
    kronos_device: str = field(default_factory=lambda: os.environ.get("IBKR_KRONOS_DEVICE", "auto").strip().lower())
    kronos_samples: int = _envi("IBKR_KRONOS_SAMPLES", 20)
    kronos_horizon: int = _envi("IBKR_KRONOS_HORIZON", 20)        # az értékelés (kutatas/KRONOS.md) is 20 napos
    kronos_timeout: float = _envf("IBKR_KRONOS_TIMEOUT", 900.0)  # a rutin Kronos-lépésének felső korlátja (mp)
    use_kronos: bool = False                                     # csak a 'kronos' profil kapcsolja be
    # v6.2 válságvédelem (a piaci szabály 2. lépcsője): SPY < below x SMA200 -> KINT, SPY > above x SMA200 -> BENT
    market_exit: bool = field(default_factory=lambda: os.environ.get("IBKR_MARKET_EXIT", "1").strip() != "0")
    market_exit_below: float = _envf("IBKR_MARKET_EXIT_BELOW", 0.95)
    market_reentry_above: float = _envf("IBKR_MARKET_REENTRY_ABOVE", 1.00)


CFG = Config()
_BASE_CFG = dataclasses.replace(CFG)                      # a környezeti változókból kapott alapértékek

# Kockázati profilok. A profil a felsorolt mezőket felülírja (a környezeti változókét is). Közös szabályok: lásd fent.
# A 25%-os stop és a teljes tiltás (készpénzbe menekülés) az 1989-2026-os tesztben rontott az eredményen.
RISK_PROFILES: Dict[str, Dict[str, Any]] = {
    "mag": {                                              # óvatos (alap): a számla fele ETF-mag (kézzel), a fele 5 papír
        "stop_pct": 0.45, "rotation_days": 7,
        "top_n": 5, "max_positions": 6, "max_position_pct": 0.10, "max_total_exposure_pct": 1.00,
        "risk_per_trade_pct": 0.055, "max_new_per_day": 5, "max_trades_per_day": 10, "max_per_sector": 2,
        "corr_max": 0.90, "earnings_block_days": 0, "core_frac": 0.50,
        "max_daily_loss_pct": 0.05, "max_weekly_loss_pct": 0.10, "max_drawdown_pct": 0.30,
    },
    "momentum": {                                         # kiegyensúlyozott: 5 papír, a teljes számla
        "stop_pct": 0.45, "rotation_days": 7,
        "top_n": 5, "max_positions": 5, "max_position_pct": 0.20, "max_total_exposure_pct": 1.00,
        "risk_per_trade_pct": 0.10, "max_new_per_day": 5, "max_trades_per_day": 10, "max_per_sector": 2,
        "corr_max": 0.90, "earnings_block_days": 0, "core_frac": 0.0,
        "max_daily_loss_pct": 0.06, "max_weekly_loss_pct": 0.12, "max_drawdown_pct": 0.35,
    },
    "lendulet": {                                         # lendületes: 3 papír, a teljes számla
        "stop_pct": 0.45, "rotation_days": 7,
        "top_n": 3, "max_positions": 3, "max_position_pct": 0.34, "max_total_exposure_pct": 1.00,
        "risk_per_trade_pct": 0.16, "max_new_per_day": 3, "max_trades_per_day": 6, "max_per_sector": 2,
        "corr_max": 0.90, "earnings_block_days": 0, "core_frac": 0.0,
        "max_daily_loss_pct": 0.10, "max_weekly_loss_pct": 0.20, "max_drawdown_pct": 0.45,
    },
}
# 'kronos' profil: a lendulet összes szabálya; v6.2 óta a Kronos csak az előre rögzített szűrőként vesz részt a vételi
# döntésben, és csak ha az értékelés átment (kronos_decision_on) - addig a döntések a lendulettel azonosak.
RISK_PROFILES["kronos"] = {**RISK_PROFILES["lendulet"], "use_kronos": True}
DEFAULT_PROFILE = "mag"
PROFILE_NAMES = ("mag", "momentum", "lendulet", "kronos")
PROFILE_BLURB = {
    "mag": "a számla fele ETF-mag (kézzel), a fele 5 momentum-papír, SMA200 alatt fél pozícióméret (alapértelmezett)",
    "momentum": "5 papír, nyers 12-1 momentum, egyenlő súly, 45%-os vészstop, havi forduló, SMA200 alatt fél pozícióméret",
    "lendulet": "3 momentum-papír, papíronként a számla harmada, 45%-os vészstop, havi forduló, SMA200 alatt fél "
                "pozícióméret; a legnagyobb hozam és a legnagyobb visszaesés",
    "kronos": "a lendulet szabályai; a Kronos előrejelző modell csak akkor szűr a vételnél (a 30 jelöltből az alsó "
              "30% kimarad), ha az előre rögzített értékelés átment - addig csak tájékoztat (kísérleti, torch kell "
              "hozzá; csak paper számlán ajánlott)",
}
# A v6.0-ban kivett profilok (és régi beceneveik): ha a profilfájl vagy az IBKR_RISK_PROFILE ilyet ír, a szerver a
# 'mag' profilra áll át.
REMOVED_PROFILES: Dict[str, Tuple[str, ...]] = {
    "konzervativ": ("konzervativ", "conservative", "biztonsagos", "ovatos"),
    "agressziv": ("agressziv", "agresziv", "aggressive", "aggressziv", "agressive", "magas", "kockazatos", "high"),
    "agressziv_alpha": ("agressziv_alpha", "alpha", "high_alpha", "aggressive_alpha"),
    "tokeattetes_mag": ("tokeattetes_mag", "tokeattetes", "tokeattetel_mag", "tokeattetel", "tokeatteteles",
                        "leveraged", "leverage"),
}


def _ascii_key(name: str) -> str:
    return unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().strip().lower()


def _norm_profile(name: str) -> Optional[str]:
    """A profilnév egységesítése (ékezettel és anélkül is): mag | momentum | lendulet | kronos, egyébként None."""
    s = _ascii_key(name)
    if s in ("mag", "etf-mag", "etfmag", "etf", "mag+momentum", "mag+szatellit", "core", "core-satellite", "szatellit",
             "alap", "default", "normal", "alapertelmezett"):
        return "mag"
    if s in ("momentum", "kiegyensulyozott", "balanced", "mom", "momentum5"):
        return "momentum"
    if s in ("lendulet", "lenduletes", "momentum3", "lendulet3"):
        return "lendulet"
    if s in ("kronos", "kronosz", "kronos-lendulet", "lendulet+kronos"):
        return "kronos"
    return None


def removed_profile(name: str) -> Optional[str]:
    """Ha a név egy v6.0-ban kivett profil (vagy annak beceneve), a kivett profil neve; egyébként None. Az ékezet, a
    kis-/nagybetű és az elválasztó (szóköz, '_', '-') nem számít."""
    s = re.sub(r"[\s_\-]+", "", _ascii_key(name))
    for k, aliases in REMOVED_PROFILES.items():
        if s in {re.sub(r"[\s_\-]+", "", _ascii_key(a)) for a in aliases}:
            return k
    return None


def profile_cfg(name: str) -> "Config":
    """Egy profil teljes beállítása (a globális CFG módosítása nélkül) - pl. a backtesthez."""
    key = _norm_profile(name) or DEFAULT_PROFILE
    c = dataclasses.replace(_BASE_CFG)
    for k, v in RISK_PROFILES[key].items():
        setattr(c, k, v)
    c.risk_profile = key
    return c


def stop_text(c: Optional["Config"] = None) -> str:
    c = c or CFG
    return f"{c.stop_pct * 100:.0f}%-os vészstop a belépési ártól"


def default_stop(price: float, c: Optional["Config"] = None) -> float:
    """A profil szerinti védő stop: fix százalékos vészstop a belépési ártól (legfeljebb 50%-kal az ár alatt)."""
    c = c or CFG
    return max(float(price) * (1.0 - float(c.stop_pct)), 0.5 * float(price))


def core_symbol_set(c: Optional["Config"] = None) -> set:
    c = c or CFG
    return {x.strip().upper() for x in (c.core_symbols or "").split(",") if x.strip()}


def strategy_text(c: Optional["Config"] = None) -> str:
    c = c or CFG
    return (f"nyers 12-1 hónapos momentum, top-{c.top_n}, csak pozitív 12 havi hozamú papír; SPY-szűrő félméretben "
            f"(SMA200 alatt fél pozícióméret); stop: {stop_text(c)}"
            + (f"; havi forduló: a hónap első {c.rotation_days} napján top-{c.top_n}, egyébként top-{2 * c.top_n} puffer"
               if c.rotation_days > 0 else "")
            + (f"; ETF-mag: a számla {c.core_frac * 100:.0f}%-a" if c.core_frac > 0 else "")
            + (f"; piaci kiszállás: ha a SPY {c.market_exit_below:.2f} x SMA200 alá zár, minden pozíció zárása, új vétel "
               f"csak az SMA200 fölötti zárás után" if c.market_exit else "")
            + (f"; Kronos-szűrő: a 12-1 momentum első {KRONOS_FILTER_POOL} jelöltjéből a {c.kronos_horizon} napos "
               f"előrejelzés szerinti alsó {KRONOS_FILTER_DROP * 100:.0f}% nem vehető - csak ha az előre rögzített "
               "értékelés átment (kutatas/KRONOS.md), addig a Kronos csak tájékoztat" if c.use_kronos else ""))


def half_cfg(c: Optional["Config"] = None) -> "Config":
    """Piaci szűrő félméretben: ugyanaz a beállítás, fele akkora pozícióméreti felső korláttal."""
    c = c or CFG
    return dataclasses.replace(c, max_position_pct=c.max_position_pct * 0.5)


def exit_rank_limit(c: Optional["Config"] = None, day: Optional[dt.date] = None) -> Tuple[int, bool]:
    """Hányadik helyig tarthat meg (és v6.0 óta: hányadik helyig vehet) egy papírt a stratégia: a havi forduló napjain
    top-N, egyébként top-2N (puffer). day: a végrehajtás napja (alap: routine_day() - zárás után már a következő
    kereskedési nap, mert a rangsor akkor a mai záróárat is tartalmazza)."""
    c = c or CFG
    d = day or routine_day()
    if c.rotation_days > 0 and d.day <= c.rotation_days:
        return c.top_n, True
    return c.top_n * 2, False


def profile_summary(c: Optional["Config"] = None) -> str:
    c = c or CFG
    lines = [
        f"- stratégia: {strategy_text(c)}",
        f"- egy részvény max. a számla {c.max_position_pct * 100:.0f}%-a; összes kitettség max. {c.max_total_exposure_pct * 100:.0f}%",
        f"- egy ügylet max. vesztesége (a stopig): a számla {c.risk_per_trade_pct * 100:.1f}%-a",
        f"- max. {c.max_positions} pozíció, naponta max. {c.max_new_per_day} új, szektoronként max. {c.max_per_sector}",
        ("- piaci szabály: 1. lépcső - SPY < SMA200: az új pozíciók fél méretűek; 2. lépcső (válságvédelem) - ha a SPY "
         f"{c.market_exit_below:.2f} x SMA200 alá zár: KINT (minden momentum-pozíció zárása a következő záróáron, nincs "
         f"vétel), és csak {c.market_reentry_above:.2f} x SMA200 fölötti zárásnál BENT újra"
         if c.market_exit else "- piaci szabály: csak az 1. lépcső (a válságvédelem kikapcsolva: IBKR_MARKET_EXIT=0)"),
        f"- veszteségfék: napi -{c.max_daily_loss_pct * 100:.0f}%, heti -{c.max_weekly_loss_pct * 100:.0f}%, "
        f"csúcsról -{c.max_drawdown_pct * 100:.0f}% -> automatikus kill switch",
        f"- méretezés: a profil limitjeiből (egyenlő súly, max. pozícióméret, kockázat/trade, kitettség, fedezet), "
        f"védő stop {stop_text(c)}",
        f"- megbízásonként max. {c.max_order_value_usd:,.0f} USD (IBKR_MAX_ORDER_VALUE_USD)".replace(",", " "),
        f"- költségszámítás: IBKR Pro {c.pricing} díjszabás"]
    if c.use_kronos:
        lines.append(f"- Kronos: Kronos-{c.kronos_model}, {c.kronos_samples} minta, {c.kronos_horizon} napos előrejelzés az "
                     f"utolsó 400 napi gyertyából; eszköz: {c.kronos_device}; döntésben: {kronos_verdict_text()}")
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
V6_MARK_FILE = STATE_DIR / ".v6_alapprofil"               # v6.0: a mappa már v6-tal indult (lásd _startup_profile)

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


_PROFILE_NOTE: List[str] = [""]          # v6.0: a kivett profilról való átállás üzenete (status, napló)


def _migrate_removed(old: str, source: str, write_file: bool, implicit: bool = False) -> str:
    """Kivett profil helyett a 'mag': napló + status-üzenet; a profilfájlba is beírja (migrated_from mezővel)."""
    note = (f"A(z) '{old}' profil a v6.0-ban megszűnt ({source}), ezért a szerver a '{DEFAULT_PROFILE}' profilra "
            "állt át (a limitjei: show_risk_profile). Másik profil: set_risk_profile (mag / momentum / lendulet).")
    _PROFILE_NOTE[0] = note
    log.warning("%s", note)
    if write_file:
        try:
            with state_tx():
                _write_json(PROFILE_FILE, {"profile": DEFAULT_PROFILE, "migrated_from": old, "implicit": implicit,
                                           "set_at": dt.datetime.now().isoformat(timespec="seconds")})
        except Exception:
            log.exception("a profilfájl átírása nem sikerült")
    journal("PROFILE_MIGRATED", old=old, new=DEFAULT_PROFILE, source=source)
    return DEFAULT_PROFILE


def _startup_profile() -> str:
    """A felhasználó utolsó (jelszóval megerősített) választása, ennek híján az IBKR_RISK_PROFILE, végül a 'mag'.
    Kivett profilnál (konzervativ, agressziv, agressziv_alpha, tokeattetes_mag) a 'mag' és egy figyelmeztetés."""
    d = _read_json(PROFILE_FILE, {})
    raw = str(d.get("profile", "")) if isinstance(d, dict) else ""
    if raw:
        name = _norm_profile(raw)
        env_name = _norm_profile(os.environ.get("IBKR_RISK_PROFILE", ""))
        if name and d.get("implicit") and env_name:
            return env_name                         # a v5.3 alapprofiljáról történt átállás: a környezeti változó nyer
        if name:
            if d.get("migrated_from") and name == DEFAULT_PROFILE:
                _PROFILE_NOTE[0] = (f"A(z) '{d['migrated_from']}' profil a v6.0-ban megszűnt, ezért a szerver a "
                                    f"'{DEFAULT_PROFILE}' profilra állt át ({d.get('set_at', '?')}).")
            return name
        old = removed_profile(raw)
        if old:
            return _migrate_removed(old, "state/profile.json", write_file=True)
        log.warning("ismeretlen profil a profilfájlban: %r - az alapértelmezett profilt használom", raw)
    env = os.environ.get("IBKR_RISK_PROFILE", "").strip()
    first_v6 = not V6_MARK_FILE.exists()
    if not raw:
        try:                                        # jelzés: ez a mappa már v6-tal futott (lásd lent)
            ensure_dirs()
            V6_MARK_FILE.touch(exist_ok=True)
        except OSError:
            pass
    name = _norm_profile(env)
    if name:
        return name
    old = removed_profile(env)
    if old:
        return _migrate_removed(old, f"IBKR_RISK_PROFILE={env}", write_file=False)
    if env:
        log.warning("ismeretlen IBKR_RISK_PROFILE: %r - az alapértelmezett '%s' profilt használom", env, DEFAULT_PROFILE)
    elif not raw and first_v6 and (STATE_FILE.exists() or JOURNAL_FILE.exists()):
        # v5.3-ig a kódban rögzített alapprofil a 'konzervativ' volt: aki sosem váltott profilt, az azon futott
        return _migrate_removed("konzervativ", "a v5.3 alapértelmezett profilja", write_file=True, implicit=True)
    return DEFAULT_PROFILE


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


def next_trading_day(d: dt.date) -> dt.date:
    d += dt.timedelta(days=1)
    while d.weekday() >= 5 or d in NYSE_HOLIDAYS:
        d += dt.timedelta(days=1)
    return d


def routine_day(now: Optional[dt.datetime] = None) -> dt.date:
    """A nap, amelyen a napi rutin javaslatai végrehajthatók: ma, ha ma kereskedési nap, és a rangsor még a tegnapi
    záróárakból készül (16:20 előtt); egyébként - zárás után, hétvégén, ünnepnap - a következő kereskedési nap."""
    n = now or ny_now()
    d = n.date()
    if d.weekday() < 5 and d not in NYSE_HOLIDAYS and n.time() < dt.time(16, 20):
        return d
    return next_trading_day(d)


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
    raw = str(d.get("profile", "")) if isinstance(d, dict) else ""
    name = _norm_profile(raw)
    if not name and removed_profile(raw):          # pl. egy régi (v5) parancssor írta be
        name = _migrate_removed(removed_profile(raw), "state/profile.json", write_file=True)
        d = {"profile": name, "migrated_from": removed_profile(raw)}
        try:
            _PROFILE_MTIME[0] = PROFILE_FILE.stat().st_mtime
        except OSError:
            pass
    migrated = isinstance(d, dict) and bool(d.get("migrated_from"))
    if name and migrated and d.get("implicit") and _norm_profile(os.environ.get("IBKR_RISK_PROFILE", "")):
        name = _norm_profile(os.environ.get("IBKR_RISK_PROFILE", ""))   # mint induláskor: a környezeti változó nyer
    if name and not migrated:
        _PROFILE_NOTE[0] = ""                       # a felhasználó (pl. a parancssorban) azóta maga választott
    if name and name != CFG.risk_profile:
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
        return f"Hiányzó csomag: {e}. Telepítés: pip install ib_async yfinance reportlab"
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
    """Mai rangsor: z-pontszám a nyers 12-1 hónapos momentumra, CSAK a likvid papírok között."""
    cols = ["symbol", "sector", "price", "mom", "vol", "ram", "score", "mom12", "abs_ok", "trend_ok", "dollar_vol",
            "liquid", "z"]
    rows = []
    for s, df in data.items():
        if s == BENCH and s not in sectors:
            continue
        m = momentum_metrics(df["close"].values)
        if not m or not np.isfinite(m["ram"]):
            continue
        sc = m["mom"]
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
    """A vételre szóba jöhető papírok: likvid és pozitív 12 havi hozamú (abszolút momentum). A sorrend a rangsoré."""
    if not len(rank):
        return rank
    ok = rank["liquid"].astype(bool) & rank["z"].notna()
    if "abs_ok" in rank.columns:
        ok &= rank["abs_ok"].astype(bool)
    return rank[ok]


def market_regime(data: Dict[str, pd.DataFrame]) -> dict:
    df = data.get(BENCH)
    if df is None or len(df) < 210:
        return {"ok": False, "known": False,
                "text": "A piaci index (SPY) adata nem elérhető - óvatosságból az új pozíciók fél méretűek."}
    c = df["close"].values
    s200 = float(np.mean(c[-200:]))
    ok = bool(c[-1] > s200)
    return {"ok": ok, "known": True, "spy": float(c[-1]), "sma200": s200,
            "text": f"SPY {c[-1]:.2f} {'>' if ok else '<='} SMA200 {s200:.2f} -> "
                    + ("kockázatvállalós (long engedett)" if ok else "védekező (az új pozíciók fél méretűek)")}


# ---- v6.2: válságvédelem (a piaci szabály 2. lépcsője) ---------------------------------------------------------------
MARKET_EXIT_FILE = STATE_DIR / "market_exit.json"
MARKET_EXIT_MIN_DAYS = 400                 # ennél rövidebb SPY-előzményből nem számol (ismeretlen állapot)
MARKET_EXIT_MAX_STALE = 3                  # ennyi kereskedési napnál régebbi utolsó gyertya: ismeretlen állapot
_MX_MEMO: Dict[str, Any] = {"key": None, "val": None}


def market_exit_states(close, below: float = 0.95, above: float = 1.00, n: int = 200) -> Tuple[np.ndarray, np.ndarray]:
    """A 2. lépcső állapotgépe a SPY napi záróárain (osztalékkal korrigált, csak lezárt gyertyák). (off, arány):
    off[t] igaz = KINT a t. nap zárója után. SMA: az utolsó n záró átlaga a t. nappal bezárólag. BENT kezdőállapot;
    BENT -> KINT, ha záró < below x SMA; KINT -> BENT, ha záró > above x SMA (szigorú egyenlőtlenségek, hiszterézis).
    Amíg nincs n nap, az állapot BENT marad."""
    c = np.asarray(close, dtype=float)
    s = pd.Series(c).rolling(n, min_periods=n).mean().to_numpy()
    off = np.zeros(len(c), dtype=bool)
    ratio = np.full(len(c), np.nan)
    state = False
    for t in range(len(c)):
        if np.isfinite(c[t]) and np.isfinite(s[t]) and s[t] > 0:
            ratio[t] = c[t] / s[t]
            if not state and c[t] < below * s[t]:
                state = True
            elif state and c[t] > above * s[t]:
                state = False
        off[t] = state
    return off, ratio


def _last_closed_session(now: Optional[dt.datetime] = None) -> dt.date:
    """Az utolsó lezárt kereskedési nap (16:20 után a mai, egyébként az előző)."""
    n = now or ny_now()
    d = n.date()
    if d.weekday() < 5 and d not in NYSE_HOLIDAYS and n.time() >= dt.time(16, 20):
        return d
    d -= dt.timedelta(days=1)
    while d.weekday() >= 5 or d in NYSE_HOLIDAYS:
        d -= dt.timedelta(days=1)
    return d


def _trading_days_between(a: dt.date, b: dt.date) -> int:
    """Hány kereskedési nap van a után, b-vel bezárólag (a < b esetén)."""
    k, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        if d.weekday() < 5 and d not in NYSE_HOLIDAYS:
            k += 1
    return k


def market_exit_state(data: Optional[Dict[str, pd.DataFrame]] = None, record: bool = True,
                      c: Optional["Config"] = None) -> dict:
    """A piaci szabály (2. lépcső) mai állapota a teljes elérhető SPY-előzmény végigjátszásából.
    {"enabled", "known", "out", "since", "asof", "spy", "sma200", "ratio", "to_exit", "to_reentry", "text", "warn"}
    to_exit: a kiszállásig szükséges esés (BENT-nél), to_reentry: a visszatéréshez szükséges emelkedés (KINT-nél),
    mindkettő a mai SMA200-hoz mérve, törtként. Ismeretlen, ha nincs SPY-adat, kevesebb mint 400 nap van, vagy az
    utolsó gyertya 3 kereskedési napnál régebbi - ilyenkor nincs új vétel és nincs kényszereladás."""
    c = c or CFG
    out = {"enabled": bool(c.market_exit), "known": False, "out": False, "since": None, "asof": None, "spy": None,
           "sma200": None, "ratio": None, "to_exit": None, "to_reentry": None, "text": "", "warn": ""}
    if not c.market_exit:
        out["text"] = "Piaci szabály (2. lépcső): kikapcsolva (IBKR_MARKET_EXIT=0)"
        return out
    df = (data or {}).get(BENCH)
    if df is None:
        try:                                       # csak a gyorsítótárból (az IB-munkaszálon se legyen letöltés);
            df = load_cached(BENCH)                # a vételi utak előtte _warm_spy()-jal töltik
        except Exception as e:
            out["warn"] = f"a SPY-adat nem tölthető be ({type(e).__name__})"
    if df is None or not len(df):
        out["warn"] = out["warn"] or "nincs SPY-adat"
    elif len(df) < MARKET_EXIT_MIN_DAYS:
        out["warn"] = f"csak {len(df)} napi SPY-gyertya van (legalább {MARKET_EXIT_MIN_DAYS} kell)"
    else:
        last = df.index[-1].date()
        stale = _trading_days_between(last, _last_closed_session())
        if stale > MARKET_EXIT_MAX_STALE:
            out["warn"] = f"a SPY utolsó gyertyája ({last}) {stale} kereskedési napja nem frissült"
    if out["warn"]:
        out["text"] = (f"Piaci szabály (2. lépcső): ISMERETLEN - {out['warn']}; óvatosságból nincs új vétel, és nincs "
                       "kényszereladás")
        return out
    key = (str(df.index[-1].date()), len(df), float(df["close"].iloc[-1]), c.market_exit_below, c.market_reentry_above)
    if _MX_MEMO["key"] == key:
        res = dict(_MX_MEMO["val"])
    else:
        closes = df["close"].astype(float).values
        off, ratio = market_exit_states(closes, c.market_exit_below, c.market_reentry_above)
        now_out = bool(off[-1])
        k = len(off) - 1
        while k > 0 and off[k - 1] == now_out:
            k -= 1
        spy = float(closes[-1])
        sma = float(np.mean(closes[-200:]))
        res = {"known": True, "out": now_out, "since": str(df.index[k].date()), "asof": str(df.index[-1].date()),
               "spy": spy, "sma200": sma, "ratio": float(ratio[-1]),
               "to_exit": None if now_out else max(0.0, 1.0 - c.market_exit_below * sma / spy),
               "to_reentry": max(0.0, c.market_reentry_above * sma / spy - 1.0) if now_out else None,
               "_off": {str(d.date()): bool(o) for d, o in zip(df.index[-30:], off[-30:])}}
        _MX_MEMO.update(key=key, val=dict(res))
    out.update(res)
    out["text"] = market_exit_text(out, c)
    if record:
        out["warn"] = _market_exit_record(out)
    out.pop("_off", None)
    return out


def market_exit_text(m: dict, c: Optional["Config"] = None) -> str:
    c = c or CFG
    if not m.get("enabled"):
        return "Piaci szabály (2. lépcső): kikapcsolva (IBKR_MARKET_EXIT=0)"
    if not m.get("known"):
        return m.get("text") or "Piaci szabály (2. lépcső): ISMERETLEN"
    tail = f"(SPY {m['spy']:.2f}, SMA200 {m['sma200']:.2f}, arány {m['ratio']:.3f}; {m['asof']} záró)"
    if m["out"]:
        return (f"Piaci szabály: KINT {m['since']} óta - a visszatéréshez a SPY-nak {c.market_reentry_above:.2f} x SMA200 "
                f"fölé kell zárnia, ehhez "
                f"kb. {m['to_reentry'] * 100:.1f}% emelkedés kell {tail}")
    return (f"Piaci szabály: BENT - a kiszállásig (SPY < {c.market_exit_below:.2f} x SMA200) még kb. "
            f"{m['to_exit'] * 100:.1f}% esés kell {tail}")


def _market_exit_record(m: dict) -> str:
    """Állapotváltáskor naplóbejegyzés (MARKET_EXIT_ON / OFF) és mentés a state/market_exit.json-ba. Mérvadó a
    végigjátszás; ha a fájl ellentmond neki, figyelmeztetést ad vissza."""
    warn = ""
    try:
        with state_tx():
            old = _read_json(MARKET_EXIT_FILE, {})
            old = old if isinstance(old, dict) else {}
            if old.get("asof") and "out" in old:
                replay = (m.get("_off") or {}).get(str(old["asof"]))
                if replay is not None and bool(replay) != bool(old["out"]):
                    warn = (f"a state/market_exit.json szerint {old['asof']}-én {'KINT' if old['out'] else 'BENT'} volt, "
                            f"a végigjátszás szerint {'KINT' if replay else 'BENT'} - a végigjátszást követem")
                    log.warning("piaci szabály: %s", warn)
            if old.get("asof") and str(m["asof"]) < str(old["asof"]):
                return warn                          # régebbi adat (pl. 16:20 előtti gyorsítótár): nem írja felül
            if old.get("out") is None or bool(old.get("out")) != m["out"]:
                if old.get("out") is not None or m["out"]:
                    journal("MARKET_EXIT_ON" if m["out"] else "MARKET_EXIT_OFF", since=m["since"], spy=m["spy"],
                            sma200=m["sma200"], ratio=m["ratio"])
                    log.warning("piaci szabály: %s", "KINT (kiszállás)" if m["out"] else "BENT (visszatérés)")
            if old.get("out") != m["out"] or old.get("asof") != m["asof"]:
                _write_json(MARKET_EXIT_FILE, {"out": m["out"], "since": m["since"], "asof": m["asof"],
                                               "ratio": m["ratio"], "updated": dt.datetime.now().isoformat(timespec="seconds")})
    except Exception:
        log.exception("market_exit.json")
    return warn


def market_exit_reason(m: dict, c: Optional["Config"] = None) -> str:
    c = c or CFG
    return (f"piaci kiszállás: a SPY {(1 - c.market_exit_below) * 100:.0f}%-nál mélyebben az SMA200 alatt, "
            f"{m.get('since')} óta")


def market_exit_blocks(m: Optional[dict]) -> Optional[str]:
    """A vételi kapu blokkoló oka a piaci szabály miatt (None = enged)."""
    if not m or not m.get("enabled"):
        return None
    if not m.get("known"):
        return f"a piaci szabály állapota ismeretlen ({m.get('warn') or 'nincs adat'}) - óvatosságból nincs új vétel"
    if m.get("out"):
        return f"{market_exit_reason(m)} - KINT állapotban új vétel és feltöltés tilos"
    return None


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


# =====================================================================================
# 9. (v6.0: a backtest-kapu kikerült)
# =====================================================================================


# =====================================================================================
# 10. MÉRETEZÉS (a profil limitjeiből)
# =====================================================================================


def size_position(equity_usd: Optional[float], price: float, stop: float, exposure_usd: float = 0.0,
                  avail_usd: Optional[float] = None, cfg: Optional[Config] = None) -> dict:
    """Méretezés a profil limitjeiből; a legszigorúbb korlát nyer: kockázat/trade (a jutalékkal együtt), max pozíció,
    egyenlő súly, összkitettség, fedezet, megbízásonkénti USD-limit. Az exposure_usd a meglévő + függő kitettség."""
    c = cfg or CFG
    if not equity_usd or equity_usd <= 0 or not price or price <= 0:
        return {"shares": 0, "value": 0.0, "frac": 0.0, "risk_usd": 0.0, "commission": 0.0,
                "binding": "érvénytelen tőke/ár", "constraints": {}}
    risk_ps = max(price - (stop or 0.0), 0.0)
    cap_risk = c.risk_per_trade_pct * equity_usd
    cands: Dict[str, float] = {}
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
    target = frac * equity_usd
    unaffordable = bool(shares == 0 and frac > 0 and price > target)
    if unaffordable:
        binding = f"{binding}: egy darab ({price:.2f} USD) drágább a keretnél ({target:.0f} USD)"
    return {"shares": shares, "value": value, "frac": value / equity_usd,
            "risk_usd": shares * risk_ps + 2 * com if shares else 0.0, "commission": com,
            "binding": binding, "constraints": cands, "target_usd": target, "unaffordable": unaffordable}


def unaffordable_text(price: float, target: float, half: bool = False) -> str:
    """A megfizethetetlen jelölt indoklása (kis számla): egész darab vehető, és egy darab is drágább a célértéknél."""
    return (f"megfizethetetlen: 1 db ({price:.2f} USD) drágább a célértéknél ({target:.0f} USD"
            + (", fél méret" if half else "") + ") - a következő jelölt jön")

# =====================================================================================
# 11. HÍREK, GYORSJELENTÉS (Yahoo - tájékoztató)
# =====================================================================================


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


_PDF_FONTS: Optional[Tuple[str, str]] = None


def _pdf_fonts() -> Tuple[str, str]:
    """Unicode TTF betűtípus (a Helvetica nem tud ő/ű betűt): Arial, ha nincs, a matplotlib DejaVu fontja (ha telepítve)."""
    global _PDF_FONTS
    if _PDF_FONTS:
        return _PDF_FONTS
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    win = os.environ.get("WINDIR", "C:/Windows")
    cands = [(f"{win}/Fonts/arial.ttf", f"{win}/Fonts/arialbd.ttf"),
             ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
             ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf")]
    try:                                          # opcionális: a matplotlib DejaVu betűtípusa (ékezetek)
        import matplotlib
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
                           "daily_pnl": pnl, "kill": kill_active(), "paper_ok": _paper_ok(acct),
                           "market": market_exit_state()}           # v6.2: a piaci szabály (IB-hívás nélkül számol)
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
    if "market" in ctx:
        mb = market_exit_blocks(ctx["market"])
        if mb:
            r.append(mb)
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
# 12/b. KRONOS-ELŐREJELZÉS  (v6.1, opcionális: torch + a kronos/ mappa; döntést csak a 'kronos' profilban befolyásol)
# =====================================================================================

KRONOS_DIR = STATE_DIR / "kronos_cache"                    # napi előrejelzés-gyorsítótár (adatnap + modell + beállítás)
KRONOS_MODEL_DIR = STATE_DIR / "kronos_modellek"           # a letöltött súlyok (Hugging Face gyorsítótár)
KRONOS_RETRY_SEC = 1800                                     # sikertelen betöltés után fél óráig nem próbálja újra
KRONOS_CUTOFF = dt.date(2024, 6, 30)                        # a Kronos előtanító adatainak vége (a cikk szerint)
# v6.2: előre rögzített döntési szabály (kutatas/KRONOS.md). A Kronos csak a 'kronos' profilban, csak szűrőként és csak
# akkor vehet részt a vételi döntésben, ha a kutatas/kronos_ertekeles.py értékelése átment: a b) (30 jelölt) vagy a c)
# (momentumra kontrollált) rang-IC >= 0,05 és a Newey-West t-érték >= 2, a tiszta időszakon (2025-08 után).
KRONOS_VERDICT_FILE = Path(__file__).resolve().parent / "kutatas" / "kronos_ertekeles.json"
KRONOS_FILTER_POOL = 30                                     # a szűrő a 12-1 momentum első 30 vehető jelöltjén dolgozik
KRONOS_FILTER_DROP = 0.30                                   # ... és az előrejelzés szerinti alsó 30% nem vehető
KRONOS_IC_MIN, KRONOS_T_MIN = 0.05, 2.0
KRONOS_INSTALL = ('pip install torch einops "huggingface_hub>=0.33" safetensors   (Windows, csak CPU: '
                  'pip install torch --index-url https://download.pytorch.org/whl/cpu, majd '
                  'pip install einops huggingface_hub safetensors)')
KRONOS_CONTAMINATION = (
    "A Kronos előtanító adatai kb. 2024 júniusáig tartanak, így a 2024-06-30 előtti időszakra számolt eredmény "
    "SZENNYEZETT (a modell láthatta ezeket az árfolyamokat); csak a 2024-07-01 utáni rész valódi, mintán kívüli teszt.")
_KRONOS: Dict[str, Any] = {"fc": None, "key": None, "err": "", "err_at": 0.0}
_KRONOS_LOCK = threading.Lock()
_KRONOS_JOB: List[Optional[threading.Thread]] = [None]   # a futó előrejelzés (daemon szál; időtúllépés után is fut)


def kronos_wanted(c: Optional["Config"] = None) -> bool:
    """Fut-e a Kronos: IBKR_KRONOS=1 esetén minden profilban (tájékoztatásul), a 'kronos' profilban mindig."""
    c = c or CFG
    return bool(c.kronos_enabled or c.use_kronos)


def _kronos_module():
    """A kronos/elorejelzes.py (a szerver mellől). A torch-ot NEM tölti be."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    from kronos import elorejelzes
    return elorejelzes


def kronos_forecaster():
    """A (lustán betöltött) Kronos-előrejelző. Kivételt dob, ha nem használható (hiányzó csomag, korábbi hiba)."""
    key = (CFG.kronos_model, CFG.kronos_device)
    with _KRONOS_LOCK:
        if _KRONOS["fc"] is not None and _KRONOS["key"] == key:
            return _KRONOS["fc"]
        if _KRONOS["err"] and _KRONOS["key"] == key and time.time() - _KRONOS["err_at"] < KRONOS_RETRY_SEC:
            raise RuntimeError(_KRONOS["err"])
    try:
        ke = _kronos_module()
    except Exception as e:
        raise RuntimeError(f"a kronos/ mappa nem tölthető be ({type(e).__name__}: {e})") from e
    miss = ke.missing_packages()
    if miss:
        _kronos_failed(key, f"hiányzó csomag: {', '.join(miss)}. Telepítés: {KRONOS_INSTALL}")
    fc = ke.Forecaster(CFG.kronos_model, CFG.kronos_device, cache_dir=str(KRONOS_MODEL_DIR))
    with _KRONOS_LOCK:
        _KRONOS.update(fc=fc, key=key, err="", err_at=0.0)
    return fc


def _kronos_failed(key, msg: str):
    with _KRONOS_LOCK:
        _KRONOS.update(fc=None, key=key, err=msg, err_at=time.time())
    log.warning("Kronos nem elérhető: %s", msg)
    raise RuntimeError(msg)


def kronos_status_text() -> str:
    """Rövid állapot a status / rutin számára (a modellt nem tölti be)."""
    if not kronos_wanted():
        return "Kronos: kikapcsolva (IBKR_KRONOS=1 vagy a 'kronos' profil kapcsolja be)"
    head = f"Kronos-{CFG.kronos_model} ({CFG.kronos_samples} minta, {CFG.kronos_horizon} nap, eszköz: {CFG.kronos_device})"
    try:
        miss = _kronos_module().missing_packages()
    except Exception as e:
        return f"{head}: NEM ELÉRHETŐ - a kronos/ mappa hiányzik vagy hibás ({type(e).__name__})"
    if miss:
        return f"{head}: NEM ELÉRHETŐ - hiányzó csomag: {', '.join(miss)}. Telepítés: {KRONOS_INSTALL}"
    with _KRONOS_LOCK:
        err, fc = _KRONOS["err"], _KRONOS["fc"]
    if err:
        return f"{head}: NEM ELÉRHETŐ - {err}"
    return f"{head}: " + ("betöltve" if fc is not None and getattr(fc, "_loaded", None) else "telepítve (első használatkor "
                                                                                            "tölti le / be a súlyokat)")


def _kronos_cache_file(asof: str, horizon: int, samples: int, sub: str = "") -> Path:
    d = KRONOS_DIR / sub if sub else KRONOS_DIR
    return d / f"{asof}_{CFG.kronos_model}_h{horizon}_s{samples}.json"


def _kronos_cache_get(path: Path, sym: str) -> Optional[dict]:
    try:
        with state_tx():
            d = _read_json(path, {})
    except Exception:
        return None
    v = d.get(sym) if isinstance(d, dict) else None
    return v if isinstance(v, dict) and "exp_ret" in v else None


def _kronos_cache_put(path: Path, sym: str, fc: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with state_tx():
            d = _read_json(path, {})
            d = d if isinstance(d, dict) else {}
            d[sym] = fc
            _write_json(path, d)
    except Exception:
        log.exception("Kronos-gyorsítótár írási hiba")


def _kronos_cache_prune(days: int = 14) -> None:
    try:
        lim = time.time() - days * 86400
        for f in KRONOS_DIR.glob("*.json"):
            if f.stat().st_mtime < lim:
                f.unlink(missing_ok=True)
    except Exception:
        pass


def kronos_forecasts(data: Dict[str, pd.DataFrame], syms: List[str], progress=lambda m: None,
                     horizon: Optional[int] = None, samples: Optional[int] = None, timeout: Optional[float] = None,
                     sub: str = "") -> Tuple[Dict[str, dict], str]:
    """{szimbólum: előrejelzés} és egy megjegyzés ('' = minden kész). Kivételt nem dob: ha a Kronos nem érhető el,
    üres eredményt és az okot adja vissza. A kész előrejelzések az adatnap szerinti gyorsítótárba kerülnek."""
    H = int(max(2, min(int(horizon or CFG.kronos_horizon), 120)))
    S = int(max(2, min(int(samples or CFG.kronos_samples), 200)))
    syms = [s for s in dict.fromkeys(syms) if s in data and data[s] is not None and len(data[s]) >= 60]
    out: Dict[str, dict] = {}
    todo: List[str] = []
    for s in syms:
        hit = _kronos_cache_get(_kronos_cache_file(str(data[s].index[-1].date()), H, S, sub), s)
        if hit:
            out[s] = hit
        else:
            todo.append(s)
    if not todo:
        return out, ""
    try:
        fc = kronos_forecaster()
    except Exception as e:
        return out, f"A Kronos nem elérhető: {e}"
    prev = _KRONOS_JOB[0]
    if prev is not None and prev.is_alive():         # pl. egy korábbi, időtúllépett feladat (vagy a modell letöltése)
        return out, ("A Kronos még egy korábbi feladaton dolgozik (pl. a modell első letöltésén) - most "
                     f"{len(todo)} papír előrejelzése kimarad; pár perc múlva újra próbálható")
    stop = threading.Event()
    failed: List[str] = []
    errs: Dict[str, str] = {}
    shared: Dict[str, dict] = {}

    def job():
        for k, s in enumerate(todo):
            if stop.is_set():
                return
            progress(f"Kronos-előrejelzés: {s} ({k + 1}/{len(todo)})")
            df = data[s]
            try:
                r = fc.forecast(df, s, H, S)
            except Exception as e:
                if type(e).__name__ == "KronosUnavailable":
                    failed.append(str(e))              # a modell nem tölthető be: a többit sem érdemes próbálni
                    return
                errs[s] = f"{type(e).__name__}: {e}"
                continue
            shared[s] = r
            _kronos_cache_put(_kronos_cache_file(str(df.index[-1].date()), H, S, sub), s, r)

    t0 = time.time()
    th = threading.Thread(target=job, name="kronos", daemon=True)
    _KRONOS_JOB[0] = th
    th.start()
    lim = float(timeout or CFG.kronos_timeout)
    note = ""
    th.join(timeout=lim)
    if th.is_alive():
        stop.set()
        note = (f"Kronos-időtúllépés ({lim:g} mp, IBKR_KRONOS_TIMEOUT): {len(out) + len(shared)}/{len(syms)} papírra "
                "készült előrejelzés")
    elif failed:
        try:
            _kronos_failed((CFG.kronos_model, CFG.kronos_device), failed[0])
        except RuntimeError:
            pass
        note = f"A Kronos nem elérhető: {failed[0]}"
    out.update(dict(shared))
    if errs and not note:
        note = "Kronos-hiba: " + "; ".join(f"{k}: {v}" for k, v in list(errs.items())[:3])
    if shared:
        log.info("Kronos: %d előrejelzés %.0f mp alatt (%.1f mp/papír)", len(shared), time.time() - t0,
                 (time.time() - t0) / max(1, len(shared)))
        _kronos_cache_prune()
    return out, note


def _zscores(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    ok = np.isfinite(x)
    z = np.zeros(len(x))
    if ok.sum() >= 2:
        mu, sd = x[ok].mean(), x[ok].std(ddof=0)
        if sd > 1e-9 * max(1.0, abs(mu)):           # (szinte) egyforma értékeknél a kerekítési zajt ne nagyítsa fel
            z[ok] = (x[ok] - mu) / sd
    return z


def kronos_verdict() -> dict:
    """Az előre rögzített Kronos-értékelés eredménye (kutatas/kronos_ertekeles.json, a kronos_ertekeles.py írja).
    A szűrő csak akkor élhet, ha a vizsgálat lefutott, átment (b vagy c: IC >= 0,05 és t >= 2), és ugyanarra a
    beállításra (modell, mintaszám, horizont) szól, amellyel a szerver számol. Minden más eset: nem engedi."""
    try:
        d = json.loads(KRONOS_VERDICT_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"passed": False, "reason": "az értékelés még nem futott le"}
    except Exception as e:
        return {"passed": False, "reason": f"az értékelés fájlja nem olvasható ({type(e).__name__})"}
    if not isinstance(d, dict):
        return {"passed": False, "reason": "az értékelés fájlja hibás"}
    if not d.get("passed"):
        return {**d, "passed": False, "reason": str(d.get("reason") or "az értékelés nem ment át")}
    ic = d.get("ic") or {}

    def ok(k):
        v = ic.get(k) or {}
        try:
            return float(v.get("mean")) >= KRONOS_IC_MIN and float(v.get("t")) >= KRONOS_T_MIN
        except (TypeError, ValueError):
            return False
    if not (ok("b") or ok("c")) or d.get("status") != "kesz":
        return {**d, "passed": False, "reason": "az értékelés fájlja szerint átment, de a számai nem teljesítik a "
                                                "szabályt - nem engedem"}
    want = (CFG.kronos_model, int(CFG.kronos_samples), int(CFG.kronos_horizon))
    got = (d.get("model"), int(d.get("samples") or 0), int(d.get("horizon") or 0))
    if got != want:
        return {**d, "passed": False, "reason": f"az értékelés más beállításra szól (modell, minta, horizont: {got}; "
                                                f"a szerver: {want})"}
    return d


def kronos_verdict_text() -> str:
    v = kronos_verdict()
    if v.get("passed"):
        return f"a Kronos-szűrő engedélyezett (értékelés: {v.get('reason', 'átment')})"
    return f"nem (az előre rögzített értékelés nem engedi: {v.get('reason')}; kutatas/KRONOS.md)"


def kronos_decision_on(c: Optional["Config"] = None) -> bool:
    """Részt vehet-e a Kronos a vételi döntésben: csak a 'kronos' profilban, és csak ha az értékelés átment."""
    c = c or CFG
    return bool(c.use_kronos and kronos_verdict().get("passed"))


def kronos_filter(cands: List[str], fcs: Dict[str, dict], drop: float = None) -> Tuple[set, List[Tuple[str, str]]]:
    """Az előre rögzített Kronos-szűrő. cands: a 12-1 momentum szerinti első 30 vehető jelölt (sorrendben). Az
    előrejelzéssel rendelkezők közül a várható hozam szerinti alsó 30% (felfelé kerekítve) nem vehető; egyenlőségnél a
    gyengébb momentumú esik ki. Ha a jelöltek felénél kevesebbre van előrejelzés, nem szűr (üres halmaz).
    Vissza: (kizárt szimbólumok, [(szimbólum, ok)])."""
    drop = KRONOS_FILTER_DROP if drop is None else float(drop)
    have = [(k, s, float(fcs[s]["exp_ret"])) for k, s in enumerate(cands) if s in fcs and fcs[s] is not None
            and np.isfinite(float(fcs[s].get("exp_ret", np.nan)))]
    if not cands or len(have) < max(3, len(cands) / 2):
        return set(), []
    n = int(math.ceil(drop * len(have) - 1e-9))
    worst = sorted(have, key=lambda x: (x[2], -x[0]))[:n]
    excl = {s for _, s, _ in worst}
    return excl, [(s, f"Kronos-szűrő: az előrejelzés szerinti alsó {drop * 100:.0f}%-ban (várható {er * 100:+.1f}%)")
                  for _, s, er in sorted(worst, key=lambda x: x[0])]


def kronos_brief(f: Optional[dict]) -> str:
    if not f:
        return "Kronos: n/a"
    return (f"Kronos: várható {float(f['exp_ret']) * 100:+.1f}% ({int(f.get('horizon', 21))} nap), emelkedés "
            f"{float(f['prob_up']) * 100:.0f}%, vol {float(f['exp_vol']) * 100:.0f}%")


# =====================================================================================
# 13/a. MEGLÉVŐ OPCIÓS POZÍCIÓK ZÁRÁSA  (v6.0 óta opciót nem nyit; a zárás és a lejárati figyelmeztetés maradt)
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


def _entry_pool(c: "Config", day: Optional[dt.date] = None) -> int:
    """Hányadik helyig vehet a stratégia (v6.0): a tartási határon belülről - a havi forduló napjain top-N, egyébként
    top-2N. Így nem vesz olyat, amit másnap a zárási szabály már eladna (v5.3-ig a top-3N-ből vett)."""
    return exit_rank_limit(c, day)[0]


def _ranked_at(i: int, score: pd.DataFrame, ok_mask: pd.DataFrame) -> List[str]:
    """Rangsor az i. nap záróárán, CSAK az addig ismert adatokból: likvid, pozitív 12 havi hozamú papírok nyers 12-1
    momentum szerint csökkenő sorrendben."""
    if i < 0:
        return []
    row = score.iloc[i]
    ok = ok_mask.iloc[i].values.astype(bool) & row.notna().values
    return list(row[ok].sort_values(ascending=False, kind="stable").index)


def _live_period(data: Dict[str, pd.DataFrame], sectors: Dict[str, str], closes: pd.DataFrame, opens: pd.DataFrame,
                 lows: pd.DataFrame, i: int, a: int, b: int, ranked: List[str], eq: float,
                 cfg: Optional[Config] = None, carry: Optional[Dict[str, float]] = None, new_scale: float = 1.0,
                 exclude: Optional[set] = None) -> dict:
    """Egy periódus a szerver szabályaival (az adott profil szerint): vételi kör a tartási határon belül, szektor- és
    korrelációs limit, méretezés a profil limitjeiből, százalékos vészstop a napi open/low alapján, csúszás + valós
    (minimum)jutalék. new_scale az új pozíciók méretaránya (0.5 = fél méret, védekező rezsimben), carry az előző
    periódusból megtartott papíroké (azok nem változnak)."""
    cf = cfg or CFG
    carry = carry or {}
    idx = closes.index
    slip = cf.slippage_bps_side / 1e4
    positions: List[dict] = []
    skipped: List[Tuple[str, str]] = []
    exposure = cf.core_frac * eq if cf.core_frac > 0 else 0.0     # az ETF-mag a kitettségi keret része
    max_pos = cf.max_positions - (1 if cf.core_frac > 0 else 0)   # az ETF-mag is pozíciónak számít
    if ranked:
        # ugyanaz a sorrend, mint a napi rutinban (a belépés napján érvényes vételi körből), a szektor- és korrelációs
        # limitet és a méretezést is figyelembe véve (ami 0 db-ot adna, azt átugorja)
        for s in ranked[: _entry_pool(cf, idx[a].date())]:
            if len(positions) >= max_pos:
                break
            if exclude and s in exclude:                       # Kronos-szűrő (csak ha az értékelés engedi)
                skipped.append((s, "Kronos-szűrő"))
                continue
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
            scale = float(carry.get(s, new_scale))
            cfs = cf if scale >= 1.0 else half_cfg(cf)
            stop = default_stop(entry, cf)
            sz = size_position(eq, entry, stop, exposure, eq - exposure, cfg=cfs)
            if sz["shares"] <= 0:
                skipped.append((s, unaffordable_text(entry, sz["target_usd"], scale < 1.0) if sz.get("unaffordable")
                                else f"0 db ({sz['binding']})"))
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


def window_backtest(data: Dict[str, pd.DataFrame], sectors: Dict[str, str], months: int = 1,
                    equity_usd: float = 100_000.0, lag: Optional[int] = None, context: bool = True,
                    cfg: Optional[Config] = None, kronos_fn=None, start: Optional[dt.date] = None) -> dict:
    """Az elmúlt N hónap (N × 21 kereskedési nap) visszamérése a legutolsó lezárt napig, két változatban:
      1) 'jel': top-N egyenlő súllyal, 100%-ban befektetve, havi újrasúlyozással;
      2) 'szerver': a szerver szabályaival (félméret védekező rezsimben, vételi kör a tartási határon belül, szektor-
         és korrelációs limit, méretezés, vészstop, költségek) a megadott számlamérettel.
    A jel az i. nap záróárán születik, a belépés az (i+lag). nap záróárán, a kilépés a következő újrasúlyozáskor
    (az utolsó periódusban a legutolsó lezárt napon). Minden döntés csak az adott napig ismert adatot használja.
    kronos_fn(nap, szimbólumok) -> {szimbólum: előrejelzés}: a 'kronos' profilhoz (csak az adott napig ismert adatból).
    start: ha meg van adva, az első belépés ezen a napon (vagy az utána következő kereskedési napon) van, és a havi
    periódusok innen indulnak a legutolsó lezárt napig (a paper bot heti jelentéséhez: ugyanaz az időszak)."""
    cf = cfg or CFG
    lag = cf.exec_lag_days if lag is None else int(lag)
    months = int(max(1, min(int(months), 46)))
    reb = cf.rebalance_days
    syms = [s for s in data if s in sectors and s != BENCH]
    if len(syms) < 12:
        return {"ok": False, "reason": f"kevés szimbólum ({len(syms)} < 12)"}
    if BENCH not in data:
        return {"ok": False, "reason": "nincs SPY-adat a piaci rezsimhez"}
    closes = pd.DataFrame({s: data[s]["close"] for s in syms}).sort_index().ffill(limit=3)
    idx = closes.index
    opens = pd.DataFrame({s: data[s]["open"] for s in syms}).reindex(idx)
    lows = pd.DataFrame({s: data[s]["low"] for s in syms}).reindex(idx)
    vols = pd.DataFrame({s: data[s]["volume"] for s in syms}).reindex(idx)
    T = len(idx) - 1
    first_sig = T - lag - reb * months
    if start is not None:
        a0 = int(idx.searchsorted(pd.Timestamp(start)))
        if a0 >= T:
            return {"ok": False, "reason": f"a kezdőnap ({start}) után még nincs lezárt kereskedési nap"}
        first_sig = a0 - lag
        months = max(1, int(math.ceil((T - a0) / reb)))
    if first_sig < 253:
        return {"ok": False, "reason": f"kevés történeti adat ({len(idx)} nap) egy {months} hónapos ablakhoz"}
    score = (closes.shift(21) / closes.shift(252) - 1).replace([np.inf, -np.inf], np.nan)
    ok_mask = (closes >= cf.min_price) & ((closes * vols).rolling(20).mean() >= cf.min_dollar_vol)
    ok_mask = ok_mask & ((closes / closes.shift(252) - 1) > 0)
    spy = data[BENCH]["close"].reindex(idx).ffill()
    regime = (spy > spy.rolling(200).mean()).values.astype(bool)
    off = np.zeros(len(idx), dtype=bool)            # v6.2: a piaci szabály 2. lépcsője (KINT) a teljes SPY-előzményből
    if cf.market_exit:
        sfull = data[BENCH]["close"].astype(float)
        o_full, _ = market_exit_states(sfull.values, cf.market_exit_below, cf.market_reentry_above)
        off = pd.Series(o_full, index=sfull.index).reindex(idx).ffill().fillna(False).values.astype(bool)
    rets = closes.pct_change()
    cost = cf.cost_bps_side / 1e4
    top = cf.top_n
    prev = _ranked_at(first_sig - reb, score, ok_mask)[:top] if first_sig - reb >= 253 else []
    sig_days: List[float] = []
    periods: List[dict] = []
    carry: Dict[str, float] = {}           # félméret-mód: a megtartott papírok méretaránya (mint élesben)
    eq = float(equity_usd)
    for k in range(months):
        i = first_sig + reb * k
        a, b = i + lag, min(i + lag + reb, T)
        ranked = _ranked_at(i, score, ok_mask)
        kinfo, excl = None, None
        if cf.use_kronos and kronos_fn is not None and kronos_decision_on(cf):   # Kronos-szűrő (értékelés: átment)
            head = ranked[:KRONOS_FILTER_POOL]
            fcs = kronos_fn(idx[i], head)
            excl, ksk = kronos_filter(head, fcs)
            kinfo = {"forecasts": len(fcs), "skipped": ksk,
                     "exp": {x: float(fcs[x]["exp_ret"]) for x in head if x in fcs}}
        picks = [x for x in ranked if not excl or x not in excl][:top]
        # 1) jel: egyenlő súly, napi újrasúlyozással
        turn = len(set(picks) ^ set(prev)) / top
        d = (rets.iloc[a + 1:b + 1][picks].fillna(0.0).sum(axis=1).values / top) if picks else np.zeros(b - a)
        if len(d):
            d[0] -= turn * cost
        sig_days.extend(d.tolist())
        prev = picks
        # 2) szerver: mint élesben - védekező rezsimben csak az ÚJ pozíció fél méretű, a megtartott papír a korábbi
        # méretén marad; jó rezsimben minden pozíció teljes méretű (élesben a napi rutin ilyenkor javasolja a feltöltést)
        mx_day = None
        if off[i]:                                   # KINT a jel napján: nincs pozíció a periódusban (készpénz)
            ranked_live, b_live = [], b
        else:                                        # ha közben KINT lesz: zárás a jel utáni nap záróárán
            ranked_live, b_live = ranked, b
            hit = next((t for t in range(a, b) if off[t]), None)
            if hit is not None:
                b_live, mx_day = hit + 1, str(idx[hit].date())
        live = _live_period(data, sectors, closes, opens, lows, i, a, b_live, ranked_live, eq, cfg=cf,
                            carry=None if regime[i] else carry, new_scale=1.0 if regime[i] else 0.5, exclude=excl)
        carry = {q["symbol"]: q["scale"] for q in live["positions"] if not q["stopped"]} if b_live == b and not off[i] \
            else {}
        if cf.core_frac > 0:                           # ETF-mag (a SPY-jal közelítve), egyszeri vétel, költség nélkül
            core_r = float(spy.iloc[b] / spy.iloc[a] - 1)
            live["ret"] += cf.core_frac * core_r
            live["core_ret"] = core_r
        eq *= 1 + live["ret"]
        periods.append({"signal_date": str(idx[i].date()), "entry_date": str(idx[a].date()), "exit_date": str(idx[b].date()),
                        "regime_ok": bool(regime[i]), "picks": picks,
                        "pick_rets": {s: float(closes[s].iloc[b] / closes[s].iloc[a] - 1) for s in picks},
                        "sig_ret": float(np.prod(1 + d) - 1), "live": live, "market_out": bool(off[i]),
                        "market_exit_day": mx_day, **({"kronos": kinfo} if kinfo else {})})
    a0 = first_sig + lag
    path = np.cumprod(1 + np.asarray(sig_days)) if sig_days else np.ones(1)
    out = {"ok": True, "months": months, "lag": lag, "equity": float(equity_usd), "days": T - a0,
           "profile": cf.risk_profile, "top_n": top, "fees": float(sum(p["live"]["fees"] for p in periods)),
           "settings": strategy_text(cf), "core_frac": cf.core_frac, "market_exit": bool(cf.market_exit),
           "signal_date": str(idx[first_sig].date()), "start": str(idx[a0].date()), "end": str(idx[T].date()),
           "sig_total": float(path[-1] - 1), "sig_maxdd": float((path / np.maximum.accumulate(path) - 1).min()),
           "live_total": eq / float(equity_usd) - 1, "live_pnl": eq - float(equity_usd),
           "spy": float(spy.iloc[T] / spy.iloc[a0] - 1),
           "ew": float(np.nanmean(closes.iloc[T].values / closes.iloc[a0].values - 1)),
           "periods": periods, "context": []}
    if context:
        for m in (3, 6, 12):
            if m > months:
                r = window_backtest(data, sectors, months=m, equity_usd=equity_usd, lag=lag, context=False, cfg=cf,
                                    kronos_fn=kronos_fn)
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
                f"rezsim {'long engedett' if p['regime_ok'] else 'VÉDEKEZŐ, az új pozíciók fél méretűek'}"
                + (" | piaci szabály: KINT - nincs pozíció" if p.get("market_out") else "")
                + (f" | piaci kiszállás: jel {p['market_exit_day']}, zárás a következő záróáron"
                   if p.get("market_exit_day") else ""))
        L.append(head)
        if p["picks"]:
            L.append("  jel: " + ", ".join(f"{s} {p['pick_rets'][s] * 100:+.1f}%" for s in p["picks"])
                     + f" -> {p['sig_ret'] * 100:+.2f}%")
        if lv["positions"]:
            L.append(f"  szerver ({lv['exposure'] * 100:.0f}% befektetve): " + ", ".join(
                f"{q['symbol']} {q['shares']} db ({q['weight'] * 100:.1f}%{', fél méret' if q.get('scale', 1.0) < 1.0 else ''}) "
                f"{q['ret'] * 100:+.1f}%"
                + (f" STOP {q['exit_day']}" if q["stopped"] else "") for q in lv["positions"])
                + f" -> {lv['ret'] * 100:+.2f}% a számlára")
        else:
            L.append("  szerver: nem vásárolt volna (a limitek / a méretezés miatt)")
        if lv["skipped"]:
            L.append("  kimaradt: " + ", ".join(f"{s} ({w})" for s, w in lv["skipped"][:6]))
    kp = [p for p in r["periods"] if p.get("kronos") is not None]
    if kp:
        L.append("Kronos: " + KRONOS_CONTAMINATION)
        for lab, sel in (("szennyezett (2024-06-30-ig)", [p for p in kp if p["entry_date"] <= str(KRONOS_CUTOFF)]),
                         ("tiszta (2024-07-01-től)", [p for p in kp if p["entry_date"] > str(KRONOS_CUTOFF)])):
            if sel:
                tot = float(np.prod([1 + p["live"]["ret"] for p in sel]) - 1)
                L.append(f"- {lab}: {len(sel)} hónap, a szerver szabályaival {tot * 100:+.2f}%")
            else:
                L.append(f"- {lab}: ebben az ablakban nincs ilyen hónap")
        sk = sum(len(p["kronos"]["skipped"]) for p in kp)
        L.append(f"- a Kronos-szűrő {sk} jelöltet zárt ki (a {KRONOS_FILTER_POOL} jelölt alsó "
                 f"{KRONOS_FILTER_DROP * 100:.0f}%-a); előrejelzés: {sum(p['kronos']['forecasts'] for p in kp)} db")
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
          "- Vételi kör: csak a tartási határon belülről (a havi forduló napjain top-N, egyébként top-2N), mint a napi rutin.",
          (f"- Piaci szabály (2. lépcső): ha a SPY {CFG.market_exit_below:.2f} x SMA200 alá zár, a pozíciók a következő "
           "záróáron zárulnak, és "
           f"KINT alatt nincs vétel ({sum(1 for p in r['periods'] if p.get('market_out'))} hónap volt KINT, "
           f"{sum(1 for p in r['periods'] if p.get('market_exit_day'))} hónapban hónap közben szállt ki). Egyszerűsítés: "
           "a visszatérés a következő havi fordulón történik (élesben a BENT jelzés utáni napi rutin már vesz)."
           if r.get("market_exit") else "- Piaci szabály (2. lépcső): kikapcsolva."),
          "- Nincs benne: gyorsjelentés-tiltás, napi/heti veszteséglimit, napi max. új pozíció (a vételek több napra "
          "oszolhatnak), valamint a tényleges kitöltési árak eltérése."]
    if r.get("core_frac"):
        L.append(f"- Az ETF-mag ({r['core_frac'] * 100:.0f}%) hozamát a SPY közelíti; egy UCITS S&P 500 ETF ettől kissé eltérhet.")
    return "\n".join(L)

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


def execute_buy(ib, ibm, tok: str, rec: dict, parent_fn=None, result: Optional[dict] = None) -> str:
    """Kapu (élő adatokkal) -> limit vétel (szülő, DAY) + védő stop (gyerek, GTC), státusz-ellenőrzéssel.
    parent_fn(qty, limit, ref, account) -> megbízás: más szülő-típus (a paper bot LOC-ot küld); result: a hívó
    számára kitöltött állapot (status, order_type, rejected, blocked, duplicate, msg)."""
    res = result if result is not None else {}
    p = rec["params"]
    sym, qty, lim, stop = p["symbol"], int(p["qty"]), _px(p["limit"]), _px(p["stop"])
    ref = rec["ref"]
    ctx = build_context(ib, ibm, sym)
    if _ref_seen(ib, ctx["orders"], ref):
        res["duplicate"] = True
        return f"A(z) {ref} megbízás már be van küldve - nem küldöm újra. Részletek: order_status('{tok}')."
    reasons, warns = risk_check_buy({"symbol": sym, "qty": qty, "limit": lim, "stop": stop}, ctx, rec.get("checks"))
    if reasons:
        journal("BLOCKED", token=tok, order=p, reasons=reasons)
        res.update(blocked=True, msg="; ".join(reasons))
        return "ELUTASÍTVA a kockázati kapun (megerősítéskor, élő adatokkal):\n" + "\n".join(f"- {x}" for x in reasons)
    ex = exposure_info(ctx)
    is_new = sym not in ex["held_syms"] and sym not in ex["pending_syms"]
    acc = ctx["acct"].get("account") or ""
    c = ctx["contract"]
    parent = parent_fn(qty, lim, ref, acc) if parent_fn else \
        ibm.LimitOrder("BUY", qty, lim, tif="DAY", outsideRth=CFG.outside_rth, orderRef=ref, account=acc)
    res["order_type"] = getattr(parent, "orderType", "LMT")
    parent.orderId = ib.client.getReqId()
    parent.transmit = False
    child = ibm.StopOrder("SELL", qty, stop, tif="GTC", parentId=parent.orderId, orderRef=ref, account=acc)
    child.orderId = ib.client.getReqId()
    child.transmit = True
    token_update(tok, submitted=True)
    tp = ib.placeOrder(c, parent)
    tc = ib.placeOrder(c, child)
    sp, sc = _await(ib, [tp, tc])
    journal("PLACED", token=tok, order=p, status=[sp, sc], quote=ctx.get("quote"), mode=mode_label(),
            order_type=res["order_type"])
    res["status"] = sp
    if sp in BAD_STATES:
        res.update(rejected=True, msg=_trade_msgs(tp) or sp)
        if sc not in BAD_STATES and tc.orderStatus.status not in CANCELLED_STATES:
            try:                                     # az IB a gyereket is törli; biztonságból mi is
                ib.cancelOrder(child)
            except Exception:
                log.exception("a védő stop (gyerek) törlése")
        return f"Az IB ELUTASÍTOTTA a vételt ({sp}): {_trade_msgs(tp) or 'nincs részlet'}. Nem nyílt pozíció."
    if p.get("half"):
        half_positions_update(add=sym)               # jó rezsimben a napi rutin feltöltést javasol rá
    elif p.get("topup"):
        half_positions_update(remove=sym)
    head = (f"BEKÜLDVE ({mode_label()}): BUY {qty} {sym} @ {lim:.2f} "
            + ("limit (DAY)" if res["order_type"] == "LMT" else f"{res['order_type']} (a záróáron)") + f" | státusz: {sp}")
    if sc in BAD_STATES:
        filled = _fnum(tp.orderStatus.filled, 0.0) or 0.0
        if filled <= 0:
            ib.cancelOrder(parent)
            _await_cancel(ib, [tp])
            journal("PROTECT_FAIL_CANCEL", token=tok, msg=_trade_msgs(tc))
            res.update(aborted=True, msg=f"a védő stopot az IB elutasította ({_trade_msgs(tc) or sc}); a vétel visszavonva")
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


def execute_close(ib, ibm, tok: str, rec: dict, order_fn=None, until_filled: bool = True,
                  result: Optional[dict] = None) -> str:
    """Zárás: előbb a védő stop(ok) törlése / átméretezése (ne nyílhasson short), aztán piacképes SELL limit.
    order_fn(plan, account) -> megbízás: más záró típus (a paper bot LOC-ot küld; ilyenkor until_filled=False, mert a
    záróáron teljesül); result: a hívó számára kitöltött állapot (status, filled, qty, limit, order_type, rejected)."""
    res = result if result is not None else {}
    p = rec["params"]
    sym, ref = p["symbol"], rec["ref"]
    ctx = build_context(ib, ibm, sym, need_pnl=False)
    if _ref_seen(ib, ctx["orders"], ref):
        res["duplicate"] = True
        return f"A(z) {ref} záró megbízás már be van küldve - nem küldöm újra. Részletek: order_status('{tok}')."
    plan = plan_close(sym, int(p.get("qty") or 0), ctx)
    if plan["reasons"]:
        journal("CLOSE_BLOCKED", token=tok, reasons=plan["reasons"])
        res.update(blocked=True, msg="; ".join(plan["reasons"]))
        return "A zárás most nem indítható:\n" + "\n".join(f"- {x}" for x in plan["reasons"])
    c = ctx["contract"]
    acc = ctx["acct"].get("account") or ""
    stop_px = max([o["aux"] or 0.0 for o in plan["stops"]] or [0.0])
    res["stop_px"] = stop_px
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
            res.update(aborted=True, msg="a védő stop közben teljesült, záró megbízás nem ment ki")
            return ("A védő stop közben teljesült (" + ", ".join(f"#{o['orderId']}" for o in hit) + "), a pozíció "
                    "(részben) már zárult - záró megbízást NEM küldtem (különben short nyílhatna). Nézd meg: status.")
        bad = [o for k, o, _, t in changed if k == "cancel" and t.orderStatus.status not in CANCELLED_STATES]
        if bad:
            journal("CLOSE_ABORT_STOP", token=tok, orders=[o["orderId"] for o in bad])
            res.update(aborted=True, msg="a védő stop törlését az IB nem igazolta vissza, záró megbízás nem ment ki")
            return ("A védő stop törlését az IB nem igazolta vissza (" + ", ".join(f"#{o['orderId']}" for o in bad)
                    + "), ezért a záró megbízást NEM küldtem be (különben short nyílhatna). Ellenőrizd TWS-ben.")
    token_update(tok, submitted=True)
    order = order_fn(plan, acc) if order_fn else \
        ibm.LimitOrder("SELL", int(plan["qty"]), plan["limit"], tif="DAY", outsideRth=CFG.outside_rth, orderRef=ref,
                       account=acc)
    res.update(order_type=getattr(order, "orderType", "LMT"), qty=int(plan["qty"]),
               limit=_fnum(getattr(order, "lmtPrice", None), plan["limit"]))
    t = ib.placeOrder(c, order)
    st = _await(ib, [t], timeout=10.0, until_filled=until_filled)[0]
    filled = _fnum(t.orderStatus.filled, 0.0) or 0.0
    res.update(status=st, filled=filled, rejected=bool(st in BAD_STATES and filled <= 0),
               msg=_trade_msgs(t) if st in BAD_STATES else "")
    journal("CLOSE", token=tok, symbol=sym, qty=plan["qty"], limit=plan["limit"], status=st, filled=filled,
            stop_actions=[(k, o["orderId"], n) for k, o, n, _ in changed], mode=mode_label())
    lines = [f"ZÁRÁS ({mode_label()}): SELL {plan['qty']} {sym} @ {res['limit']:.2f} "
             + (f"limit (ár {plan['ref']:.2f} - {CFG.close_slippage_pct * 100:.1f}%)" if res["order_type"] == "LMT"
                else f"{res['order_type']} (a záróáron)") + f" | státusz: {st}, teljesült: {filled:g} db"]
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
    if filled < plan["qty"] and res["order_type"] == "LMT":
        lines.append("A záró megbízás még nem teljesült teljesen; DAY limitként tovább dolgozik. Amíg nem teljesül, "
                     "erre a részre nincs stop. Ellenőrizd pár perc múlva: status.")
    elif filled < plan["qty"]:
        lines.append("A záró megbízás a záróáron teljesül; ha a záróár a limit alatt van, nem teljesül, és erre a "
                     "részre addig nincs stop (a bot másnap pótolja).")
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
                    proposals: List[dict]) -> List[dict]:
    """Félméret-mód: ha a piaci rezsim ismét jó, a fél méretben vett (és a stratégia szerint továbbra is tartandó)
    pozíciókra feltöltést javasol teljes méretre. A lezárt / nem teljesült félméretes vételeket törli a listából."""
    hp = half_positions()
    ex = exposure_info(ctx)
    live = set(ex["held_syms"]) | set(ex["pending_syms"])
    if any(s not in live for s in hp):
        half_positions_update(keep=live)
        hp = {s: v for s, v in hp.items() if s in live}
    st = ctx.get("state") or {}
    if (not hp or not reg.get("known") or not reg.get("ok") or ctx.get("kill")
            or int(st.get("trades", 0)) >= CFG.max_trades_per_day or market_exit_blocks(ctx.get("market"))):
        return []
    acct = ctx.get("acct") or {}
    eqv = acct.get("equity_usd") or 0.0
    if eqv <= 0:
        return []
    used = sum(float(p.get("value_hint") or 0.0) for p in proposals)
    expo = ex["held_usd"] + ex["pending_usd"] + used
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
        stop = default_stop(px)
        tgt = size_position(eqv, px, stop, expo - held * px, None)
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
                    "price": px, "stop": stop, "stop_dist": px - stop, "qty_hint": add, "value_hint": add * px,
                    "risk_hint": add * (px - stop), "binding": f"feltöltés {held} -> {held + add} db",
                    "z": 0.0, "mom": 0.0, "corr": [None, None], "adv_usd": None, "earnings": None, "news": [],
                    "size_scale": 1.0, "held_qty": held})
    return out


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


def daily_plan(progress=lambda m: None) -> dict:
    """A napi rutin döntési része (a fájlok, a napló és a PDF nélkül): adat, rezsim, rangsor, számla, zárási és vételi
    javaslatok. A run_daily_routine és a paper bot (bot/ibkr_bot.py) is ezt használja."""
    uni = universe()
    syms = [BENCH] + [s for s in uni if s != BENCH]          # a SPY kell a rezsimhez: elsőként töltjük le
    progress("árfolyamok letöltése")
    data, src = load_prices(syms, use_ib=True, progress=progress)
    missing = [s for s in syms if s not in data]
    cnt: Dict[str, int] = {}
    for v in src.values():
        cnt[v] = cnt.get(v, 0) + 1
    progress("rezsim és rangsor")
    reg = market_regime(data)
    rank = rank_universe({s: d for s, d in data.items() if s in uni}, uni)
    progress("számla és pozíciók")
    ctx, ctx_err = None, None
    try:
        ctx = ib_job(lambda ib, ibm: build_context(ib, ibm), wait=120)
    except Exception as e:
        ctx_err = _err(e)
    blockers: List[str] = []
    half_now = not reg.get("ok")                    # SPY < SMA200 (vagy ismeretlen): az új pozíciók fél méretűek
    mkt = market_exit_state(data)                   # v6.2: a piaci szabály 2. lépcsője (a rutin saját SPY-adatából)
    if ctx is not None:
        ctx["market"] = mkt
    if ctx is None:
        blockers.append(f"a számla nem érhető el: {ctx_err}")
    elif ctx["kill"]:
        blockers.append("KILL SWITCH aktív")
    mb = market_exit_blocks(mkt)
    if mb:
        blockers.append(mb)
    proposals: List[dict] = []
    skipped: List[Tuple[str, str]] = []
    issues: List[str] = []
    exits: List[Tuple[str, str]] = []
    if ctx is not None:
        issues, _ = protection_report(ctx)
        exits = exit_suggestions(ctx, rank, reg, uni)
    pool = _entry_pool(CFG)                         # v6.0: csak a tartási határon belülről vesz
    # v6.1: Kronos-előrejelzés a vételi kör jelöltjeire és a tartott papírokra (tájékoztató). v6.2: döntésben csak a
    # 'kronos' profilban és csak az előre rögzített szűrőként vesz részt, ha az értékelés átment (kronos_decision_on)
    kr_fc: Dict[str, dict] = {}
    kr_note = ""
    kr_used = False
    kr_excl: set = set()
    if kronos_wanted():
        held_syms = sorted({p["symbol"] for p in ctx["positions"].values() if p.get("sec", "STK") == "STK"
                            and p["qty"] > 0}) if ctx is not None else []
        head = list(eligible_rank(rank)["symbol"].head(KRONOS_FILTER_POOL if kronos_decision_on() else pool))
        kr_syms = head + held_syms
        progress(f"Kronos-előrejelzés ({len(kr_syms)} papír)")
        kr_fc, kr_note = kronos_forecasts(data, kr_syms, progress)
        if kronos_decision_on():
            kr_excl, ksk = kronos_filter(head, kr_fc)
            kr_used = bool(ksk)
            inpool = set(head[:pool])
            skipped += [(x, w) for x, w in ksk if x in inpool]
    progress("jelöltek és méretezés")
    if ctx is not None and not blockers:
        ex = exposure_info(ctx)
        st = ctx["state"]
        acct = ctx["acct"]
        names = set(ex["held_syms"]) | set(ex["pending_syms"])
        slots = min(CFG.max_positions - len(names), CFG.max_new_per_day - len(st.get("new_syms") or []),
                    CFG.max_trades_per_day - int(st.get("trades", 0)))
        if CFG.core_frac > 0:                       # mag-profil: legfeljebb top_n momentum-papír az ETF-mag mellett
            slots = min(slots, CFG.top_n - len(names - core_symbol_set()))
        if slots <= 0:
            blockers.append("nincs szabad hely (pozíciószám / napi új pozíció / napi tradeszám limit)")
        exposure = ex["held_usd"] + ex["pending_usd"]
        avail = acct.get("avail_usd")
        avail = (avail - ex["pending_usd"]) if avail is not None else None
        chosen: List[str] = []
        cand = eligible_rank(rank)
        rows = [row for _, row in cand.head(pool).iterrows() if row["symbol"] not in kr_excl]
        for row in rows:
            if len(chosen) >= max(slots, 0):
                break
            s = row["symbol"]
            if s in names:
                continue
            sec = sector_of(s)
            if sum(1 for x in names | set(chosen) if sector_of(x) == sec) >= CFG.max_per_sector:
                skipped.append((s, f"szektorlimit ({sec})"))
                continue
            corr, other = max_correlation(s, list(names) + chosen, data)
            if corr is not None and corr >= CFG.corr_max:
                skipped.append((s, f"korreláció {corr:.2f} ({other})"))
                continue
            e = next_earnings(s)
            if e and 0 <= (e - ny_today()).days <= CFG.earnings_block_days:
                skipped.append((s, f"gyorsjelentés {e}"))
                continue
            df = data[s]
            px = float(df["close"].iloc[-1])
            stop = default_stop(px)
            scfg = half_cfg() if half_now else None
            sz = size_position(acct.get("equity_usd"), px, stop, exposure, avail, cfg=scfg)
            if sz["shares"] <= 0:
                skipped.append((s, unaffordable_text(px, sz["target_usd"], half_now) if sz.get("unaffordable")
                                else f"a méretezés 0 db-ot ad ({sz['binding']})"))
                continue
            exposure += sz["value"]
            avail = (avail - sz["value"]) if avail is not None else None
            chosen.append(s)
            proposals.append({
                "no": len(proposals) + 1, "symbol": s, "sector": sec, "price": px, "stop": stop,
                "stop_dist": px - stop, "qty_hint": sz["shares"], "value_hint": sz["value"], "risk_hint": sz["risk_usd"],
                "binding": sz["binding"], "z": float(row["z"]), "mom": float(row["mom"]),
                "corr": [corr, other], "adv_usd": float(row["dollar_vol"]), "earnings": e.isoformat() if e else None,
                "news": news_items(s, 2), "size_scale": 0.5 if half_now else 1.0})
            if s in kr_fc:                          # tájékoztató (döntés: csak a Kronos-szűrő, ha engedélyezett)
                proposals[-1]["kronos"] = {k: kr_fc[s][k] for k in ("exp_ret", "prob_up", "exp_vol", "horizon")}
    if ctx is not None:
        try:
            proposals += topup_proposals(ctx, data, reg, exits, proposals)
        except Exception:
            log.exception("feltöltési javaslat")
    return {"uni": uni, "syms": syms, "data": data, "src": src, "missing": missing, "cnt": cnt, "reg": reg,
            "rank": rank, "ctx": ctx, "ctx_err": ctx_err, "blockers": blockers, "proposals": proposals,
            "skipped": skipped, "issues": issues, "exits": exits, "pool": pool, "kr_fc": kr_fc, "kr_note": kr_note,
            "kr_used": kr_used, "half_now": half_now, "market": mkt}


def run_daily_routine(progress=lambda m: None) -> str:
    P = daily_plan(progress)
    syms, data, missing, cnt, reg, rank, ctx = (P[k] for k in ("syms", "data", "missing", "cnt", "reg", "rank", "ctx"))
    blockers, proposals, skipped, issues, exits, pool = (P[k] for k in ("blockers", "proposals", "skipped", "issues",
                                                                         "exits", "pool"))
    kr_fc, kr_note, kr_used = P["kr_fc"], P["kr_note"], P["kr_used"]
    mkt = P["market"]
    cancelled: List[str] = []
    if mkt.get("out") and ctx is not None and any(o["action"] == "BUY" for o in ctx["orders"]):
        try:                                        # v6.2: KINT alatt a szerver függő vételi megbízásai törlődnek
            done, foreign = ib_job(cancel_buy_orders)             # (a naplóba CANCEL_BUYS-ként kerül)
            cancelled = done + [f"{x} (NEM törölhető innen, töröld TWS-ben)" for x in foreign]
        except Exception as e:
            cancelled = [f"a függő vételek törlése nem sikerült: {_err(e)}"]
    payload = {"created": time.time(), "asof": _asof_key(), "items": proposals, "blockers": blockers}
    with state_tx():
        _write_json(PROPOSALS_FILE, payload)
    journal("ROUTINE", proposals=[p["symbol"] for p in proposals], blockers=blockers, exits=exits)
    progress("PDF jelentés")
    pdf = None
    try:
        pdf = _routine_pdf(reg, rank, proposals, skipped, blockers, ctx, issues, cnt, missing, exits, kr_fc, kr_note,
                           mkt)
    except Exception:
        log.exception("PDF hiba")
    # ---- összefoglaló szöveg
    L = [f"NAPI RUTIN - {ny_today()} ({mode_label()}, v{VERSION}, profil: {CFG.risk_profile})",
         f"Univerzum: {universe_source()}",
         f"Adat: {len(data)}/{len(syms)} szimbólum (" + ", ".join(f"{k}: {v}" for k, v in cnt.items()) + ")"
         + (f" | hiányzik: {', '.join(missing[:8])}" if missing else ""),
         "Piaci rezsim: " + reg["text"],
         mkt["text"] + (f" | FIGYELEM: {mkt['warn']}" if mkt.get("warn") and mkt.get("known") else ""),
         f"Stratégia: {strategy_text()}"]
    if cancelled:
        L.append("Piaci kiszállás - függő vételi megbízások: " + "; ".join(cancelled))
    if _PROFILE_NOTE[0]:
        L.append(f"FIGYELEM: {_PROFILE_NOTE[0]}")
    if kronos_wanted():
        L.append(kronos_routine_line(kr_fc, kr_note, kr_used))
    if CFG.rotation_days > 0:
        lim, strict = exit_rank_limit()
        L.append("Havi forduló: " + (f"MA ÉRVÉNYES - a rangsor első {lim} helyéről kieső papírokra is zárást javaslok, "
                                      f"és csak a top-{pool}-ből veszek"
                                      if strict else f"a hónap első {CFG.rotation_days} napján; ma a top-{lim} puffer "
                                                     f"számít (vétel is csak innen)"))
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
        L += [f"- {k}: {why} -> prepare_close_position(\"{k}\")" for k, why in exits]
    if blockers:
        L.append(("Új pozícióra nincs javaslat: " if proposals else "Nincs vételi javaslat: ") + "; ".join(blockers))
    if proposals:
        L.append("JAVASLATOK (ez még NEM vásárlás):")
        for p in proposals:
            if p.get("kind") == "feltöltés":
                L.append(f"{p['no']}. {p['symbol']} FELTÖLTÉS ({p['sector']}): +{p['qty_hint']} db @ ~{p['price']:.2f} (tegnapi "
                         f"záró) -> {p['held_qty'] + p['qty_hint']} db = teljes méret (a védekező rezsimben fél méretben vetted, "
                         f"a rezsim azóta javult) | az új darabok stopja ~{p['stop']:.2f} ({stop_text()})")
                continue
            L.append(f"{p['no']}. {p['symbol']} ({p['sector']}): ~{p['qty_hint']} db @ ~{p['price']:.2f} (tegnapi záró), "
                     f"~{_f(p['value_hint'], 0)} USD, stop ~{p['stop']:.2f} ({stop_text()}) | kockázat ~{_f(p['risk_hint'], 0)} "
                     f"USD | 12-1 momentum {p['mom'] * 100:+.0f}% | korlát: {p['binding']}"
                     + (" | FÉL MÉRET (védekező piaci rezsim)" if float(p.get("size_scale", 1.0)) < 1.0 else "")
                     + (f" | {kronos_brief(p['kronos'])}" if p.get("kronos") else ""))
        fee = sum(commission_usd(p["qty_hint"], p["price"]) for p in proposals)
        val = sum(p["qty_hint"] * p["price"] for p in proposals)
        L.append(f"Méretezés: egész darab a tényleges árfolyamon; a megfizethetetlen jelölt (1 db drágább a célértéknél) "
                 f"kimarad, és a következő jön. Becsült díj a javaslatokon: {_f(fee)} USD"
                 + (f" ({fee / val * 100:.2f}%)" if val > 0 else "") + f" - IBKR Pro {CFG.pricing}: 0,005 USD/db, "
                 "min. 1 USD, max. a kötés 1%-a (+ oda-vissza ugyanennyi a záráskor).")
        L.append("Vételhez: „vétel <sorszám>” (prepare_proposal_order) élő árral újraszámol, majd a felhasználó maga írja "
                 "be a jelszót (confirm_order).")
    if skipped:
        L.append("Kihagyva: " + ", ".join(f"{s} ({why})" for s, why in skipped[:10]))
    if kr_fc and ctx is not None:
        held_k = [k for k in sorted(kr_fc) if any(p["symbol"] == k and p["qty"] > 0 for p in ctx["positions"].values())]
        if held_k:
            L.append("Kronos a tartott papírokra: " + "; ".join(f"{k} {kronos_brief(kr_fc[k])[8:]}" for k in held_k))
    if pdf:
        L.append(f"PDF jelentés: {pdf}")
    return "\n".join(L)


def kronos_routine_line(fcs: Dict[str, dict], note: str, used: bool) -> str:
    head = kronos_status_text() if not fcs else (f"Kronos-{CFG.kronos_model}: {len(fcs)} papírra előrejelzés "
                                                 f"({CFG.kronos_samples} minta, {CFG.kronos_horizon} nap)")
    if CFG.use_kronos and kronos_decision_on():
        tail = (f"Kronos-szűrő: a {KRONOS_FILTER_POOL} jelöltből az előrejelzés szerinti alsó "
                f"{KRONOS_FILTER_DROP * 100:.0f}% nem vehető" if used else
                "FIGYELEM: a Kronos-szűrő most nem futott (nincs elég előrejelzés) - a lendulet szabályai szerint javasol")
    elif CFG.use_kronos:
        tail = f"csak tájékoztató - a döntésben nem vesz részt: {kronos_verdict_text()}"
    else:
        tail = "csak tájékoztató (döntésben legfeljebb a 'kronos' profil szűrőjeként, ha az értékelés átment)"
    return f"{head} | {tail}" + (f" | {note}" if note else "")


def core_note(ctx: dict) -> str:
    """Az ETF-mag állapota a 'mag' profilhoz (a magot a felhasználó kézzel veszi meg és tartja)."""
    cs = core_symbol_set()
    eqv = (ctx.get("acct") or {}).get("equity_usd") or 0.0
    val = sum(abs(p.get("value_usd") or 0.0) for p in ctx["positions"].values()
              if p["symbol"] in cs and p.get("sec", "STK") == "STK")
    mout = bool((ctx.get("market") or {}).get("out"))
    if eqv <= 0:
        return "ETF-mag: a számlaérték nem ismert."
    if val <= 0 and mout:                          # v6.2: KINT alatt a magot sem javasoljuk megvenni
        return ("ETF-mag: nincs. A piaci szabály KINT, ezért most nem javaslom a megvételét; a magot kézzel kezeled, "
                "a szerver nem nyúl hozzá.")
    if val <= 0:
        return (f"ETF-mag: nincs. A profil szerint a számla {CFG.core_frac * 100:.0f}%-a (~{_f(CFG.core_frac * eqv, 0)} USD) "
                "egy S&P 500 UCITS ETF-ben lenne (pl. CSPX vagy VUAA); ezt kézzel vedd meg a TWS-ben.")
    share = val / eqv
    if mout and share < CFG.core_frac - 0.10:      # v6.2: KINT alatt a magot nem javasoljuk visszatölteni
        return (f"ETF-mag: a számla {share * 100:.0f}%-a (cél {CFG.core_frac * 100:.0f}%) - a piaci szabály KINT, "
                "ezért most nem javaslom a visszatöltését; a magot kézzel kezeled, a szerver nem nyúl hozzá")
    return (f"ETF-mag: a számla {share * 100:.0f}%-a (cél {CFG.core_frac * 100:.0f}%)"
            + (" - érdemes visszaigazítani a célhoz" if abs(share - CFG.core_frac) > 0.10 else ""))


LEGACY_SLEEVE = {"SOXL", "UPRO", "TLT", "TQQQ", "SQQQ", "SPXU", "SOXS"}   # a v5.3 tőkeáttételes profiljainak ETF-jei


def is_momentum_position(sym: str, uni: Dict[str, str], gone: Optional[Dict[str, str]] = None) -> bool:
    """A stratégia által kezelt (momentum-) pozíció-e: az univerzum tagja, onnan kikerült tag vagy a megszűnt
    tőkeáttételes profilok ETF-je. A kézzel tartott egyéb papírokhoz (pl. GLD, VOO, SPY) és az ETF-maghoz a
    piaci szabály nem nyúl."""
    if sym == BENCH or sym in core_symbol_set():
        return False
    return sym in uni or sym in (gone or {}) or sym in LEGACY_SLEEVE


def exit_suggestions(ctx: dict, rank: pd.DataFrame, reg: dict, uni: Dict[str, str]) -> List[Tuple[str, str]]:
    """Mely pozíciókat zárná a stratégia: negatív lett a 12 havi hozama, kiesett a rangsor első 2×N helyéről (puffer
    a felesleges forgás ellen; a havi forduló napjain az első N helyről), kikerült a dinamikus univerzumból (S&P 500);
    opciónál a közeli lejárat. v6.2: ha a piaci szabály KINT, minden momentum-pozíció (az ETF-mag kivételével)."""
    out: List[Tuple[str, str]] = []
    mkt = ctx.get("market") or {}
    mout = bool(CFG.market_exit and mkt.get("known") and mkt.get("out"))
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
        if s in uni and len(rank):
            row = rank[rank["symbol"] == s]
            if row.empty:
                why.append("nincs friss rangsor-adat a papírhoz")
            elif not bool(row.iloc[0].get("abs_ok", True)):
                why.append("negatív lett a 12 havi hozama (abszolút momentum)")
            elif s not in top_set:
                why.append(f"kiesett a momentum-rangsor első {lim} helyéről" + (" (havi forduló)" if strict else ""))
        elif s in gone and s not in uni and s not in core_symbol_set():
            why.append(f"kikerült az univerzumból (S&P 500; utoljára a {gone[s]}-i listán szerepelt)")
        elif s in LEGACY_SLEEVE and s not in uni and s not in core_symbol_set():
            why.append("a v6.0-ban megszűnt tőkeáttételes profil (agressziv_alpha / tokeattetes_mag) része volt - "
                       "ha nem szándékosan tartod, zárd")
        if mout and is_momentum_position(s, uni, gone):
            why.insert(0, market_exit_reason(mkt))
        if why:
            out.append((s, "; ".join(why)))
    return out


def _routine_pdf(reg, rank, proposals, skipped, blockers, ctx, issues, cnt, missing, exits=None, kr_fc=None,
                 kr_note="", mkt=None) -> str:
    B: List[tuple] = [("h", "Összefoglaló")]
    B.append(("p", f"Piaci rezsim: {reg['text']}"))
    if mkt:
        B.append(("p", mkt["text"]))
    B.append(("p", f"Profil: {CFG.risk_profile} - {strategy_text()}"))
    if _PROFILE_NOTE[0]:
        B.append(("p", f"FIGYELEM: {_PROFILE_NOTE[0]}"))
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
    B.append(("h", "Momentum-rangsor (top 15, likvid papírok)"))
    if len(rank):
        rows = [["#", "Papír", "Szektor", "Ár", "12-1 mom.", "Vol", "z", "12 havi"]]
        for i, r in rank.head(15).iterrows():
            rows.append([i + 1, r["symbol"], r["sector"], f"{r['price']:.2f}", f"{r['mom'] * 100:+.1f}%",
                         f"{r['vol'] * 100:.0f}%", "n/a" if pd.isna(r["z"]) else f"{r['z']:+.2f}",
                         "pozitív" if r.get("abs_ok") else "negatív"])
        B.append(("table", rows))
    if kronos_wanted():
        B.append(("h", "Kronos-előrejelzés" + (" (Kronos-szűrő: a döntés része)" if kronos_decision_on()
                                               else " (csak tájékoztató)")))
        B.append(("p", kronos_routine_line(kr_fc or {}, kr_note, bool(kronos_decision_on() and kr_fc))))
        if kr_fc:
            mom = dict(zip(rank["symbol"], rank["mom"])) if len(rank) else {}
            rows = [["Papír", "12-1 mom.", "Kronos várható", "Emelkedés", "Vol (év)", "10-90% (a végén)"]]
            for k, f in sorted(kr_fc.items(), key=lambda kv: -float(kv[1]["exp_ret"])):
                rows.append([k, f"{mom[k] * 100:+.0f}%" if k in mom else "n/a", f"{float(f['exp_ret']) * 100:+.1f}%",
                             f"{float(f['prob_up']) * 100:.0f}%", f"{float(f['exp_vol']) * 100:.0f}%",
                             f"{float(f['p10'][-1]):.2f} - {float(f['p90'][-1]):.2f}" if f.get("p10") else ""])
            B.append(("table", rows))
    B.append(("h", "Javaslatok (nem megbízás)"))
    if proposals:
        rows = [["#", "Papír", "db", "Ár", "Stop", "Érték", "Kockázat", "Korlát"]]
        for p in proposals:
            tu = p.get("kind") == "feltöltés"
            rows.append([p["no"], p["symbol"] + (" (feltöltés)" if tu else ""), p["qty_hint"], f"{p['price']:.2f}",
                         f"{p['stop']:.2f}", f"{_f(p['value_hint'], 0)} USD", f"{_f(p['risk_hint'], 0)} USD", p["binding"]])
        B.append(("table", rows))
        for p in proposals:
            if p.get("news"):
                B.append(("h", f"{p['no']}. {p['symbol']} - hírek"))
                for n in p["news"]:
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
    B.append(("p", "Ez a jelentés nem befektetési tanács. " + SURVIVORSHIP_WARNING +
                   " A vételi döntés és a felelősség a felhasználóé."))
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


def _warm_spy() -> None:
    """A SPY napi adatának betöltése a gyorsítótárba (az IB-munkaszálon a piaci szabály IB-hívás nélkül számol)."""
    if CFG.market_exit:
        try:
            load_prices([BENCH])
        except Exception as e:
            log.warning("SPY-adat: %s", e)


@_tool
def status() -> str:
    """Teljes állapot: számla, napi/heti eredmény, drawdown, limitek, pozíciók piaci értéken, védő stopok,
    nyitott megbízások, figyelmeztetések, kill switch, napi rutin, piaci szabály."""
    _warm_spy()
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
    if _PROFILE_NOTE[0]:
        L.append(f"FIGYELEM: {_PROFILE_NOTE[0]}")
    if st.get("note"):
        L.append(f"FIGYELEM: {st['note']}")
    m = ctx.get("market") or market_exit_state()
    L.append(m["text"] + (f" | FIGYELEM: {m['warn']}" if m.get("warn") and m.get("known") else ""))
    if kronos_wanted():
        L.append(kronos_status_text())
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
def calculate_position_size(ticker: str, stop_price: float = 0.0) -> str:
    """Pozícióméret élő számlaadatokkal, az aktív profil limitjeiből: kockázat/trade, max pozíció, egyenlő súly,
    összkitettség (a függő vételekkel együtt), fedezet, megbízás-limit. stop_price=0 esetén a profil vészstopja
    (45% a belépési ártól). Nem ad megbízást."""
    sym = _sym(ticker)
    data, _ = load_prices([sym])
    if sym not in data:
        return f"Nincs árfolyamadat ehhez: {sym}"
    df = data[sym]
    ctx = ib_job(lambda ib, ibm: build_context(ib, ibm, sym, need_pnl=False))
    q = ctx.get("quote") or {}
    price = q.get("ask") or q.get("last") or float(df["close"].iloc[-1])
    sp = _fnum(stop_price, 0.0) or 0.0
    stop = sp if 0 < sp < price else default_stop(price)
    acct = ctx["acct"]
    ex = exposure_info(ctx)
    avail = acct.get("avail_usd")
    sz = size_position(acct.get("equity_usd"), price, stop, ex["held_usd"] + ex["pending_usd"],
                       (avail - ex["pending_usd"]) if avail is not None else None)
    eq = acct.get("equity_usd") or 0.0
    lines = [f"--- POZÍCIÓMÉRETEZÉS: {sym} (profil: {CFG.risk_profile}) ---",
             f"Ár: {price:.2f} | stop: {stop:.2f} ({'megadott' if 0 < sp < price else stop_text()})",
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
    """Elindítja a napi rutint a háttérben („rutin”): adatletöltés, piaci rezsim, momentum-rangsor, javaslatok a
    profil limitjeivel méretezve, zárási javaslatok, PDF jelentés. Nem vásárol, csak javaslatot ad.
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


def proposal_order(item: dict, ctx: dict, limit: float) -> Tuple[Optional[dict], str]:
    """Egy napi-rutin javaslatból élő adatokkal számolt megbízás (a „vétel N” és a paper bot közös része):
    ({"symbol", "qty", "limit", "stop", ["half" | "topup"]}, a méretet meghatározó korlát) vagy (None, ok)."""
    sym = item["symbol"]
    limit = _px(limit)
    stop = _px(default_stop(limit))                  # a vészstop az élő limitárból számol, nem a tegnapi záróból
    ex = exposure_info(ctx)
    acct = ctx["acct"]
    avail = acct.get("avail_usd")
    topup = item.get("kind") == "feltöltés"
    if topup:                                        # fél méretben vett pozíció feltöltése teljes méretre, élő árral
        held = int(sum(p["qty"] for p in ctx["positions"].values()
                       if p["symbol"] == sym and p.get("sec", "STK") == "STK" and p["qty"] > 0))
        if held <= 0:
            return None, "már nincs ilyen pozíció, nincs mit feltölteni."
        tgt = size_position(acct.get("equity_usd"), limit, stop, ex["held_usd"] + ex["pending_usd"] - held * limit, None)
        add = int(tgt["shares"]) - held
        if avail is not None:
            add = min(add, int(max(0.0, avail - ex["pending_usd"] - 2.0) // limit))
        sz = {"shares": max(add, 0), "binding": f"feltöltés {held} -> {held + max(add, 0)} db (teljes méret)"}
    else:
        sz = size_position(acct.get("equity_usd"), limit, stop, ex["held_usd"] + ex["pending_usd"],
                           (avail - ex["pending_usd"]) if avail is not None else None,
                           cfg=half_cfg() if float(item.get("size_scale", 1.0)) < 1.0 else None)
    if sz["shares"] <= 0:
        return None, f"a méretezés most 0 db-ot ad ({sz['binding']}), nincs mit beküldeni."
    order = {"symbol": sym, "qty": int(sz["shares"]), "limit": limit, "stop": stop}
    if topup:
        order["topup"] = True
    elif float(item.get("size_scale", 1.0)) < 1.0:
        order["half"] = True                         # jó rezsimben a napi rutin ezt feltöltésre javasolja
    return order, sz["binding"]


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
    if item.get("kind") not in (None, "feltöltés"):
        return "Ez a javaslat egy korábbi verzió napi rutinjából származik. Futtasd újra: start_daily_routine."
    sym = item["symbol"]
    _warm_spy()
    ctx = ib_job(lambda ib, ibm: build_context(ib, ibm, sym))
    q = ctx.get("quote") or {}
    ref = q.get("ask") or q.get("last")
    if not ref or not q.get("fresh"):
        return f"{sym}: nincs friss ár (zárt piac / nincs adat), most nem készíthető megbízás."
    order, binding = proposal_order(item, ctx, _px(ref * 1.001))
    if order is None:
        return f"{sym}: {binding}"
    limit, stop = order["limit"], order["stop"]
    sz = {"binding": binding}
    topup = bool(order.get("topup"))
    ex = exposure_info(ctx)
    checks = data_checks(sym, sorted(ex["held_syms"] | ex["pending_syms"]))
    reasons, warns = risk_check_buy(order, ctx, checks)
    if reasons:
        return f"A kockázati kapu most nem engedné a(z) {sym} vételét:\n" + "\n".join(f"- {x}" for x in reasons)
    extra = (f"Alap: {item['no']}. javaslat (" + ("feltöltés teljes méretre" if topup else
                                                 f"12-1 momentum {float(item.get('mom', 0.0)) * 100:+.0f}%")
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
    _warm_spy()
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
    """Kockázati profil váltása: 'mag' (alapértelmezett: a számla fele kézzel vett S&P 500 UCITS ETF, a fele 5
    momentum-papír), 'momentum' (5 papír a teljes számlán), 'lendulet' (3 papír, papíronként a számla harmada; a
    legnagyobb hozam és visszaesés) vagy 'kronos' (kísérleti: a lendulet szabályai + a Kronos előrejelző modell).
    Ékezettel is megadható ('lendület'). A felhasználó által begépelt jelszót kéri."""
    name = _norm_profile(profile)
    if not name:
        old = removed_profile(profile)
        if old:
            return (f"A(z) '{old}' profil a v6.0-ban megszűnt. Választható: {', '.join(PROFILE_NAMES)} "
                    "(a kivétel okai: kutatas/HIGH_RISK.md).")
        return f"Ismeretlen profil: {profile!r}. Választható: {', '.join(PROFILE_NAMES)}."
    if not _check_phrase(phrase):
        journal("BAD_PHRASE_PROFILE", profile=name)
        return "Hibás megerősítő jelszó - a profil nem változott. A jelszót a felhasználónak kell begépelnie."
    old = CFG.risk_profile
    apply_profile(name)
    _PROFILE_NOTE[0] = ""
    with state_tx():
        _write_json(PROFILE_FILE, {"profile": name, "set_at": dt.datetime.now().isoformat(timespec="seconds")})
        try:
            _PROFILE_MTIME[0] = PROFILE_FILE.stat().st_mtime
        except OSError:
            pass
    journal("PROFILE", old=old, new=name)
    warn = {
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
        "kronos": "\nKÍSÉRLETI: a lendulet szabályai, a jelöltek sorrendjét a Kronos előrejelző modell is alakítja. Kell "
                  f"hozzá: {KRONOS_INSTALL}. Az első rutin letölti a modellt; utána papíronként kb. fél perc CPU-n. Ha "
                  "a Kronos nem érhető el, a profil a lendulet szabályai szerint javasol. A Kronos 2024 közepéig "
                  "tartó adatokon tanult, ezért a korábbi időszakra mért eredménye nem mintán kívüli "
                  "(kutatas/EREDMENYEK_KRONOS.md). Csak paper számlán használd.",
    }.get(name, "")
    return f"Aktív kockázati profil: {name} (előtte: {old})\n" + profile_summary() + warn


@_tool
def show_risk_profile() -> str:
    """Az aktív kockázati profil részletei és a választható profilok rövid leírása."""
    others = "\n".join(f"- {n}: {PROFILE_BLURB[n]}" for n in PROFILE_NAMES if n != CFG.risk_profile)
    return (f"Aktív profil: {CFG.risk_profile}\n{profile_summary()}\n\nVálasztható profilok:\n{others}\n"
            "Összehasonlítás: run_backtest(months=24, profile=...). "
            "Váltás: set_risk_profile(profil, jelszó) - a jelszót a felhasználó írja be.")


CLI_HELP = """  python ibkr_mcp_v5.py                   menü (terminálból vagy dupla kattintással indítva)
  python ibkr_mcp_v5.py statusz           számla, pozíciók, figyelmeztetések   (ékezettel is: státusz, állapot)
  python ibkr_mcp_v5.py rutin             napi rutin + PDF: rezsim, rangsor, javaslatok, zárási javaslatok (nem vásárol)
  python ibkr_mcp_v5.py javaslatok        a legutóbbi napi rutin javaslatai
  python ibkr_mcp_v5.py vetel 1           az 1. javaslat előkészítése élő árral, majd jóváhagyás a jelszóval   (vétel 1)
  python ibkr_mcp_v5.py zaras NVDA        az NVDA pozíció zárásának előkészítése, majd jóváhagyás              (zárás NVDA)
  python ibkr_mcp_v5.py jovahagy          egy már előkészített megbízás jóváhagyása itt, a terminálban
  python ibkr_mcp_v5.py profil lendulet   profilváltás a jelszóval (mag | momentum | lendulet | kronos; ékezettel is)
  python ibkr_mcp_v5.py backtest 24       az elmúlt 24 hónap (számla USD-ben és profil is megadható: backtest 24 5000 mag)
  python ibkr_mcp_v5.py veszfek           vészfék (kill switch) be; kikapcsolás: veszfek ki             (vészfék)
  python ibkr_mcp_v5.py kronos NVDA       Kronos-előrejelzés (21 nap; kronos NVDA 10 = 10 nap); kronos rangsor
  python ibkr_mcp_v5.py segitseg          ez a lista"""

COMMANDS_TEXT = """EGYSZERŰ PARANCSOK (profilok: mag - alapértelmezett, momentum, lendulet, kronos - kísérleti)

Claude Desktopban elég ennyit írni (vagy a + menüben az IBKR-parancsok közül választani):
- „rutin” - napi elemzés, javaslatok és zárási javaslatok, PDF (nem vásárol)
- „javaslatok” - a napi rutin eredménye
- „vétel 1” - az 1. javaslat előkészítése élő árral (utána a jelszóval hagyod jóvá)
- „zárás NVDA” - az NVDA pozíció zárásának előkészítése (részvény, vagy ha csak az van, opció)
- „jóváhagyom: <jelszó>” - a legutóbb előkészített megbízás beküldése
- „profil lendület” - profilváltás a jelszóval (mag / momentum / lendület)
- „backtest 24” - az elmúlt 24 hónap az aktív profillal (pl. „backtest 24, 5000 dollár, momentum”)
- „státusz” - számla, pozíciók, védő stopok, figyelmeztetések
- „vészfék” - új vételek tiltása, függő vételek törlése (kikapcsolás: „vészfék ki” + jelszó)
- Piaci szabály (mindegyik profilban): ha a SPY mélyen (alapból 5%-nál mélyebben) az SMA200 alá zár, a szerver minden
  momentum-pozícióra zárást javasol, és nem vesz, amíg a SPY újra az SMA200 fölé nem zár („státusz” mutatja, hol tart)
- „kronos NVDA” - Kronos-előrejelzés: várható pálya, 10-90%-os sáv, emelkedés valószínűsége, volatilitás, grafikon
- „kronos rangsor” - a 30 momentum-jelölt Kronos-előrejelzése és a szűrő (alsó 30%) - tájékoztató, a döntésben csak
  akkor él, ha az előre rögzített értékelés átment (kutatas/KRONOS.md)
- „vegyél 3 KO-t 70.10-es limittel, 60-as stoppal” - kézi vétel; „pozícióméret NVDA” - mennyit vehetnék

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
            return "Nincs jóváhagyásra váró megbízás. Előbb készíts elő egyet (pl. „vétel 1” = prepare_proposal_order, prepare_order vagy „zárás NVDA” = prepare_close_position)."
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
    if rec.get("kind") == "BUY":
        _warm_spy()
    rec, why = token_claim(tok)
    if rec is None:
        return f"Nem hajtom végre: {why}. Részletek: order_status('{tok}')."
    runner = {"BUY": execute_buy, "CLOSE": execute_close, "OPT_CLOSE": execute_option_close}.get(rec["kind"])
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
    volna (1) a stratégia jele 100%-ban befektetve, és (2) a szerver a saját szabályaival: félméret védekező
    rezsimben, vételi kör a tartási határon belül, méretezés, szektor- és korrelációs limit, vészstop, valós
    minimumjutalék, a számla méretével (equity_usd=0: a valódi számlaérték, ha az IB elérhető). profile: mag /
    momentum / lendulet / kronos (üres = az aktív). Összehasonlításként a SPY-t és a hosszabb ablakokat is mutatja.
    A 'kronos' profil csak akkor számol Kronos-előrejelzést (havonta a 30 jelöltre, a háttérben, ugyanezzel a hívással
    lekérdezhető), ha az előre rögzített értékelés átment; különben a lendulet szabályaival fut."""
    m = int(max(1, min(int(months), 46)))
    if profile and not _norm_profile(profile):
        old = removed_profile(profile)
        if old:
            return f"A(z) '{old}' profil a v6.0-ban megszűnt. Választható: {', '.join(PROFILE_NAMES)}."
        return f"Ismeretlen profil: {profile!r}. Választható: {', '.join(PROFILE_NAMES)}."
    cf = profile_cfg(profile) if profile else dataclasses.replace(CFG)   # másolat: a háttérben futó backtest alatt
    if cf.use_kronos and not kronos_decision_on(cf):                      # a Kronos most nem része a döntésnek
        return ("A 'kronos' profil döntésében a Kronos most nem vesz részt (" + kronos_verdict_text() + "), ezért a "
                "backtest a lendulet szabályaival fut:\n" + _run_backtest_job(m, equity_usd, cf))
    if cf.use_kronos:                                                     # egy profilváltás ne keverje össze
        msg = _kronos_unavailable_text()
        if msg:
            return msg + "\nA 'kronos' profil backtestje a Kronos-modell nélkül nem futtatható."
        key = f"bt|{m}|{_fnum(equity_usd, 0.0)}|{cf.risk_profile}|{_asof_key()}|{CFG.kronos_model}|{CFG.kronos_samples}"
        return _bg_run(key, lambda progress: _run_backtest_job(m, equity_usd, cf, progress), CFG.routine_wait_sec)
    return _run_backtest_job(m, equity_usd, cf)


def _run_backtest_job(m: int, equity_usd: float, cf: "Config", progress=lambda x: None) -> str:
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
    data, src = load_prices([BENCH] + [s for s in uni if s != BENCH])
    cnt: Dict[str, int] = {}
    for v in src.values():
        cnt[v] = cnt.get(v, 0) + 1
    missing = [s for s in [BENCH] + list(uni) if s not in data]
    src_note = f"{len(data)} szimbólum (" + ", ".join(f"{k}: {v}" for k, v in cnt.items()) + ")" \
        + (f", hiányzik: {', '.join(missing[:8])}" if missing else "")
    notes: List[str] = []

    def kfn(day, syms):
        progress(f"Kronos-előrejelzés {day.date()}")
        sub = {x: data[x].loc[:day] for x in syms if x in data}
        fcs, note = kronos_forecasts(sub, syms, progress, sub="backtest")
        if note:
            notes.append(note)
        if syms and not fcs:                     # Kronos nélkül ez lendulet-backtest lenne: inkább leáll
            raise RuntimeError(f"a {day.date()}-i jelöltekre nincs Kronos-előrejelzés ({note or 'ismeretlen ok'}); "
                               "a 'kronos' backtest Kronos nélkül nem értelmes - próbáld újra később")
        return fcs
    r = window_backtest(data, uni, months=m, equity_usd=eq, cfg=cf,
                        kronos_fn=kfn if kronos_decision_on(cf) else None)
    if not r.get("ok"):
        return f"A backtest nem futott: {r.get('reason')}"
    journal("WINDOW_BACKTEST", months=m, profile=cf.risk_profile, sig=r["sig_total"], live=r["live_total"], spy=r["spy"],
            end=r["end"])
    txt = _backtest_text(r, src_note, eq_src)
    if cf.use_kronos and notes:
        txt += "\nKronos-megjegyzés: " + "; ".join(dict.fromkeys(notes))
    return txt


# ---- v6.1: Kronos-eszközök (hosszú futás: háttérszálon, ugyanazzal a hívással lekérdezhető)

_BG: Dict[str, dict] = {}
_BG_LOCK = threading.Lock()
_BG_BLOCKING = [False]                  # parancssorból: megvárja a végét


def _bg_run(key: str, fn, wait: float = 40.0) -> str:
    """Hosszú feladat háttérszálon. Ha ugyanez a feladat (key) már kész, az eredményét adja; ha fut, az állapotát;
    különben elindítja, és legfeljebb `wait` mp-ig vár rá."""
    with _BG_LOCK:
        job = _BG.get(key)
        if job is None or (job["state"] == "error" and job.get("seen")):
            for k in [k for k, v in _BG.items() if v["state"] != "running" and time.time() - v.get("finished", 0) > 86400]:
                _BG.pop(k, None)                         # a régi (tegnapi) eredmények takarítása
            job = {"state": "running", "started": time.time(), "step": "indul"}

            def runner(j=job):
                try:
                    res = fn(lambda m: j.__setitem__("step", m))
                    j.update(state="done", result=res, finished=time.time())
                except Exception as e:
                    log.exception("háttérfeladat hiba (%s)", key)
                    j.update(state="error", error=_err(e), finished=time.time())

            job["thread"] = threading.Thread(target=runner, name="kronos-job", daemon=True)
            _BG[key] = job
            job["thread"].start()
    th = job.get("thread")
    if job["state"] == "running" and th is not None:
        th.join(timeout=None if _BG_BLOCKING[0] else wait)
    if job["state"] == "done":
        return job["result"]
    if job["state"] == "error":
        job["seen"] = True
        return f"A feladat hibával állt le: {job['error']} (a következő hívás újrapróbálja)"
    return (f"Fut ({time.time() - job['started']:.0f} mp), jelenleg: {job.get('step')}. Ugyanezzel a kéréssel pár perc "
            "múlva lekérdezhető (az eredmény addig is a háttérben készül).")


def _kronos_unavailable_text() -> str:
    """'' ha a Kronos használható (a modellt még nem tölti be), különben az ok a telepítési útmutatóval."""
    try:
        kronos_forecaster()
        return ""
    except Exception as e:
        return f"A Kronos nem elérhető: {e}"


def _kronos_chart(sym: str, df: pd.DataFrame, f: dict) -> Optional[str]:
    try:
        from matplotlib.figure import Figure             # szálbiztos (nem a pyplot globális állapotával)
    except Exception:
        return None
    try:
        ensure_dirs()
        hist = df["close"].tail(120)
        days = pd.to_datetime(f["days"])
        fig = Figure(figsize=(8, 4))
        ax = fig.subplots()
        ax.plot(hist.index, hist.values, color="black", lw=1.2, label="záróár")
        ax.plot(days, f["median"], color="tab:blue", lw=1.5, label="Kronos medián")
        ax.fill_between(days, f["p10"], f["p90"], color="tab:blue", alpha=0.2, label="10-90%")
        ax.set_title(f"{sym} - Kronos-{f.get('model', '')}, {f['samples']} minta, {f['horizon']} nap")
        ax.legend(loc="upper left")
        ax.grid(alpha=0.3)
        fig.autofmt_xdate()
        path = CHART_DIR / f"kronos_{sym}_{f.get('asof', '')}.png"
        fig.savefig(path, dpi=110, bbox_inches="tight")
        return str(path)
    except Exception:
        log.exception("Kronos-grafikon")
        return None


def kronos_text(sym: str, df: pd.DataFrame, f: dict) -> str:
    last = float(f["last"])
    L = [f"KRONOS-ELŐREJELZÉS: {sym} (Kronos-{f.get('model', CFG.kronos_model)}, {f['samples']} minta, "
         f"{f['horizon']} kereskedési nap, adat: {f.get('asof')}-ig, eszköz: {f.get('device', '?')})",
         f"Utolsó záró: {last:.2f} USD",
         f"Várható ár a {f['horizon']}. napon: {last * (1 + float(f['exp_ret'])):.2f} ({float(f['exp_ret']) * 100:+.1f}%) | "
         f"10-90% sáv: {f['p10'][-1]:.2f} - {f['p90'][-1]:.2f} ({(f['p10'][-1] / last - 1) * 100:+.1f}% ... "
         f"{(f['p90'][-1] / last - 1) * 100:+.1f}%)",
         f"Emelkedés valószínűsége: {float(f['prob_up']) * 100:.0f}% | várható volatilitás: {float(f['exp_vol']) * 100:.0f}% "
         "(évesítve)"]
    pts = sorted({min(len(f["days"]), k) for k in (5, 10, 15, len(f["days"]))})
    L.append("Pálya (medián, 10-90%): " + "; ".join(
        f"{k}. nap {f['median'][k - 1]:.2f} ({f['p10'][k - 1]:.2f}-{f['p90'][k - 1]:.2f})" for k in pts))
    ch = _kronos_chart(sym, df, f)
    if ch:
        L.append(f"Grafikon: {ch}")
    L.append("Tájékoztató előrejelzés, nem garancia. Kereskedési döntésben legfeljebb a 'kronos' profil vételi "
             f"szűrőjeként vesz részt, és csak ha az előre rögzített értékelés átment - most: {kronos_verdict_text()}. "
             + KRONOS_CONTAMINATION.split(",")[0] + ".")
    return "\n".join(L)


@_tool
def kronos_elorejelzes(symbol: str, napok: int = 21) -> str:
    """Kronos-előrejelzés egy papírra („kronos NVDA”): a következő N kereskedési nap (alap 21, 5-60) várható pályája
    (medián), 10-90%-os sáv, az emelkedés valószínűsége, várható volatilitás és grafikon. Tájékoztató. Az első
    futás letölti a modellt; egy papír CPU-n kb. fél perc, ezért a háttérben fut, és ugyanezzel a hívással
    lekérdezhető."""
    sym = _sym(symbol)
    h = int(max(5, min(int(napok or 21), 60)))
    msg = _kronos_unavailable_text()
    if msg:
        return msg

    def job(progress):
        progress("árfolyam")
        data, _ = load_prices([sym])
        if sym not in data:
            return f"{sym}: nincs árfolyamadat."
        fcs, note = kronos_forecasts(data, [sym], progress, horizon=h)
        if sym not in fcs:
            raise RuntimeError(f"{sym}: nem készült előrejelzés. {note}")     # hiba: a következő hívás újrapróbálja
        return kronos_text(sym, data[sym], fcs[sym])

    return _bg_run(f"kr|{sym}|{h}|{_asof_key()}|{CFG.kronos_model}|{CFG.kronos_samples}", job, CFG.routine_wait_sec)


@_tool
def kronos_rangsor() -> str:
    """A Kronos-szűrő nézete („kronos rangsor”): a 12-1 momentum első 30 vehető jelöltjének és a tartott pozícióknak a
    Kronos-előrejelzése, és hogy a szűrő melyeket zárná ki (az előrejelzés szerinti alsó 30%). Tájékoztató: a döntésben
    csak a 'kronos' profilban és csak akkor él, ha az előre rögzített értékelés átment. A háttérben fut."""
    msg = _kronos_unavailable_text()
    if msg:
        return msg

    def job(progress):
        uni = universe()
        data, _ = load_prices([BENCH] + [x for x in uni if x != BENCH], progress=progress)
        rank = rank_universe({x: d for x, d in data.items() if x in uni}, uni)
        el = eligible_rank(rank).head(KRONOS_FILTER_POOL)
        held: List[str] = []
        try:
            ctx = ib_job(lambda ib, ibm: build_context(ib, ibm, need_pnl=False), wait=30)
            held = sorted({p["symbol"] for p in ctx["positions"].values() if p.get("sec", "STK") == "STK" and p["qty"] > 0})
        except Exception:
            pass
        head = list(el["symbol"])
        fcs, note = kronos_forecasts(data, head + held, progress)
        if not fcs:
            raise RuntimeError(f"nem készült Kronos-előrejelzés. {note}")       # a következő hívás újrapróbálja
        mom = dict(zip(rank["symbol"], rank["mom"]))
        excl, _ = kronos_filter(head, fcs)
        L = [f"KRONOS-RANGSOR ({ny_today()}, Kronos-{CFG.kronos_model}, {CFG.kronos_samples} minta, "
             f"{CFG.kronos_horizon} nap; a 12-1 momentum első {len(head)} vehető jelöltje)",
             f"A Kronos a döntésben: {kronos_verdict_text()}"]
        if note:
            L.append(f"Megjegyzés: {note}")
        for k, x in enumerate(head, 1):
            flag = " -> a szűrő kizárná (alsó 30%)" if x in excl else ""
            L.append(f"{k}. {x} ({sector_of(x)}): 12-1 momentum {mom[x] * 100:+.0f}% | {kronos_brief(fcs.get(x))}{flag}")
        for x in held:
            L.append(f"Tartott: {x} | {kronos_brief(fcs.get(x))}")
        L.append("Tájékoztató lista; a vételnél a szektor- és korrelációs limit és a méretezés is érvényes.")
        return "\n".join(L)

    return _bg_run(f"krr|{_asof_key()}|{CFG.kronos_model}|{CFG.kronos_samples}", job, CFG.routine_wait_sec)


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


@_prompt("parancsok", "Parancsok", "Mit mondhatok Claude-nak?")
def prompt_parancsok() -> str:
    return "Futtasd a parancsok eszközt, és mutasd meg a listát."


def _cli_ascii(x) -> str:
    return unicodedata.normalize("NFKD", str(x or "")).encode("ascii", "ignore").decode().strip().lower()


CLI_CMDS = {
    "menu": "menu",
    "allapot": "statusz", "status": "statusz", "statusz": "statusz", "state": "statusz",
    "backtest": "backtest", "--backtest": "backtest", "teszt": "backtest",
    "rutin": "rutin", "napi": "rutin", "routine": "rutin", "napi_rutin": "rutin",
    "javaslatok": "javaslatok", "javaslat": "javaslatok", "proposals": "javaslatok",
    "vetel": "vetel", "vasarlas": "vetel", "buy": "vetel", "vedd": "vetel",
    "zaras": "zaras", "zard": "zaras", "eladas": "zaras", "close": "zaras", "sell": "zaras",
    "profil": "profil", "profile": "profil",
    "jovahagy": "jovahagy", "jovahagyas": "jovahagy", "jovahagyom": "jovahagy", "megerosit": "jovahagy",
    "confirm": "jovahagy",
    "veszfek": "veszfek", "kill": "veszfek", "stop": "veszfek",
    "kronos": "kronos", "kronosz": "kronos", "elorejelzes": "kronos",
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
        if _norm_profile(a) or removed_profile(a):
            profile = _norm_profile(a) or str(a)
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


def proposals_text() -> str:
    """A legutóbbi napi rutin javaslatai (a state/last_proposals.json-ból) - a parancssori „javaslatok” parancshoz."""
    d = _read_json(PROPOSALS_FILE, {})
    if d is _CORRUPT or not isinstance(d, dict) or not d.get("created"):
        return "Még nincs javaslat. Futtasd: rutin"
    age_h = (time.time() - float(d.get("created", 0))) / 3600
    L = [f"A legutóbbi napi rutin javaslatai ({age_h:.1f} órája készült"
         + ("; ELAVULT, futtasd újra: rutin" if age_h > CFG.proposal_ttl_h else "") + "):"]
    for p in d.get("items") or []:
        L.append(f"{p['no']}. {p['symbol']}" + (" FELTÖLTÉS" if p.get("kind") == "feltöltés" else "")
                 + f": ~{p.get('qty_hint')} db @ ~{float(p.get('price') or 0):.2f}, stop ~{float(p.get('stop') or 0):.2f}"
                 + (" (fél méret)" if float(p.get("size_scale", 1.0)) < 1.0 else ""))
    if not d.get("items"):
        L.append("Nincs vételi javaslat.")
    for b in d.get("blockers") or []:
        L.append(f"- {b}")
    L.append("Vétel: vetel <sorszám>")
    return "\n".join(L)


def _cli_confirm_token(prepared: str) -> str:
    """Egy előkészítő eszköz szövege után (ha van benne token) a terminálban kéri a jelszót, és beküldi."""
    print(prepared)
    m = re.search(r"Token: ([0-9A-F]{8})", prepared)
    if not m:
        return ""
    phrase = _cli_input("\nJóváhagyáshoz írd be a jelszót (üresen hagyva megszakítás): ") or ""
    if not phrase.strip():
        return "Megszakítva, semmi nem lett beküldve (a token 15 percig még érvényes: jovahagy)."
    return confirm_order(m.group(1), phrase)


def _cli_confirm() -> str:
    waiting = pending_tokens()
    if not waiting:
        return "Nincs jóváhagyásra váró megbízás. Előbb készíts elő egyet (pl. „vetel 1” vagy „zaras NVDA”)."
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
        if cmd == "statusz":
            return status()
        if cmd == "backtest":
            m, eq, pr = _cli_backtest_args(args)
            return run_backtest(m, eq, pr)
        if cmd == "rutin":
            return run_daily_routine(_cli_progress)
        if cmd == "javaslatok":
            return proposals_text()
        if cmd == "vetel":
            num = next((int(re.sub(r"\D", "", a)) for a in args if re.sub(r"\D", "", a)), None)
            if num is None:
                return "Add meg a javaslat sorszámát, pl.: vetel 1   (a javaslatok: javaslatok)"
            return _cli_confirm_token(prepare_proposal_order(num))
        if cmd == "zaras":
            words = " ".join(str(a) for a in args).split()
            if not words:
                return "Add meg a papírt, pl.: zaras NVDA   (részben: zaras NVDA 5)"
            qty = 0
            m = re.fullmatch(r"(\d+)(?:db|darab|kontraktus)?", _cli_ascii(words[-1]))
            if len(words) > 1 and m and not parse_opt_key(" ".join(words)):
                qty = int(m.group(1))
                words = words[:-1]
            key = " ".join(words)
            if len(words) > 1 and not parse_opt_key(key):
                return (f"Nem értem: {' '.join(args)}. Részvény: zaras NVDA [darab]; opció a pozíció teljes nevével, "
                        "ahogy a statusz mutatja: zaras NVDA 2026-11-20 150C [kontraktus]")
            return _cli_confirm_token(prepare_close_position(key, qty))
        if cmd == "profil":
            if not args:
                return show_risk_profile()
            name = _norm_profile(args[0])
            if not name:
                old = removed_profile(args[0])
                if old:
                    return f"A(z) '{old}' profil a v6.0-ban megszűnt (választható: {', '.join(PROFILE_NAMES)})"
                return f"Ismeretlen profil: {args[0]} (választható: {', '.join(PROFILE_NAMES)})"
            if name == CFG.risk_profile:
                return f"Már ez az aktív profil: {name}"
            print(f"Váltás erre: {name}\n{profile_summary(profile_cfg(name))}")
            return set_risk_profile(name, _cli_input("Megerősítő jelszó: ") or "")
        if cmd == "jovahagy":
            return _cli_confirm()
        if cmd == "kronos":
            words = " ".join(str(a) for a in args).split()
            if not words or _cli_ascii(words[0]) in ("rangsor", "lista", "jeloltek"):
                return kronos_rangsor()
            n = int(words[1]) if len(words) > 1 and words[1].isdigit() else 21
            return kronos_elorejelzes(words[0], n)
        if cmd == "veszfek":
            if args and _cli_ascii(args[0]) in ("ki", "off", "kikapcs", "kikapcsol", "kikapcsolas"):
                return deactivate_kill_switch(_cli_input("Megerősítő jelszó a kikapcsoláshoz: ") or "")
            return activate_kill_switch("parancssorból")
    except Exception as e:
        return _err(e)
    return "IBKR Quant - egyszerű parancsok:\n" + CLI_HELP


MENU_ITEMS = [("1", "Státusz", "statusz"), ("2", "Napi rutin (+ PDF)", "rutin"), ("3", "Javaslatok", "javaslatok"),
              ("4", "Vétel egy javaslatból", "vetel"), ("5", "Pozíció zárása", "zaras"),
              ("6", "Megbízás jóváhagyása", "jovahagy"), ("7", "Profil", "profil"), ("8", "Backtest", "backtest"),
              ("9", "Vészfék (kill switch)", "veszfek"), ("k", "Kronos-előrejelzés", "kronos"),
              ("h", "Parancsok listája", "segitseg"), ("0", "Kilépés", "")]


def _cli_menu() -> int:
    while True:
        _sync_profile_from_file()
        print(f"\n=== IBKR Quant v{VERSION} | {mode_label()} | profil: {CFG.risk_profile} | "
              f"kill switch: {'BE' if kill_active() else 'ki'} ===")
        if _PROFILE_NOTE[0]:
            print(f"FIGYELEM: {_PROFILE_NOTE[0]}")
        for k, label, _ in MENU_ITEMS:
            print(f"  {k}) {label}")
        ch = _cli_input("Választás: ")
        if ch is None or ch.strip() == "0":
            return 0
        item = next((m for m in MENU_ITEMS if m[0] == ch.strip().lower()), None)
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
            if cmd == "vetel":
                print(proposals_text())
                n = (_cli_input("Melyik javaslatot? (sorszám, Enter = mégse): ") or "").strip()
                if not n:
                    continue
                args = [n]
            elif cmd == "zaras":
                t = (_cli_input("Melyik pozíciót zárjam? (pl. NVDA, NVDA 5 vagy NVDA 2026-11-20 150C; Enter = mégse): ")
                     or "").strip()
                if not t:
                    continue
                args = [t]
            elif cmd == "kronos":
                t = (_cli_input("Melyik papír? (pl. NVDA; „rangsor” = a kronos-profil jelöltjei; Enter = mégse): ") or "").strip()
                if not t:
                    continue
                args = t.split()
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
    _BG_BLOCKING[0] = True                          # a terminálban a hosszú (Kronos) feladatot megvárja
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
