"""Indulás előtti ellenőrző a paper bothoz: minden pontra egy sor - OK, FIGY. (figyelmeztetés) vagy HIBA.

    python bot_preflight.py                    # teljes ellenőrzés, Telegram-tesztüzenettel
    python bot_preflight.py --nincs-uzenet     # tesztüzenet nélkül
    python bot_preflight.py --nincs-tws        # TWS / IB Gateway nélkül (port, számla és élő adat kimarad)

Ellenőrzi:
  - a paper portot (7497 TWS / 4002 IB Gateway) és hogy a számla 'DU' kezdetű (paper);
  - a Telegramot: megvan-e a token és a chat-azonosító, kimegy-e a tesztüzenet - csak a beállított chatre -, a bot
    nem olvas és nem válaszol bejövő üzenetre (idegen chatnek sem), és a token nincs a gitben;
  - a SPY- és a tagsági (S&P 500) adat elérhetőségét és frissességét;
  - a piaci szabály és a vészfék (kill switch) állapotát;
  - az aktív profilt (figyelmeztet, ha nem lendulet - a profilt a chatben, jelszóval állítod);
  - az időzítést: budapesti idő, amerikai tőzsdenap, ünnepnap / rövidített nap, a Feladatütemező feladata;
  - hogy a naplómappák írhatók, és van szabad lemezhely.
Kilépési kód: 0 = nincs HIBA, 1 = van legalább egy HIBA. A jelszót nem kéri és nem használja.
"""
import argparse
import datetime as dt
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent
BOT = ROOT / "bot"
sys.path.insert(0, str(BOT))
import idozites  # noqa: E402
import telegram  # noqa: E402

OK, FIGY, HIBA = "OK", "FIGY.", "HIBA"
Result = Tuple[str, str]
MIN_FREE_GB = 1.0
TASK_NAME = "IBKR paper bot"


# --------------------------------------------------------------------------------------------- egyes ellenőrzések

def check_port(srv) -> Result:
    import ibkr_bot
    port = int(srv.CFG.port)
    if port in ibkr_bot.PAPER_PORTS:
        return OK, f"Port: {port} ({'TWS' if port == 7497 else 'IB Gateway'} paper)"
    return HIBA, f"Port: {port} - NEM paper port (csak 7497 vagy 4002); a bot így el sem indul"


def check_account(srv) -> Result:
    import ibkr_bot
    b = ibkr_bot.Bot(srv, telegram.Telegram({}, sender=lambda *a: {"ok": True}))
    try:
        acct = b.assert_paper()
    except ibkr_bot.BotAbort as e:
        return HIBA, f"Számla: {e}"
    except Exception as e:
        return HIBA, f"Számla: a TWS / IB Gateway nem érhető el ({srv._err(e)})"
    ids = [acct["account"]] if acct.get("account") else list(acct.get("account_ids") or [])
    eq = acct.get("equity_usd")
    return OK, f"Számla: {', '.join(ids)} (paper)" + (f", számlaérték {eq:,.0f} USD".replace(",", " ") if eq else "")


def check_telegram(cfg: Optional[dict], send: bool, sender=None, now: Optional[dt.datetime] = None) -> List[Result]:
    out: List[Result] = []
    if not cfg or not cfg.get("token") or not cfg.get("chat_id"):
        return [(HIBA, "Telegram: nincs beállítva (bot/telegram.local.json) - futtasd: python bot/telegram_beallitas.py")]
    chat = str(cfg["chat_id"])
    if send:
        tg = telegram.Telegram(cfg, sender=sender)
        seen: List[str] = []
        real = tg.sender

        def spy(token, method, d):                  # ellenőrzés: csak a beállított chatre megy
            seen.append(str(d.get("chat_id")))
            return real(token, method, d)
        tg.sender = spy
        when = (now or dt.datetime.now(idozites.BUD)).strftime("%Y-%m-%d %H:%M")
        ok = tg.send(f"✅ IBKR paper bot - indulás előtti ellenőrzés ({when}): a Telegram működik. Ezt az üzenetet "
                     "csak a beállított chat kapja.")
        if not ok:
            out.append((HIBA, "Telegram: a tesztüzenet NEM ment ki (rossz token / chat-azonosító, vagy nincs hálózat)"))
        elif set(seen) != {chat}:
            out.append((HIBA, f"Telegram: az üzenet nem csak a beállított chatre ment ({', '.join(sorted(set(seen)))})"))
        else:
            out.append((OK, f"Telegram: a tesztüzenet kiment, csak a beállított chatre ({chat})"))
    else:
        out.append((OK, f"Telegram: token és chat-azonosító megvan ({chat}); tesztüzenet kihagyva"))
    src = (BOT / "ibkr_bot.py").read_text(encoding="utf-8")
    if "getUpdates" in src or "get_updates" in src:
        out.append((HIBA, "Telegram: a bot kódja bejövő üzeneteket olvas - ennek nem szabadna"))
    else:
        out.append((OK, "Telegram: a bot nem olvas és nem válaszol bejövő üzenetre (idegen chatnek sem), csak küld"))
    out.append(check_token_not_in_git())
    return out


def check_token_not_in_git() -> Result:
    rel = "bot/telegram.local.json"
    try:
        inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=ROOT, capture_output=True,
                                timeout=20)
        if inside.returncode != 0 or inside.stdout.decode("utf-8", "replace").strip() != "true":
            return FIGY, "Telegram-token: a mappa nem git-munkapéldány, nem tudom ellenőrizni (a token maradjon helyi)"
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=ROOT, capture_output=True,
                                 timeout=20).returncode == 0
        ignored = subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT, capture_output=True,
                                 timeout=20).returncode == 0
    except Exception:
        return FIGY, "Telegram-token: a git nem futtatható, nem tudom ellenőrizni, hogy a token nincs-e a gitben"
    if tracked:
        return HIBA, f"Telegram-token: a {rel} a gitben van! Töröld a gitből (git rm --cached), és cserélj tokent"
    if not ignored:
        return HIBA, f"Telegram-token: a {rel} nincs a .gitignore-ban"
    return OK, f"Telegram-token: a {rel} nincs a gitben (.gitignore)"


def load_spy(srv, use_ib: bool = True):
    """A SPY napi gyertyái (a TWS-ből, ennek híján a Yahoo-ról); None, ha nem tölthető le."""
    try:
        data, _ = srv.load_prices([srv.BENCH], use_ib=use_ib)
        return data.get(srv.BENCH)
    except Exception:
        return None


def check_data(srv, today: Optional[dt.date] = None, spy=None) -> List[Result]:
    """A SPY frissessége ugyanaz a mérce, mint a bot adatellenőrzésénél: a tegnapi (előző kereskedési napi) gyertya
    kell, különben a bot aznap nem kereskedik."""
    out: List[Result] = []
    today = today or dt.datetime.now(idozites.NY).date()
    df = load_spy(srv) if spy is None else spy
    if df is not None and len(df):
        last = df.index[-1].date()
        want = idozites.prev_trading_day(today)
        if len(df) < 400:
            out.append((HIBA, f"SPY-adat: csak {len(df)} nap (a piaci szabályhoz legalább 400 kell)"))
        elif last < want:
            out.append((HIBA, f"SPY-adat: az utolsó gyertya {last}, a {want}-i hiányzik - a bot ma nem kereskedne"))
        else:
            out.append((OK, f"SPY-adat: {len(df)} nap, utolsó lezárt gyertya {last}"))
    else:
        out.append((HIBA, "SPY-adat: nem tölthető le / nincs"))
    try:
        uni, src = srv.get_dynamic_universe()
        n = len(uni)
        if n >= 400:
            out.append((OK, f"Tagsági adat: {src} - {n} papír"))
        else:
            out.append((FIGY, f"Tagsági adat: csak {n} papír ({src}) - a bot a tartalék listával is fut, de nem az "
                              "S&P 500 teljes univerzumán"))
    except Exception as e:
        out.append((HIBA, f"Tagsági adat: nem érhető el ({srv._err(e)})"))
    return out


def check_market(srv, spy=None, tws: bool = True) -> Result:
    """A piaci szabály állapota - csak olvas (nem írja a state/market_exit.json-t és a naplót)."""
    if not srv.CFG.market_exit:
        return FIGY, "Piaci szabály: a 2. lépcső (válságvédelem) KI van kapcsolva (IBKR_MARKET_EXIT=0)"
    if spy is None:
        spy = load_spy(srv, use_ib=tws)
    if spy is None or not len(spy):
        return ((HIBA, "Piaci szabály: nincs SPY-adat - ilyenkor a bot nem vesz") if tws else
                (FIGY, "Piaci szabály: TWS nélkül nincs SPY-adat, nem ellenőrizhető"))
    try:
        m = srv.market_exit_state({srv.BENCH: spy}, record=False)
    except Exception as e:
        return HIBA, f"Piaci szabály: nem számolható ({srv._err(e)})"
    if not m.get("known"):
        return HIBA, f"Piaci szabály: ISMERETLEN ({m.get('warn') or 'kevés vagy elavult adat'}) - ilyenkor a bot nem vesz"
    return OK, srv.market_exit_text(m)


def check_kill(srv) -> Result:
    if srv.kill_active():
        return FIGY, ("Vészfék: AKTÍV - a bot nem vesz (a zárások és a stopok mennek). Kikapcsolni csak te tudod, a "
                      "jelszóval, ha nincs technikai hiba és a piaci szabály BENT")
    return OK, "Vészfék: ki"


def check_profile(srv) -> Result:
    import ibkr_bot
    w = ibkr_bot.profile_warning(srv)
    if w:
        return FIGY, "Profil: " + w
    return OK, f"Profil: {srv.CFG.risk_profile} (a bot erre van tervezve)"


def check_timing(now: Optional[dt.datetime] = None, task_query: Optional[Callable[[], Optional[bool]]] = None
                 ) -> List[Result]:
    out: List[Result] = []
    now = now or dt.datetime.now(idozites.BUD)
    bud = idozites.budapest(now)
    ny_day = idozites.ny_date_of(now)
    warn = idozites.calendar_warning(ny_day)
    if warn:
        out.append((FIGY, f"Naptár: {warn}"))
    nxt = ny_day
    for _ in range(10):
        if idozites.is_trading_day(nxt):
            break
        nxt += dt.timedelta(days=1)
    sch = idozites.schedule(nxt, idozites.close_time(nxt))
    if sch:
        target, deadline, close = sch
        what = "ma" if nxt == ny_day else f"a következő tőzsdenap: {nxt}"
        out.append((OK, f"Időzítés: {what} amerikai tőzsdenap, zárás {idozites.budapest(close):%H:%M} Budapest "
                        f"({close:%H:%M} New York); a bot {idozites.budapest(target):%H:%M}-kor dönt, a megbízások "
                        f"{idozites.budapest(deadline):%H:%M}-ig mennek ki"
                        + (" - RÖVIDÍTETT NAP" if idozites.close_time(nxt) != idozites.NORMAL_CLOSE else "")))
        if nxt != ny_day:
            out.append((OK, f"Időzítés: ma ({ny_day}) nincs kereskedés (hétvége vagy amerikai ünnep)"))
    else:
        out.append((HIBA, "Időzítés: a következő 10 napban nincs tőzsdenap a naptár szerint"))
    if not (dt.time(15, 30) <= bud.time() <= dt.time(22, 15)):     # 22:15: a zárás utáni rögzítéssel együtt
        out.append((OK, f"Gép ideje: {bud:%H:%M} Budapest (a bot 15:30 és 22:15 között fut; most a sávon kívül)"))
    else:
        out.append((OK, f"Gép ideje: {bud:%H:%M} Budapest (a bot működési sávjában: 15:30-22:15)"))
    has = (task_query or query_task)()
    if has is None:
        out.append((OK, "Feladatütemező: nem Windows - a feladatot itt nem ellenőrzöm"))
    elif has:
        out.append((OK, f"Feladatütemező: a '{TASK_NAME}' feladat megvan"))
    else:
        out.append((FIGY, f"Feladatütemező: nincs '{TASK_NAME}' feladat - telepítés: powershell -ExecutionPolicy "
                          "Bypass -File bot\\telepites.ps1 -DryRun"))
    return out


def query_task() -> Optional[bool]:
    if os.name != "nt":
        return None
    try:
        return subprocess.run(["schtasks", "/Query", "/TN", TASK_NAME], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def check_dirs(srv, naplo: Optional[Path] = None, disk=shutil.disk_usage) -> List[Result]:
    out: List[Result] = []
    for name, d in (("Napló", naplo or BOT / "naplo"), ("Szerver-állapot", Path(srv.STATE_DIR))):
        try:
            d.mkdir(parents=True, exist_ok=True)
            probe = d / ".preflight_iras_proba"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            out.append((OK, f"{name}: {d} írható"))
        except OSError as e:
            out.append((HIBA, f"{name}: {d} NEM írható ({e})"))
    try:
        free = disk(str(naplo or BOT)).free / 1e9
        out.append((OK if free >= MIN_FREE_GB else HIBA, f"Lemezhely: {free:.1f} GB szabad"
                    + ("" if free >= MIN_FREE_GB else f" (legalább {MIN_FREE_GB:g} GB kell)")))
    except OSError as e:
        out.append((FIGY, f"Lemezhely: nem kérdezhető le ({e})"))
    return out


# --------------------------------------------------------------------------------------------- futtatás

def run_checks(srv, cfg: Optional[dict], send: bool = True, tws: bool = True, sender=None,
               now: Optional[dt.datetime] = None, task_query=None, naplo: Optional[Path] = None) -> List[Result]:
    res: List[Result] = [check_port(srv)]
    if tws:
        res.append(check_account(srv))
    res += check_telegram(cfg, send, sender, now)
    spy = load_spy(srv, use_ib=tws)
    if tws:
        res += check_data(srv, idozites.ny_date_of(now) if now else None, spy=spy)
    res += [check_market(srv, spy, tws), check_kill(srv), check_profile(srv)]
    res += check_timing(now, task_query)
    res += check_dirs(srv, naplo)
    return res


def report(res: List[Result]) -> str:
    L = [f"{st:<6} {txt}" for st, txt in res]
    n = {k: sum(1 for st, _ in res if st == k) for k in (OK, FIGY, HIBA)}
    L.append(f"\nÖsszesen: {n[OK]} OK, {n[FIGY]} figyelmeztetés, {n[HIBA]} hiba"
             + (" - a bot így NE induljon" if n[HIBA] else " - a bot indulhat (paper)"))
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--nincs-uzenet", action="store_true", help="Telegram-tesztüzenet nélkül")
    ap.add_argument("--nincs-tws", action="store_true", help="TWS / IB Gateway és élő adat nélkül")
    a = ap.parse_args(argv)
    import ibkr_bot
    print(f"IBKR paper bot - indulás előtti ellenőrzés ({dt.datetime.now(idozites.BUD):%Y-%m-%d %H:%M} Budapest)\n")
    srv = ibkr_bot.load_server()
    res = run_checks(srv, telegram.load_config(), send=not a.nincs_uzenet, tws=not a.nincs_tws)
    print(report(res))
    try:
        srv._IB_POOL.shutdown(wait=False)
    except Exception:
        pass
    return 1 if any(st == HIBA for st, _ in res) else 0


if __name__ == "__main__":
    sys.exit(main())
