"""Profilok: átállás kivett profilról (profilfájl és IBKR_RISK_PROFILE), ékezetes nevek, jelszavas váltás,
parancslista."""
import csv
import datetime as dt
import json
import logging

import pytest

from conftest import PHRASE

KIVETT = ["konzervativ", "agressziv", "Agresszív", "agressziv_alpha", "tokeattetes_mag", "tőkeáttétel_mag"]


def _journal_events(srv):
    if not srv.JOURNAL_FILE.exists():
        return []
    with open(srv.JOURNAL_FILE, encoding="utf-8") as f:
        return [row[1] for row in csv.reader(f) if len(row) > 1]


@pytest.mark.parametrize("old", KIVETT)
def test_kivett_profil_a_profilfajlban(load_server, caplog, old):
    caplog.set_level(logging.WARNING, logger="ibkr_quant")
    srv = load_server(profile_file={"profile": old, "set_at": "2026-09-01T10:00:00"})
    assert srv.CFG.risk_profile == "mag"
    assert srv.CFG.top_n == 5 and srv.CFG.core_frac == 0.5           # tényleg a mag beállításai élnek
    note = srv._PROFILE_NOTE[0]
    assert "megszűnt" in note and "mag" in note
    d = json.loads(srv.PROFILE_FILE.read_text(encoding="utf-8"))
    assert d["profile"] == "mag" and d["migrated_from"] == srv.removed_profile(old)
    assert "PROFILE_MIGRATED" in _journal_events(srv)
    assert any("megszűnt" in r.getMessage() for r in caplog.records)


def test_atallas_utan_ujrainditva_is_latszik(load_server, tmp_path):
    out = tmp_path / "ki"
    load_server(profile_file={"profile": "agressziv_alpha"}, out_dir=out)
    srv2 = load_server(out_dir=out)
    assert srv2.CFG.risk_profile == "mag"
    assert "agressziv_alpha" in srv2._PROFILE_NOTE[0]


def test_kivett_profil_kornyezeti_valtozoban(load_server):
    srv = load_server(env={"IBKR_RISK_PROFILE": "tokeattetes_mag"})
    assert srv.CFG.risk_profile == "mag"
    assert "tokeattetes_mag" in srv._PROFILE_NOTE[0] and "IBKR_RISK_PROFILE" in srv._PROFILE_NOTE[0]
    assert not srv.PROFILE_FILE.exists()                              # a környezeti változót nem írja felül fájllal


def test_status_mutatja_az_atallast(make_env, tmp_path):
    e = make_env("agressziv_alpha", day=dt.date(2026, 10, 14))
    assert e.srv.CFG.risk_profile == "mag"
    out = e.srv.status()
    assert "profil: mag" in out
    assert "FIGYELEM: A(z) 'agressziv_alpha' profil a v6.0-ban megszűnt" in out
    txt = e.srv.run_daily_routine()
    assert "FIGYELEM: A(z) 'agressziv_alpha'" in txt


@pytest.mark.parametrize("nev, varhato", [("lendület", "lendulet"), ("Lendület", "lendulet"), ("lendulet", "lendulet"),
                                          ("MOMENTUM", "momentum"), ("mag", "mag"), ("alapértelmezett", "mag")])
def test_profilnevek_ekezettel_es_anelkul(load_server, nev, varhato):
    srv = load_server()
    assert srv._norm_profile(nev) == varhato
    out = srv.set_risk_profile(nev, PHRASE)
    assert f"Aktív kockázati profil: {varhato}" in out
    assert srv.CFG.risk_profile == varhato
    assert json.loads(srv.PROFILE_FILE.read_text(encoding="utf-8"))["profile"] == varhato


def test_profilvaltas_jelszo_nelkul_nem_megy(load_server):
    srv = load_server()
    assert "Hibás megerősítő jelszó" in srv.set_risk_profile("lendulet", "rossz")
    assert srv.CFG.risk_profile == "mag"


@pytest.mark.parametrize("old", KIVETT)
def test_kivett_profilra_nem_lehet_valtani(load_server, old):
    srv = load_server()
    out = srv.set_risk_profile(old, PHRASE)
    assert "megszűnt" in out and srv.CFG.risk_profile == "mag"
    assert "megszűnt" in srv.run_backtest(24, 10_000, old)
    assert "megszűnt" in srv._cli_run("profil", [old])


def test_valtas_utan_a_note_eltunik(load_server):
    srv = load_server(profile_file={"profile": "agressziv"})
    assert srv._PROFILE_NOTE[0]
    srv.set_risk_profile("momentum", PHRASE)
    assert srv._PROFILE_NOTE[0] == "" and srv.CFG.risk_profile == "momentum"


def test_regi_parancssor_irta_be_a_kivett_profilt(load_server):
    """Ha egy régi (v5) parancssor menet közben kivett profilt ír a fájlba, a futó szerver a 'mag'-ra áll át."""
    srv = load_server(env={"IBKR_RISK_PROFILE": "lendulet"})
    assert srv.CFG.risk_profile == "lendulet"
    srv.ensure_dirs()
    srv.PROFILE_FILE.write_text(json.dumps({"profile": "tokeattetes_mag"}), encoding="utf-8")
    srv._PROFILE_MTIME[0] = None
    srv.show_risk_profile()                                           # minden eszközhívás szinkronizál
    assert srv.CFG.risk_profile == "mag" and "tokeattetes_mag" in srv._PROFILE_NOTE[0]


def test_csak_a_megmaradt_profilok_vannak(load_server):
    srv = load_server()
    assert set(srv.RISK_PROFILES) == {"mag", "momentum", "lendulet", "kronos"} == set(srv.PROFILE_NAMES)
    assert srv.DEFAULT_PROFILE == "mag"
    for p in srv.PROFILE_NAMES:
        c = srv.profile_cfg(p)
        assert c.stop_pct == 0.45 and c.rotation_days == 7


ROVID = ["„rutin”", "„javaslatok”", "„vétel 1”", "„zárás NVDA”", "„profil lendület”", "„backtest 24”", "„státusz”",
         "„vészfék”"]
TILTOTT = ["opportunity_scan", "option_ideas", "prepare_option", "find_mispricing", "analyze_upside", "scan_market",
           "monte_carlo", "monte carlo", "kelly", "konzervativ", "agressziv", "tokeattetes", "alpha"]


def test_parancsok_es_utasitasok(load_server):
    srv = load_server()
    txt = srv.parancsok()
    for r in ROVID:
        assert r in txt, r
        assert r in srv.SERVER_INSTRUCTIONS, r
    low = (txt + srv.SERVER_INSTRUCTIONS + srv.CLI_HELP).lower()
    for t in TILTOTT:
        assert t not in low, t
    for cmd in ("statusz", "rutin", "javaslatok", "vetel 1", "zaras NVDA", "profil lendulet", "backtest 24", "veszfek"):
        assert f"python ibkr_mcp_v5.py {cmd}" in srv.CLI_HELP, cmd


@pytest.mark.parametrize("szo, parancs", [("státusz", "statusz"), ("rutin", "rutin"), ("javaslatok", "javaslatok"),
                                           ("vétel", "vetel"), ("zárás", "zaras"), ("profil", "profil"),
                                           ("backtest", "backtest"), ("vészfék", "veszfek")])
def test_parancssori_szavak_ekezettel(load_server, szo, parancs):
    srv = load_server()
    assert srv.CLI_CMDS[srv._cli_ascii(szo)] == parancs


def test_backtest_argumentumok(load_server):
    srv = load_server()
    assert srv._cli_backtest_args(["24"]) == (24, 0.0, "")
    assert srv._cli_backtest_args(["24", "5000", "lendület"]) == (24, 5000.0, "lendulet")


def test_v53_alapertelmezett_konzervativ_felhasznalo(load_server, tmp_path):
    """v5.3-ig a kódban rögzített alapprofil a 'konzervativ' volt: aki sosem váltott, annak is szólni kell."""
    out = tmp_path / "regi"
    (out / "state").mkdir(parents=True)
    (out / "state" / "state.json").write_text('{"day": "2026-10-02", "trades": 0}', encoding="utf-8")
    srv = load_server(out_dir=out)
    assert srv.CFG.risk_profile == "mag"
    assert "konzervativ" in srv._PROFILE_NOTE[0] and "v5.3 alapértelmezett" in srv._PROFILE_NOTE[0]
    assert json.loads(srv.PROFILE_FILE.read_text(encoding="utf-8"))["migrated_from"] == "konzervativ"


def test_uj_telepites_nem_kap_atallasi_uzenetet(load_server, tmp_path):
    out = tmp_path / "uj"
    srv = load_server(out_dir=out)
    assert srv._PROFILE_NOTE[0] == ""
    srv.journal("TESZT")                                              # a v6 már írt állapotot
    srv2 = load_server(out_dir=out)
    assert srv2._PROFILE_NOTE[0] == "" and srv2.CFG.risk_profile == "mag"


def test_kornyezeti_valtozo_nyer_az_alapprofil_atallasa_felett(load_server):
    """A v5.3 alapprofiljáról (nem a felhasználó választása) történt átállás után a később beállított
    IBKR_RISK_PROFILE érvényesül."""
    srv = load_server(env={"IBKR_RISK_PROFILE": "lendület"},
                      profile_file={"profile": "mag", "migrated_from": "konzervativ", "implicit": True})
    assert srv.CFG.risk_profile == "lendulet"
    srv._PROFILE_MTIME[0] = None
    srv.show_risk_profile()
    assert srv.CFG.risk_profile == "lendulet"


def test_parancssori_valtas_utan_eltunik_a_figyelmeztetes(load_server):
    srv = load_server(profile_file={"profile": "agressziv_alpha"})
    assert srv._PROFILE_NOTE[0]
    srv.PROFILE_FILE.write_text(json.dumps({"profile": "momentum"}), encoding="utf-8")   # egy másik folyamat írta
    srv._PROFILE_MTIME[0] = None
    srv.show_risk_profile()
    assert srv.CFG.risk_profile == "momentum" and srv._PROFILE_NOTE[0] == ""


def test_vegrehajtasi_nap_zaras_utan(load_server):
    srv = load_server()
    assert srv.routine_day(dt.datetime(2026, 10, 14, 10, 30)) == dt.date(2026, 10, 14)
    assert srv.routine_day(dt.datetime(2026, 10, 30, 17, 0)) == dt.date(2026, 11, 2)     # péntek zárás után -> hétfő
    assert srv.routine_day(dt.datetime(2026, 10, 31, 10, 0)) == dt.date(2026, 11, 2)     # szombat
    assert srv.routine_day(dt.datetime(2026, 11, 25, 16, 30)) == dt.date(2026, 11, 27)   # hálaadás előtt
    srv.ny_now = lambda: dt.datetime(2026, 10, 30, 17, 0)
    srv.apply_profile("lendulet")
    assert srv.exit_rank_limit() == (3, True)          # a rangsor már a pénteki zárót tartalmazza: hétfői forduló


def test_regi_javaslattipus_nem_veheto(load_server):
    srv = load_server()
    srv.ensure_dirs()
    srv.PROPOSALS_FILE.write_text(json.dumps({"created": __import__("time").time(), "items": [
        {"no": 1, "symbol": "SOXL", "kind": "tőkeáttétel", "price": 30.0, "size_scale": 1.0}]}), encoding="utf-8")
    assert "korábbi verzió" in srv.prepare_proposal_order(1)
