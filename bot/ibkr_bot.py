"""IBKR paper bot - automatikus kereskedés a szerver (ibkr_mcp_v5.py) kódjával, KIZÁRÓLAG paper számlán.

Futás (a Windows Feladatütemező hétköznap 15:35-kor, budapesti idő szerint indítja, lásd telepites.ps1):
  python bot/ibkr_bot.py              éles paper-futás: vár a New York-i 15:40-ig (rövidített napon 12:40), lefut, kilép
  python bot/ibkr_bot.py --dry-run    PRÓBAÜZEM: mindent kiszámol, de semmit nem küld be; a tervet Telegramon küldi
  python bot/ibkr_bot.py --most       nem vár a célidőig (kézi próba; a beküldési határidő ekkor is él)

Profil: a szerver aktív profilja - amit a felhasználó a chatben jelszóval beállított (tervezve: lendulet). A bot a
profilt sosem állítja át; ha nem lendulet, figyelmeztet. Indulás előtti ellenőrzés: python bot_preflight.py

Sorrend: a) napi rutin (a tegnapi záróárakból, mint a backtest) -> b) zárások (a védő stop törlésével / átméretezésével,
mint a prepare_close_position) -> c) vételek és feltöltések (bracket: LOC vétel + GTC védő stop) -> a hiányzó védő
stopok pótlása -> összefoglaló Telegramon -> ha ment ki megbízás: a zárás után 5 perccel (16:05 ET) a teljesülések
rögzítése díjjal (bot/naplo/kotesek.csv; a TWS a végrehajtásokat alapból csak a mai napra adja vissza).
Megbízások: limit-on-close (LOC), legkésőbb a zárás előtt 15 perccel (15:45 ET); ha a LOC nem megy, piacképes limit
a határidőkor. Minden vétel ugyanazon a kockázati kapun (risk_check_buy) és limiteken megy át, mint a chatben.

Biztonság: csak 7497 / 4002 porton ÉS 'DU' kezdetű számlán kereskedik; különben azonnal leáll és Telegramon jelez. Éles
mód nincs, és nincs olyan kapcsoló, ami bekapcsolná (az IBKR_ALLOW_LIVE-ot a bot figyelmen kívül hagyja). A chat
jelszavát nem használja és nem tárolja. Vészfék (kill switch): új vétel nincs, a zárások és a stopok kezelése megy.
Napi limit: legfeljebb 10 megbízás, a vételek összértéke legfeljebb a számla 100%-a. Adatellenőrzés: nincs kereskedés,
ha a SPY adata nem friss, vagy az univerzum >10%-ára nincs ár; az egy nap alatt >50%-ot ugró jelöltet kihagyja.
Dupla küldés ellen: napi és szimbólumonkénti orderRef (BOT-ÉÉÉÉHHNN-SZIMBÓLUM-...), beküldés előtt a nyitott
megbízások és teljesülések ellenőrzése. Egyszerre egy példány fut (zárolt bot.lock). Ha a bot/STOP fájl létezik,
semmit nem küld be.
"""
import argparse
import csv
import dataclasses
import datetime as dt
import importlib.util
import json
import logging
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Callable, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import idozites  # noqa: E402
import telegram  # noqa: E402

NAPLO = HERE / "naplo"
STOP_FILE = HERE / "STOP"
LOCK_FILE = HERE / "bot.lock"
PAPER_PORTS = {7497, 4002}
EXPECTED_PROFILE = "lendulet"     # a paper bot tervezett profilja (a felhasználó jelszóval állítja be; a bot nem vált)
MAX_ORDERS = 10                    # naponta legfeljebb ennyi zárás + vétel (a pótolt védő stop nem számít bele;
                                   # egy bracket - vétel + védő stop - egy megbízásnak számít)
MAX_BUY_FRAC = 1.00                # a napi vételek összértéke legfeljebb a számla 100%-a
JUMP_LIMIT = 0.50                  # ennél nagyobb egynapos árugrású jelöltet kihagy
MISSING_LIMIT = 0.10               # ha az univerzum ennél nagyobb részére nincs ár, nem kereskedik
BUY_LOC_PCT = 0.01                 # LOC vétel limitje: az aktuális ár +1% (a záróáron teljesül, ha az ez alatt van)
SELL_LOC_PCT = 0.03                # LOC eladás limitje: az aktuális ár -3%
KILL_REMINDER = ("A kill switch vészfék, nem stratégia-jel. Ha nincs technikai hiba (adat, megbízások, kapcsolat), és a "
                 "piaci szabály BENT, kapcsold ki a jelszóval (a csúcs nullázódik). A teszt szerint, ha soha nem "
                 "kapcsolod vissza, a lendulet évi ~23% helyett ~8%-ot hozott volna; ha néhány napon belül "
                 "visszakapcsolod, gyakorlatilag semmit nem veszítesz.")
CSV_COLS = ["datum", "rangsor_eleje", "javaslat", "megbizas", "teljesules", "ar", "ok"]
log = logging.getLogger("ibkr_bot")


class BotAbort(Exception):
    """Azonnali leállás (nem paper számla, TWS nem érhető el...)."""


# ---------------------------------------------------------------------------------------------------------------
# betöltés, napló, zár
# ---------------------------------------------------------------------------------------------------------------

def load_server():
    """A szerver betöltése könyvtárként. A bot a szerver AKTÍV profiljával fut: amit a felhasználó a chatben
    jelszóval beállított (state/profile.json), ennek híján az IBKR_RISK_PROFILE / az alapértelmezett. A bot a profilt
    sosem állítja át; ha nem a tervezett 'lendulet', figyelmeztet (Telegram, napi összefoglaló, bot_preflight.py)."""
    os.environ.pop("IBKR_ALLOW_LIVE", None)               # éles mód nincs: ezt a kapcsolót a bot nem veszi figyelembe
    spec = importlib.util.spec_from_file_location("ibkr_srv_bot", ROOT / "ibkr_mcp_v5.py")
    srv = importlib.util.module_from_spec(spec)
    sys.modules["ibkr_srv_bot"] = srv
    spec.loader.exec_module(srv)
    return configure_server(srv)


def configure_server(srv, profile: Optional[str] = None):
    """profile: CSAK a tesztekhez (memóriában vált, a profilfájlt nem írja). Élesben None: az aktív profil marad."""
    if profile is not None:
        name = srv._norm_profile(profile)
        if not name:
            raise BotAbort(f"ismeretlen profil: {profile!r} (mag | momentum | lendulet | kronos)")
        srv._sync_profile_from_file = lambda: None
        srv.apply_profile(name)
    srv.PROPOSALS_FILE = NAPLO / "javaslatok.json"        # a chat „vétel N” javaslatait ne írja felül
    return srv


def profile_warning(srv) -> str:
    """'' ha az aktív profil a tervezett (lendulet); különben a figyelmeztetés szövege."""
    name = srv.CFG.risk_profile
    if name == EXPECTED_PROFILE:
        return ""
    return (f"az aktív profil '{name}', a bot a '{EXPECTED_PROFILE}' profilra van tervezve. A bot a profilt nem "
            f"állítja át: ha a '{EXPECTED_PROFILE}' kell, a chatben válts rá jelszóval (set_risk_profile)")


class _Mask(logging.Filter):
    def __init__(self, token: Optional[str]):
        super().__init__()
        self.token = token

    def filter(self, record):
        if self.token:
            record.msg = telegram.mask(record.getMessage(), self.token)
            record.args = ()
        return True


def setup_logging(day: dt.date, token: Optional[str]) -> Path:
    NAPLO.mkdir(parents=True, exist_ok=True)
    path = NAPLO / f"{day:%Y-%m-%d}.log"
    log.setLevel(logging.INFO)
    for h in list(log.handlers):
        log.removeHandler(h)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    for h in (logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler(sys.stderr)):
        h.setFormatter(fmt)
        h.addFilter(_Mask(token))
        log.addHandler(h)
    logging.getLogger("ibkr_quant").setLevel(logging.INFO)
    for name in ("ibkr_quant", "ib_async", "ib_insync"):
        lg = logging.getLogger(name)
        for h in log.handlers:
            if h not in lg.handlers:
                lg.addHandler(h)
    return path


class SingleInstance:
    """Operációs rendszer szintű fájlzár: ha a folyamat összeomlik, a zár magától felszabadul."""

    def __init__(self, path: Optional[Path] = None):
        self.path = path or LOCK_FILE
        self.fh = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.path, "a+")
        try:
            if os.name == "nt":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.fh.close()
            self.fh = None
            return False
        self.fh.seek(0)
        self.fh.truncate()
        self.fh.write(f"{os.getpid()} {dt.datetime.now().isoformat(timespec='seconds')}\n")
        self.fh.flush()
        return True

    def release(self) -> None:
        if self.fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        self.fh.close()
        self.fh = None


# ---------------------------------------------------------------------------------------------------------------
# a bot
# ---------------------------------------------------------------------------------------------------------------

@dataclasses.dataclass
class Item:
    """Egy döntés (zárás / vétel / feltöltés / stop) és sorsa - a naplóhoz, a CSV-hez és a Telegram-összefoglalóhoz."""
    kind: str                    # ZÁRÁS | VÉTEL | FELTÖLTÉS | STOP
    symbol: str
    qty: int = 0
    limit: Optional[float] = None
    stop: Optional[float] = None
    order: str = ""              # a beküldött megbízás leírása
    status: str = ""             # beküldve | próbaüzem | kihagyva | hiba | már beküldve
    why: str = ""
    ref: str = ""


class Bot:
    def __init__(self, srv, tg: telegram.Telegram, dry_run: bool = False, now_fn: Optional[Callable] = None,
                 sleep_fn: Callable = time.sleep, stop_file: Path = STOP_FILE, naplo: Path = NAPLO, wait: bool = True):
        self.srv, self.tg, self.dry = srv, tg, dry_run
        self.now_fn = now_fn or (lambda: dt.datetime.now(idozites.NY))
        self.sleep = sleep_fn
        self.stop_file, self.naplo, self.wait = stop_file, naplo, wait
        self.items: List[Item] = []
        self.notes: List[str] = []
        self.alerts: List[str] = []
        self.orders_sent = 0
        self.buy_value = 0.0
        self.day: Optional[dt.date] = None
        self.plan: Optional[dict] = None
        self.ctx_end: Optional[dict] = None
        self.loc_ok = True
        self.fallback: List[Item] = []
        self.in_fallback = False
        self.deadline: Optional[dt.datetime] = None
        self._fills: Optional[List[dict]] = None
        self.mem: dict = {}
        self.perf = None
        self._kill_noticed = False
        self.sent_refs: set = set()        # a ma már beküldött azonosítók (újraindítás után is: naplo/<nap>.json)
        self.brake_alerted = False

    # ---- segédfüggvények
    def now(self) -> dt.datetime:
        return self.now_fn().astimezone(idozites.NY)

    def alert(self, text: str) -> None:
        """Azonnali Telegram-jelzés (hiba, TWS, veszteségfék, vészfék, adatprobléma, nem paper számla)."""
        self.alerts.append(text)
        log.warning("RIASZTÁS: %s", text)
        self.tg.send(f"⚠ IBKR paper bot ({self.day or ''}): {text}")

    def stopped(self) -> bool:
        return self.stop_file.exists()

    def ref(self, sym: str, kind: str) -> str:
        """Napi és papíronkénti azonosító; a LOC helyetti tartalék-megbízásé '-T' végű."""
        return f"BOT-{self.day:%Y%m%d}-{sym}-{kind}" + ("" if self.loc_ok else "-T")

    def _mem_path(self) -> Path:
        return self.naplo / "allapot.json"

    def load_mem(self) -> dict:
        """A napokon átívelő emlék: a piaci szabály utoljára jelentett állapota, a vészfék, az induló számlaérték."""
        try:
            d = json.loads(self._mem_path().read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_mem(self, d: dict) -> None:
        if self.dry:
            return                                   # a próbaüzem nem írja át a bot emlékét (az élesnek kell jeleznie)
        try:
            self.naplo.mkdir(parents=True, exist_ok=True)
            tmp = self._mem_path().with_suffix(".tmp")
            tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self._mem_path())
        except OSError:
            log.exception("a bot állapota nem menthető")

    def _state_path(self) -> Path:
        return self.naplo / f"{self.day:%Y-%m-%d}.json"

    def load_day_state(self) -> None:
        """A napi számlálók és a beküldött azonosítók (egy újraindítás nem nullázza a napi limitet)."""
        try:
            d = json.loads(self._state_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.orders_sent = int(d.get("orders_sent", 0))
        self.buy_value = float(d.get("buy_value", 0.0))
        self.sent_refs = set(d.get("refs") or [])

    def save_day_state(self) -> None:
        try:
            self.naplo.mkdir(parents=True, exist_ok=True)
            tmp = self._state_path().with_suffix(".tmp")
            tmp.write_text(json.dumps({"orders_sent": self.orders_sent, "buy_value": self.buy_value,
                                       "refs": sorted(self.sent_refs)}), encoding="utf-8")
            tmp.replace(self._state_path())
        except OSError:
            log.exception("a napi állapot nem menthető")

    def mark_sent(self, ref: str, buy_value: float = 0.0, count: bool = True) -> None:
        self.sent_refs.add(ref)
        if count:
            self.orders_sent += 1
        self.buy_value += buy_value
        self.save_day_state()

    def job(self, fn, wait: float = 120.0):
        return self.srv.ib_job(fn, wait=wait)

    # ---- biztonság
    def assert_paper(self, acct: Optional[dict] = None) -> dict:
        """Csak 7497 / 4002 porton ÉS csak 'DU' kezdetű számlán. Bármi más: azonnali leállás + riasztás."""
        port = int(self.srv.CFG.port)
        if port not in PAPER_PORTS:
            raise BotAbort(f"NEM PAPER PORT: {port} (csak 7497 vagy 4002) - a bot leállt, semmit nem küldött be")
        if acct is None:
            acct = self.job(lambda ib, ibm: self.srv.get_account(ib), wait=60)
        ids = [acct["account"]] if acct.get("account") else list(acct.get("account_ids") or [])
        if not ids or not all(str(a).upper().startswith("DU") for a in ids):
            raise BotAbort(f"NEM PAPER SZÁMLA: {', '.join(map(str, ids)) or 'ismeretlen'} (csak 'DU' kezdetű) - a bot "
                           "leállt, semmit nem küldött be")
        if acct.get("account_problem"):
            raise BotAbort(f"számla-probléma: {acct['account_problem']}")
        return acct

    def data_check(self, plan: dict) -> List[str]:
        """Kereskedést tiltó adatproblémák (üres lista = rendben)."""
        out = []
        spy = plan["data"].get(self.srv.BENCH)
        want = idozites.prev_trading_day(self.day)
        if spy is None or not len(spy):
            out.append("nincs SPY-adat")
        elif spy.index[-1].date() < want:
            out.append(f"a SPY adata nem friss (utolsó nap {spy.index[-1].date()}, várt {want})")
        syms = plan["syms"]
        miss = [s for s in syms if s not in plan["data"]]
        if syms and len(miss) / len(syms) > MISSING_LIMIT:
            out.append(f"az univerzum {len(miss) / len(syms) * 100:.0f}%-ára nincs ár ({len(miss)}/{len(syms)}, "
                       f"limit {MISSING_LIMIT * 100:.0f}%)")
        return out

    def loss_brakes(self, rk: dict) -> List[str]:
        c = self.srv.CFG
        out = []
        for key, lim, name in (("day_ret", c.max_daily_loss_pct, "napi"), ("week_ret", c.max_weekly_loss_pct, "heti"),
                               ("dd", c.max_drawdown_pct, "csúcsról számolt")):
            v = rk.get(key)
            if v is not None and v <= -lim:
                out.append(f"{name} veszteség {v * 100:.1f}% (limit -{lim * 100:.0f}%) - új vétel nincs")
        return out

    def jumped(self, sym: str, live: Optional[float] = None) -> Optional[str]:
        df = self.plan["data"].get(sym)
        if df is None or len(df) < 3:
            return "nincs elég adat"
        c = df["close"].astype(float).values
        r = c[-1] / c[-2] - 1
        if abs(r) > JUMP_LIMIT:
            return f"egy nap alatt {r * 100:+.0f}% árváltozás ({df.index[-1].date()}) - gyanús adat / esemény"
        if live and abs(live / c[-1] - 1) > JUMP_LIMIT:
            return f"ma {(live / c[-1] - 1) * 100:+.0f}% a tegnapi záróhoz képest"
        return None

    # ---- megbízások (a szerver végrehajtó kódjával, LOC megbízás-típussal)
    def _loc(self, ibm, action: str, qty: int, limit: float, ref: str, acc: str):
        o = ibm.LimitOrder(action, qty, limit, tif="DAY", orderRef=ref, account=acc)
        o.orderType = "LOC"
        return o

    def defer(self, it: Item) -> bool:
        """Ha a LOC nem elérhető, a többi megbízás is a határidőkor megy ki piacképes limittel."""
        if self.loc_ok or self.in_fallback or self.now() >= self.deadline:
            return False
        it.status = "átütemezve"
        it.why = f"{it.why} | a LOC nem elérhető: piacképes limit a határidőkor".strip(" |")
        self.fallback.append(it)
        return True

    def late(self) -> Optional[str]:
        if self.now() >= self.deadline:
            return f"lejárt a beküldési határidő ({self.deadline:%H:%M} New York)"
        return None

    def can_send(self, ref: str = "") -> Optional[str]:
        if ref and ref in self.sent_refs:
            return "már beküldve (ma, a bot napi állapota szerint)"
        if self.stopped():
            return "a bot/STOP fájl létezik - nem küldök be semmit"
        if self.orders_sent >= MAX_ORDERS:
            return f"elérte a napi {MAX_ORDERS} megbízásos limitet"
        if self.now() >= self.deadline:
            return f"lejárt a beküldési határidő ({self.deadline:%H:%M} New York)"
        return None

    # ---- zárás
    def close(self, key: str, why: str) -> Item:
        srv = self.srv
        po = srv.parse_opt_key(key)
        sym = po[0] if po else key
        it = Item("ZÁRÁS", key, why=why, ref=self.ref(sym.replace(" ", ""), "ZAR"))
        self.items.append(it)
        if po:
            it.status, it.why = "kihagyva", why + " | opciót a bot nem kezel - zárd a chatben („zárás …”)"
            self.alert(f"opciós pozíció zárási javaslata: {key} ({why}) - a bot opciót nem kezel")
            return it
        block = self.can_send(it.ref)
        if block:
            it.status, it.why = ("már beküldve" if block.startswith("már") else "kihagyva"), f"{why} | {block}"
            return it
        if self.defer(it):
            return it
        res: dict = {}
        oca = f"{it.ref}-OCA"

        def make(ibm, pl, acc):
            """LOC (vagy tartalékként piacképes limit) SELL egy OCA-csoportban az új védő stoppal: ha a záró megbízás
            nem teljesül (pl. a záróár a limit alatt van), a stop megmarad; ha teljesül, a stopot az IB törli."""
            if self.loc_ok:
                o = self._loc(ibm, "SELL", int(pl["qty"]), it.limit, it.ref, acc)
            else:
                o = ibm.LimitOrder("SELL", int(pl["qty"]), it.limit, tif="DAY", orderRef=it.ref, account=acc)
            o.ocaGroup, o.ocaType = oca, 2
            return o

        def fn(ib, ibm):
            self.assert_paper(srv.get_account(ib))
            ctx = srv.build_context(ib, ibm, sym, need_pnl=False)
            if srv._ref_seen(ib, ctx["orders"], it.ref):
                return "már beküldve"
            plan = srv.plan_close(sym, 0, ctx)
            if plan["reasons"]:
                return "kihagyva: " + "; ".join(plan["reasons"])
            it.qty = int(plan["qty"])
            it.limit = srv._px_down(plan["ref"] * (1 - SELL_LOC_PCT)) if self.loc_ok else plan["limit"]
            if self.dry:
                return "próbaüzem"
            late = self.late()
            if late:
                return "kihagyva: " + late
            rec = {"params": {"symbol": sym, "qty": 0}, "ref": it.ref}
            txt = srv.execute_close(ib, ibm, "BOT", rec, order_fn=lambda pl, acc: make(ibm, pl, acc),
                                    until_filled=not self.loc_ok, result=res)
            rest = int(it.qty - (res.get("filled") or 0))
            if res.get("status") and not res.get("rejected") and not res.get("aborted") and rest > 0:
                stop_px = float(res.get("stop_px") or 0.0) or srv.default_stop(plan["ref"])
                so = ibm.StopOrder("SELL", rest, srv._px(stop_px), tif="GTC", orderRef=it.ref + "-V",
                                   account=ctx["acct"].get("account") or "")
                so.ocaGroup, so.ocaType = oca, 2
                st = srv._await(ib, [ib.placeOrder(ctx["contract"], so)])[0]
                it.stop = srv._px(stop_px)
                if st in srv.BAD_STATES:
                    self.alert(f"{sym}: a záró megbízás melletti védő stopot az IB elutasította - ellenőrizd TWS-ben!")
            return txt

        try:
            txt = self.job(fn)
        except BotAbort:
            raise
        except Exception as e:
            it.status, it.why = "hiba", f"{why} | {srv._err(e)}"
            self.alert(f"zárási hiba ({key}): {srv._err(e)}")
            return it
        self._settle(it, txt, res, "SELL")
        return it

    def _settle(self, it: Item, txt: str, res: dict, action: str) -> None:
        if res.get("duplicate"):
            it.status = "már beküldve"
            return
        if res.get("aborted"):
            it.status, it.why = "megszakítva", f"{it.why} | {res.get('msg', txt)}".strip(" |")
            self.alert(f"{it.symbol}: {res.get('msg', txt)} - ellenőrizd TWS-ben")
            return
        if txt in ("már beküldve", "próbaüzem") or txt.startswith("kihagyva"):
            it.status = txt.split(":")[0]
            if txt.startswith("kihagyva"):
                it.why = f"{it.why} | {txt.split(':', 1)[1].strip()}" if it.why else txt.split(":", 1)[1].strip()
            return
        if res.get("rejected"):
            it.status = "elutasítva"
            it.why = f"{it.why} | {res.get('msg', '')}".strip(" |")
            if res.get("order_type") == "LOC":
                self.loc_ok = False
                self.fallback.append(it)
            return
        if res.get("blocked"):
            it.status, it.why = "kihagyva", f"{it.why} | {txt}".strip(" |")
            return
        if not res.get("status"):                    # nem derül ki, hogy kiment-e: nem számoljuk elküldöttnek
            it.status, it.why = "ismeretlen", f"{it.why} | {txt}".strip(" |")
            self.alert(f"{it.symbol}: a megbízás állapota ismeretlen ({txt[:200]}) - ellenőrizd TWS-ben")
            return
        it.status = "beküldve"
        it.order = (f"{action} {it.qty} {it.symbol} {res.get('order_type', 'LMT')} @ {it.limit:.2f}"
                    + (f" + védő stop {it.stop:.2f} (GTC)" if it.stop else ""))
        self.mark_sent(it.ref, it.qty * it.limit if action == "BUY" else 0.0)
        log.info("%s: %s | %s", it.kind, it.order, txt.replace("\n", " | "))

    # ---- vétel / feltöltés
    def buy(self, p: dict, equity: float) -> Item:
        srv = self.srv
        sym = p["symbol"]
        it = Item("FELTÖLTÉS" if p.get("kind") == "feltöltés" else "VÉTEL", sym, ref=self.ref(sym, "VET"))
        self.items.append(it)
        bad = self.jumped(sym)
        if bad:
            it.status, it.why = "kihagyva", f"adatellenőrzés: {bad}"
            return it
        block = self.can_send(it.ref)
        if block:
            it.status, it.why = ("már beküldve" if block.startswith("már") else "kihagyva"), block
            return it
        if self.defer(it):
            return it
        try:
            self._buy(p, equity, it)
        except BotAbort:
            raise
        except Exception as e:
            it.status, it.why = "hiba", srv._err(e)
            self.alert(f"vételi hiba ({sym}): {srv._err(e)}")
        return it

    def _buy(self, p: dict, equity: float, it: Item) -> None:
        srv = self.srv
        sym = p["symbol"]
        ctx = self.job(lambda ib, ibm: srv.build_context(ib, ibm, sym))
        self.assert_paper(ctx["acct"])
        q = ctx.get("quote") or {}
        ref_px = q.get("ask") or q.get("last")
        if not ref_px or not q.get("fresh"):
            it.status, it.why = "kihagyva", "nincs friss ár"
            return
        bad = self.jumped(sym, ref_px)
        if bad:
            it.status, it.why = "kihagyva", f"adatellenőrzés: {bad}"
            return
        limit = srv._px(ref_px * (1 + (BUY_LOC_PCT if self.loc_ok else 0.001)))
        order, info = srv.proposal_order(p, ctx, limit)
        if order is None:
            it.status, it.why = "kihagyva", info
            return
        room = MAX_BUY_FRAC * equity - self.buy_value
        if order["qty"] * limit > room:
            order["qty"] = int(max(0.0, room) // limit)
            if order["qty"] <= 0:
                it.status, it.why = "kihagyva", f"a napi vételi keret (a számla {MAX_BUY_FRAC * 100:.0f}%-a) elfogyott"
                return
            info += f"; a napi vételi keret miatt {order['qty']} db"
        it.qty, it.limit, it.stop = order["qty"], order["limit"], order["stop"]
        ex = srv.exposure_info(ctx)
        checks = srv.data_checks(sym, sorted(ex["held_syms"] | ex["pending_syms"]))
        reasons, _ = srv.risk_check_buy(order, ctx, checks)
        if reasons:
            it.status, it.why = "kihagyva", "kockázati kapu: " + "; ".join(reasons)
            if any("veszteséglimit" in r or "drawdown" in r for r in reasons) and not self.brake_alerted:
                self.brake_alerted = True
                self.alert("VESZTESÉGFÉK: " + "; ".join(r for r in reasons if "veszteséglimit" in r or "drawdown" in r))
            return
        it.why = info
        if self.dry:
            it.status = "próbaüzem"
            self.buy_value += it.qty * it.limit   # csak a terv kerete (nem mentjük)
            return
        res: dict = {}

        def fn(ib, ibm):
            self.assert_paper(srv.get_account(ib))
            late = self.late()
            if late:
                return "kihagyva: " + late
            parent = (lambda qty, lim, ref, acc: self._loc(ibm, "BUY", qty, lim, ref, acc)) if self.loc_ok else None
            return srv.execute_buy(ib, ibm, "BOT", {"params": order, "ref": it.ref, "checks": checks},
                                   parent_fn=parent, result=res)

        txt = self.job(fn)
        self._settle(it, txt, res, "BUY")

    # ---- hiányzó védő stop pótlása
    def missing_stops(self, skip: set) -> List[Item]:
        srv = self.srv
        out: List[Item] = []
        try:
            ctx = self.job(lambda ib, ibm: srv.build_context(ib, ibm, need_pnl=False))
        except BotAbort:
            raise
        except Exception as e:
            self.alert(f"a védő stopok ellenőrzése nem sikerült: {srv._err(e)}")
            return out
        for p in ctx["positions"].values():
            sym = p["symbol"]
            if (p.get("sec", "STK") != "STK" or p["qty"] <= 0 or p.get("ccy", "USD") != "USD" or sym in skip
                    or sym in srv.core_symbol_set()):
                continue
            have = sum(o["qty"] for o in srv.protective_orders(sym, ctx["orders"]))
            selling = sum(o["qty"] for o in ctx["orders"] if o["symbol"] == sym and o["sec"] == "STK"
                          and o["action"] == "SELL" and o["type"] not in srv.PROTECTIVE_TYPES)
            need = int(p["qty"] - have - selling)     # egy futó záró megbízás mellé nem tesz stopot (short-kockázat)
            if need <= 0:
                continue
            px = float(p.get("price") or p.get("avg_cost") or 0.0)
            base = float(p.get("avg_cost") or px)
            stop = srv._px(srv.default_stop(base))
            note = f"{need} db védő stop nélkül; stop a belépési ár ({base:.2f}) alatt {srv.stop_text()}"
            if px and stop >= px * 0.97:
                stop = srv._px(srv.default_stop(px))
                note = f"{need} db védő stop nélkül; a belépési árhoz mért stop a mai ár fölött lenne, ezért a mai ártól"
            it = Item("STOP", sym, qty=need, stop=stop, why=note, ref=self.ref(sym, "STOP"))
            out.append(it)
            self.items.append(it)
            if self.stopped():                       # a védő stop kockázatot csökkent: a napi limit és a határidő
                it.status, it.why = "kihagyva", f"{note} | a bot/STOP fájl létezik"   # nem vonatkozik rá
                continue
            if self.dry:
                it.status = "próbaüzem"
                continue

            def fn(ib, ibm, it=it):
                self.assert_paper(srv.get_account(ib))
                c = srv.build_context(ib, ibm, it.symbol, need_pnl=False)
                if srv._ref_seen(ib, c["orders"], it.ref) or it.ref in self.sent_refs:
                    return "már beküldve"
                acc = c["acct"].get("account") or ""
                o = ibm.StopOrder("SELL", it.qty, it.stop, tif="GTC", orderRef=it.ref, account=acc)
                t = ib.placeOrder(c["contract"], o)
                return srv._await(ib, [t])[0]

            try:
                st = self.job(fn)
            except BotAbort:
                raise
            except Exception as e:
                it.status, it.why = "hiba", f"{note} | {srv._err(e)}"
                self.alert(f"a hiányzó stop ({sym}) nem pótolható: {srv._err(e)}")
                continue
            if st == "már beküldve":
                it.status = st
            elif st in srv.BAD_STATES:
                it.status, it.why = "elutasítva", f"{note} | IB: {st}"
                self.alert(f"a pótolt védő stopot ({sym}) az IB elutasította - ellenőrizd TWS-ben!")
            else:
                it.status, it.order = "beküldve", f"SELL {it.qty} {sym} STP {it.stop:.2f} (GTC)"
                self.mark_sent(it.ref, count=False)
        return out

    # ---- a nap
    def run(self) -> int:
        srv = self.srv
        now = self.now()
        self.day = now.date()
        plan_t = idozites.plan_for(now)
        if plan_t["action"] == "zarva":
            log.info("%s: a New York-i tőzsde zárva - nincs teendő", self.day)
            return 0
        warn = idozites.calendar_warning(self.day)
        if warn:
            self.notes.append(warn)
        self.connect_until(plan_t["target"])                 # TWS / Gateway + paper-ellenőrzés
        close = self.ib_close_time()
        plan_t = idozites.plan_for(self.now(), close)
        if plan_t["action"] == "zarva":
            log.info("%s: az IB szerint ma nincs kereskedés", self.day)
            return 0
        self.deadline = plan_t["deadline"]
        self.close_dt = plan_t["close"]
        self.load_day_state()
        if plan_t["action"] == "keso":
            self.alert(f"a bot későn indult ({self.now():%H:%M} New York; határidő {self.deadline:%H:%M}) - ma nem "
                       "kereskedik")
            return 0
        if self.wait and plan_t["action"] == "var":
            if plan_t["wait_s"] > 15 * 60:
                self.prefetch()
            self.sleep_until(plan_t["target"])
        if self.stopped():
            self.dry = True
            self.notes.append("a bot/STOP fájl létezik: semmit nem küldök be (a tervet elküldöm)")
        self.assert_paper()
        srv._sync_profile_from_file()              # ha a felhasználó a várakozás alatt a chatben profilt váltott
        log.info("napi rutin indul (profil %s, %s)", srv.CFG.risk_profile, "PRÓBAÜZEM" if self.dry else "paper")
        self.plan = plan = srv.daily_plan(lambda m: log.info("rutin: %s", m))
        ctx = plan["ctx"]
        if ctx is None:
            raise BotAbort(f"a számla nem érhető el: {plan.get('ctx_err')}")
        self.assert_paper(ctx["acct"])
        self.mem = self.load_mem()
        pw = profile_warning(srv)
        if pw:
            self.notes.append(pw)
            if self.mem.get("profile_warned") != srv.CFG.risk_profile:
                self.alert("PROFIL: " + pw)
                self.mem["profile_warned"] = srv.CFG.risk_profile
        else:
            self.mem.pop("profile_warned", None)
        self.market_notice(plan)
        self.kill_notice(ctx, plan)
        brakes = self.loss_brakes(ctx.get("risk") or {})
        if brakes:
            self.alert("VESZTESÉGFÉK: " + "; ".join(brakes))
        problems = self.data_check(plan)
        if problems:
            self.alert("ADATPROBLÉMA, ma nincs kereskedés: " + "; ".join(problems))
        try:
            if not problems:
                for key, why in plan["exits"]:
                    self.close(key, why)
                eq = float(ctx["acct"].get("equity_usd") or 0.0)
                for p in plan["proposals"]:
                    self.buy(p, eq)
            else:
                for p in plan["proposals"]:
                    self.items.append(Item("VÉTEL", p["symbol"], status="kihagyva", why="adatprobléma"))
            self.run_fallback()
            mkt = plan.get("market") or {}
            if (mkt.get("out") and not self.dry and not self.stopped()
                    and any(o["action"] == "BUY" for o in ctx["orders"])):
                done, foreign = self.job(srv.cancel_buy_orders)     # KINT: a függő vételi megbízások törlése
                if done or foreign:
                    self.notes.append("piaci kiszállás - függő vételek törölve: " + "; ".join(done)
                                      + (" | NEM törölhető (más clientId): " + "; ".join(foreign) if foreign else ""))
        except BotAbort:
            raise
        except Exception as e:                       # a stopok pótlása és az összefoglaló ekkor is lefut
            self.alert(f"hiba a megbízások közben: {srv._err(e)}")
            log.error("%s", traceback.format_exc()[-2000:])
        try:
            closing = {i.symbol for i in self.items if i.kind == "ZÁRÁS"
                       and i.status in ("beküldve", "próbaüzem", "már beküldve", "átütemezve")}
            self.missing_stops(closing)
        except BotAbort:
            raise
        except Exception as e:
            self.alert(f"hiba a védő stopok pótlásakor: {srv._err(e)}")
        try:
            self.ctx_end = self.job(lambda ib, ibm: srv.build_context(ib, ibm, srv.BENCH, need_pnl=True))
            self.performance()
        except Exception as e:
            self.notes.append(f"a záró számlaállapot nem kérdezhető le: {srv._err(e)}")
        try:
            self.write_csv()
        except OSError as e:                         # pl. a donesek.csv nyitva van az Excelben
            self.notes.append(f"a döntési tábla (donesek.csv) nem írható: {e}")
        if self.ctx_end is not None:
            self.kill_notice(self.ctx_end, plan)     # a futás közben bekapcsolt vészfék is még ma jelez
        try:
            self.log_fills()
            self.annotate_closes(plan)
        except Exception as e:                       # a kötésnapló hibája (pl. Excelben nyitva) ne állítsa le a botot
            log.warning("kötésnapló (kotesek.csv): %s", traceback.format_exc()[-800:])
            self.notes.append(f"a kötésnapló (kotesek.csv) nem frissíthető: {srv._err(e)}")
        try:
            self.weekly_report()                     # a hét első futásakor; a napi összefoglaló marad az utolsó üzenet
        except Exception as e:                       # a heti jelentés hibája ne állítsa le a botot
            log.error("heti jelentés: %s", traceback.format_exc()[-1500:])
            self.notes.append(f"a heti jelentés nem készült el: {srv._err(e)}")
        self.tg.send(self.summary())
        self.save_mem(self.mem)
        try:
            self.after_close()                       # a záró aukció teljesüléseinek rögzítése (16:05 New York)
        except Exception:
            log.warning("zárás utáni rögzítés: %s", traceback.format_exc()[-800:])
        return 0

    # ---- piaci szabály, vészfék, teljesítmény
    @staticmethod
    def pct(x: float, nd: int = 1, sign: bool = False) -> str:
        return (f"{x * 100:+.{nd}f}%" if sign else f"{x * 100:.{nd}f}%").replace(".", ",")

    def market_line(self) -> str:
        m = (self.plan or {}).get("market") or {}
        if not m.get("enabled"):
            return "Piaci szabály: kikapcsolva (IBKR_MARKET_EXIT=0)"
        if not m.get("known"):
            return f"Piaci szabály: ISMERETLEN ({m.get('warn')}) - nincs vétel, nincs kényszereladás"
        if m["out"]:
            return f"Piaci szabály: KINT {m['since']} óta - a visszatéréshez {self.pct(m['to_reentry'])} emelkedés kell"
        return f"Piaci szabály: BENT - a kiszállásig még {self.pct(m['to_exit'])} esés kell"

    def market_notice(self, plan: dict) -> None:
        """Állapotváltáskor (és ismeretlen állapotnál) azonnali Telegram-üzenet."""
        m = plan.get("market") or {}
        if not m.get("enabled"):
            return
        if not m.get("known"):
            self.alert(f"a piaci szabály állapota ISMERETLEN ({m.get('warn')}): ma nincs vétel és nincs kényszereladás")
            return
        prev = self.mem.get("market") or {}
        cur = {"out": m["out"], "since": m["since"], "asof": m["asof"]}
        if prev.get("out") is None and not m["out"]:
            self.mem["market"] = cur
            return                                   # első futás, BENT: nincs mit jelezni
        if prev.get("out") == m["out"] and not (prev.get("asof") and m["since"] and m["since"] > prev["asof"]):
            self.mem["market"] = cur                 # nincs új szakasz; a "since" a gördülő 5 éves adatablak vagy
            return                                   # adatkorrekció miatt is mozoghat, az nem állapotváltás
        c = self.srv.CFG
        uni = plan.get("uni") or {}
        gone = self.srv.universe_dropouts()
        held = sorted({p["symbol"] for p in plan["ctx"]["positions"].values()
                       if p.get("sec", "STK") == "STK" and p["qty"] > 0
                       and self.srv.is_momentum_position(p["symbol"], uni, gone)})
        head = (f"SPY {m['spy']:.2f}, SMA200 {m['sma200']:.2f}, arány {m['ratio']:.3f} ({m['asof']} záró)")
        would = "PRÓBAÜZEM - ma semmit nem küld be, élesben " if (self.dry or self.stopped()) else ""
        if m["out"]:
            txt = (f"🔴 PIACI KISZÁLLÁS ({self.day}): a SPY {(1 - c.market_exit_below) * 100:.0f}%-nál mélyebben az "
                   f"SMA200 alá zárt - {head}.\n"
                   f"A bot {would}ma ({self.day}) a záróáron (LOC) minden momentum-pozíciót elad"
                   + (f": {', '.join(held)}" if held else " (nincs nyitott momentum-pozíció)")
                   + ", a függő vételeket törli, és KINT alatt nem vesz. Az ETF-maghoz és a kézzel tartott egyéb "
                   "papírokhoz nem nyúl.\n"
                   f"Visszatérés: ha a SPY {c.market_reentry_above:.2f} x SMA200 fölé zár (ma ehhez kb. "
                   f"{self.pct(m['to_reentry'])} emelkedés kell).")
        else:
            txt = (f"🟢 PIACI VISSZATÉRÉS ({self.day}): a SPY {c.market_reentry_above:.2f} x SMA200 fölé zárt - {head}.\n"
                   f"A bot {would}ma ({self.day}) a záróáron (LOC) újra vesz a momentum-rangsor elejéről, a szokásos "
                   "méretezéssel.\n"
                   f"Újabb kiszállás: ha a SPY {c.market_exit_below:.2f} x SMA200 alá zár (ma ehhez kb. "
                   f"{self.pct(m['to_exit'])} esés kell).")
        self.alerts.append(txt.split("\n")[0])
        log.warning("%s", txt.replace("\n", " | "))
        if self.tg.send(txt) or not self.tg.ok:
            self.mem["market"] = cur                 # ha nem ment el, a következő futás újra küldi

    def kill_notice(self, ctx: dict, plan: dict) -> None:
        """Vészfék: bekapcsoláskor azonnali üzenet, amíg aktív, naponta emlékeztető. A bot SOHA nem kapcsolja ki.
        A futás végén újra hívódik (a vészfék a futás közben is bekapcsolhat, pl. egy vétel ellenőrzésekor)."""
        if self._kill_noticed:
            return
        was = bool(self.mem.get("kill"))
        on = bool(ctx.get("kill"))
        if not on:
            self.mem["kill"] = False
            return
        self._kill_noticed = True
        rk = ctx.get("risk") or {}
        since, days = "", None
        try:
            first = self.srv.KILL_FILE.read_text(encoding="utf-8").split()[0]
            d0 = dt.datetime.fromisoformat(first).date()
            since, days = str(d0), (self.day - d0).days
        except (OSError, ValueError, IndexError):
            pass
        dd = rk.get("dd")
        body = (f"visszaesés a csúcstól: {self.pct(dd, 1, True) if dd is not None else 'n/a'} | {self.market_line()}"
                + (f" | aktív {since} óta ({days} napja)" if days is not None else ""))
        if not was:
            txt = (f"⛔ VÉSZFÉK BEKAPCSOLT ({self.day}): új vétel nincs; a zárások és a védő stopok kezelése megy.\n{body}\n"
                   + KILL_REMINDER)
        else:
            txt = f"⛔ Emlékeztető: a VÉSZFÉK aktív.\n{body}\n{KILL_REMINDER}"
        self.alerts.append(txt.split("\n")[0])
        log.warning("%s", txt.replace("\n", " | "))
        if self.tg.send(txt) or not self.tg.ok:
            self.mem["kill"] = True                  # ha a bekapcsolási üzenet nem ment el, holnap újra próbálja

    def performance(self) -> None:
        """A számla hozama az indulás óta, a SPY árfolyamához mérve (osztalék nélkül; az első valódi futás az alap -
        új alaphoz töröld a "start" kulcsot a bot/naplo/allapot.json-ból, pl. a paper számla visszaállítása után)."""
        ctx = self.ctx_end or {}
        eq = (ctx.get("acct") or {}).get("equity_usd")
        spy = (ctx.get("quote") or {}).get("last") or (ctx.get("quote") or {}).get("close")
        if not eq or not spy:
            return
        start = self.mem.get("start")
        if not start:
            self.mem["start"] = start = {"date": str(self.day), "equity": float(eq), "spy": float(spy)}
        self.perf = (start["date"], eq / start["equity"] - 1.0, spy / start["spy"] - 1.0)
        if not self.dry:                             # a heti jelentéshez: számlaérték és SPY az előző záróárakon
            a = ctx.get("acct") or {}
            nl, pe = a.get("net_liq_base"), a.get("prev_equity_base")
            day_ret = (ctx.get("risk") or {}).get("day_ret")
            if nl and pe:
                eq_close = float(eq) * float(pe) / float(nl)
            elif day_ret is not None:
                eq_close = float(eq) / (1.0 + float(day_ret))
            else:
                eq_close = float(eq)
            spy_df = ((self.plan or {}).get("data") or {}).get(self.srv.BENCH)
            rec = {"eq": float(eq), "spy": float(spy), "eq_close": eq_close}
            if spy_df is not None and len(spy_df):
                rec.update(spy_close=float(spy_df["close"].iloc[-1]), asof=str(spy_df.index[-1].date()))
            log_ = self.mem.setdefault("equity_log", {})
            log_[str(self.day)] = rec
            for k in sorted(log_)[:-400]:
                del log_[k]

    def connect_until(self, target: Optional[dt.datetime]) -> dict:
        """Paper-ellenőrzés a TWS-sel. Ha a TWS még nem fut (pl. az IBC most indítja), percenként újrapróbálja a
        célidőig; utána riaszt és leáll."""
        last = None
        while True:
            try:
                return self.assert_paper()
            except BotAbort:
                raise
            except Exception as e:
                last = e
            if target is None or self.now() >= target:
                break
            log.info("a TWS / IB Gateway még nem érhető el (%s) - újrapróbálom", self.srv._err(last)[:120])
            self.sleep(min(60.0, max(1.0, (target - self.now()).total_seconds())))
        raise BotAbort(f"a TWS / IB Gateway nem érhető el: {self.srv._err(last)}")

    def ib_close_time(self) -> Optional[dt.time]:
        """A mai zárás az IB szerint (rövidített nap, előre nem ismert ünnep); None, ha nem derül ki."""
        srv = self.srv

        def fn(ib, ibm):
            c = srv._qualify(ib, ibm, srv.BENCH)
            if c is None:
                return None
            cds = ib.reqContractDetails(c)
            return getattr(cds[0], "liquidHours", "") if cds else None

        try:
            spec = self.job(fn, wait=60)
        except Exception:
            return None
        t = idozites.ib_close_time(spec or "", self.day)
        if t and t != idozites.close_time(self.day):
            self.notes.append(f"az IB szerint ma {t:%H:%M}-kor zár a tőzsde (a naptár: {idozites.close_time(self.day)})")
        return t

    def prefetch(self) -> None:
        """Az árfolyamok előtöltése a várakozás elején (a 15:40-es rutin így a gyorsítótárból dolgozik)."""
        srv = self.srv
        try:
            uni = srv.universe()
            data, _ = srv.load_prices([srv.BENCH] + [s for s in uni if s != srv.BENCH])
            log.info("előtöltés: %d/%d szimbólum", len(data), len(uni) + 1)
            if srv.kronos_wanted():                  # a Kronos-előrejelzés is előre (a gyorsítótárba)
                srv.daily_plan(lambda m: log.info("előtöltés: %s", m))
        except Exception as e:
            log.warning("előtöltés sikertelen (a rutin később újrapróbálja): %s", srv._err(e))

    def sleep_until(self, target: dt.datetime) -> None:
        while True:
            left = (target - self.now()).total_seconds()
            if left <= 0:
                return
            self.sleep(min(300.0, left))

    def run_fallback(self) -> None:
        """Ha a LOC megbízást az IB elutasította: a határidőkor (15:45) piacképes limittel küldi újra."""
        if not self.fallback:
            return
        self.notes.append("a LOC megbízás nem volt elérhető: piacképes limit a határidőkor")
        if self.now() < self.deadline:
            self.sleep_until(self.deadline)
        todo, self.fallback = list(self.fallback), []
        self.deadline = self.deadline + dt.timedelta(minutes=5)     # a tartalék-küldés ablaka
        self.in_fallback = True
        for it in todo:
            if it.status != "átütemezve":
                it.status = "elutasítva (LOC) -> piacképes limit"
            if it.kind == "ZÁRÁS":
                new = self.close(it.symbol, it.why)
            else:
                p = next((x for x in self.plan["proposals"] if x["symbol"] == it.symbol), None)
                new = self.buy(p, float(self.plan["ctx"]["acct"].get("equity_usd") or 0.0)) if p else None
            if new is not None:
                new.why = f"{new.why} | tartalék: piacképes limit (a LOC-ot az IB elutasította)".strip(" |")

    # ---- napló és összefoglaló
    def write_csv(self) -> None:
        self.naplo.mkdir(parents=True, exist_ok=True)
        path = self.naplo / "donesek.csv"
        new = not path.exists()
        rank = self.plan["rank"] if self.plan else None
        top = ""
        if rank is not None and len(rank):
            top = " ".join(f"{s}({m * 100:+.0f}%)" for s, m in zip(rank["symbol"].head(5), rank["mom"].head(5)))
        fills = self.fills_since_yesterday()
        with open(path, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:   # BOM: az Excel így ékezethelyes
            w = csv.writer(f, delimiter=";")
            if new:
                w.writerow(CSV_COLS)
            for it in self.items:
                w.writerow([str(self.day), top, f"{it.kind} {it.symbol}" + (f" {it.qty} db" if it.qty else ""),
                            it.order or "", it.status, f"{it.limit:.2f}" if it.limit else "", it.why])
            for fl in fills:
                w.writerow([str(self.day), "", f"TELJESÜLÉS {fl['symbol']}", fl["ref"], f"{fl['side']} {fl['shares']:g}",
                            f"{fl['price']:.2f}", fl["kind"]])

    FILL_COLS = ["datum", "ido", "papir", "oldal", "darab", "ar", "dij", "tipus", "ref", "exec_id", "zaro"]

    @staticmethod
    def fill_kind(ref: str, side: str) -> str:
        """A teljesülés fajtája a megbízás-azonosítóból."""
        if side == "BUY":
            return "vétel"
        if ref.startswith("BOT-") and ref.endswith("-V"):
            return "stop"                            # a zárás / vétel védő stopja (OCA vagy bracket)
        if ref.startswith("BOT-") and "-ZAR" in ref:
            return "zárás"
        if ref.startswith("BOT-"):
            return "stop"                            # pótolt védő stop
        return "eladás (chat / TWS - zárás vagy stop)"

    def fetch_executions(self) -> List[dict]:
        """Az IB végrehajtási listája (a TWS alapból csak a mai napot adja vissza). A díj az ib.fills()-ből jön: a
        reqExecutions új Fill-objektumainak díja üres; a 0 vagy az ismeretlen díj None (a jelentés akkor becsül)."""
        def fn(ib, ibm):
            try:
                ex = ib.reqExecutions()
            except Exception:
                ex = ib.fills()
            coms = {}
            try:
                for f2 in ib.fills() or []:
                    eid = str(getattr(getattr(f2, "execution", None), "execId", "") or "")
                    c = getattr(getattr(f2, "commissionReport", None), "commission", None)
                    if eid and c is not None and 0 < float(c) < 1e9:
                        coms[eid] = float(c)
            except Exception:
                pass
            out = []
            for f in ex or []:
                e = f.execution
                ref = getattr(e, "orderRef", "") or ""
                side = "BUY" if str(e.side).upper() in ("BOT", "BUY") else "SELL"
                eid = str(getattr(e, "execId", "") or "")
                cr = getattr(f, "commissionReport", None)
                c = getattr(cr, "commission", None) if cr is not None else None
                com = coms.get(eid)
                if com is None and c is not None and getattr(cr, "execId", "") and 0 < float(c) < 1e9:
                    com = float(c)
                tm = getattr(e, "time", "") or getattr(f, "time", "")
                day = tm.astimezone(idozites.NY).date() if hasattr(tm, "astimezone") and getattr(tm, "tzinfo", None) \
                    else (tm.date() if hasattr(tm, "date") else None)
                out.append({"symbol": f.contract.symbol, "side": side, "shares": float(e.shares),
                            "price": float(e.price), "ref": ref, "kind": self.fill_kind(ref, side), "time": str(tm),
                            "date": str(day) if day else str(tm)[:10], "commission": com, "exec_id": eid})
            return out
        return self.job(fn, wait=60)

    def log_fills(self, fills: Optional[List[dict]] = None) -> int:
        """A teljesülések (díjjal) a bot/naplo/kotesek.csv-be. Egy teljesülést csak egyszer ír be (végrehajtás-
        azonosító, ennek híján dátum + papír + oldal + darab + ár). Vissza: az új sorok száma."""
        if self.dry:
            return 0
        fills = self.fills_since_yesterday() if fills is None else fills
        if not fills:
            return 0
        path = self.naplo / "kotesek.csv"
        seen = {r.get("exec_id") or "|".join(r.get(k, "") for k in ("datum", "papir", "oldal", "darab", "ar"))
                for r in self.read_fills()}
        new = not path.exists() or path.stat().st_size == 0
        self.naplo.mkdir(parents=True, exist_ok=True)
        n = 0
        with open(path, "w" if new else "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
            w = csv.writer(f, delimiter=";")
            if new:
                w.writerow(self.FILL_COLS)
            for fl in fills:
                row = [fl.get("date", ""), fl.get("time", ""), fl["symbol"], fl["side"], f"{fl['shares']:g}",
                       f"{fl['price']:.4f}", "" if fl.get("commission") is None else f"{fl['commission']:.4f}",
                       fl["kind"], fl["ref"], fl.get("exec_id", ""), ""]
                key = fl.get("exec_id") or "|".join(row[k] for k in (0, 2, 3, 4, 5))
                if key in seen:
                    continue
                seen.add(key)
                w.writerow(row)
                n += 1
        return n

    def read_fills(self) -> List[dict]:
        """A kötésnapló sorai; a sérült (csonka) sorokat kihagyja, a nem UTF-8 karaktereket kicseréli."""
        path = self.naplo / "kotesek.csv"
        try:
            with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
                rows = list(csv.DictReader(f, delimiter=";"))
        except OSError:
            return []
        need = ("datum", "papir", "oldal", "darab", "ar", "tipus", "ref")
        return [r for r in rows if all(isinstance(r.get(k), str) for k in need)]

    def annotate_closes(self, plan: dict) -> None:
        """A tegnapi teljesülések mellé a tegnapi tényleges záróár (a csúszás méréséhez): a mai rutin adatában a tegnapi
        gyertya még nincs osztalékkal visszakorrigálva. Csak az üres "zaro" mezőket tölti ki."""
        if self.dry or not plan or not plan.get("data"):
            return
        path = self.naplo / "kotesek.csv"
        rows = self.read_fills()
        if not rows:
            return
        changed = False
        for r in rows:
            if r.get("zaro"):
                continue
            df = plan["data"].get(r["papir"])
            if df is None or not len(df) or str(df.index[-1].date()) != r["datum"]:
                continue
            r["zaro"] = f"{float(df['close'].iloc[-1]):.4f}"
            changed = True
        if changed:
            tmp = path.with_suffix(".tmp")
            with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=self.FILL_COLS, delimiter=";", extrasaction="ignore")
                w.writeheader()
                for r in rows:
                    w.writerow({k: r.get(k) or "" for k in self.FILL_COLS})
            tmp.replace(path)

    def after_close(self) -> None:
        """A zárás után 5 perccel a mai teljesülések (a záró aukció LOC-kötései) rögzítése: a TWS a végrehajtásokat
        alapból csak a mai napra adja vissza, így másnap már nem látszanának. Csak ha ma ment ki megbízás."""
        close = getattr(self, "close_dt", None)
        if self.dry or self.stopped() or not self.orders_sent or close is None:
            return
        target = close + dt.timedelta(minutes=5)
        if self.now() > target + dt.timedelta(minutes=40):
            return
        self.sleep_until(target)
        self._fills = None
        try:
            n = self.log_fills(self.fetch_executions())
        except Exception as e:
            log.warning("a zárás utáni teljesülések nem rögzíthetők: %s", self.srv._err(e))
            return
        days = self.mem.setdefault("fills_days", [])
        if str(self.day) not in days:
            days.append(str(self.day))
        del days[:-120]
        self.save_mem(self.mem)
        log.info("zárás után: %d új teljesülés rögzítve", n)

    def sent_orders(self, since: dt.date) -> List[Tuple[str, str]]:
        """A since óta beküldött LOC-megbízások (nap, azonosító): vétel, feltöltés, zárás - a napi állapotfájlokból."""
        out: List[Tuple[str, str]] = []
        for p in sorted(self.naplo.glob("20*-*-*.json")):
            try:
                d = dt.date.fromisoformat(p.stem)
            except ValueError:
                continue
            if since <= d < self.day:
                try:
                    refs = json.loads(p.read_text(encoding="utf-8")).get("refs") or []
                except (OSError, ValueError):
                    continue
                out += [(str(d), r) for r in refs if ("-VET" in r or "-ZAR" in r) and not r.endswith("-V")]
        return out

    def weekly_report(self) -> None:
        """Heti jelentés (a hét első futásakor, az előző hétről): a paper számla hozama az elmúlt héten és az indulás
        óta (az előző záróárakon), a szerver saját backtestje ugyanarra az időszakra és a SPY mellett, és a különbség
        okai: kötési ár, díj, ki nem teljesült megbízás, időzítés. Pár hét alatt nem a hozam a mérce, hanem a
        szabálykövetés."""
        srv = self.srv
        if self.dry or not self.plan:
            return
        week = "%d-W%02d" % self.day.isocalendar()[:2]
        start = self.mem.get("start")
        if self.mem.get("weekly_sent") == week or not start:
            return
        elog = {k: v for k, v in (self.mem.get("equity_log") or {}).items()
                if k >= start["date"] and v.get("eq_close") and v.get("asof")}
        if len(elog) < 2:
            return
        sday = dt.date.fromisoformat(start["date"])
        if (self.day - sday).days < 5:
            return
        keys = sorted(elog)
        cur = elog[keys[-1]]
        old = [k for k in keys[:-1] if elog[k]["asof"] <= str(dt.date.fromisoformat(cur["asof"]) - dt.timedelta(days=7))]
        prv = elog[old[-1] if old else keys[0]]
        tot = cur["eq_close"] / start["equity"] - 1
        L = [f"📊 HETI JELENTÉS ({self.day}; {srv.CFG.risk_profile}, paper)",
             f"Hozam az elmúlt héten ({prv['asof']} -> {cur['asof']} záró): számla "
             f"{self.pct(cur['eq_close'] / prv['eq_close'] - 1, 1, True)} | SPY (árfolyam) "
             f"{self.pct(cur['spy_close'] / prv['spy_close'] - 1, 1, True)}",
             f"Hozam az indulás ({start['date']}) óta ({cur['asof']} záró): számla {self.pct(tot, 1, True)} | SPY "
             f"{self.pct(cur['spy_close'] / start['spy'] - 1, 1, True)}"]
        plan = self.plan
        bt = None
        try:
            bt = srv.window_backtest(plan["data"], plan["uni"], equity_usd=float(start["equity"]), context=False,
                                     cfg=srv.CFG, start=sday)
        except Exception as e:
            L.append(f"A szerver backtestje nem futott: {srv._err(e)}")
        if bt and bt.get("ok"):
            L.append(f"A szerver backtestje ugyanerre az időszakra ({bt['start']} -> {bt['end']}, a szerver szabályaival, "
                     f"havi periódusokban): {self.pct(bt['live_total'], 1, True)} (díj {bt['fees']:.2f} USD) | a "
                     f"stratégia jele: {self.pct(bt['sig_total'], 1, True)}")
            L.append(f"Különbség (számla - backtest): {(tot - bt['live_total']) * 100:+.1f} pont".replace(".", ","))
        elif bt is not None:
            L.append(f"A szerver backtestje nem futott: {bt.get('reason')}")
        # a különbség okai
        fills = [r for r in self.read_fills() if r.get("datum", "") >= start["date"]]
        slip = fee = 0.0
        n_fee_est = n_slip = 0
        for r in fills:
            try:
                sh, px = float(r["darab"]), float(r["ar"])
            except ValueError:
                continue
            try:
                d = float(r["dij"]) if r.get("dij") else None
            except ValueError:
                d = None
            if d is not None and d > 0:
                fee += d
            else:
                fee += srv.commission_usd(sh, px)
                n_fee_est += 1
            if r.get("tipus") in ("vétel", "zárás") and r.get("zaro"):
                try:
                    slip += (px - float(r["zaro"])) * sh * (1 if r["oldal"] == "BUY" else -1)
                    n_slip += 1
                except ValueError:
                    pass
        days_ok = set(self.mem.get("fills_days") or [])
        sent = self.sent_orders(sday)
        filled_refs = {r.get("ref", "") for r in fills}
        checked = [(d, x) for d, x in sent if d in days_ok]
        unfilled = [x for d, x in checked if x not in filled_refs]
        L.append("A különbség okai:")
        L.append(f"- kötési ár: a vételek / zárások a napi záróárhoz képest összesen {slip:+.2f} USD"
                 + (" (drágább vétel / olcsóbb eladás)" if slip > 0.005 else " (kedvezőbb)" if slip < -0.005 else "")
                 + f" ({n_slip} kötés; a LOC a záró aukción teljesül, ott ez közel 0)")
        L.append(f"- díj: {fee:.2f} USD" + (f" ({n_fee_est} kötésnél becsült)" if n_fee_est else "")
                 + (f" | a backtestben {bt['fees']:.2f} USD" if bt and bt.get("ok") else ""))
        L.append(f"- ki nem teljesült megbízás: {len(unfilled)}"
                 + (" (" + ", ".join(sorted(unfilled)[:6]) + ")" if unfilled else "")
                 + (f" | {len(sent) - len(checked)} megbízás napjáról nincs zárás utáni rögzítés"
                    if len(checked) < len(sent) else ""))
        L.append("- időzítés: a backtest havi periódusokban számol (belépés a periódus elején, kilépés a végén), a bot "
                 "naponta dönt (vétel a tartási határon belül, feltöltés, piaci kiszállás) - a maradék különbség "
                 "főleg ebből jön")
        mkt = plan.get("market") or {}
        issues = plan.get("issues") or []
        L.append("Szabálykövetés: " + "; ".join([
            f"piaci szabály {'KINT' if mkt.get('out') else 'BENT' if mkt.get('known') else 'ismeretlen'}",
            f"vészfék {'BE' if (plan.get('ctx') or {}).get('kill') else 'ki'}",
            "minden pozíción van védő stop" if not issues else f"stopprobléma: {len(issues)}",
            f"beküldött LOC-megbízás az indulás óta: {len(sent)}"]))
        L.append("Pár hét alatt nem a hozam a mérce, hanem az, hogy a bot a szabályok szerint működik-e.")
        if self.tg.send("\n".join(L)) or not self.tg.ok:
            self.mem["weekly_sent"] = week

    def fills_since_yesterday(self) -> List[dict]:
        """Az előző kereskedési nap és a mai nap teljesülései: a tegnapiak a kötésnaplóból (a zárás utáni rögzítésből),
        a maiak (pl. ma elsült stop) az IB végrehajtási listájából."""
        if self._fills is not None:
            return self._fills
        prev = str(idozites.prev_trading_day(self.day))
        out, seen = [], set()
        try:
            live = self.fetch_executions()
        except Exception:
            live = []
        for fl in live:
            if fl.get("date", "") >= prev:
                out.append(fl)
                seen.add(fl.get("exec_id") or (fl["date"], fl["symbol"], fl["side"], fl["shares"], fl["price"]))
        for r in self.read_fills():
            if r["datum"] < prev:
                continue
            try:
                fl = {"symbol": r["papir"], "side": r["oldal"], "shares": float(r["darab"]), "price": float(r["ar"]),
                      "ref": r["ref"], "kind": r["tipus"], "time": r.get("ido", ""), "date": r["datum"],
                      "commission": float(r["dij"]) if r.get("dij") else None, "exec_id": r.get("exec_id", "")}
            except ValueError:
                continue
            key = fl["exec_id"] or (fl["date"], fl["symbol"], fl["side"], fl["shares"], fl["price"])
            if key not in seen:
                seen.add(key)
                out.append(fl)
        self._fills = out
        return self._fills

    def summary(self) -> str:
        srv = self.srv
        mode = "PRÓBAÜZEM (dry-run) - semmi nem lett beküldve" if self.dry else "paper számla"
        L = [f"IBKR paper bot - {self.day} ({srv.CFG.risk_profile}, {mode})"]
        if self.plan:
            L.append("Piaci rezsim: " + self.plan["reg"]["text"])
            L.append(self.market_line())
        perf = getattr(self, "perf", None)
        if perf:
            L.append(f"Hozam az indulás ({perf[0]}) óta: {self.pct(perf[1], 1, True)} | SPY (árfolyam): {self.pct(perf[2], 1, True)} "
                     f"| különbség: {(perf[1] - perf[2]) * 100:+.1f} pont".replace(".", ","))
        for n in self.notes:
            L.append(f"Megjegyzés: {n}")
        for a in self.alerts:
            L.append(f"⚠ {a}")
        groups = [("ZÁRÁS", "Zárások (LOC, a mai záróáron)"), ("VÉTEL", "Vételek (LOC + GTC védő stop)"),
                  ("FELTÖLTÉS", "Feltöltések"), ("STOP", "Pótolt védő stopok")]
        for kind, title in groups:
            its = [i for i in self.items if i.kind == kind]
            if not its:
                continue
            L.append(f"{title}:")
            for i in its:
                desc = i.order or (f"{i.qty} db" + (f" @ {i.limit:.2f}" if i.limit else "") +
                                   (f", stop {i.stop:.2f}" if i.stop else "") if i.qty else "")
                L.append(f"- {i.symbol}: {i.status}" + (f" | {desc}" if desc else "") + (f" | {i.why}" if i.why else ""))
        if not any(i.kind in ("ZÁRÁS", "VÉTEL", "FELTÖLTÉS") for i in self.items):
            L.append("Ma nem volt zárás vagy vétel.")
        skipped = [(sy, why) for sy, why in (self.plan or {}).get("skipped") or [] if why.startswith("megfizethetetlen")]
        if skipped:                      # kis számla: miért nem a rangsor első jelöltjét vette
            L.append("Kihagyott jelöltek (kis számla): " + "; ".join(f"{sy} - {why}" for sy, why in skipped[:5]))
        fills = self.fills_since_yesterday()
        if fills:
            L.append("Teljesülések (tegnap és ma; a tegnapiak a zárás utáni rögzítésből):")
            for f in fills:
                L.append(f"- {f['symbol']} {f['side']} {f['shares']:g} @ {f['price']:.2f} ({f['kind']})")
            stops = [f for f in fills if f["kind"] == "stop"]
            if stops:
                L.append("Elsült stopok: " + ", ".join(f"{f['symbol']} {f['shares']:g} @ {f['price']:.2f}" for f in stops))
        ctx = self.ctx_end or (self.plan or {}).get("ctx")
        if ctx:
            a, rk = ctx["acct"], ctx.get("risk") or {}
            eq = a.get("equity_usd") or 0.0
            L.append("Pozíciók:" if ctx["positions"] else "Pozíciók: nincs")
            for k, p in ctx["positions"].items():
                pnl = (f" ({(p['price'] / p['avg_cost'] - 1) * 100:+.1f}%)" if p.get("avg_cost") and p.get("price")
                       and p.get("sec") == "STK" else "")
                L.append(f"- {k}: {p['qty']:g} @ {srv._f(p['price'])} = {srv._f(p.get('value_usd'), 0)} USD{pnl}")
            L.append(f"Számla: {srv._f(eq, 0)} USD | napi eredmény {srv._pct(rk.get('day_ret'), 2)} "
                     f"({srv._f(ctx.get('daily_pnl'), 0)} USD) | csúcstól {srv._pct(rk.get('dd'), 1)} | "
                     f"vészfék: {'BE' if ctx.get('kill') else 'ki'}")
        return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="IBKR paper bot (csak paper számlán)")
    ap.add_argument("--dry-run", action="store_true", help="próbaüzem: mindent kiszámol, semmit nem küld be")
    ap.add_argument("--most", action="store_true", help="nem vár a New York-i célidőig")
    a = ap.parse_args(argv)
    cfg = telegram.load_config()
    tg = telegram.Telegram(cfg)
    today = dt.datetime.now(idozites.NY).date()
    setup_logging(today, cfg["token"] if cfg else None)
    lock = SingleInstance()
    if not lock.acquire():
        log.warning("már fut egy bot-példány (bot/bot.lock) - kilépek")
        return 1
    bot = None
    try:
        srv = load_server()
        bot = Bot(srv, tg, dry_run=a.dry_run, wait=not a.most)
        return bot.run()
    except BotAbort as e:
        log.error("LEÁLLÁS: %s", e)
        tg.send(f"⛔ IBKR paper bot LEÁLLT ({today}): {e}")
        return 2
    except Exception as e:
        log.error("váratlan hiba: %s", "".join(traceback.format_exception(type(e), e, e.__traceback__))[-2000:])
        tg.send(f"⛔ IBKR paper bot hiba ({today}): {type(e).__name__}: {e}")
        return 4
    finally:
        lock.release()


if __name__ == "__main__":
    sys.exit(main())
