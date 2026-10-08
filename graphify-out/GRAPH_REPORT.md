# Graph Report - ibkr-claude  (2026-10-08)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 2185 nodes · 5406 edges · 96 communities (69 shown, 27 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 155 edges (avg confidence: 0.84)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `7b568564`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Preflight és időzítés
- PIT backtest-motor
- v5.3: végrehajtás, megbízások
- v5.3: árfolyam, lehetőségek
- v5 szerver: modul, promptok
- v5 szerver: eszközhívások (_tool)
- v5.3: piac, promptok
- Hamis IB
- Kronos-értékelés
- v5.3: számla, méretezés
- Bot tesztjei
- v5 szerver: dátum, napi terv
- v5 szerver: CLI, profilok
- PIT-adat és faktorok
- Bot: napi futás
- v5 szerver: számla, zárás
- v5.3: napi rutin
- v5.3: állapotfájlok
- Repó-kutatás
- Kötésnapló tesztjei
- v5 szerver: napi rutin, PDF
- Válság- és kisszámla-tesztek
- Bot–motor konzisztencia
- Tőkeáttételes kutatás
- Többszörös tesztelés (PBO, FDR)
- Kronos tesztjei
- Kronos-mérés és modell
- Éjszakai lendület kódja
- v5.3: hibák, vészfék, PDF
- Nagy kockázatú ellenőrzések
- v5 szerver: árfolyamadat
- Kronos-előrejelzések tárolása
- v5 szerver: piaci szabály, idő
- Bot: indítás, naplózás
- v5.3: eszközök, keresés
- Telegram
- v5 szerver: napi terv, méretezés
- Kelly-kutatás
- Tesztkörnyezet (conftest)
- Bot: vétel, zárás, stopok
- v5.3: CLI, profilok
- Profilok tesztjei
- v5.3: méretezés, backtest
- Kitörés-kutatás
- Megbízás-tesztek
- Válságvédelem tesztjei
- Kronos-előrejelző
- v5 szerver: állapot-tranzakciók
- Kronos PIT-előrejelzés
- Kronos prediktor
- Kronos gyors mintavétel
- Kronos kvantáló (BSQ)
- Stresszteszt
- Szimulátor (Sim)
- Indulási tesztek
- Kronos-előrejelzés tesztjei
- PIT-adat
- Bot–motor konzisztencia-teszt
- Kitörés-ellenőrzés
- Vagyongörbék (ábra)
- Éjszakai lendület, adat
- Módszertan: előregisztráció
- CLAUDE.md (gráf-útmutató)
- Napi rutin tesztjei
- Kronos beágyazások
- Bot üzemeltetés, CI
- Tőkeáttétel-ellenőrzés
- Kronos modulok
- Hosszú távú eredmények
- Kronos normalizálás
- Kronos keresztfigyelem
- Kronos transzformer-blokk
- Kronos figyelem (RoPE)
- Kronos profil eredményei
- Tőkeáttételes ETF-profilok
- pytest (külső)
- v5 szerver: IB-ütemező
- v5.3: IB-ütemező
- Követő stop szimuláció
- Bot: teljesülések
- Kronos kettős fej
- C modell kontrollok
- Fölösleges forgás
- Kronos entrópia

## God Nodes (most connected - your core abstractions)
1. `Bot` - 50 edges
2. `run_daily_routine()` - 50 edges
3. `FakeIB` - 36 edges
4. `daily_plan()` - 34 edges
5. `_tool()` - 32 edges
6. `botenv()` - 29 edges
7. `_fnum()` - 29 edges
8. `_cli_run()` - 27 edges
9. `build_context()` - 27 edges
10. `ib_job()` - 26 edges

## Surprising Connections (you probably didn't know these)
- `EWMA volatilitás (λ = 0,94)` --semantically_similar_to--> `ewma_vol()`  [INFERRED] [semantically similar]
  kutatas/KRONOS.md → kutatas/repok.py
- `daily_plan()` --implements--> `Megfizethetetlen jelölt kihagyása`  [INFERRED]
  ibkr_mcp_v5.py → kutatas/KISSZAMLA.md
- `Shared IB client id with chat (IBKR_CLIENT_ID 7311)` --references--> `status()`  [EXTRACTED]
  bot/BOT.md → ibkr_mcp_v5.py
- `Kronos a kronos profilban (v6.1) – vizsgálat` --references--> `KronosPredictor`  [EXTRACTED]
  kutatas/EREDMENYEK_KRONOS.md → kronos/model/kronos.py
- `run_backtest()` --implements--> `Szennyezett vs tiszta időszak (2024-07-01 határ)`  [EXTRACTED]
  ibkr_mcp_v5.py → kutatas/EREDMENYEK_KRONOS.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Rejected trading-rule candidates from awesome-systematic-trading** — kutatas_awesome_turbulence_exit, kutatas_awesome_tbill_cash_parking, kutatas_awesome_ear_filter, kutatas_awesome_insider_selling_filter, kutatas_awesome_awesome_systematic_trading_review [EXTRACTED 1.00]
- **Paper bot safety rules** — bot_bot_paper_lock, bot_bot_kill_switch, bot_bot_daily_limit, bot_bot_submission_deadline, bot_bot_data_validation, bot_bot_duplicate_order_guard, bot_bot_single_instance_lock, bot_bot_stop_file [EXTRACTED 1.00]
- **C modell robusztussági tesztsor** — kutatas_ejszakai_eloregisztracio_fama_macbeth, kutatas_ejszakai_eloregisztracio_blokk_bootstrap, kutatas_ejszakai_eloregisztracio_zajkeverek_kontroll, kutatas_ejszakai_eloregisztracio_reszuniverzum_teszt, kutatas_ejszakai_eloregisztracio_fuggetlen_reprodukcio, kutatas_ejszakai_eloregisztracio_deflated_sharpe [EXTRACTED 1.00]
- **High-alpha jelöltcsaládok (A/B/C)** — kutatas_high_risk_tokeattetes_rezsim_etf, kutatas_high_risk_kelly_atr_stop, kutatas_high_risk_volumen_kitores [EXTRACTED 1.00]
- **A kis számla lemaradásának okai** — kutatas_kisszamla_minimumdij_hatas, kutatas_kisszamla_egesz_darab_kerekites, kutatas_kisszamla_sulyzaj, kutatas_kisszamla_ibkr_pro_fix_dij, kutatas_kisszamla_kis_szamla_buntetes [EXTRACTED 1.00]
- **Kronos vendoring and probabilistic forecasting** — kronos_forras_kronos_foundation_model, kronos_forras_vendored_model_files, kronos_forras_unaveraged_sampling, kronos_forras_hf_weights [EXTRACTED 1.00]
- **Strategy profile variants on point-in-time S&P 500 under v5.1 rules** — kutatas_abrak_vagyongorbek_profile_lendulet_top3, kutatas_abrak_vagyongorbek_profile_momentum_top5, kutatas_abrak_vagyongorbek_profile_full_regime_filter, kutatas_abrak_vagyongorbek_profile_core_50_spy, kutatas_abrak_vagyongorbek_v5_1_daily_routine [EXTRACTED 1.00]
- **Négy előre regisztrált jelölt a K1–K8 feltételek ellen** — kutatas_repok_eloregisztracio_m_lotto_szuro, kutatas_repok_eloregisztracio_b_beta_szuro, kutatas_repok_eloregisztracio_v_inverz_volatilitas_suly, kutatas_repok_eloregisztracio_s_szektorkorlat, kutatas_repok_eloregisztracio_elfogadasi_feltetelek [EXTRACTED 1.00]
- **Piaci kockázatkezelés rétegei (félméret, BENT/KINT, ismeretlen állapot, vészfék)** — kutatas_valsagvedelem_sma200_felmeret, kutatas_valsagvedelem_bent_kint_allapotgep, kutatas_valsagvedelem_ismeretlen_allapot, kutatas_valsagvedelem_vesfek_kill_switch [EXTRACTED 1.00]
- **Universe choice drives backtest result (survivorship bias test)** — kutatas_abrak_vagyongorbek_universe_current_sp500, kutatas_abrak_vagyongorbek_universe_fixed_49, kutatas_abrak_vagyongorbek_universe_point_in_time_sp500, kutatas_abrak_vagyongorbek_survivorship_bias [INFERRED 0.85]
- **Momentum-alapú kereskedési profilok** — kutatas_eredmenyek_lendulet_profil, kutatas_eredmenyek_momentum_profil, kutatas_eredmenyek_mag_profil, kutatas_eredmenyek_kronos_kronos_profil, kutatas_high_risk_agressziv_alpha, kutatas_high_risk_tokeattetes_mag [INFERRED 0.85]

## Communities (96 total, 27 thin omitted)

### Community 0 - "Preflight és időzítés"
Cohesion: 0.08
Nodes (33): budapest(), calendar_warning(), close_time(), ib_close_time(), is_trading_day(), ny_date_of(), ny_dt(), plan_for() (+25 more)

### Community 1 - "PIT backtest-motor"
Cohesion: 0.07
Nodes (27): holdings(), main(), small_fees(), stats(), lendulet_curve(), main(), run(), run() (+19 more)

### Community 2 - "v5.3: végrehajtás, megbízások"
Cohesion: 0.07
Nodes (39): _account_checks(), _await(), _await_cancel(), _basic_checks(), _buy_text(), job(), confirm_order(), job() (+31 more)

### Community 3 - "v5.3: árfolyam, lehetőségek"
Cohesion: 0.06
Nodes (35): atr(), _avg_score(), _bt_returns(), build_opportunities(), _cache_path(), data_checks(), dollar_vol20(), _drop_partial() (+27 more)

### Community 4 - "v5 szerver: modul, promptok"
Cohesion: 0.06
Nodes (27): build_pdf(), daily_routine_status(), _ef(), _envf(), _envi(), _fetch_sp500_github(), _fetch_sp500_wikipedia(), generate_pdf_report() (+19 more)

### Community 5 - "v5 szerver: eszközhívások (_tool)"
Cohesion: 0.05
Nodes (41): activate_kill_switch(), _await(), _await_cancel(), _basic_checks(), _buy_text(), cancel_order(), job(), check_balance() (+33 more)

### Community 6 - "v5.3: piac, promptok"
Cohesion: 0.06
Nodes (37): _asof_key(), _atm_iv(), _connect(), daily_routine_status(), _ef(), _envf(), _envi(), _ewma_var() (+29 more)

### Community 7 - "Hamis IB"
Cohesion: 0.06
Nodes (10): Contract, FakeIB, LimitOrder(), MarketOrder(), Option(), Order, OrderStatus, Stock() (+2 more)

### Community 8 - "Kronos-értékelés"
Cohesion: 0.09
Nodes (31): build(), consolidate(), eval_days(), evaluate(), kr(), ewma_vol(), fmt_report(), forecast_dir() (+23 more)

### Community 9 - "v5.3: számla, méretezés"
Cohesion: 0.07
Nodes (32): _accounts(), analyst_info(), build_context(), build_option_context(), calculate_position_size(), cancel_buy_orders(), default_stop(), _exp_ib() (+24 more)

### Community 10 - "Bot tesztjei"
Cohesion: 0.07
Nodes (35): last_close(), botenv(), _make(), _orders(), Sent, test_adat_hianyzo_arak(), test_adat_spy_nem_friss(), test_adat_ugro_jelolt_kimarad() (+27 more)

### Community 11 - "v5 szerver: dátum, napi terv"
Cohesion: 0.13
Nodes (13): _cache_age_days(), get_dynamic_universe(), kronos_brief(), job(), ny_today(), _read_universe_cache(), _sector_map(), sector_of() (+5 more)

### Community 12 - "v5 szerver: CLI, profilok"
Cohesion: 0.08
Nodes (25): apply_profile(), _ascii_key(), _asof_key(), _bg_run(), runner(), _cli_ascii(), _cli_backtest_args(), _cli_confirm() (+17 more)

### Community 13 - "PIT-adat és faktorok"
Cohesion: 0.11
Nodes (12): lendulet risk profile (momentum strategy), Ali-Hirshleifer 2017 (insider classification on sales adds nothing), awesome-systematic-trading review (364 links), Cohen-Malloy-Pomorski opportunistic insiders, Ken French data library, Martineau 2022 (no post-earnings drift after 2006), ff_factors(), ols_nw() (+4 more)

### Community 15 - "v5 szerver: számla, zárás"
Cohesion: 0.08
Nodes (28): _accounts(), build_context(), build_option_context(), days_to_expiry(), _exp_ib(), _exp_iso(), _fnum(), get_account() (+20 more)

### Community 16 - "v5.3: napi rutin"
Cohesion: 0.08
Nodes (27): backtest_momentum(), _backtest_text(), core_note(), core_symbol_set(), days_to_expiry(), eligible_rank(), exit_rank_limit(), exit_suggestions() (+19 more)

### Community 17 - "v5.3: állapotfájlok"
Cohesion: 0.08
Nodes (24): _cache_age_days(), _check_phrase(), deactivate_kill_switch(), _default_state(), fetch_fundamentals(), find_mispricing(), get_dynamic_universe(), half_positions() (+16 more)

### Community 18 - "Repó-kutatás"
Cohesion: 0.08
Nodes (21): rec(), met(), beta(), daily_returns(), diagnozis(), m(), ewma_vol(), held_corr() (+13 more)

### Community 19 - "Kötésnapló tesztjei"
Cohesion: 0.08
Nodes (18): _frame(), market(), prev_business_day(), write_cache(), Clock, test_megfizethetetlen_jelolt_kimarad_es_a_kovetkezo_jon(), test_backtest_adott_kezdonaptol(), make() (+10 more)

### Community 20 - "v5 szerver: napi rutin, PDF"
Cohesion: 0.10
Nodes (21): _account_checks(), _backtest_text(), calculate_position_size(), cancel_buy_orders(), core_note(), exposure_info(), _f(), kronos_decision_on() (+13 more)

### Community 21 - "Válság- és kisszámla-tesztek"
Cohesion: 0.25
Nodes (12): test_bot_osszefoglalo_kihagyott_jelolt(), test_heti_jelentes(), crisis_data(), CrisisRun, test_bot_futas_kozben_bekapcsolt_veszfek_meg_aznap_jelez(), test_bot_hianyzo_spy(), test_bot_napi_sor_es_hozam_spyhoz(), test_bot_sikertelen_telegram_eseten_masnap_ujrakuldi() (+4 more)

### Community 22 - "Bot–motor konzisztencia"
Cohesion: 0.11
Nodes (15): check_day(), _cli_loader(), compare(), decision_days(), _frame(), install(), load_panel(), main() (+7 more)

### Community 23 - "Tőkeáttételes kutatás"
Cohesion: 0.07
Nodes (18): blend(), Data, _Keys, lev_returns(), main(), add(), run_p(), neighbours() (+10 more)

### Community 24 - "Többszörös tesztelés (PBO, FDR)"
Cohesion: 0.20
Nodes (3): bh_fdr(), pbo_cscv(), test_pbo_es_fdr()

### Community 25 - "Kronos tesztjei"
Cohesion: 0.16
Nodes (19): _eligible(), FakeForecaster, _strip(), test_ertekeles_fajl_kapu(), test_hiba_utan_ujraprobal(), test_idotullepes_utan_nem_all_sorba(), test_kronos_backtest_kapu_zarva_lendulet(), test_kronos_backtest_kronos_nelkul_nem_lesz_lendulet() (+11 more)

### Community 26 - "Kronos-mérés és modell"
Cohesion: 0.08
Nodes (5): Kronos, KronosTokenizer, frame(), main(), random_forecaster()

### Community 27 - "Éjszakai lendület kódja"
Cohesion: 0.10
Nodes (26): blend(), boot_idx(), deflated_sharpe(), diagnozis(), intraday(), main(), line(), nw_t() (+18 more)

### Community 28 - "v5.3: hibák, vészfék, PDF"
Cohesion: 0.08
Nodes (18): _acquire_file_lock(), activate_kill_file(), activate_kill_switch(), build_pdf(), chart_backtest(), chart_mc(), ensure_dirs(), _err() (+10 more)

### Community 29 - "Nagy kockázatú ellenőrzések"
Cohesion: 0.17
Nodes (10): cash_curve(), leveraged(), _m(), panel(), report(), rf_daily(), series(), evaluate() (+2 more)

### Community 30 - "v5 szerver: árfolyamadat"
Cohesion: 0.09
Nodes (22): atr(), _cache_path(), data_checks(), dollar_vol20(), _drop_partial(), fetch_ib_chunk(), fetch_ib_one(), fetch_yahoo() (+14 more)

### Community 31 - "Kronos-előrejelzések tárolása"
Cohesion: 0.20
Nodes (9): _kronos_cache_file(), _kronos_cache_prune(), _kronos_failed(), kronos_forecaster(), kronos_forecasts(), job(), _kronos_module(), _run_backtest_job() (+1 more)

### Community 32 - "v5 szerver: piaci szabály, idő"
Cohesion: 0.09
Nodes (17): _default_state(), _entry_pool(), exit_rank_limit(), iso_week(), _last_closed_session(), market_exit_state(), market_exit_states(), market_exit_text() (+9 more)

### Community 33 - "Bot: indítás, naplózás"
Cohesion: 0.11
Nodes (9): Dry-run mode (--dry-run, --most), BotAbort, configure_server(), load_server(), main(), _Mask, profile_warning(), setup_logging() (+1 more)

### Community 34 - "v5.3: eszközök, keresés"
Cohesion: 0.08
Nodes (13): analyze_upside_for_tickers(), cancel_order(), check_balance(), get_stock_price(), market_news(), news_items(), opportunity_scan(), opportunity_text() (+5 more)

### Community 35 - "Telegram"
Cohesion: 0.11
Nodes (10): CI check: Telegram token file not in repo, Telegram daily summary and instant alerts, chat_ids(), main(), get_updates(), load_config(), mask(), _post() (+2 more)

### Community 36 - "v5 szerver: napi terv, méretezés"
Cohesion: 0.07
Nodes (24): commission_usd(), Config, core_symbol_set(), daily_plan(), default_stop(), eligible_rank(), exit_suggestions(), half_cfg() (+16 more)

### Community 37 - "Kelly-kutatás"
Cohesion: 0.15
Nodes (14): _dd_info(), diag(), evaluate(), grid(), main(), add(), make_cfg(), neighbours() (+6 more)

### Community 38 - "Tesztkörnyezet (conftest)"
Cohesion: 0.10
Nodes (9): _close_log_handlers(), Env, install_fake(), load_server(), _load(), make_env(), _make(), no_network() (+1 more)

### Community 39 - "Bot: vétel, zárás, stopok"
Cohesion: 0.18
Nodes (5): fn(), fn(), make(), fn(), Item

### Community 40 - "v5.3: CLI, profilok"
Cohesion: 0.13
Nodes (16): apply_profile(), _cli_ascii(), _cli_backtest_args(), _cli_confirm(), _cli_input(), cli_main(), _cli_menu(), _cli_progress() (+8 more)

### Community 41 - "Profilok tesztjei"
Cohesion: 0.11
Nodes (10): _journal_events(), test_kivett_profil_a_profilfajlban(), test_kivett_profilra_nem_lehet_valtani(), test_kornyezeti_valtozo_nyer_az_alapprofil_atallasa_felett(), test_parancssori_szavak_ekezettel(), test_parancssori_valtas_utan_eltunik_a_figyelmeztetes(), test_profilnevek_ekezettel_es_anelkul(), test_regi_javaslattipus_nem_veheto() (+2 more)

### Community 42 - "v5.3: méretezés, backtest"
Cohesion: 0.13
Nodes (12): commission_usd(), Config, half_cfg(), lev_sleeve_value(), lev_symbol_set(), _live_period(), round_trip_cost_frac(), size_position() (+4 more)

### Community 43 - "Kitörés-kutatás"
Cohesion: 0.16
Nodes (10): Feat, grid1(), grid2(), grid3(), main(), run(), pick_is(), simulate() (+2 more)

### Community 44 - "Megbízás-tesztek"
Cohesion: 0.13
Nodes (10): _buy_args(), menv(), _parents(), test_dupla_kuldes_vedelem_orderref_alapjan(), test_harom_hibas_jelszo_ervenytelenit(), test_kockazati_kapu_tilt(), test_megerositeskor_ujra_ellenoriz(), test_parancssori_zaras() (+2 more)

### Community 45 - "Válságvédelem tesztjei"
Cohesion: 0.15
Nodes (17): srv(), test_5_eves_elozmeny_az_elso_valtas_utan_egyezik(), test_fajl_ellentmondas_figyelmeztet(), test_hianyzo_vagy_elavult_spy(), test_hiszterezis_es_szigoru_kuszobok(), test_kapu_tilt_kint_alatt_es_fuggo_vetel_torles(), test_kikapcsolhato(), test_kint_csak_a_strategia_papirjait_zarja() (+9 more)

### Community 46 - "Kronos-előrejelző"
Cohesion: 0.15
Nodes (5): Forecaster, KronosUnavailable, missing_packages(), _time_features(), test_gyorsitott_mintavetel_egyezik_a_referenciaval()

### Community 47 - "v5 szerver: állapot-tranzakciók"
Cohesion: 0.10
Nodes (25): _acquire_file_lock(), activate_kill_file(), _check_phrase(), create_token(), deactivate_kill_switch(), ensure_dirs(), half_positions(), half_positions_update() (+17 more)

### Community 48 - "Kronos PIT-előrejelzés"
Cohesion: 0.11
Nodes (13): build(), cache_dir(), candidates(), control(), frame(), load_cache(), main(), month_ends() (+5 more)

### Community 49 - "Kronos prediktor"
Cohesion: 0.16
Nodes (6): kronos risk profile (precomputed Kronos forecasts), Kronos: A Foundation Model for the Language of Financial Markets (arXiv:2508.02739), Kronos MIT License (ShiYu 2025), auto_regressive_inference(), calc_time_stamps(), KronosPredictor

### Community 50 - "Kronos gyors mintavétel"
Cohesion: 0.16
Nodes (10): _block_chunk(), _cached_generate(), load_model_cache_dir(), _rope(), _rotate_half(), _sample_token(), _stack_prefix(), Kronos weights from Hugging Face (NeoQuasar Kronos-small/base, Kronos-Tokenizer-base, pinned revisions) (+2 more)

### Community 52 - "Stresszteszt"
Cohesion: 0.14
Nodes (7): Account, _bootstrap(), _ohlcv(), scenario_data(), scenario_days(), scenarios(), test_stressz_forgatokonyv()

### Community 53 - "Szimulátor (Sim)"
Cohesion: 0.15
Nodes (7): capped_weights(), ibkr_fee(), Sim, act_px(), fee_of(), sell_net(), size_frac()

### Community 54 - "Indulási tesztek"
Cohesion: 0.13
Nodes (6): ohl(), _env(), _Mcp, mcp_proc(), test_new_york_ido_tzdata_nelkul(), test_parancssor_opcionalis_csomagok_nelkul()

### Community 55 - "Kronos-előrejelzés tesztjei"
Cohesion: 0.16
Nodes (6): future_days(), seed_for(), summarize(), fake_fc(), test_kronos_mintavetel_egyezik_az_eredetivel(), test_summarize()

### Community 56 - "PIT-adat"
Cohesion: 0.24
Nodes (7): build_panel(), data_dir(), download(), _get(), infer_sectors(), load(), _wide()

### Community 57 - "Bot–motor konzisztencia-teszt"
Cohesion: 0.05
Nodes (21): Kis számla büntetés (évi 0,6–1,4 pont 5000 USD-nél), Kis számla realitása (v6.2), NVDA 2024-es split előtti ár (−3,3 pont 2024-ben), Heti Telegram-jelentés, Konzisztencia-teszt (bot vs. kutatási motor), Likviditási küszöb (20 M USD napi forgalom), LOC (záróáras limit) megbízás, Megbízásonkénti USD-limit (10 000 USD) (+13 more)

### Community 58 - "Kitörés-ellenőrzés"
Cohesion: 0.32
Nodes (4): table(), build(), main(), run()

### Community 59 - "Vagyongörbék (ábra)"
Cohesion: 0.23
Nodes (14): Vagyongörbék (equity curves 1997-2026, log scale), Point-in-time S&P 500: profiles and variants (right panel), Profile: mag (50% SPY core) 68x, Profile: teljes rezsimszűrő (full regime filter) 107x, Profile: lendület (top3) 264x, Profile: momentum (top5) 159x, github.com/Johnbrick123/sp500-data (pre-2005 delisted prices incomplete), SPY benchmark (17x) (+6 more)

### Community 60 - "Éjszakai lendület, adat"
Cohesion: 0.15
Nodes (14): Elavult nyitóár (nyitó = előző záró), Éjszakai hozam on(i,u) = ln(O/C_prev), Éjszakai lendület ONM (231 napos összeg, ≥200 érvényes nap), A tug of war: Overnight versus intraday expected returns (Lou, Polk, Skouras 2019, JFE), Éjszakai lendület (C modell) – végleges teszt, Napközbeni keverék kontroll, PIT-adathibák (PBG split, EXPE spin-off, JCI), mag profil (50% SPY + top-5) (+6 more)

### Community 61 - "Módszertan: előregisztráció"
Cohesion: 0.18
Nodes (12): Páros blokk-bootstrap (63 napos blokk, 2000 ismétlés), Deflated Sharpe Ratio, Független reprodukció (második ágens a specifikációból), Éjszakai lendület (C modell) – előzetes regisztráció, Holtversenyek ábécérendű feloldása, Rejtett „régi tag” szűrő, IBKR_MAX_ORDER_VALUE_USD megbízáslimit, Koncentrált Kelly + szűk ATR-stop (B család) (+4 more)

### Community 63 - "Napi rutin tesztjei"
Cohesion: 0.22
Nodes (6): _eligible(), test_kill_switch_mellett_nincs_vetel_de_zarasi_javaslat_van(), test_mag_profil_top5_es_etf_mag(), test_veteli_kor_fordulo_napjan_csak_top_n(), test_veteli_kor_kozbenso_napon_top_2n(), test_veteli_kor_regi_hibaja()

### Community 67 - "Bot üzemeltetés, CI"
Cohesion: 0.20
Nodes (8): tesztek CI workflow (GitHub Actions pytest), Daily run schedule (NY 15:40 target, 16:05 fill capture), Fills log with fees (bot/naplo/kotesek.csv), IBC (IbcAlpha) TWS/Gateway auto-login, IBKR paper bot, Bot state files (bot/naplo/YYYY-MM-DD.json, allapot.json), Windows Task Scheduler setup (bot/telepites.ps1, WakeToRun), Weekly report (paper return vs SPY vs server window_backtest)

### Community 68 - "Tőkeáttétel-ellenőrzés"
Cohesion: 0.33
Nodes (4): blend(), lev_sleeve(), main(), zaro()

### Community 70 - "Hosszú távú eredmények"
Cohesion: 0.36
Nodes (8): 12-1 momentum (MOM), Ítélet: a C modell nem ment át (K4, K6, K7 bukott), Félméret-mód SMA200 alatt, konzervativ és agressziv profil (v6.0-ban megszűnt), lendulet profil (top-3, 12-1 momentum), Hosszú távú backtest és a dinamikus univerzum vizsgálata, Teljes rezsimszűrő (SPY < SMA200: kiszállás), Válságvédelem (v6.2, kétlépcsős piaci szabály)

### Community 76 - "Kronos profil eredményei"
Cohesion: 0.48
Nodes (7): Kronos-gyorsítótár (havi előrejelzések, state/kronos_cache), arXiv:2607.26792 (Kronos-korpusz vége: 2024 június), kronos + inverz volatilitás méretezés, Kronos idősor-alapmodell (Shi és mtsai., arXiv:2508.02739), kronos profil (kísérleti, paper), Kronos a kronos profilban (v6.1) – vizsgálat, Szennyezett vs tiszta időszak (2024-07-01 határ)

### Community 77 - "Tőkeáttételes ETF-profilok"
Cohesion: 0.43
Nodes (6): agressziv_alpha profil (50% SOXL/TLT + 50% lendulet), PRIIPs-korlát (EU lakossági számla), Szintetikus 3x ETF (napi újrasúlyozás), tokeattetes_mag profil (70% UPRO/TLT + 30% momentum), Tőkeáttételes rezsim-ETF (A család), Napi volatilitás-fék (20 napos vol > 2× 3 éves medián)

### Community 78 - "pytest (külső)"
Cohesion: 0.14
Nodes (5): test_24_honapos_backtest(), test_tartasi_ido(), test_kutatasi_dij_egyezik_a_szerverevel(), test_size_position_egesz_darab_es_megfizethetetlen(), test_bot_az_aktiv_profilt_hasznalja_es_figyelmeztet()

### Community 85 - "C modell kontrollok"
Cohesion: 0.40
Nodes (5): Elfogadási feltételek K1–K8, Havi Fama–MacBeth regresszió (Newey–West, 6 késés), 12 véletlen 75%-os részuniverzum teszt, 20 véletlen zajkeverék kontroll, Véletlen pontszámú kontroll (20 mag)

### Community 86 - "Fölösleges forgás"
Cohesion: 0.60
Nodes (4): Gyors zárás aránya (≤4 / ≤6 nap), Kis számla díjterhe (IBKR Pro fix díj + 3 bp), Fölösleges forgás: a vételi kör a tartási határon belül, Top-3N vételi kör hiba (v5.3-ig)

## Knowledge Gaps
- **22 isolated node(s):** `Ali-Hirshleifer 2017 (insider classification on sales adds nothing)`, `Cohen-Malloy-Pomorski opportunistic insiders`, `Martineau 2022 (no post-earnings drift after 2006)`, `Ken French data library`, `Dry-run mode (--dry-run, --most)` (+17 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 758 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **27 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `FakeIB` connect `Hamis IB` to `Preflight és időzítés`, `Kötésnapló tesztjei`, `Bot–motor konzisztencia`?**
  _High betweenness centrality (0.043) - this node is a cross-community bridge._
- **What connects `Ali-Hirshleifer 2017 (insider classification on sales adds nothing)`, `Cohen-Malloy-Pomorski opportunistic insiders`, `Martineau 2022 (no post-earnings drift after 2006)` to the rest of the system?**
  _22 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Preflight és időzítés` be split into smaller, more focused modules?**
  _Cohesion score 0.07740112994350283 - nodes in this community are weakly interconnected._
- **Why does `Bot` connect `Bot: napi futás` to `Bot: indítás, naplózás`, `Bot: vétel, zárás, stopok`, `Bot: napi állapot`, `Bot: teljesülések`, `Bot: IB záróidő`?**
  _High betweenness centrality (0.043) - this node is a cross-community bridge._
- **Should `PIT backtest-motor` be split into smaller, more focused modules?**
  _Cohesion score 0.06599326599326599 - nodes in this community are weakly interconnected._
- **Why does `install()` connect `Bot–motor konzisztencia` to `Éjszakai lendület kódja`, `Kötésnapló tesztjei`, `Hamis IB`?**
  _High betweenness centrality (0.022) - this node is a cross-community bridge._
- **Should `v5.3: végrehajtás, megbízások` be split into smaller, more focused modules?**
  _Cohesion score 0.07103825136612021 - nodes in this community are weakly interconnected._