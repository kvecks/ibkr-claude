"""A bot időzítése: New York-i kereskedési napok, rövidített napok, a célidő és a budapesti indulás.

Minden időpont időzónával (zoneinfo) számol: America/New_York és Europe/Budapest. A két ország nem ugyanakkor áll
át nyári időre (USA: március 2. vasárnapja / november 1. vasárnapja; EU: március és október utolsó vasárnapja), ezért
évente kb. 3 hétig a különbség 6 helyett 5 óra (pl. 2026. október 25. - november 1.: 15:40 New York = 20:40 Budapest).
A Feladatütemező minden hétköznap 15:35-kor (budapesti idő) indítja a botot; a bot kiszámolja a New York-i célidőt,
és addig vár."""
import datetime as dt
from typing import Optional, Tuple

try:
    from zoneinfo import ZoneInfo
    NY = ZoneInfo("America/New_York")
    BUD = ZoneInfo("Europe/Budapest")
except Exception as e:                       # Windows: pip install tzdata
    raise ImportError("A bothoz időzóna-adat kell (Windows alatt: pip install tzdata)") from e

# NYSE zárva (teljes nap). Forrás: a NYSE hivatalos naptára (2026-2028).
HOLIDAYS = {dt.date(*x) for x in [
    (2026, 1, 1), (2026, 1, 19), (2026, 2, 16), (2026, 4, 3), (2026, 5, 25), (2026, 6, 19), (2026, 7, 3),
    (2026, 9, 7), (2026, 11, 26), (2026, 12, 25),
    (2027, 1, 1), (2027, 1, 18), (2027, 2, 15), (2027, 3, 26), (2027, 5, 31), (2027, 6, 18), (2027, 7, 5),
    (2027, 9, 6), (2027, 11, 25), (2027, 12, 24),
    (2028, 1, 17), (2028, 2, 21), (2028, 4, 14), (2028, 5, 29), (2028, 6, 19), (2028, 7, 4), (2028, 9, 4),
    (2028, 11, 23), (2028, 12, 25)]}
# Rövidített napok (zárás 13:00 New York-i idő szerint).
EARLY_CLOSE = {dt.date(*x) for x in [(2026, 11, 27), (2026, 12, 24), (2027, 11, 26), (2028, 7, 3), (2028, 11, 24)]}
LAST_KNOWN_YEAR = 2028

NORMAL_CLOSE = dt.time(16, 0)
SHORT_CLOSE = dt.time(13, 0)
RUN_BEFORE_CLOSE = dt.timedelta(minutes=20)     # 15:40 (rövidített napon 12:40)
SEND_DEADLINE_BEFORE_CLOSE = dt.timedelta(minutes=15)   # a LOC megbízások legkésőbb 15:45-ig (12:45-ig) mennek ki


def is_trading_day(d: dt.date) -> bool:
    return d.weekday() < 5 and d not in HOLIDAYS


def close_time(d: dt.date) -> Optional[dt.time]:
    """A zárás New York-i ideje (None: nincs kereskedés)."""
    if not is_trading_day(d):
        return None
    return SHORT_CLOSE if d in EARLY_CLOSE else NORMAL_CLOSE


def ny_dt(d: dt.date, t: dt.time) -> dt.datetime:
    return dt.datetime.combine(d, t, tzinfo=NY)


def schedule(d: dt.date, close: Optional[dt.time] = None) -> Optional[Tuple[dt.datetime, dt.datetime, dt.datetime]]:
    """(célidő, beküldési határidő, zárás) időzónás datetime-ként a New York-i `d` napra; None, ha zárva.
    close: a zárás ideje, ha az IB (liquidHours) mást mond, mint a naptár."""
    c = close or close_time(d)
    if c is None:
        return None
    cl = ny_dt(d, c)
    return cl - RUN_BEFORE_CLOSE, cl - SEND_DEADLINE_BEFORE_CLOSE, cl


def ny_date_of(now: dt.datetime) -> dt.date:
    return now.astimezone(NY).date()


def budapest(t: dt.datetime) -> dt.datetime:
    return t.astimezone(BUD)


def calendar_warning(d: dt.date) -> str:
    return (f"A beépített NYSE-naptár {LAST_KNOWN_YEAR}-ig ismeri az ünnepnapokat; {d.year}-ben az IB kereskedési órái "
            "döntenek (frissítsd a bot/idozites.py listáit)." if d.year > LAST_KNOWN_YEAR else "")


def prev_trading_day(d: dt.date) -> dt.date:
    p = d - dt.timedelta(days=1)
    while not is_trading_day(p):
        p -= dt.timedelta(days=1)
    return p


def plan_for(now: dt.datetime, close: Optional[dt.time] = None) -> dict:
    """Mit tegyen a bot most? now: időzónás datetime (bármely zónában).
    {"action": "zarva" | "var" | "fut" | "keso", "day": NY-nap, "target", "deadline", "close", "wait_s"}"""
    d = ny_date_of(now)
    s = schedule(d, close)
    if s is None:
        return {"action": "zarva", "day": d, "target": None, "deadline": None, "close": None, "wait_s": 0.0}
    target, deadline, cl = s
    if now >= deadline:
        act, wait = "keso", 0.0
    elif now < target:
        act, wait = "var", (target - now).total_seconds()
    else:
        act, wait = "fut", 0.0
    return {"action": act, "day": d, "target": target, "deadline": deadline, "close": cl, "wait_s": wait}


def ib_close_time(liquid_hours: str, d: dt.date) -> Optional[dt.time]:
    """Az IB liquidHours mezőjéből (pl. '20261127:0930-20261127:1300;...') a `d` napi zárás; None, ha nem derül ki
    (zárt napon is None - azt a naptár dönti el)."""
    key = d.strftime("%Y%m%d")
    for part in (liquid_hours or "").split(";"):
        part = part.strip()
        if not part.startswith(key) or part.endswith("CLOSED"):
            continue
        try:
            end = part.split("-")[1]
            hhmm = end.split(":")[1] if ":" in end else end
            return dt.time(int(hhmm[:2]), int(hhmm[2:4]))
        except (IndexError, ValueError):
            continue
    return None
