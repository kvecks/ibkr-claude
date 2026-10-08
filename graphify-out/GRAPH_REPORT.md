# Graph Report - ibkr-claude  (2026-10-08)

## Corpus Check
- 77 files · ~162,755 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 75 file(s) not represented in the graph (top: .csv 60, (none) 10, .gz 2)

## Summary
- 2181 nodes · 5405 edges · 99 communities (72 shown, 27 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 155 edges (avg confidence: 0.84)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Preflight és időzítés
- PIT backtest-motor
- v5.3: végrehajtás, megbízások
- v5.3: árfolyam, lehetőségek
- v5 szerver: modul, promptok
- v5 szerver: végrehajtás, állapot
- v5.3: piac, promptok
- Hamis IB
- Kronos-értékelés
- v5.3: számla, méretezés
- Bot tesztjei
- v5 szerver: napi terv, univerzum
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
- Túltanulás-statisztika
- Kronos tesztjei
- Kronos-mérés és modell
- Éjszakai lendület kódja
- v5.3: hibák, vészfék, PDF
- Nagy kockázatú ellenőrzések
- v5 szerver: árfolyamadat
- v5 szerver: Kronos-gyorsítótár
- v5 szerver: piaci szabály, idő
- Bot: indítás, naplózás
- v5.3: eszközök, keresés
- Telegram
- v5 szerver: méretezés, díj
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
- v5 szerver: kockázati kapu
- Kronos PIT-előrejelzés
- Kronos prediktor
- Kronos gyors mintavétel
- Kronos kvantáló (BSQ)
- Stresszteszt
- Szimulátor (Sim)
- Kronos döntési kapu
- Kronos-előrejelzés tesztjei
- Tőkeáttételes adatok
- Kis számla és konzisztencia
- Bot tesztóra, Telegram
- Vagyongörbék (ábra)
- Éjszakai lendület, adat
- Módszertan: előregisztráció
- Válságvédelem, Kronos-stressz
- Napi rutin tesztjei
- Kronos-stresszpályák
- Repó-jelöltek, profilok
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
- Backtest-tesztek
- v5 szerver: IB-ütemező
- v5.3: IB-ütemező
- Követő stop szimuláció
- Végrehajtási biztonság
- Bot: teljesülések
- Kronos kettős fej
- C modell kontrollok
- Fölösleges forgás
- Inverz volatilitás jelölt
- Kronos entrópia
- Zárási terv, kerekítés

## God Nodes (most connected - your core abstractions)
1. `Bot` - 50 edges
2. `run_daily_routine()` - 50 edges
3. `FakeIB` - 36 edges
4. `daily_plan()` - 34 edges
5. `_tool()` - 32 edges
6. `_fnum()` - 29 edges
7. `botenv()` - 29 edges
8. `build_context()` - 27 edges
9. `_cli_run()` - 27 edges
10. `_tool()` - 26 edges

## Surprising Connections (you probably didn't know these)
- `daily_plan()` --implements--> `Megfizethetetlen jelölt kihagyása`  [INFERRED]
  ibkr_mcp_v5.py → kutatas/KISSZAMLA.md
- `EWMA volatilitás (λ = 0,94)` --semantically_similar_to--> `ewma_vol()`  [INFERRED] [semantically similar]
  kutatas/KRONOS.md → kutatas/repok.py
- `exit_rank_limit()` --implements--> `Vételi kör a tartási határon belül (v6.0 javítás)`  [EXTRACTED]
  ibkr_mcp_v5.py → kutatas/FORGAS.md
- `_px()` --implements--> `Centre kerekített limitár (_px, _px_down)`  [EXTRACTED]
  ibkr_mcp_v5.py → kutatas/REPOK.md
- `size_position()` --implements--> `Egész darabos kerekítés`  [EXTRACTED]
  ibkr_mcp_v5.py → kutatas/KISSZAMLA.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Paper bot safety rules** — bot_bot_paper_lock, bot_bot_kill_switch, bot_bot_daily_limit, bot_bot_submission_deadline, bot_bot_data_validation, bot_bot_duplicate_order_guard, bot_bot_single_instance_lock, bot_bot_stop_file [EXTRACTED 1.00]
- **Kronos vendoring and probabilistic forecasting** — kronos_forras_kronos_foundation_model, kronos_forras_vendored_model_files, kronos_forras_unaveraged_sampling, kronos_forras_hf_weights [EXTRACTED 1.00]
- **Rejected trading-rule candidates from awesome-systematic-trading** — kutatas_awesome_turbulence_exit, kutatas_awesome_tbill_cash_parking, kutatas_awesome_ear_filter, kutatas_awesome_insider_selling_filter, kutatas_awesome_awesome_systematic_trading_review [EXTRACTED 1.00]
- **C modell robusztussági tesztsor** — kutatas_ejszakai_eloregisztracio_fama_macbeth, kutatas_ejszakai_eloregisztracio_blokk_bootstrap, kutatas_ejszakai_eloregisztracio_zajkeverek_kontroll, kutatas_ejszakai_eloregisztracio_reszuniverzum_teszt, kutatas_ejszakai_eloregisztracio_fuggetlen_reprodukcio, kutatas_ejszakai_eloregisztracio_deflated_sharpe [EXTRACTED 1.00]
- **Momentum-alapú kereskedési profilok** — kutatas_eredmenyek_lendulet_profil, kutatas_eredmenyek_momentum_profil, kutatas_eredmenyek_mag_profil, kutatas_eredmenyek_kronos_kronos_profil, kutatas_high_risk_agressziv_alpha, kutatas_high_risk_tokeattetes_mag [INFERRED 0.85]
- **High-alpha jelöltcsaládok (A/B/C)** — kutatas_high_risk_tokeattetes_rezsim_etf, kutatas_high_risk_kelly_atr_stop, kutatas_high_risk_volumen_kitores [EXTRACTED 1.00]
- **A kis számla lemaradásának okai** — kutatas_kisszamla_minimumdij_hatas, kutatas_kisszamla_egesz_darab_kerekites, kutatas_kisszamla_sulyzaj, kutatas_kisszamla_ibkr_pro_fix_dij, kutatas_kisszamla_kis_szamla_buntetes [EXTRACTED 1.00]
- **Négy előre regisztrált jelölt a K1–K8 feltételek ellen** — kutatas_repok_eloregisztracio_m_lotto_szuro, kutatas_repok_eloregisztracio_b_beta_szuro, kutatas_repok_eloregisztracio_v_inverz_volatilitas_suly, kutatas_repok_eloregisztracio_s_szektorkorlat, kutatas_repok_eloregisztracio_elfogadasi_feltetelek [EXTRACTED 1.00]
- **Piaci kockázatkezelés rétegei (félméret, BENT/KINT, ismeretlen állapot, vészfék)** — kutatas_valsagvedelem_sma200_felmeret, kutatas_valsagvedelem_bent_kint_allapotgep, kutatas_valsagvedelem_ismeretlen_allapot, kutatas_valsagvedelem_vesfek_kill_switch [EXTRACTED 1.00]
- **Strategy profile variants on point-in-time S&P 500 under v5.1 rules** — kutatas_abrak_vagyongorbek_profile_lendulet_top3, kutatas_abrak_vagyongorbek_profile_momentum_top5, kutatas_abrak_vagyongorbek_profile_full_regime_filter, kutatas_abrak_vagyongorbek_profile_core_50_spy, kutatas_abrak_vagyongorbek_v5_1_daily_routine [EXTRACTED 1.00]
- **Universe choice drives backtest result (survivorship bias test)** — kutatas_abrak_vagyongorbek_universe_current_sp500, kutatas_abrak_vagyongorbek_universe_fixed_49, kutatas_abrak_vagyongorbek_universe_point_in_time_sp500, kutatas_abrak_vagyongorbek_survivorship_bias [INFERRED 0.85]

## Communities (99 total, 27 thin omitted)

### Community 0 - "Preflight és időzítés"
Cohesion: 0.05
Nodes (40): budapest(), calendar_warning(), close_time(), ib_close_time(), is_trading_day(), ny_date_of(), ny_dt(), plan_for() (+32 more)

### Community 1 - "PIT backtest-motor"
Cohesion: 0.06
Nodes (28): holdings(), main(), small_fees(), stats(), main(), run(), run(), summarize() (+20 more)

### Community 2 - "v5.3: végrehajtás, megbízások"
Cohesion: 0.07
Nodes (39): _account_checks(), _await(), _await_cancel(), _basic_checks(), _buy_text(), job(), confirm_order(), job() (+31 more)

### Community 3 - "v5.3: árfolyam, lehetőségek"
Cohesion: 0.06
Nodes (35): atr(), _avg_score(), _bt_returns(), build_opportunities(), _cache_path(), data_checks(), dollar_vol20(), _drop_partial() (+27 more)

### Community 4 - "v5 szerver: modul, promptok"
Cohesion: 0.05
Nodes (31): _acquire_file_lock(), _connect(), daily_routine_status(), _ef(), _envf(), _envi(), _fetch_sp500_github(), _fetch_sp500_wikipedia() (+23 more)

### Community 5 - "v5 szerver: végrehajtás, állapot"
Cohesion: 0.07
Nodes (38): activate_kill_file(), _await(), _await_cancel(), job(), _check_phrase(), confirm_order(), job(), create_token() (+30 more)

### Community 6 - "v5.3: piac, promptok"
Cohesion: 0.06
Nodes (37): _asof_key(), _atm_iv(), _connect(), daily_routine_status(), _ef(), _envf(), _envi(), _ewma_var() (+29 more)

### Community 7 - "Hamis IB"
Cohesion: 0.06
Nodes (10): Contract, FakeIB, LimitOrder(), MarketOrder(), Option(), Order, OrderStatus, Stock() (+2 more)

### Community 8 - "Kronos-értékelés"
Cohesion: 0.09
Nodes (30): consolidate(), eval_days(), evaluate(), kr(), ewma_vol(), fmt_report(), forecast_dir(), fwd_ret() (+22 more)

### Community 9 - "v5.3: számla, méretezés"
Cohesion: 0.07
Nodes (32): _accounts(), analyst_info(), build_context(), build_option_context(), calculate_position_size(), cancel_buy_orders(), default_stop(), _exp_ib() (+24 more)

### Community 10 - "Bot tesztjei"
Cohesion: 0.08
Nodes (31): last_close(), botenv(), _orders(), test_adat_hianyzo_arak(), test_adat_spy_nem_friss(), test_adat_ugro_jelolt_kimarad(), test_chat_profilja_es_javaslatai_erintetlenek(), test_eles_kapcsolo_nincs() (+23 more)

### Community 11 - "v5 szerver: napi terv, univerzum"
Cohesion: 0.06
Nodes (29): _cache_age_days(), core_symbol_set(), daily_plan(), eligible_rank(), exit_suggestions(), get_dynamic_universe(), is_momentum_position(), kronos_brief() (+21 more)

### Community 12 - "v5 szerver: CLI, profilok"
Cohesion: 0.08
Nodes (27): apply_profile(), _ascii_key(), _asof_key(), _bg_run(), runner(), _cli_ascii(), _cli_backtest_args(), _cli_confirm() (+19 more)

### Community 13 - "PIT-adat és faktorok"
Cohesion: 0.08
Nodes (19): lendulet risk profile (momentum strategy), Ali-Hirshleifer 2017 (insider classification on sales adds nothing), awesome-systematic-trading review (364 links), Cohen-Malloy-Pomorski opportunistic insiders, Ken French data library, Martineau 2022 (no post-earnings drift after 2006), ff_factors(), ols_nw() (+11 more)

### Community 15 - "v5 szerver: számla, zárás"
Cohesion: 0.08
Nodes (27): _accounts(), build_context(), build_option_context(), calculate_position_size(), days_to_expiry(), _exp_ib(), _exp_iso(), _fnum() (+19 more)

### Community 16 - "v5.3: napi rutin"
Cohesion: 0.08
Nodes (27): backtest_momentum(), _backtest_text(), core_note(), core_symbol_set(), days_to_expiry(), eligible_rank(), exit_rank_limit(), exit_suggestions() (+19 more)

### Community 17 - "v5.3: állapotfájlok"
Cohesion: 0.08
Nodes (24): _cache_age_days(), _check_phrase(), deactivate_kill_switch(), _default_state(), fetch_fundamentals(), find_mispricing(), get_dynamic_universe(), half_positions() (+16 more)

### Community 18 - "Repó-kutatás"
Cohesion: 0.10
Nodes (18): met(), nw_t(), pct(), beta(), daily_returns(), diagnozis(), m(), ewma_vol() (+10 more)

### Community 19 - "Kötésnapló tesztjei"
Cohesion: 0.10
Nodes (17): _frame(), market(), prev_business_day(), write_cache(), test_megfizethetetlen_jelolt_kimarad_es_a_kovetkezo_jon(), test_backtest_adott_kezdonaptol(), make(), rows() (+9 more)

### Community 20 - "v5 szerver: napi rutin, PDF"
Cohesion: 0.10
Nodes (22): activate_kill_switch(), _backtest_text(), cancel_buy_orders(), cancel_order(), check_balance(), core_note(), _f(), ib_job() (+14 more)

### Community 21 - "Válság- és kisszámla-tesztek"
Cohesion: 0.15
Nodes (15): test_tartasi_ido(), test_bot_osszefoglalo_kihagyott_jelolt(), test_kutatasi_dij_egyezik_a_szerverevel(), test_size_position_egesz_darab_es_megfizethetetlen(), test_heti_jelentes(), crisis_data(), CrisisRun, test_bot_futas_kozben_bekapcsolt_veszfek_meg_aznap_jelez() (+7 more)

### Community 22 - "Bot–motor konzisztencia"
Cohesion: 0.11
Nodes (15): check_day(), _cli_loader(), compare(), decision_days(), _frame(), install(), load_panel(), main() (+7 more)

### Community 23 - "Tőkeáttételes kutatás"
Cohesion: 0.11
Nodes (15): blend(), _Keys, main(), add(), run_p(), neighbours(), off_key(), pick() (+7 more)

### Community 24 - "Túltanulás-statisztika"
Cohesion: 0.12
Nodes (16): main(), bh_fdr(), p_from_t(), pbo_cscv(), frames(), panel(), test_ejszakai_hozam_es_ablak(), test_motor_pontszam_es_reszuniverzum() (+8 more)

### Community 25 - "Kronos tesztjei"
Cohesion: 0.16
Nodes (19): _eligible(), FakeForecaster, _strip(), test_ertekeles_fajl_kapu(), test_hiba_utan_ujraprobal(), test_idotullepes_utan_nem_all_sorba(), test_kronos_backtest_kapu_zarva_lendulet(), test_kronos_backtest_kronos_nelkul_nem_lesz_lendulet() (+11 more)

### Community 26 - "Kronos-mérés és modell"
Cohesion: 0.08
Nodes (5): Kronos, KronosTokenizer, frame(), main(), random_forecaster()

### Community 27 - "Éjszakai lendület kódja"
Cohesion: 0.14
Nodes (15): blend(), boot_idx(), deflated_sharpe(), diagnozis(), intraday(), main(), line(), rec() (+7 more)

### Community 28 - "v5.3: hibák, vészfék, PDF"
Cohesion: 0.08
Nodes (18): _acquire_file_lock(), activate_kill_file(), activate_kill_switch(), build_pdf(), chart_backtest(), chart_mc(), ensure_dirs(), _err() (+10 more)

### Community 29 - "Nagy kockázatú ellenőrzések"
Cohesion: 0.12
Nodes (14): cash_curve(), lendulet_curve(), leveraged(), _m(), panel(), report(), rf_daily(), series() (+6 more)

### Community 30 - "v5 szerver: árfolyamadat"
Cohesion: 0.12
Nodes (18): atr(), _cache_path(), data_checks(), dollar_vol20(), _drop_partial(), fetch_ib_chunk(), fetch_ib_one(), fetch_yahoo() (+10 more)

### Community 31 - "v5 szerver: Kronos-gyorsítótár"
Cohesion: 0.09
Nodes (17): build_pdf(), generate_pdf_report(), half_positions(), _kronos_cache_file(), _kronos_cache_get(), _kronos_cache_prune(), _kronos_cache_put(), _kronos_failed() (+9 more)

### Community 32 - "v5 szerver: piaci szabály, idő"
Cohesion: 0.11
Nodes (15): _default_state(), _entry_pool(), exit_rank_limit(), iso_week(), _last_closed_session(), market_exit_state(), market_exit_text(), market_open_clock() (+7 more)

### Community 33 - "Bot: indítás, naplózás"
Cohesion: 0.11
Nodes (9): Dry-run mode (--dry-run, --most), BotAbort, configure_server(), load_server(), main(), _Mask, profile_warning(), setup_logging() (+1 more)

### Community 34 - "v5.3: eszközök, keresés"
Cohesion: 0.08
Nodes (13): analyze_upside_for_tickers(), cancel_order(), check_balance(), get_stock_price(), market_news(), news_items(), opportunity_scan(), opportunity_text() (+5 more)

### Community 35 - "Telegram"
Cohesion: 0.11
Nodes (10): CI check: Telegram token file not in repo, Telegram daily summary and instant alerts, chat_ids(), main(), get_updates(), load_config(), mask(), _post() (+2 more)

### Community 36 - "v5 szerver: méretezés, díj"
Cohesion: 0.11
Nodes (14): commission_usd(), Config, default_stop(), half_cfg(), _live_period(), market_exit_states(), proposal_order(), _ranked_at() (+6 more)

### Community 37 - "Kelly-kutatás"
Cohesion: 0.15
Nodes (14): _dd_info(), diag(), evaluate(), grid(), main(), add(), make_cfg(), neighbours() (+6 more)

### Community 38 - "Tesztkörnyezet (conftest)"
Cohesion: 0.11
Nodes (9): _close_log_handlers(), Env, install_fake(), load_server(), _load(), make_env(), _make(), no_network() (+1 more)

### Community 39 - "Bot: vétel, zárás, stopok"
Cohesion: 0.18
Nodes (5): fn(), fn(), make(), fn(), Item

### Community 40 - "v5.3: CLI, profilok"
Cohesion: 0.13
Nodes (16): apply_profile(), _cli_ascii(), _cli_backtest_args(), _cli_confirm(), _cli_input(), cli_main(), _cli_menu(), _cli_progress() (+8 more)

### Community 41 - "Profilok tesztjei"
Cohesion: 0.10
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

### Community 47 - "v5 szerver: kockázati kapu"
Cohesion: 0.13
Nodes (11): _account_checks(), _basic_checks(), _buy_text(), exposure_info(), parancsok(), prepare_order(), prepare_proposal_order(), risk_check_buy() (+3 more)

### Community 48 - "Kronos PIT-előrejelzés"
Cohesion: 0.21
Nodes (9): build(), build(), cache_dir(), candidates(), control(), frame(), load_cache(), main() (+1 more)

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
Cohesion: 0.18
Nodes (6): ibkr_fee(), Sim, act_px(), fee_of(), sell_net(), size_frac()

### Community 54 - "Kronos döntési kapu"
Cohesion: 0.14
Nodes (3): kronos_verdict(), Kronos-értékelés (v6.2), Időpont-helyes S&P 500 univerzum

### Community 55 - "Kronos-előrejelzés tesztjei"
Cohesion: 0.16
Nodes (6): future_days(), seed_for(), summarize(), fake_fc(), test_kronos_mintavetel_egyezik_az_eredetivel(), test_summarize()

### Community 56 - "Tőkeáttételes adatok"
Cohesion: 0.13
Nodes (3): Data, lev_returns(), proxy_returns()

### Community 57 - "Kis számla és konzisztencia"
Cohesion: 0.14
Nodes (6): Kis számla büntetés (évi 0,6–1,4 pont 5000 USD-nél), Kis számla realitása (v6.2), NVDA 2024-es split előtti ár (−3,3 pont 2024-ben), Konzisztencia-teszt (bot vs. kutatási motor), Likviditási küszöb (20 M USD napi forgalom), Megbízásonkénti USD-limit (10 000 USD)

### Community 58 - "Bot tesztóra, Telegram"
Cohesion: 0.15
Nodes (5): _make(), Clock, Sent, __init__(), test_telegram_osszefoglalo_es_darabolas()

### Community 59 - "Vagyongörbék (ábra)"
Cohesion: 0.23
Nodes (14): Vagyongörbék (equity curves 1997-2026, log scale), Point-in-time S&P 500: profiles and variants (right panel), Profile: mag (50% SPY core) 68x, Profile: teljes rezsimszűrő (full regime filter) 107x, Profile: lendület (top3) 264x, Profile: momentum (top5) 159x, github.com/Johnbrick123/sp500-data (pre-2005 delisted prices incomplete), SPY benchmark (17x) (+6 more)

### Community 60 - "Éjszakai lendület, adat"
Cohesion: 0.15
Nodes (14): Elavult nyitóár (nyitó = előző záró), Éjszakai hozam on(i,u) = ln(O/C_prev), Éjszakai lendület ONM (231 napos összeg, ≥200 érvényes nap), A tug of war: Overnight versus intraday expected returns (Lou, Polk, Skouras 2019, JFE), Éjszakai lendület (C modell) – végleges teszt, Napközbeni keverék kontroll, PIT-adathibák (PBG split, EXPE spin-off, JCI), mag profil (50% SPY + top-5) (+6 more)

### Community 61 - "Módszertan: előregisztráció"
Cohesion: 0.18
Nodes (12): Páros blokk-bootstrap (63 napos blokk, 2000 ismétlés), Deflated Sharpe Ratio, Független reprodukció (második ágens a specifikációból), Éjszakai lendület (C modell) – előzetes regisztráció, Holtversenyek ábécérendű feloldása, Rejtett „régi tag” szűrő, IBKR_MAX_ORDER_VALUE_USD megbízáslimit, Koncentrált Kelly + szűk ATR-stop (B család) (+4 more)

### Community 62 - "Válságvédelem, Kronos-stressz"
Cohesion: 0.19
Nodes (4): Kronos-small idősor-alapmodell (arXiv 2508.02739), Válságvédelem: kétlépcsős piaci szabály (v6.2), mag profil (kézzel kezelt ETF-mag), momentum profil

### Community 63 - "Napi rutin tesztjei"
Cohesion: 0.22
Nodes (6): _eligible(), test_kill_switch_mellett_nincs_vetel_de_zarasi_javaslat_van(), test_mag_profil_top5_es_etf_mag(), test_veteli_kor_fordulo_napjan_csak_top_n(), test_veteli_kor_kozbenso_napon_top_2n(), test_veteli_kor_regi_hibaja()

### Community 64 - "Kronos-stresszpályák"
Cohesion: 0.27
Nodes (4): bootstrap(), kronos_paths(), main(), max_drawdown()

### Community 65 - "Repó-jelöltek, profilok"
Cohesion: 0.29
Nodes (5): A 30 jelölt (lendulet, 12-1 momentum szerinti első 30), kronos profil, lendulet profil (3 papíros momentum), Vibe-Trading (HKUDS 0.1.16), Három külső repó – végleges, előre regisztrált teszt

### Community 67 - "Bot üzemeltetés, CI"
Cohesion: 0.20
Nodes (8): tesztek CI workflow (GitHub Actions pytest), Daily run schedule (NY 15:40 target, 16:05 fill capture), Fills log with fees (bot/naplo/kotesek.csv), IBC (IbcAlpha) TWS/Gateway auto-login, IBKR paper bot, Bot state files (bot/naplo/YYYY-MM-DD.json, allapot.json), Windows Task Scheduler setup (bot/telepites.ps1, WakeToRun), Weekly report (paper return vs SPY vs server window_backtest)

### Community 68 - "Tőkeáttétel-ellenőrzés"
Cohesion: 0.31
Nodes (5): blend(), lev_sleeve(), main(), show(), zaro()

### Community 70 - "Hosszú távú eredmények"
Cohesion: 0.36
Nodes (8): 12-1 momentum (MOM), Ítélet: a C modell nem ment át (K4, K6, K7 bukott), Félméret-mód SMA200 alatt, konzervativ és agressziv profil (v6.0-ban megszűnt), lendulet profil (top-3, 12-1 momentum), Hosszú távú backtest és a dinamikus univerzum vizsgálata, Teljes rezsimszűrő (SPY < SMA200: kiszállás), Válságvédelem (v6.2, kétlépcsős piaci szabály)

### Community 76 - "Kronos profil eredményei"
Cohesion: 0.48
Nodes (7): Kronos-gyorsítótár (havi előrejelzések, state/kronos_cache), arXiv:2607.26792 (Kronos-korpusz vége: 2024 június), kronos + inverz volatilitás méretezés, Kronos idősor-alapmodell (Shi és mtsai., arXiv:2508.02739), kronos profil (kísérleti, paper), Kronos a kronos profilban (v6.1) – vizsgálat, Szennyezett vs tiszta időszak (2024-07-01 határ)

### Community 77 - "Tőkeáttételes ETF-profilok"
Cohesion: 0.43
Nodes (6): agressziv_alpha profil (50% SOXL/TLT + 50% lendulet), PRIIPs-korlát (EU lakossági számla), Szintetikus 3x ETF (napi újrasúlyozás), tokeattetes_mag profil (70% UPRO/TLT + 30% momentum), Tőkeáttételes rezsim-ETF (A család), Napi volatilitás-fék (20 napos vol > 2× 3 éves medián)

### Community 82 - "Végrehajtási biztonság"
Cohesion: 0.40
Nodes (4): Heti Telegram-jelentés, LOC (záróáras limit) megbízás, Előzetes regisztráció: három külső repó, nautilus_trader (v2.0.0rc7)

### Community 85 - "C modell kontrollok"
Cohesion: 0.40
Nodes (5): Elfogadási feltételek K1–K8, Havi Fama–MacBeth regresszió (Newey–West, 6 késés), 12 véletlen 75%-os részuniverzum teszt, 20 véletlen zajkeverék kontroll, Véletlen pontszámú kontroll (20 mag)

### Community 86 - "Fölösleges forgás"
Cohesion: 0.60
Nodes (4): Gyors zárás aránya (≤4 / ≤6 nap), Kis számla díjterhe (IBKR Pro fix díj + 3 bp), Fölösleges forgás: a vételi kör a tartási határon belül, Top-3N vételi kör hiba (v5.3-ig)

## Knowledge Gaps
- **21 isolated node(s):** `Dry-run mode (--dry-run, --most)`, `Windows Task Scheduler setup (bot/telepites.ps1, WakeToRun)`, `IBC (IbcAlpha) TWS/Gateway auto-login`, `Kronos MIT License (ShiYu 2025)`, `Kronos weights from Hugging Face (NeoQuasar Kronos-small/base, Kronos-Tokenizer-base, pinned revisions)` (+16 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 754 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **27 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `FakeIB` connect `Hamis IB` to `Preflight és időzítés`, `Kötésnapló tesztjei`, `Bot–motor konzisztencia`?**
  _High betweenness centrality (0.049) - this node is a cross-community bridge._
- **What connects `Dry-run mode (--dry-run, --most)`, `Windows Task Scheduler setup (bot/telepites.ps1, WakeToRun)`, `IBC (IbcAlpha) TWS/Gateway auto-login` to the rest of the system?**
  _21 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Preflight és időzítés` be split into smaller, more focused modules?**
  _Cohesion score 0.05126582278481013 - nodes in this community are weakly interconnected._
- **Why does `Bot` connect `Bot: napi futás` to `Bot: indítás, naplózás`, `Bot: vétel, zárás, stopok`, `Bot: napi állapot`, `Bot: teljesülések`, `Bot: IB záróidő`?**
  _High betweenness centrality (0.043) - this node is a cross-community bridge._
- **Should `PIT backtest-motor` be split into smaller, more focused modules?**
  _Cohesion score 0.061343204653622425 - nodes in this community are weakly interconnected._
- **Why does `install()` connect `Bot–motor konzisztencia` to `Túltanulás-statisztika`, `Kötésnapló tesztjei`, `Hamis IB`?**
  _High betweenness centrality (0.033) - this node is a cross-community bridge._
- **Should `v5.3: végrehajtás, megbízások` be split into smaller, more focused modules?**
  _Cohesion score 0.07103825136612021 - nodes in this community are weakly interconnected._