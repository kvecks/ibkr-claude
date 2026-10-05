# Kis számla realitása (v6.2)

*2026-10-05; kód: `kutatas/kisszamla.py` (a `pit_backtest.Opts(small=True)` módja); nyers eredmény:
`kutatas/kisszamla_eredmeny.csv`*

## Mit modellez a kis számla mód

- **A kutatási motor alapbeállítása:** tört darab és fix 6 bp/oldal költség.
- **Kis számla módban (`Opts.small`):**
  - **Egész darab a tényleges (nem korrigált) árfolyamon.** A splitek előtti árakkal: az NVDA 2024 júniusa előtt ~1000
    USD, az AVGO júliusig ~1700 USD volt.
  - **IBKR Pro fix díj:** 0,005 USD/db, min. 1 USD, max. a kötés értékének 1%-a, plusz 3 bp csúszás oldalanként. Ez
    ugyanaz, mint a szerver `commission_usd`-je (teszt).
  - **A megfizethetetlen jelölt kimarad.** Ha egy darab is drágább a célértéknél, a jelölt már a döntésnél kimarad, és
    a következő jön.
  - **A darabszám a végrehajtás napi árán számolódik,** ahogy a bot 15:40-kor az élő árral újraszámol. A döntés napján
    csak a célérték és a megfizethetőség dől el.
- **`small_whole=False`:** tört darab IBKR-díjjal. Ezzel választható szét a díj és a kerekítés hatása.

## Reprodukálás: lendulet + válságvédelem, 5000 USD, 2020-01-02 – 2026-10-01

| | külső mérés | mi, top-3N vételi kör (mint a külső alap) | mi, v6.x vételi kör (ez fut) |
|---|---:|---:|---:|
| tört darab, 6 bp (a motor alapja) | 25,4% | **25,4%** | 25,0% |
| kis számla, 5000 USD | 24,2% | 26,9% | 26,2% |
| kis számla, 1 millió USD (ugyanaz a mechanika, súrlódás nélkül) | – | 25,9% | 25,5% |
| díj + csúszás a tőke %-ában évente, 5000 USD | ~1,2% | **1,18%** (0,69 + 0,49) | 0,88% (0,56 + 0,32) |
| minimumdíjas megbízás, 5000 USD | „főleg” | **100%** | **100%** |
| túl drága jelölt miatt kihagyott vétel, 5000 USD | 0 | **0** | **0** |
| kis számla, 10 000 USD | „eltűnik a különbség” | 26,3% | 26,3% |

**Ami egyezik:**
- az alap (25,4%);
- a díjteher (~1,2% évente);
- hogy szinte minden megbízás minimumdíjas;
- hogy 5000 USD-nél nem kellett túl drága papírt kihagyni.

**Ami ezen az egy pályán nem jött ki: a −1,2 pont.**
- Itt a kis számla 2020-tól még jobb is volt: +1,0 pont (3N), illetve +0,7 pont (v6.x) az 1 millió USD-s számlához
  képest.
- Az ok szerencse, nem a modell hibája:
  - a két számla ugyanazokat a papírokat vette ugyanazokon a napokon;
  - a kerekítés miatt a 3 pozíció súlya eltér a tervezettől;
  - ez évente ±5–9 pontos eltérést okoz.

| év | 1 M USD | 5000 USD | különbség | kitettség 1 M / 5000 USD |
|---|---:|---:|---:|---|
| 2020 | +12,4% | +7,0% | −5,4 | 75% / 62% |
| 2021 | −2,2% | −0,4% | +1,8 | 93% / 82% |
| 2022 | +2,0% | +3,9% | +1,9 | 34% / 32% |
| 2023 | +14,4% | +9,5% | −4,9 | 93% / 82% |
| 2024 | +65,6% | +73,8% | +8,2 | 96% / 89% |
| 2025 | −11,2% | −4,1% | +7,1 | 87% / 82% |
| 2026 (szept. végéig) | +144,0% | +136,7% | −7,4 | 85% / 83% |

*(v6.x vételi kör)*

## Hosszabb időszakon: a kis számla büntetése egy nagy számlához képest (évi százalékpont)

Ugyanaz a mechanika, csak a számla mérete más:

| kezdés | vételi kör | 2500 USD | 5000 USD | 10 000 USD | 20 000 USD |
|---|---|---:|---:|---:|---:|
| 2010-01 | v6.x | −1,4 | **−0,8** | −0,3 | −0,1 |
| 2010-01 | 3N | −1,8 | **−0,8** | −0,2 | −0,2 |
| 2015-01 | v6.x | −1,1 | **−0,7** | −0,5 | −0,1 |
| 2015-01 | 3N | −1,4 | **−0,6** | −0,3 | −0,2 |
| 2020-01 | v6.x | −7,4 (18 kihagyás) | +0,7 | +0,9 | +0,3 |
| 2020-01 | 3N | −4,0 (9 kihagyás) | +1,0 | +0,5 | +0,7 |

- **A rendszeres büntetés 5000 USD-nél évi ~0,6–0,8 pont.** A 2020-as kezdés ±1 pontos zaja ezt bármelyik irányba
  elviheti. A külső −1,2 pont ezen a sávon belül van.
- **10 000 USD-nél kb. a fele, 20 000 USD-nél gyakorlatilag eltűnik.**
- **2500 USD alatt már nagyobb a baj:**
  - a drága papírok nem férnek bele, és kimaradnak;
  - a minimumdíj a tőke 1,4–1,6%-a évente.

## Az okok

1. **Minimumdíj.**
   - 5000 USD-nél minden megbízás eléri az 1 USD-s minimumot. Egy ~1700 USD-s pozíción ez 6 bp, egy félméretű
     ~850 USD-sen 12 bp.
   - Évente ~45 megbízás (v6.x) vagy ~58 (3N) a tőke 0,56–0,69%-a; egy nagy számlán 0,06–0,08%.
   - A díj főleg a sok kis megbízásból jön: félméretes vétel, majd feltöltés, gyors ki-be. A 3N vételi kör több
     megbízást ad. A tartási határon belüli vétel ezt csökkenti, lásd `FORGAS.md`.
2. **Egész darab: kevesebb befektetett tőke.**
   - Átlagosan a papíronkénti célérték néhány százaléka készpénzben marad. Drága papírnál ez sokkal több: egy ~1700
     USD-s keretbe 1 db 900 USD-s részvény fér.
   - Az átlagos kitettség 5000 USD-nél 73–82%, nagy számlán 80–84%.
   - Emelkedő piacon ez hozamba kerül, eséskor véd. Várhatóan évi néhány tized pont.
3. **Súlyzaj.** A kerekítés miatt a 3 papír súlya nem egyenlő, és évente ±5–9 pontos, előjel nélküli eltérést okoz.
   Hosszú távon kiátlagolódik, 6–7 éven még ±1 pont.
4. **A csúszás** (3 bp oldalanként) a számla méretétől független, évente 0,3–0,5%. Nagy számlán is ennyi.

## A szerver méretezése (egyezik a kis számla móddal)

- **Egész darab:** `size_position` lefelé kerekít a tényleges (utolsó záró, illetve a bot esetén élő) árfolyamon.
- **A díj része a méretezésnek:** a kockázatba és a fedezetbe beszámít az IBKR Pro fix díj.
- **A megfizethetetlen jelölt kimarad, és a következő jön.** A napi rutin indokolja, például:
  `NVDA (megfizethetetlen: 1 db (1200.00 USD) drágább a célértéknél (833 USD) - a következő jelölt jön)`.
  A bot napi összefoglalója is kiírja.
- **A napi rutin a javaslatok becsült díját is mutatja** (USD-ben és a kötés %-ában).
- **Tesztek:** `tests/test_kisszamla.py`.

## Mit jelent a te számládnak (5000 USD, lendulet)

- **Számolj évi ~0,6–0,8 pont lemaradással egy nagy számlához képest.** Emellett a kerekítés miatt évente akár ±5–9
  pontos véletlen eltérés is jöhet a backtesthez képest.
- **A díj a tőke ~0,9%-a évente** (v6.x vételi kör), szinte mind minimumdíj.
- **10–20 ezer USD fölött a különbség elhanyagolható.**
