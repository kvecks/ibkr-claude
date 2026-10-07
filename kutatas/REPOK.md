# Három külső repó (nautilus_trader, skfolio, Vibe-Trading) – a végleges, előre regisztrált teszt

*2026-10-08.*
- *Előzetes regisztráció: `REPOK_ELOREGISZTRACIO.md`, a teszt előtt commitolva (`75ad9f5`).*
- *Kód: `kutatas/repok.py`, `kutatas/tobbszoros.py` és a motor-hookok a `pit_backtest.py`-ban, a futás előtt
  commitolva (`953413e`).*
- *Nyers eredmény: `repok_eredmeny.csv` és `.json`.*
- *Az utólagos diagnózis (`--diagnozis`) a futás után került a kódba, eredménye: `repok_diagnozis.json`.*
- *Adat: időpont-helyes S&P 500, 1997-01-02 – 2026-10-01, 6 bp/oldal, ha nincs másképp jelölve.*

## Ítélet: egyik jelölt sem ment át

**A mostani `lendulet` marad. A szerverbe, a botba és a profilokba nem kerül új kereskedési szabály.**

| | évi hozam | legnagyobb visszaesés | Sharpe | Sharpe 1997–2009 | Sharpe 2010–2026 | bukott feltételek |
|---|---|---|---|---|---|---|
| **mostani** (`lendulet` + válságvédelem) | 22,8% | −49,6% | 0,76 | 0,85 | 0,68 | – |
| M – lottó-szűrő (Vibe-Trading) | 17,3% | −51,0% | 0,66 | 0,78 | 0,55 | K1, K3–K8 |
| B – béta-szűrő (Vibe-Trading) | 10,6% | −47,0% | 0,51 | 0,52 | 0,51 | K1, K3–K8 |
| V – inverz volatilitás szerinti súly (skfolio) | 23,1% | −50,9% | 0,77 | 0,82 | 0,72 | K1, K3, K8 |
| S – szektoronként 1 papír (Vibe-Trading) | 18,0% | −46,0% | 0,71 | 0,79 | 0,65 | K1, K3, K5, K6, K8 |

- **A két szűrő (M, B) rontja a lendületet.**
  - A 30 jelölt közül éppen a kizártak hoztak többet a következő hónapban: a lottó-szűrőnél +0,19%/hó (t = 0,7), a
    béta-szűrőnél +0,36%/hó (t = 1,0).
  - A lendület-vezetők közül a nagy ugrásúak és a nagy bétájúak viszik a hozam egy részét.
  - A két akadémiai anomália (MAX, alacsony béta) a teljes piacon, long-short formában mért hatás. Egy 30-as
    lendület-listán belül, csak long oldalon itt nem működött.
- **Az inverz volatilitás szerinti súlyozás (V) majdnem semleges.**
  - A teljes időszakban 0,76 → 0,77, de 1997–2009-ben rosszabb (0,85 → 0,82).
  - Egyenlő súllyal, ugyanazon a súlyozási úton 0,763 jön ki (a félméret-mód apró eltérése miatt), így maga az 1/σ
    csak +0,007 Sharpe.
  - A véletlen súlyozás is ennyit tud: a 20-ból 5 jobb, a 90. percentilis 0,79.
  - A napi volatilitás csak 35,4% → 35,0%.
- **A szektorkorlát (S) csökkenti a korrelációt, de a hozamot jobban.** A tartott papírok átlagos páronkénti
  korrelációja 0,35 → 0,30, a Sharpe viszont 0,76 → 0,71.
- **3 papírnál a véletlen is nagyot mozdít.**
  - A 20 véletlen kontroll Sharpe-ja jelöltenként 0,61 és 0,84 között szór, a mostani 0,76 a sáv közepén van.
  - Ami nem lépi át a kontrollok 90. percentilisét (K3), azt nem lehet megkülönböztetni attól, hogy egy apró
    szabálymódosítás véletlenül más papírokat választ.
  - Egyik jelölt sem lépte át.

## Elfogadási feltételek jelöltenként

A zárójelben a mostani értéke. ✓ = teljesül, ✗ = nem teljesül.

| | M | B | V | S |
|---|---|---|---|---|
| **K1** Sharpe nagyobb: teljes / 1997–2009 / 2010–2026 (0,76 / 0,85 / 0,68) | 0,66 / 0,78 / 0,55 ✗ | 0,51 / 0,52 / 0,51 ✗ | 0,77 / 0,82 / 0,72 ✗ | 0,71 / 0,79 / 0,65 ✗ |
| **K2** visszaesés legfeljebb 2 ponttal rosszabb (−49,6%) | −51,0% ✓ | −47,0% ✓ | −50,9% ✓ | −46,0% ✓ |
| **K3** Sharpe > a 20 véletlen kontroll 90. percentilise | 0,66 < 0,81 ✗ | 0,51 < 0,82 ✗ | 0,77 < 0,79 ✗ | 0,71 < 0,80 ✗ |
| **K4** mechanizmus | kizártak − megtartottak: +0,19%/hó, t = 0,7 ✗ | +0,36%/hó, t = 1,0 ✗ | volatilitás kisebb mindhárom időszakban ✓ | korreláció kisebb mindhárom időszakban ✓ |
| **K5** Sharpe 15 bp/oldal / 5 nap késés (0,73 / 0,72) | 0,60 / 0,54 ✗ | 0,43 / 0,46 ✗ | 0,74 / 0,73 ✓ | 0,66 / 0,64 ✗ |
| **K6** kis számla, 2010 / 2015 / 2020 (0,67 / 0,71 / 0,74) | 0,51 / 0,60 / 0,46 ✗ | 0,49 / 0,39 / 0,63 ✗ | 0,72 / 0,78 / 0,82 ✓ | 0,63 / 0,70 / 0,78 ✗ |
| **K7** mindkét szomszéd jobb (0,758) | 20%: 0,711, 40%: 0,574 ✗ | 20%: 0,501, 40%: 0,416 ✗ | 20 nap: 0,774, 60 nap: 0,766 ✓ | korr. 0,80: 0,764, korr. 0,70: 0,784 ✓ |
| **K8** 12 részuniverzumból legalább 9-ben jobb | 0/12 ✗ | 0/12 ✗ | 4/12 ✗ | 3/12 ✗ |

## 1. A jelöltek részletesen

### M – lottó-szűrő (a 30 jelöltből a 30% legnagyobb 21 napos MAX-ú nem vehető)

| | évi hozam | legnagyobb visszaesés | Sharpe | 1997–2009 | 2010–2026 |
|---|---|---|---|---|---|
| mostani | 22,8% | −49,6% | 0,76 | 27,7% / 0,85 | 18,9% / 0,68 |
| M (30%) | 17,3% | −51,0% | 0,66 | 23,3% / 0,78 | 12,6% / 0,55 |
| M 20% | 20,0% | −49,3% | 0,71 | 25,8% / 0,83 | 15,4% / 0,60 |
| M 40% | 13,1% | −50,2% | 0,57 | 13,0% / 0,57 | 12,8% / 0,57 |

- Minél többet zár ki, annál rosszabb.
- 20 véletlen kontroll (21 napos fehérzaj-maximum ugyanígy szűrve): Sharpe 0,70–0,82, medián 0,75. Mind a 20 jobb
  az M-nél.
- Mechanizmus, havonta a 30 jelölt között (kizártak − megtartottak, következő havi hozam, Newey–West t, 6 késés):

  | időszak | különbség | t | hónap |
  |---|---|---|---|
  | 1998–2026 | +0,19%/hó | 0,65 | 343 |
  | 1998–2009 | −0,11%/hó | −0,21 | 142 |
  | 2010–2026 | +0,40%/hó | 1,25 | 201 |

### B – béta-szűrő (a 30 jelöltből a 30% legnagyobb 252 napos SPY-bétájú nem vehető)

| | évi hozam | legnagyobb visszaesés | Sharpe | 1997–2009 | 2010–2026 |
|---|---|---|---|---|---|
| B (30%) | 10,6% | −47,0% | 0,51 | 9,9% / 0,52 | 11,0% / 0,51 |
| B 20% | 11,0% | −50,5% | 0,50 | 11,3% / 0,51 | 10,7% / 0,49 |
| B 40% | 7,4% | −44,5% | 0,42 | 9,6% / 0,52 | 5,5% / 0,34 |

- A legnagyobb bétájúak kizárása a hozam több mint felét elviszi, a visszaesés alig javul.
- 20 véletlen kontroll (252 napos fehérzaj-átlag): Sharpe 0,61–0,84, medián 0,76. Mind a 20 jobb a B-nél.
- Mechanizmus: 1998–2026-ban +0,36%/hó (t = 1,00), 1998–2009-ben +0,10%/hó (t = 0,14), 2010–2026-ban +0,54%/hó
  (t = 1,41). A kizártak hoztak többet.

### V – inverz volatilitás szerinti súlyozás (EWMA, felezési idő 40 nap, papíronként legfeljebb 50%)

| | évi hozam | legnagyobb visszaesés | Sharpe | 1997–2009 | 2010–2026 | napi volatilitás (évesítve) |
|---|---|---|---|---|---|---|
| mostani | 22,8% | −49,6% | 0,758 | 27,7% / 0,85 | 18,9% / 0,68 | 35,4% |
| egyenlő súly, a súlyozási úton (ellenőrzés) | 23,1% | −49,6% | 0,763 | 27,7% / 0,85 | 19,3% / 0,68 | 35,4% |
| V (40 nap) | 23,1% | −50,9% | 0,770 | 26,2% / 0,82 | 20,5% / 0,72 | 35,0% |
| V 20 nap | 23,2% | −50,3% | 0,774 | 25,7% / 0,82 | 20,9% / 0,73 | 34,7% |
| V 60 nap | 23,0% | −51,0% | 0,766 | 26,4% / 0,83 | 20,1% / 0,71 | 35,0% |

- A félidők között fordított a hatás: 1997–2009-ben rosszabb, 2010–2026-ban jobb.
- 20 véletlen kontroll (a σ-sorok véletlen papírhoz rendelve, ugyanaz az eloszlás): Sharpe 0,65–0,84, medián 0,74,
  90. percentilis 0,79. A 20-ból 5 jobb a V-nél.
- 15 bp/oldal költséggel 0,74 (a mostani 0,73), 5 napos késéssel 0,73 (a mostani 0,72).
- Kis számlán (5000 USD) mindhárom kezdésnél jobb: 2010: 18,4% / 0,67 → 20,3% / 0,72; 2015: 21,2% / 0,71 →
  24,0% / 0,78; 2020: 24,9% / 0,74 → 28,6% / 0,82. Ez nem kis-számla-hatás, lásd a 3. szakaszt.
- Részuniverzumok: 12-ből csak 4-ben jobb.

### S – szektorkorlát (szektoronként legfeljebb 1 papír, most 2)

| | évi hozam | legnagyobb visszaesés | Sharpe | 1997–2009 | 2010–2026 | átlagos páronkénti korreláció |
|---|---|---|---|---|---|---|
| mostani | 22,8% | −49,6% | 0,758 | 27,7% / 0,85 | 18,9% / 0,68 | 0,35 |
| S (szektoronként 1) | 18,0% | −46,0% | 0,710 | 20,0% / 0,79 | 16,2% / 0,65 | 0,30 |
| korrelációs limit 0,80 | 23,0% | −49,6% | 0,764 | 27,7% / 0,85 | 19,2% / 0,69 | – |
| korrelációs limit 0,70 | 23,8% | −49,6% | 0,784 | 27,9% / 0,86 | 20,5% / 0,72 | – |

- A korreláció csökken, de a hozam jobban: a legerősebb szektor második papírja gyakran a legjobb jelölt.
- 20 véletlen kontroll (véletlen szektorcímkékkel, szektoronként 1): Sharpe 0,68–0,83, medián 0,77. A 20-ból 18
  jobb az S-nél.
- 15 bp/oldal: 0,66; 5 napos késés: 0,64. Kis számlán csak 2020-ban jobb (0,74 → 0,78).
- Részuniverzumok: 12-ből 3-ban jobb.

## 2. Túltanulás (tájékoztató)

- **PBO** (CSCV, 16 blokk, 12 870 kombináció, 13 változat: a mostani, a 4 jelölt és a 8 szomszéd):
  - Értéke **0,28**: a mintán belül legjobb változat a mintán kívül az esetek 28%-ában a medián alá esik.
  - A mintán kívüli logit-rang mediánja +0,59.
  - A mintán belüli nyertes mintán kívüli Sharpe-ja szinte soha nem negatív (0,008%), mert mind ugyanaz a lendület,
    a változatok erősen együtt mozognak.
  - **Ha a 13 közül egyszerűen a legjobbat választanánk** (a korrelációs limit 0,70-et, Sharpe 0,78), minden negyedik
    esetben új adaton a középmezőny alá esne.
- **BH-FDR** (q = 10%) a két szűrő mechanizmus-tesztjére: M p = 0,51, B p = 0,32. Egyik sem szignifikáns, és az
  előjelük is fordított.

## 3. Utólagos diagnózis: V a kis számlán, és mennyi adat kellene

*Ez nem része az előzetes regisztrációnak, és a döntést nem változtatja.*

**A kérdés:** a V kis számlán mindhárom kezdésnél jobb volt (K6). Kis-számla-hatás ez, időszak-hatás, vagy a
véletlen súlyozás is ennyit adna?

**A mérés:** ugyanazokból a kezdésekből nagy (100 000 USD) és kis (5000 USD, egész darab, IBKR-díj) számlán:
mostani, egyenlő súly, 1/σ és 20 véletlen súlyozás (`python kutatas/repok.py --diagnozis`).

Évi hozam / Sharpe. A véletlen súlyoknál a Sharpe medián / 90. percentilis / maximum.

| kezdés | számla | mostani | egyenlő súly | V (1/σ) | 20 véletlen súlyozás | a V helye a 21-ből |
|---|---|---|---|---|---|---|
| 2010 | nagy | 18,8% / 0,67 | 19,2% / 0,68 | 20,5% / 0,72 | 0,65 / 0,75 / 0,78 | 5. |
| 2010 | kis | 18,4% / 0,67 | 18,9% / 0,68 | 20,3% / 0,72 | 0,64 / 0,74 / 0,78 | 4. |
| 2015 | nagy | 21,9% / 0,72 | 22,5% / 0,73 | 24,4% / 0,78 | 0,71 / 0,82 / 0,85 | 4. |
| 2015 | kis | 21,2% / 0,71 | 22,1% / 0,73 | 24,0% / 0,78 | 0,71 / 0,82 / 0,85 | 4. |
| 2020 | nagy | 25,0% / 0,74 | 26,2% / 0,76 | 28,5% / 0,81 | 0,74 / 0,81 / 0,91 | 4. |
| 2020 | kis | 24,9% / 0,74 | 25,2% / 0,75 | 28,6% / 0,82 | 0,74 / 0,82 / 0,92 | 5. |

- **Nem kis-számla-hatás.**
  - Ugyanabból a kezdésből nagy és kis számlán ugyanannyit javít: 2010-ben 0,72 és 0,72, 2015-ben 0,78 és 0,78,
    2020-ban 0,81 és 0,82.
  - Ez a 2010 utáni időszak hatása. 1997–2009-ben a V rosszabb (0,85 → 0,82).
- **A véletlen súlyozástól nem különböztethető meg.**
  - Mind a hat esetben 3–4 véletlen súlyozás jobb a V-nél: a 21-ből a 4. vagy 5. hely.
  - A 90. percentilist egyik sorban sem lépi át. A legszorosabb a 2020-as nagy számla: 0,806 < 0,811.
- **Az egyenlőtlen súly átlagosan árt.**
  - A véletlen súlyok mediánja az egyenlő súly alatt van.
  - Az 1/σ a véletlen súlyok jobbik negyedében van. Ez kevés ahhoz, hogy a véletlentől megkülönböztessük.
- **Mennyi új adat kellene a különbség kimutatásához?** A napi hozamkülönbség a mostanihoz képest, Newey–West t-vel:

  | | időszak | évi átlagos különbség | követési hiba | t | t = 2-höz kell |
  |---|---|---|---|---|---|
  | V (1/σ) | 1997–2026 | +0,08 pont | 4,0% | 0,11 | ~11 000 év |
  | V (1/σ) | 2010–2026 | +1,10 pont | 4,3% | 1,12 | ~60 év |
  | korrelációs limit 0,70 | 1997–2026 | +0,71 pont | 4,1% | 0,98 | ~135 év |
  | korrelációs limit 0,70 | 2010–2026 | +1,19 pont | 5,1% | 0,95 | ~73 év |

  - A „kell” oszlop: (2 / információs ráta)² év, azaz ennyi év adat kellene, ha a mért különbség pontosan igaz.
  - A kedvezőbb, 2010 utáni időszakot alapul véve is évtizedek.

## Mi került be

**Kereskedési szabály nem.** A szerver (`ibkr_mcp_v5.py`), a bot és a profilok változatlanok. Az `ibkr_mcp.py`
(v4.1) érintetlen.

A kutatási eszközök maradnak:

- **Motor-hookok** (`kutatas/pit_backtest.py`):
  - `Opts.screen`, `screen_drop`, `screen_pool`: szűrő az első N jelölt között.
  - `Opts.weights_raw`, `weight_cap`, `capped_weights`, `Sim.weight_targets`: súlyozás papíronkénti felső korláttal.
  - `Opts.cols_mask`: részuniverzum.
  - Alapértelmezésben kikapcsoltak, a mostani számok nem változtak (22,8% / −49,6% / 0,76, mint az `EJSZAKAI.md`-ben).
    A teszt ellenőrzi, hogy 0%-os szűrővel a számlagörbe bitre azonos.
- **Túltanulás elleni statisztika** (`kutatas/tobbszoros.py`, a Vibe-Trading `quantlib/multipletesting.py` ötlete
  alapján, saját kóddal): PBO (CSCV) és Benjamini–Hochberg FDR.
- **Jelek** (`kutatas/repok.py`): 21 napos MAX, 252 napos SPY-béta, EWMA-volatilitás.
- **Tesztek** (`tests/test_repok.py`):
  - a jelek nem látnak a jövőbe;
  - a jelek értéke kézzel számolva;
  - a súlykorlát és a V véletlen-kontrolljának súlyai;
  - a motor-hookok;
  - a PBO zajon ~0,5, valódi előnnyel < 0,1, és a BH-FDR példák.

## Repónként

### nautilus_trader
- Kereskedési platform, nem stratégia. A mellékelt stratégiák napon belüliek.
- A szimulátora nem kezel záróáras (LOC) megbízást, vállalati eseményt és időpont-helyes univerzumot. Az IB-adapterében
  nincs paper-számla-védelem.
- **A biztonsági ötletei nálunk már megvannak:**
  - centre kerekített limitár (`_px`, `_px_down`);
  - OCA-csoport 2-es típussal, szándékosan: részteljesülésnél a stop arányosan csökken;
  - vészfék (csak eladás) és STOP-fájl;
  - duplaküldés-védelem megbízás-azonosítóval;
  - bizonytalan kimenetelnél nincs vak újraküldés: Telegram-jelzés, és egy későbbi küldés előtt a bot a TWS-ben
    megkeresi a megbízás-azonosítót;
  - résnél a nyitóáron teljesülő stop a kutatási motorban.
- **Nem vettünk át belőle semmit.**

### skfolio
- Portfólió-optimalizáló könyvtár.
- 3 papírnál a kockázati paritás, a HRP, a HERC és az NCO lényegében inverz volatilitásra egyszerűsödik. Ezt teszteltük
  (V): nem ment át.
- A hozamra optimalizáló módszerek (max. Sharpe, Black–Litterman, robusztus CVaR) 3 papíron zajt illesztenek.
- A portfólió-szintű volatilitás-célzást már korábban elvetettük (`VALSAGVEDELEM.md`).
- **Nem vettünk át belőle semmit.**

### Vibe-Trading
- LLM-ügynökös kutatási asszisztens. A döntést az LLM hozza, ez egy determinisztikus, paperen futó botba nem illik.
- A napi OHLCV-ből számolható, még nem vizsgált ötleteit teszteltük: lottó-szűrő (M), béta-szűrő (B),
  szektor-/klaszterkorlát (S). Egyik sem ment át.
- **Átvettük a túltanulás elleni statisztikát** (PBO, BH-FDR), saját kóddal, kutatási eszközként.
- Ami nem illik, és miért: lásd `REPOK_ELOREGISZTRACIO.md`.

## Nyitott szálak (nem építjük be)

1. **V – inverz volatilitás szerinti súly.**
   - 2010 után nagy és kis számlán is jobb, 1997–2009-ben rosszabb.
   - A véletlen súlyozások jobbik negyedében van, de a 90. percentilis fölé soha nem jut.
   - A különbség olyan kicsi, hogy új adaton sem mutatható ki belátható időn belül (3. szakasz).
2. **Korrelációs limit 0,70 (az S szomszédja).**
   - A 13 változat közül ennek a legnagyobb a Sharpe-ja (0,78; 2010–2026-ban 0,72), a visszaesés ugyanaz.
   - De a teszt után választanánk ki, és a PBO (0,28) szerint a „legjobb a 13-ból” választás megbízhatatlan.
   - Évi +0,71 pont a mostanihoz képest, t = 0,98. Kimutatásához ~135 év adat kellene.

**Mindkettő lezárva.** A múltbeli adatot már mind láttuk, ezért egy újabb teszt rajta nem lenne független. Új adaton
pedig ekkora különbséget belátható időn belül nem lehet kimutatni.

## Mit tanultunk

- **3 papírnál minden apró szabálymódosítás „újrasorsolja” a választást.**
  - A véletlen kontrollok Sharpe-ja 0,61 és 0,84 között szór, a mostanié 0,76.
  - Ezért nehéz a K3 (a kontrollok 90. percentilise fölött) és a K8 (részuniverzumok). Ebben a tesztben mind a négy
    jelölt mindkettőn elbukott.
- **Az akadémiai anomáliák nem vihetők át gépiesen.** A MAX- és a béta-hatás a teljes piacon, long-short formában mért
  átlag. A lendület-vezetők szűk körén belül a hatás eltűnik vagy megfordul.
- **A diverzifikáció 3 papírnál drága.**
  - A szektorkorlát csökkenti a korrelációt, de a hozamot jobban.
  - Az inverz volatilitás szerinti súly a volatilitást alig csökkenti (35,4% → 35,0%). A hozamhatása a véletlen
    súlyozás sávján belül van.

## Futtatás

```
PIT_DATA=... python kutatas/repok.py               # a teljes tesztsor (~10 perc) -> repok_eredmeny.csv / .json
PIT_DATA=... python kutatas/repok.py --diagnozis   # az utólagos diagnózis (~7 perc) -> repok_diagnozis.json
python -m pytest -q tests/test_repok.py            # szintetikus adaton, hálózat nélkül
```
