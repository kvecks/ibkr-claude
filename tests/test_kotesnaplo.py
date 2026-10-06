"""A bot kötésnaplója és heti jelentése a független átnézés nyomán: díj az ib.fills()-ből (a reqExecutions díja üres),
rögzítés a zárás után (a TWS alapból csak a mai végrehajtásokat adja), sérült napló, a zárás védő stopjának
besorolása, a heti jelentés az előző záróhoz igazítva és a nem teljesült megbízás, profilváltás a várakozás alatt."""
import csv
import datetime as dt
import json

import pytest

from conftest import install_fake
import fake_ib
import szintetikus
from test_bot import BUD, NY, TOKEN, Clock, Sent, ibkr_bot, idozites, telegram


def make(load_server, tmp_path, day=dt.date(2026, 10, 14), profile="lendulet", sync=False, today_only=True):
    srv = load_server(env={"IBKR_RISK_PROFILE": profile})
    ibkr_bot.configure_server(srv, None if sync else profile)
    clock = Clock(dt.datetime.combine(day, dt.time(15, 35), tzinfo=BUD))
    data = szintetikus.market(srv.FALLBACK_UNIVERSE, idozites.prev_trading_day(day))
    ib = fake_ib.FakeIB(equity=20_000.0, today=day, prices={s: szintetikus.last_close(data, s) for s in data})
    ib.executions_today = today_only
    install_fake(srv, ib, clock.ny_naive())
    srv.ny_now = clock.ny_naive
    szintetikus.write_cache(srv, data)
    sent = Sent()
    tg = telegram.Telegram({"token": TOKEN, "chat_id": "42"}, sender=sent)
    real_sleep = clock.sleep

    def sleep(s):                                     # a záró aukció 16:00-kor (New York) teljesíti a LOC-okat
        before = clock.t.astimezone(NY)
        real_sleep(s)
        if before.time() < dt.time(16, 0) <= clock.t.astimezone(NY).time():
            ib.auction()
    clock.sleep = sleep
    bot = ibkr_bot.Bot(srv, tg, now_fn=clock.now, sleep_fn=sleep, stop_file=tmp_path / "STOP",
                       naplo=tmp_path / "naplo")
    return bot, ib, sent, clock, data


def rows(tmp_path):
    with open(tmp_path / "naplo" / "kotesek.csv", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=";"))


def test_zaras_utan_rogzit_es_a_dij_az_ib_fills_bol(load_server, tmp_path):
    bot, ib, sent, clock, data = make(load_server, tmp_path)
    assert bot.run() == 0
    assert clock.t.astimezone(NY).strftime("%H:%M") == "16:05"
    r = rows(tmp_path)
    buys = [x for x in r if x["oldal"] == "BUY"]
    assert len(buys) == 3 and all(x["datum"] == "2026-10-14" for x in buys)
    assert all(float(x["dij"]) == 1.0 for x in buys)                  # a valódi díj, nem a reqExecutions 0-ja
    mem = json.loads((tmp_path / "naplo" / "allapot.json").read_text(encoding="utf-8"))
    assert "2026-10-14" in mem["fills_days"]
    log = mem["equity_log"]["2026-10-14"]
    assert log["asof"] == "2026-10-13" and log["eq_close"] > 0 and log["spy_close"] > 0


def test_masnap_a_tegnapi_teljesulesek_a_naplobol(load_server, tmp_path):
    bot, ib, sent, clock, data = make(load_server, tmp_path)
    bot.run()
    # másnap: a TWS (csak mai végrehajtások) a tegnapiakat már nem adja vissza - a napló igen
    nxt = dt.date(2026, 10, 15)
    clock.t = dt.datetime.combine(nxt, dt.time(15, 35), tzinfo=BUD)
    ib.today = nxt
    data2 = szintetikus.market(bot.srv.FALLBACK_UNIVERSE, nxt - dt.timedelta(days=1))
    szintetikus.write_cache(bot.srv, data2)
    bot2 = ibkr_bot.Bot(bot.srv, bot.tg, now_fn=clock.now, sleep_fn=clock.sleep, stop_file=tmp_path / "STOP",
                        naplo=tmp_path / "naplo")
    assert ib.reqExecutions() == []
    bot2.run()
    summ = sent.msgs[-1]
    assert "Teljesülések (tegnap és ma" in summ and summ.count(" BUY ") >= 3
    zaro = [x["zaro"] for x in rows(tmp_path) if x["datum"] == "2026-10-14"]
    assert zaro and all(z for z in zaro)                               # a tegnapi záróár mellé került


def test_serult_vagy_ures_kotesnaplo_nem_allitja_le(load_server, tmp_path):
    bot, ib, sent, clock, data = make(load_server, tmp_path)
    (tmp_path / "naplo").mkdir(parents=True, exist_ok=True)
    p = tmp_path / "naplo" / "kotesek.csv"
    p.write_bytes(";".join(ibkr_bot.Bot.FILL_COLS).encode() + b"\r\n2026-10-13;15:50;NVDA;BUY;3;1\xe1\xe9\r\n2026-10-13;15:5")
    assert bot.run() == 0
    assert sent.msgs and "IBKR paper bot - 2026-10-14" in sent.msgs[-1]
    p.write_bytes(b"")                                                 # üres fájl: a fejléc is bekerül
    bot.log_fills([{"date": "2026-10-14", "time": "x", "symbol": "AMD", "side": "BUY", "shares": 1.0, "price": 10.0,
                    "commission": 1.0, "kind": "vétel", "ref": "BOT-20261014-AMD-VET", "exec_id": "e1"}])
    assert p.read_text(encoding="utf-8-sig").startswith("datum;ido;papir")


def test_zaras_vedo_stopja_stopnak_szamit():
    k = ibkr_bot.Bot.fill_kind
    assert k("BOT-20261014-NVDA-ZAR", "SELL") == "zárás"
    assert k("BOT-20261014-NVDA-ZAR-T", "SELL") == "zárás"
    assert k("BOT-20261014-NVDA-ZAR-V", "SELL") == "stop"
    assert k("BOT-20261014-NVDA-ZAR-T-V", "SELL") == "stop"
    assert k("BOT-20261014-NVDA-STOP", "SELL") == "stop"
    assert k("BOT-20261014-NVDA-VET", "BUY") == "vétel"
    assert k("", "SELL").startswith("eladás")


def test_heti_jelentes_nem_teljesult_es_elozo_zaro(load_server, tmp_path):
    """Egy hét napi futása: a heti jelentés az előző záróig számol, a ki nem teljesült LOC-ot megnevezi."""
    bot, ib, sent, clock, data = make(load_server, tmp_path, day=dt.date(2026, 10, 12))
    orig = ib.auction

    def auction(prices=None):                                          # NVDA záróára a limit fölött: nem teljesül
        orig({s: (p * 1.05 if s == "NVDA" else p) for s, p in ib.prices.items()})
    ib.auction = auction
    for d in ("2026-10-12", "2026-10-13", "2026-10-14", "2026-10-15", "2026-10-16", "2026-10-19"):
        day = dt.date.fromisoformat(d)
        clock.t = dt.datetime.combine(day, dt.time(15, 35), tzinfo=BUD)
        ib.today = day
        szintetikus.write_cache(bot.srv, szintetikus.market(bot.srv.FALLBACK_UNIVERSE, idozites.prev_trading_day(day)))
        b = ibkr_bot.Bot(bot.srv, bot.tg, now_fn=clock.now, sleep_fn=clock.sleep, stop_file=tmp_path / "STOP",
                         naplo=tmp_path / "naplo")
        assert b.run() == 0
    rep = [m for m in sent.msgs if m.startswith("📊 HETI JELENTÉS")]
    assert len(rep) == 1
    assert "záró): számla" in rep[0] and "Hozam az indulás (2026-10-12) óta (2026-10-16 záró)" in rep[0]
    # az NVDA minden nap első jelölt maradt, és a limit fölötti záróár miatt egyszer sem teljesült
    assert ("- ki nem teljesült megbízás: 5 (BOT-20261012-NVDA-VET, BOT-20261013-NVDA-VET, BOT-20261014-NVDA-VET, "
            "BOT-20261015-NVDA-VET, BOT-20261016-NVDA-VET)") in rep[0]
    assert "(2 kötés;" in rep[0] and "- díj: 2.00 USD" in rep[0]
    assert not [m for m in sent.msgs if "PIACI" in m]                 # a gördülő adatablak nem hamis állapotváltás


def test_profilvaltas_a_varakozas_alatt(load_server, tmp_path):
    bot, ib, sent, clock, data = make(load_server, tmp_path, profile="momentum", sync=True)
    assert bot.srv.CFG.risk_profile == "momentum"
    bot.srv.PROFILE_FILE.parent.mkdir(parents=True, exist_ok=True)
    bot.srv.PROFILE_FILE.write_text(json.dumps({"profile": "lendulet"}), encoding="utf-8")   # a chat jelszóval váltott
    bot.run()
    assert bot.srv.CFG.risk_profile == "lendulet"
    assert not any("PROFIL:" in m for m in sent.msgs)


@pytest.mark.parametrize("tws", [False])
def test_preflight_tws_nelkul_es_csak_olvas(load_server, tmp_path, tws):
    import bot_preflight as pf
    bot, ib, sent, clock, data = make(load_server, tmp_path)
    srv = bot.srv
    srv.load_prices = lambda syms, **kw: ({}, {})                      # TWS nélkül, Yahoo sincs
    st, txt = pf.check_market(srv, None, tws=tws)
    assert st == pf.FIGY and "nem ellenőrizhető" in txt
    spy = data["SPY"]
    st, txt = pf.check_market(srv, spy, tws=tws)
    assert st == pf.OK and not srv.MARKET_EXIT_FILE.exists()          # csak olvas
    stale = spy.iloc[:-1]                                               # a tegnapi gyertya hiányzik
    assert pf.check_data(srv, dt.date(2026, 10, 14), spy=stale)[0][0] == pf.HIBA
    assert pf.check_data(srv, dt.date(2026, 10, 14), spy=spy)[0][0] == pf.OK


def test_heti_jelentes_az_indulas_elotti_naplot_kihagyja(load_server, tmp_path):
    """Új alap után (pl. a paper számla visszaállítása) a régi számlaérték-napló nem kerül a heti hozamba."""
    bot, ib, sent, clock, data = make(load_server, tmp_path, day=dt.date(2026, 10, 19))
    (tmp_path / "naplo").mkdir(parents=True, exist_ok=True)
    row = lambda eq, asof: {"eq": eq, "spy": 500.0, "eq_close": eq, "spy_close": 500.0, "asof": asof}  # noqa: E731
    (tmp_path / "naplo" / "allapot.json").write_text(json.dumps({
        "start": {"date": "2026-10-13", "equity": 20_000.0, "spy": 500.0},
        "equity_log": {"2026-10-08": row(5_000.0, "2026-10-07"), "2026-10-09": row(5_000.0, "2026-10-08"),
                       "2026-10-13": row(20_000.0, "2026-10-12"), "2026-10-14": row(20_000.0, "2026-10-13"),
                       "2026-10-16": row(20_000.0, "2026-10-15")}}), encoding="utf-8")
    assert bot.run() == 0
    rep = [m for m in sent.msgs if m.startswith("📊 HETI JELENTÉS")]
    assert len(rep) == 1
    assert "Hozam az elmúlt héten (2026-10-12 -> 2026-10-16 záró): számla +0,0%" in rep[0]
    assert "Hozam az indulás (2026-10-13) óta (2026-10-16 záró): számla +0,0%" in rep[0]
