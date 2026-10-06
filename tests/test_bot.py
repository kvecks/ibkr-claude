"""A paper bot tesztjei IB és hálózat nélkül (hamis IB, szintetikus adat, hamis Telegram, léptethető óra)."""
import csv
import datetime as dt
import json
import logging
import sys

import pytest

from conftest import ROOT, install_fake
import fake_ib
import szintetikus

sys.path.insert(0, str(ROOT / "bot"))
import ibkr_bot  # noqa: E402
import idozites  # noqa: E402
import telegram  # noqa: E402

BUD, NY = idozites.BUD, idozites.NY
TOKEN = "123456:TITKOS-teszt-token"


class Clock:
    """Közös óra a botnak és a szervernek: a sleep előrébb állítja (a tesztek nem várnak)."""

    def __init__(self, t: dt.datetime):
        self.t = t

    def now(self):
        return self.t

    def sleep(self, s):
        self.t = self.t + dt.timedelta(seconds=float(s))

    def ny_naive(self):
        return self.t.astimezone(NY).replace(tzinfo=None)


class Sent:
    def __init__(self):
        self.msgs = []

    def __call__(self, token, method, data):
        self.msgs.append(data["text"])
        return {"ok": True}


@pytest.fixture
def botenv(load_server, tmp_path):
    def _make(day=dt.date(2026, 10, 14), at="15:35", profile="lendulet", dry=False, port="7497", account="DU1234567",
              equity=20_000.0, spy="bika", env=None, **kw):
        srv = load_server(env={"IBKR_PORT": port, **(env or {})})
        ibkr_bot.configure_server(srv, profile)
        h, m = map(int, at.split(":"))
        clock = Clock(dt.datetime.combine(day, dt.time(h, m), tzinfo=BUD))
        data = szintetikus.market(srv.FALLBACK_UNIVERSE, idozites.prev_trading_day(day), spy=spy)
        ib = fake_ib.FakeIB(account=account, equity=equity, today=day,
                            prices={s: szintetikus.last_close(data, s) for s in data}, **kw)
        install_fake(srv, ib, clock.ny_naive())
        srv.ny_now = clock.ny_naive
        szintetikus.write_cache(srv, data)
        sent = Sent()
        tg = telegram.Telegram({"token": TOKEN, "chat_id": "42"}, sender=sent)
        bot = ibkr_bot.Bot(srv, tg, dry_run=dry, now_fn=clock.now, sleep_fn=clock.sleep,
                           stop_file=tmp_path / "STOP", naplo=tmp_path / "naplo")
        return bot, ib, sent, clock, data
    return _make


# ---------------- időzítés

@pytest.mark.parametrize("nap, akcio, budapest_cel", [
    (dt.date(2026, 10, 23), "var", "21:40"),        # normál: 6 óra különbség
    (dt.date(2026, 10, 26), "var", "20:40"),        # EU már téli időben, USA még nyáriban (okt. 25 - nov. 1.)
    (dt.date(2026, 11, 2), "var", "21:40"),         # USA is átállt
    (dt.date(2026, 3, 9), "var", "20:40"),          # USA már nyári időben, EU még nem (márc. 8 - 29.)
    (dt.date(2026, 3, 30), "var", "21:40"),
    (dt.date(2026, 11, 27), "var", "18:40"),        # rövidített nap (13:00 zárás): 12:40 New York
    (dt.date(2026, 12, 24), "var", "18:40"),
    (dt.date(2026, 11, 26), "zarva", None),         # hálaadás
    (dt.date(2026, 12, 25), "zarva", None),
    (dt.date(2026, 10, 24), "zarva", None),         # szombat
])
def test_idozites(nap, akcio, budapest_cel):
    p = idozites.plan_for(dt.datetime.combine(nap, dt.time(15, 35), tzinfo=BUD))
    assert p["action"] == akcio
    if budapest_cel:
        assert idozites.budapest(p["target"]).strftime("%H:%M") == budapest_cel
        assert p["deadline"] - p["target"] == dt.timedelta(minutes=5)
        assert p["deadline"].astimezone(NY).strftime("%H:%M") in ("15:45", "12:45")


def test_idozites_keso_es_ib_zaras():
    late = dt.datetime(2026, 10, 14, 21, 46, tzinfo=BUD)          # 15:46 New York
    assert idozites.plan_for(late)["action"] == "keso"
    now = dt.datetime(2026, 10, 14, 21, 41, tzinfo=BUD)
    assert idozites.plan_for(now)["action"] == "fut"
    # ha az IB rövidített napot jelez, ami nincs a naptárban
    t = idozites.ib_close_time("20261014:0930-20261014:1300;20261015:0930-20261015:1600", dt.date(2026, 10, 14))
    assert t == dt.time(13, 0)
    assert idozites.plan_for(dt.datetime(2026, 10, 14, 15, 35, tzinfo=BUD), t)["target"].astimezone(NY).hour == 12


# ---------------- egy teljes nap

def _orders(ib, kind=None, action=None):
    return [t for t in ib.placed if (kind is None or t.order.orderType == kind) and (action is None or t.order.action == action)]


def test_normal_nap_loc_vetel_bracket(botenv, tmp_path):
    bot, ib, sent, clock, data = botenv()
    when = []
    orig = ib.placeOrder

    def place(c, o):
        when.append(clock.now().astimezone(NY).strftime("%H:%M"))
        return orig(c, o)
    ib.placeOrder = place
    assert bot.run() == 0
    assert when and all(w == "15:40" for w in when)                    # megvárta a célidőt, és akkor küldött
    assert clock.now().astimezone(NY).strftime("%H:%M") == "16:05"     # a zárás után rögzítette a teljesüléseket
    buys = _orders(ib, "LOC", "BUY")
    assert len(buys) == 3
    for t in buys:
        assert t.order.orderRef == f"BOT-20261014-{t.contract.symbol}-VET"
        assert t.order.transmit is False and t.order.tif == "DAY"
        kids = [c for c in ib.placed if c.order.parentId == t.order.orderId]
        assert len(kids) == 1 and kids[0].order.orderType == "STP" and kids[0].order.tif == "GTC"
        last = szintetikus.last_close(data, t.contract.symbol)
        assert t.order.lmtPrice <= last * 1.0105
    msg = sent.msgs[-1]
    assert "IBKR paper bot - 2026-10-14 (lendulet, paper számla)" in msg and "Vételek" in msg
    assert (tmp_path / "naplo" / "donesek.csv").exists()
    rows = list(csv.reader(open(tmp_path / "naplo" / "donesek.csv", encoding="utf-8-sig"), delimiter=";"))
    assert rows[0] == ibkr_bot.CSV_COLS and len(rows) >= 4
    st = bot.srv.load_state()
    assert st["trades"] == 3                                           # ugyanaz a napi számláló, mint a chatben


def test_ujrainditas_utan_nem_kuld_ketszer(botenv):
    bot, ib, sent, clock, data = botenv()
    bot.run()
    n = len(ib.placed)
    bot2 = ibkr_bot.Bot(bot.srv, bot.tg, now_fn=clock.now, sleep_fn=clock.sleep, stop_file=bot.stop_file,
                        naplo=bot.naplo)
    bot2.run()
    assert len(ib.placed) == n
    assert all(i.status in ("már beküldve", "kihagyva") for i in bot2.items if i.kind == "VÉTEL"), bot2.items


def test_zaras_loc_a_stop_torlesevel(botenv):
    bot, ib, sent, clock, data = botenv(day=dt.date(2026, 10, 5))  # havi forduló
    srv = bot.srv
    uni = srv.FALLBACK_UNIVERSE
    rank = srv.rank_universe({s: d for s, d in data.items() if s in uni}, uni)
    weak = list(srv.eligible_rank(rank)["symbol"])[-1]
    px = szintetikus.last_close(data, weak)
    ib.add_position(weak, 10, avg_cost=px)
    stop = ib.add_stop(weak, 10, round(px * 0.55, 2))
    bot.run()
    sells = _orders(ib, "LOC", "SELL")
    assert [t.contract.symbol for t in sells] == [weak]
    assert sells[0].order.totalQuantity == 10 and sells[0].order.orderRef == f"BOT-20261005-{weak}-ZAR"
    assert sells[0].order.lmtPrice < px
    assert stop.orderStatus.status == "Cancelled"
    # a LOC eladás mellett új védő stop él ugyanabban az OCA-csoportban (ha a LOC nem teljesül, a stop megmarad)
    oca = [t for t in ib.placed if t.order.orderRef == f"BOT-20261005-{weak}-ZAR-V"]
    assert len(oca) == 1 and oca[0].order.orderType == "STP" and oca[0].order.totalQuantity == 10
    assert oca[0].order.ocaGroup == sells[0].order.ocaGroup != ""
    assert oca[0].order.auxPrice == pytest.approx(round(px * 0.55, 2))
    assert not [t for t in ib.placed if t.order.orderRef.endswith("-STOP")]   # nem tesz mellé még egy stopot
    assert "Zárások" in sent.msgs[-1]
    ib.auction({weak: px * 0.9})                                      # a záróár a limit alatt: a LOC nem teljesül
    assert sells[0].orderStatus.status == "Cancelled" and oca[0].orderStatus.status == "PreSubmitted"
    assert ib.positions_[weak]["qty"] == 10


def test_paper_zar_port(botenv):
    bot, ib, sent, clock, data = botenv(port="7496")
    with pytest.raises(ibkr_bot.BotAbort, match="NEM PAPER PORT"):
        bot.run()
    assert not ib.placed


def test_paper_zar_szamla(botenv):
    bot, ib, sent, clock, data = botenv(account="U7654321")
    with pytest.raises(ibkr_bot.BotAbort, match="NEM PAPER SZÁMLA"):
        bot.run()
    assert not ib.placed


def test_eles_kapcsolo_nincs(botenv, monkeypatch):
    """Az IBKR_ALLOW_LIVE=YES a botnál nem kapcsol be semmit (a gateway éles portján sem)."""
    monkeypatch.setenv("IBKR_ALLOW_LIVE", "YES")
    bot, ib, sent, clock, data = botenv(port="4001")
    with pytest.raises(ibkr_bot.BotAbort):
        bot.run()
    assert not ib.placed


def test_vészfék_mellett_nincs_vetel_de_zaras_es_stop_van(botenv):
    bot, ib, sent, clock, data = botenv(day=dt.date(2026, 10, 5))
    srv = bot.srv
    uni = srv.FALLBACK_UNIVERSE
    rank = srv.rank_universe({s: d for s, d in data.items() if s in uni}, uni)
    order = list(srv.eligible_rank(rank)["symbol"])
    weak, strong = order[-1], order[0]
    for s in (weak, strong):
        ib.add_position(s, 10, avg_cost=szintetikus.last_close(data, s))
    ib.add_stop(weak, 10, round(szintetikus.last_close(data, weak) * 0.55, 2))   # a strong-nak nincs stopja
    srv.activate_kill_file("teszt")
    bot.run()
    assert not _orders(ib, None, "BUY")
    assert [t.contract.symbol for t in _orders(ib, "LOC", "SELL")] == [weak]
    stops = [t for t in ib.placed if t.order.orderType == "STP" and t.order.orderRef.endswith("-STOP")]
    assert [t.contract.symbol for t in stops] == [strong] and stops[0].order.tif == "GTC"
    assert any("VÉSZFÉK" in m for m in sent.msgs)                    # azonnali jelzés


def test_hianyzo_stop_potlasa(botenv):
    bot, ib, sent, clock, data = botenv()
    s = "NVDA"
    px = szintetikus.last_close(data, s)
    ib.add_position(s, 7, avg_cost=px * 0.9)
    bot.run()
    stops = [t for t in ib.placed if t.order.orderType == "STP" and t.order.parentId == 0]
    assert len(stops) == 1 and stops[0].order.totalQuantity == 7
    assert stops[0].order.orderRef == "BOT-20261014-NVDA-STOP"
    assert stops[0].order.auxPrice == pytest.approx(bot.srv._px(px * 0.9 * 0.55), abs=0.02)
    assert "Pótolt védő stopok" in sent.msgs[-1]


def test_adat_spy_nem_friss(botenv):
    bot, ib, sent, clock, data = botenv()
    spy = data["SPY"].iloc[:-3]
    spy.to_csv(bot.srv._cache_path("SPY"))
    bot.run()
    assert not [t for t in ib.placed if t.order.orderType == "LOC"]
    assert any("ADATPROBLÉMA" in m and "SPY" in m for m in sent.msgs)


def test_adat_hianyzo_arak(botenv):
    bot, ib, sent, clock, data = botenv()
    gone = sorted(bot.srv.FALLBACK_UNIVERSE)[:6]                     # 6/50 = 12% > 10%
    for s in gone:
        bot.srv._cache_path(s).unlink()
    bot.run()
    assert not [t for t in ib.placed if t.order.orderType == "LOC"]
    assert any("ADATPROBLÉMA" in m and "nincs ár" in m for m in sent.msgs)


def test_adat_ugro_jelolt_kimarad(botenv):
    bot, ib, sent, clock, data = botenv()
    srv = bot.srv
    uni = srv.FALLBACK_UNIVERSE
    rank = srv.rank_universe({s: d for s, d in data.items() if s in uni}, uni)
    top = list(srv.eligible_rank(rank)["symbol"])[0]
    df = data[top].copy()
    df.iloc[-1, df.columns.get_loc("close")] *= 1.6
    df.to_csv(srv._cache_path(top))
    ib.prices[top] = float(df["close"].iloc[-1])
    bot.run()
    it = next(i for i in bot.items if i.symbol == top)
    assert it.status == "kihagyva" and "adatellenőrzés" in it.why
    assert top not in [t.contract.symbol for t in ib.placed]


def test_proba_uzem(botenv):
    bot, ib, sent, clock, data = botenv(dry=True)
    bot.run()
    assert not ib.placed
    msg = sent.msgs[-1]
    assert "PRÓBAÜZEM" in msg and msg.count("próbaüzem") >= 3


def test_stop_fajl(botenv):
    bot, ib, sent, clock, data = botenv()
    bot.stop_file.write_text("")
    bot.run()
    assert not ib.placed
    assert "STOP" in sent.msgs[-1]


def test_loc_nem_elerheto_piackepes_limit_a_hataridon(botenv):
    bot, ib, sent, clock, data = botenv(reject_loc=True)
    when = {}
    orig = ib.placeOrder

    def place(c, o):
        when[id(o)] = clock.now().astimezone(NY).strftime("%H:%M")
        return orig(c, o)
    ib.placeOrder = place
    bot.run()
    lmt = _orders(ib, "LMT", "BUY")
    assert all(when[id(t.order)] >= "15:45" for t in lmt)              # a határidőkor, nem előtte
    assert lmt, [t.order.orderType for t in ib.placed]
    assert clock.now().astimezone(NY).strftime("%H:%M") >= "15:45"
    assert all(t.order.orderRef.endswith("-VET-T") for t in lmt)
    assert len(lmt) == 3                                              # mindhárom vétel tartalékon ment ki
    assert len([t for t in ib.placed if t.order.orderType == "LOC"]) == 1   # az első elutasítás után nem próbálja újra
    assert not [t for t in ib.placed if t.order.orderType == "LOC" and t.orderStatus.status != "Inactive"]
    assert "piacképes limit" in sent.msgs[-1]


def test_napi_megbizas_limit(botenv, monkeypatch):
    monkeypatch.setattr(ibkr_bot, "MAX_ORDERS", 2)
    bot, ib, sent, clock, data = botenv()
    bot.run()
    assert len(_orders(ib, "LOC", "BUY")) == 2
    assert any("napi 2 megbízásos limit" in i.why for i in bot.items)


def test_vételi_keret_a_szamla_100_szazaleka(botenv, monkeypatch):
    monkeypatch.setattr(ibkr_bot, "MAX_BUY_FRAC", 0.5)
    bot, ib, sent, clock, data = botenv()
    bot.run()
    tot = sum(t.order.totalQuantity * t.order.lmtPrice for t in _orders(ib, "LOC", "BUY"))
    assert tot <= 0.5 * 20_000 + 1e-6


def test_chat_profilja_es_javaslatai_erintetlenek(botenv):
    bot, ib, sent, clock, data = botenv(profile="lendulet")
    srv = bot.srv
    srv.ensure_dirs()
    chat_props = srv.STATE_DIR / "last_proposals.json"
    chat_props.write_text('{"items": []}', encoding="utf-8")
    srv.PROFILE_FILE.write_text(json.dumps({"profile": "mag"}), encoding="utf-8")
    bot.run()
    assert json.loads(srv.PROFILE_FILE.read_text(encoding="utf-8"))["profile"] == "mag"
    assert chat_props.read_text(encoding="utf-8") == '{"items": []}'
    assert srv.CFG.risk_profile == "lendulet"


# ---------------- Telegram, napló, egy példány

def test_telegram_osszefoglalo_es_darabolas():
    long = "\n".join(f"sor {k} " + "x" * 80 for k in range(200))
    parts = telegram.split(long)
    assert all(len(p) <= telegram.MAX_LEN for p in parts) and "".join(parts).count("sor ") == 200
    s = Sent()
    tg = telegram.Telegram({"token": TOKEN, "chat_id": "42"}, sender=s)
    assert tg.send(long) and len(s.msgs) == len(parts)
    assert not telegram.Telegram(None).send("x")                      # beállítás nélkül nem küld, nem dob kivételt

    def boom(*a, **k):
        raise OSError(f"https://api.telegram.org/bot{TOKEN}/sendMessage: kapcsolódási hiba")
    assert telegram.Telegram({"token": TOKEN, "chat_id": "1"}, sender=boom).send("x") is False


def test_token_soha_nincs_a_naploban(tmp_path, caplog):
    rec = logging.LogRecord("ibkr_bot", logging.WARNING, __file__, 1, "hiba: %s", (f"url .../bot{TOKEN}/x",), None)
    f = ibkr_bot._Mask(TOKEN)
    f.filter(rec)
    assert TOKEN not in rec.getMessage() and "TITKOS" not in rec.getMessage() and "***" in rec.getMessage()
    assert telegram.mask(f"x {TOKEN} y", TOKEN) == "x *** y"


def test_naplofajl_nem_tartalmaz_tokent(botenv, tmp_path, monkeypatch):
    monkeypatch.setattr(ibkr_bot, "NAPLO", tmp_path / "naplo")
    path = ibkr_bot.setup_logging(dt.date(2026, 10, 14), TOKEN)
    ibkr_bot.log.warning("telegram hiba: https://api.telegram.org/bot%s/sendMessage", TOKEN)
    for h in ibkr_bot.log.handlers:
        h.flush()
    txt = path.read_text(encoding="utf-8")
    assert "telegram hiba" in txt and TOKEN not in txt and "TITKOS" not in txt


def test_egy_peldany(tmp_path):
    a, b = ibkr_bot.SingleInstance(tmp_path / "bot.lock"), ibkr_bot.SingleInstance(tmp_path / "bot.lock")
    assert a.acquire()
    assert not b.acquire()
    a.release()
    assert b.acquire()
    b.release()


def test_gitignore_vedi_a_tokent():
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "bot/telegram.local.json" in gi


def test_main_nem_paper_szamla_telegram_es_kilepes(botenv, monkeypatch, tmp_path):
    """A teljes indítás (main): nem paper számlán azonnal leáll, semmit nem küld be, és Telegramon jelez."""
    bot, ib, sent, clock, data = botenv(account="U7654321")
    monkeypatch.setattr(ibkr_bot, "NAPLO", tmp_path / "naplo")
    monkeypatch.setattr(ibkr_bot, "LOCK_FILE", tmp_path / "bot.lock")
    monkeypatch.setattr(ibkr_bot, "load_server", lambda: bot.srv)
    monkeypatch.setattr(ibkr_bot.telegram, "load_config", lambda: {"token": TOKEN, "chat_id": "42"})
    monkeypatch.setattr(ibkr_bot.telegram, "_post", sent)
    real = ibkr_bot.Bot

    class B(real):
        def __init__(self, srv, tg, dry_run=False, wait=True):
            tg.sender = sent
            super().__init__(srv, tg, dry_run=dry_run, now_fn=clock.now, sleep_fn=clock.sleep,
                             stop_file=tmp_path / "STOP", naplo=tmp_path / "naplo", wait=wait)
    monkeypatch.setattr(ibkr_bot, "Bot", B)
    assert ibkr_bot.main(["--dry-run"]) == 2
    assert not ib.placed
    assert any("LEÁLLT" in m and "NEM PAPER SZÁMLA" in m for m in sent.msgs)
    logs = list((tmp_path / "naplo").glob("*.log"))
    assert logs and "NEM PAPER SZÁMLA" in logs[0].read_text(encoding="utf-8")
    assert all(TOKEN not in f.read_text(encoding="utf-8") for f in logs)


def test_telegram_chat_azonosito():
    import telegram_beallitas
    upd = {"result": [{"message": {"chat": {"id": 11, "first_name": "Anna"}}},
                      {"message": {"chat": {"id": 22, "first_name": "Béla"}}}]}
    assert telegram_beallitas.chat_ids(upd) == [(22, "Béla"), (11, "Anna")]
    assert telegram_beallitas.chat_ids({"result": []}) == []


def test_tws_nem_erheto_el(botenv):
    bot, ib, sent, clock, data = botenv()

    def down(fn, wait=None, **kw):
        raise ConnectionRefusedError("a TWS nem fut (teszt)")
    bot.srv.ib_job = down
    with pytest.raises(ibkr_bot.BotAbort, match="TWS / IB Gateway nem érhető el"):
        bot.run()
    assert clock.now().astimezone(NY).strftime("%H:%M") == "15:40"   # a célidőig percenként újrapróbálta


def test_teljesules_utan_ujrainditva_sem_kuld_ujra_es_masnap_jelenti(botenv):
    bot, ib, sent, clock, data = botenv()
    bot.run()
    ib.auction()                                                      # 16:00: a LOC vételek teljesülnek
    bought = sorted({f.contract.symbol for f in ib.fills()})
    assert len(bought) == 3
    n = len(ib.placed)
    again = ibkr_bot.Bot(bot.srv, bot.tg, now_fn=clock.now, sleep_fn=clock.sleep, stop_file=bot.stop_file,
                         naplo=bot.naplo)
    clock.t = clock.t.replace(hour=21, minute=42)                     # újraindítás a határidő előtt
    again.run()
    assert len(ib.placed) == n
    # másnap: egy védő stop elsül, a bot jelenti a teljesüléseket
    stop = next(t for t in ib.placed if t.order.orderType == "STP" and t.contract.symbol == bought[0])
    ib._fill(stop, stop.order.auxPrice)
    nxt = dt.date(2026, 10, 15)
    clock.t = dt.datetime.combine(nxt, dt.time(15, 35), tzinfo=BUD)
    ib.today = nxt
    szintetikus.write_cache(bot.srv, szintetikus.market(bot.srv.FALLBACK_UNIVERSE, idozites.prev_trading_day(nxt)))
    day2 = ibkr_bot.Bot(bot.srv, bot.tg, now_fn=clock.now, sleep_fn=clock.sleep, stop_file=bot.stop_file,
                        naplo=bot.naplo)
    day2.run()
    msg = sent.msgs[-1]
    assert "Teljesülések" in msg and "Elsült stopok" in msg and bought[0] in msg.split("Elsült stopok")[1]



def test_loc_zaras_teljesul_a_stop_torlodik(botenv):
    bot, ib, sent, clock, data = botenv(day=dt.date(2026, 10, 5))
    srv = bot.srv
    uni = srv.FALLBACK_UNIVERSE
    rank = srv.rank_universe({s: d for s, d in data.items() if s in uni}, uni)
    weak = list(srv.eligible_rank(rank)["symbol"])[-1]
    px = szintetikus.last_close(data, weak)
    ib.add_position(weak, 10, avg_cost=px)
    ib.add_stop(weak, 10, round(px * 0.55, 2))
    bot.run()
    ib.auction()                                                      # a záróár a limit fölött: teljesül
    assert weak not in ib.positions_
    oca = next(t for t in ib.placed if t.order.orderRef.endswith("-ZAR-V"))
    assert oca.orderStatus.status == "Cancelled"                      # OCA: nem marad árva stop


def test_futo_eladas_melle_nem_tesz_stopot(botenv):
    """Ha egy (pl. chatből indított) záró eladás fut, a hiányzó-stop pótlás nem tesz mellé stopot (short-kockázat)."""
    bot, ib, sent, clock, data = botenv()
    px = szintetikus.last_close(data, "NVDA")
    ib.add_position("NVDA", 7, avg_cost=px)
    o = fake_ib.LimitOrder("SELL", 7, round(px * 0.99, 2), tif="DAY", orderRef="MCP-ABCD1234", account=ib.account)
    ib.fill_sells = False
    ib.placeOrder(fake_ib.Stock("NVDA"), o)
    bot.run()
    assert not [t for t in ib.placed if t.order.orderRef.endswith("-STOP")]


def test_napi_limit_ujrainditas_utan_is_el(botenv, monkeypatch):
    monkeypatch.setattr(ibkr_bot, "MAX_ORDERS", 1)
    bot, ib, sent, clock, data = botenv()
    bot.run()
    assert len(_orders(ib, "LOC", "BUY")) == 1
    again = ibkr_bot.Bot(bot.srv, bot.tg, now_fn=clock.now, sleep_fn=clock.sleep, stop_file=bot.stop_file,
                         naplo=bot.naplo)
    clock.t = clock.t.replace(hour=21, minute=41)
    again.run()
    assert len(_orders(ib, "LOC", "BUY")) == 1


def test_felhasznalo_altal_torolt_megbizast_nem_kuldi_ujra(botenv):
    bot, ib, sent, clock, data = botenv()
    bot.run()
    for t in _orders(ib, "LOC", "BUY"):
        ib.cancelOrder(t.order)                                       # a felhasználó TWS-ben törli
    n = len(ib.placed)
    again = ibkr_bot.Bot(bot.srv, bot.tg, now_fn=clock.now, sleep_fn=clock.sleep, stop_file=bot.stop_file,
                         naplo=bot.naplo)
    clock.t = clock.t.replace(hour=21, minute=41)
    again.run()
    assert len(ib.placed) == n


def test_hatarido_utan_nem_kuld(botenv, monkeypatch):
    """Ha a rutin elhúzódik (pl. lassú adat), a határidő után már semmit nem küld be."""
    bot, ib, sent, clock, data = botenv()
    orig = bot.srv.daily_plan

    def slow(progress=lambda m: None):
        p = orig(progress)
        clock.sleep(6 * 60)                                           # 15:46-ra végez
        return p
    bot.srv.daily_plan = slow
    bot.run()
    assert not [t for t in ib.placed if t.order.orderType in ("LOC", "LMT")]
    assert all(i.status == "kihagyva" for i in bot.items if i.kind == "VÉTEL")


def test_megszakitott_zaras_nem_szamit_bekuldottnek(botenv):
    bot, ib, sent, clock, data = botenv(day=dt.date(2026, 10, 5))
    srv = bot.srv
    uni = srv.FALLBACK_UNIVERSE
    rank = srv.rank_universe({s: d for s, d in data.items() if s in uni}, uni)
    weak = list(srv.eligible_rank(rank)["symbol"])[-1]
    px = szintetikus.last_close(data, weak)
    ib.add_position(weak, 10, avg_cost=px)
    ib.add_stop(weak, 10, round(px * 0.55, 2))
    ib.cancelOrder = lambda order: None                               # az IB nem igazolja vissza a stop törlését
    bot.run()
    it = next(i for i in bot.items if i.kind == "ZÁRÁS")
    assert it.status == "megszakítva" and not _orders(ib, "LOC", "SELL")
    assert it.ref not in bot.sent_refs                                 # nem számít elküldöttnek
    assert any(weak in m and "ellenőrizd TWS-ben" in m for m in sent.msgs)
