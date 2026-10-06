"""Indulás előtti ellenőrző (bot_preflight.py) és a bot profilkezelése: a bot a szerver aktív (jelszóval beállított)
profiljával fut, nem vált profilt, és figyelmeztet, ha az nem lendulet."""
import datetime as dt
import sys

import pytest

from conftest import ROOT, install_fake
import fake_ib
import szintetikus
from test_bot import TOKEN, Sent

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "bot"))
import bot_preflight as pf  # noqa: E402
import ibkr_bot  # noqa: E402
import idozites  # noqa: E402

NAP = dt.date(2026, 10, 14)                      # szerda, rendes tőzsdenap
MOST = dt.datetime(2026, 10, 14, 16, 5, tzinfo=idozites.BUD)


def env(load_server, profile="lendulet", port="7497", account="DU1234567", spy="bika", kill=False):
    srv = load_server(env={"IBKR_RISK_PROFILE": profile, "IBKR_PORT": port})
    data = szintetikus.market(srv.FALLBACK_UNIVERSE, szintetikus.prev_business_day(NAP), spy=spy, days=900)
    ib = fake_ib.FakeIB(account=account, equity=5_000.0, prices={s: float(d["close"].iloc[-1]) for s, d in data.items()},
                        today=NAP)
    install_fake(srv, ib, dt.datetime.combine(NAP, dt.time(10, 5)))
    szintetikus.write_cache(srv, data)
    if kill:
        srv.activate_kill_switch("teszt")
    return srv


class Rec(Sent):
    """Rögzíti a címzett chatet is."""
    def __init__(self):
        super().__init__()
        self.chats = []

    def __call__(self, token, method, data):
        self.chats.append(str(data["chat_id"]))
        return super().__call__(token, method, data)


def by_text(res, prefix):
    return [r for r in res if r[1].startswith(prefix)]


def test_minden_rendben(load_server, tmp_path):
    srv = env(load_server)
    sent = Rec()
    res = pf.run_checks(srv, {"token": TOKEN, "chat_id": "42"}, send=True, sender=sent, now=MOST,
                        task_query=lambda: True, naplo=tmp_path / "naplo")
    txt = pf.report(res)
    assert not [r for r in res if r[0] == pf.HIBA], txt
    assert by_text(res, "Port: 7497")[0][0] == pf.OK
    assert by_text(res, "Számla: DU1234567")[0][0] == pf.OK
    assert "a tesztüzenet kiment, csak a beállított chatre (42)" in txt
    assert sent.chats == ["42"] and "indulás előtti ellenőrzés" in sent.msgs[0]
    assert "a bot nem olvas és nem válaszol bejövő üzenetre" in txt
    assert "bot/telegram.local.json nincs a gitben" in txt
    assert by_text(res, "SPY-adat:")[0][0] == pf.OK
    assert by_text(res, "Tagsági adat:")[0][0] == pf.FIGY            # a tesztben a 49 papíros tartaléklista
    assert by_text(res, "Piaci szabály: BENT")[0][0] == pf.OK
    assert by_text(res, "Vészfék: ki")[0][0] == pf.OK
    assert by_text(res, "Profil: lendulet")[0][0] == pf.OK
    assert "Időzítés: ma amerikai tőzsdenap, zárás 22:00 Budapest (16:00 New York); a bot 21:40-kor dönt" in txt
    assert "Feladatütemező: a 'IBKR paper bot' feladat megvan" in txt
    assert by_text(res, "Napló:")[0][0] == pf.OK and by_text(res, "Lemezhely:")[0][0] == pf.OK
    assert "a bot indulhat (paper)" in txt


def test_nem_paper_port_es_szamla(load_server, tmp_path):
    srv = env(load_server, port="7496", account="U1234567")
    res = pf.run_checks(srv, {"token": TOKEN, "chat_id": "42"}, send=False, now=MOST, task_query=lambda: True,
                        naplo=tmp_path / "n")
    assert by_text(res, "Port: 7496")[0][0] == pf.HIBA
    assert by_text(res, "Számla:")[0][0] == pf.HIBA
    assert "a bot így NE induljon" in pf.report(res)
    srv2 = env(load_server, account="U1234567")
    assert pf.check_account(srv2)[0] == pf.HIBA and "NEM PAPER SZÁMLA" in pf.check_account(srv2)[1]


def test_telegram_hibak(load_server):
    assert pf.check_telegram(None, True)[0][0] == pf.HIBA
    assert pf.check_telegram({"token": TOKEN}, True)[0][0] == pf.HIBA
    bad = pf.check_telegram({"token": TOKEN, "chat_id": "42"}, True,
                            sender=lambda tok, m, d: {"ok": False, "description": "Unauthorized"})
    assert bad[0][0] == pf.HIBA and "NEM ment ki" in bad[0][1]


def test_figyelmeztetesek_es_hibak(load_server, tmp_path):
    srv = env(load_server, profile="mag", spy="valsag", kill=True)
    assert pf.check_profile(srv)[0] == pf.FIGY and "a bot a 'lendulet' profilra van tervezve" in pf.check_profile(srv)[1]
    assert pf.check_kill(srv)[0] == pf.FIGY and "jelszóval" in pf.check_kill(srv)[1]
    st, txt = pf.check_market(srv)
    assert st == pf.OK and "Piaci szabály: KINT" in txt
    res = pf.check_dirs(srv, tmp_path / "n", disk=lambda p: type("U", (), {"free": 0.2e9})())
    assert by_text(res, "Lemezhely:")[0][0] == pf.HIBA
    srv.load_cached = lambda sym: None                                 # nincs SPY-adat
    srv.load_prices = lambda syms, **kw: ({}, {})
    srv._MX_MEMO["key"] = None
    assert pf.check_data(srv, NAP)[0][0] == pf.HIBA
    assert pf.check_market(srv)[0] == pf.HIBA


def test_idozites_unnepnap_es_nem_windows():
    hal = dt.datetime(2026, 11, 26, 18, 0, tzinfo=idozites.BUD)          # hálaadás: nincs kereskedés
    res = pf.check_timing(hal, task_query=lambda: None)
    txt = "\n".join(t for _, t in res)
    assert "a következő tőzsdenap: 2026-11-27" in txt and "RÖVIDÍTETT NAP" in txt
    assert "ma (2026-11-26) nincs kereskedés" in txt
    assert "nem Windows" in txt
    res = pf.check_timing(MOST, task_query=lambda: False)
    assert by_text(res, "Feladatütemező: nincs")[0][0] == pf.FIGY


def test_bot_az_aktiv_profilt_hasznalja_es_figyelmeztet(load_server, tmp_path):
    with pytest.raises(SystemExit):                                   # nincs többé saját profil-kapcsoló
        ibkr_bot.main(["--profil", "lendulet"])
    srv = load_server(env={"IBKR_RISK_PROFILE": "momentum"})
    ibkr_bot.configure_server(srv)                                     # élesben: profil nélkül, az aktív marad
    assert srv.CFG.risk_profile == "momentum"
    assert "a bot a 'lendulet' profilra van tervezve" in ibkr_bot.profile_warning(srv)
    srv2 = load_server(env={"IBKR_RISK_PROFILE": "lendulet"})
    assert ibkr_bot.profile_warning(srv2) == ""
