# Kis számla realitása (v6.2)

*2026-10-06 (javítva a független átnézés nyomán); kód: `kutatas/kisszamla.py` (a `pit_backtest.Opts(small=True)`
módja); nyers eredmény: `kutatas/kisszamla_eredmeny.csv`*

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
| kis számla, 5000 USD | 24,2% | **24,5%** | 24,9% |
| kis számla, 1 millió USD (ugyanaz a mechanika, súrlódás nélkül) | – | 25,9% | 25,5% |
| díj + csúszás a tőke %-ában évente, 5000 USD | ~1,2% | **1,22%** (0,74 + 0,48) | 0,91% (0,57 + 0,34) |
| minimumdíjas megbízás, 5000 USD | „főleg” | **100%** | **100%** |
| túl drága jelölt miatt kihagyott vétel, 5000 USD | 0 | **0** | **0** |
| kis számla, 10 000 USD | „eltűnik a különbség” | 25,7% (−0,15 pont a nagy számlához) | 25,2% (−0,26 pont) |

**Minden pont egyezik:**
- az alap (25,4%);
- a kis számla lemaradása: −0,9 pont az alaphoz, −1,4 pont az ugyanilyen mechanikájú nagy számlához képest (külső:
  −1,2 pont);
- a díjteher (~1,2% évente);
- hogy szinte minden megbízás minimumdíjas;
- hogy 5000 USD-nél nem kellett túl drága papírt kihagyni;
- hogy 10 000 USD-től a különbség gyakorlatilag eltűnik.

**Javítás a független átnézés nyomán (2026-10-06).**
- Az első változat itt 26,9%-ot (3N), illetve 26,2%-ot (v6.x) mért 5000 USD-re, a nagy számla *fölött*. Ezt
  szerencsének tulajdonítottam. Tévesen: a kutatási motor hibája volt.
- **A hiba:** a motor kétszer kerekített.
  - Egyszer a döntéskor, a döntés napi áron egész darabra.
  - Egyszer a végrehajtáskor, a végrehajtás napi áron.
  - Ha a papír a kettő között drágult, (jellemzően) eggyel kevesebb darab ment, mint amennyi a keretbe fért. Az
    átlagos kitettség így 73% lett a helyes 78% helyett.
  - Ezen az egy pályán ez véletlenül javított a hozamon (a frissen drágult papírból kevesebbet vett), de nem a kis
    számla tulajdonsága.
- **Most:** a döntés a kerekítetlen célértéket adja tovább, és csak a végrehajtás kerekít, egyszer, az élő áron. A
  szerver és a bot is így számol.

**Évente (v6.x vételi kör):** a különbség a legtöbb évben ±2 ponton belül van, és az előjele váltakozik: 4 évben
lemaradás, 3 évben előny. A kivétel 2024: −5,3 pont, ebből 3,3 pont az NVDA. Az NVDA a 2024. júniusi split előtt
480–1200 USD-be került, ezért egy 1700 USD-s keretbe csak 1–3 darab fért belőle.

| év | 1 M USD | 5000 USD | különbség | kitettség 1 M / 5000 USD |
|---|---:|---:|---:|---|
| 2020 | +12,4% | +10,3% | −2,1 | 75% / 73% |
| 2021 | −2,2% | −0,5% | +1,7 | 93% / 90% |
| 2022 | +2,0% | +3,0% | +1,0 | 34% / 33% |
| 2023 | +14,4% | +13,2% | −1,2 | 93% / 89% |
| 2024 | +65,6% | +60,3% | −5,3 | 96% / 95% |
| 2025 | −11,2% | −10,7% | +0,5 | 87% / 83% |
| 2026 (okt. 1-ig) | +144,0% | +143,2% | −0,8 | 85% / 84% |

## Hosszabb időszakon: a kis számla büntetése egy nagy számlához képest (évi százalékpont)

Ugyanaz a mechanika, csak a számla mérete más:

| kezdés | vételi kör | 2500 USD | 5000 USD | 10 000 USD | 20 000 USD |
|---|---|---:|---:|---:|---:|
| 2010-01 | v6.x | −1,4 | **−0,7** | −0,3 | −0,1 |
| 2010-01 | 3N | −1,4 | **−0,7** | −0,2 | −0,1 |
| 2015-01 | v6.x | −1,6 (1 kihagyás) | **−1,0** | −0,4 | −0,1 |
| 2015-01 | 3N | −2,0 (1 kihagyás) | **−0,9** | −0,4 | −0,1 |
| 2020-01 | v6.x | −0,7 (2 kihagyás) | **−0,6** | −0,3 | 0,0 |
| 2020-01 | 3N | −0,9 | **−1,4** | −0,2 | −0,1 |

- **A büntetés 5000 USD-nél évi 0,6–1,4 pont,** átlagosan kb. 0,9. A külső −1,2 pont ezen belül van.
- **10 000 USD-nél a harmada-fele, 20 000 USD-nél gyakorlatilag eltűnik.**
- **2500 USD-nél a minimumdíj már a tőke 0,6–1,4%-a évente,** és néha egy drága papír sem fér a keretbe.

## Az okok

1. **Minimumdíj.**
   - 5000 USD-nél minden megbízás eléri az 1 USD-s minimumot. Egy ~1700 USD-s pozíción ez 6 bp, egy félméretű
     ~850 USD-sen 12 bp.
   - Évente ~45 megbízás (v6.x) vagy ~58 (3N) a tőke 0,57–0,74%-a; egy nagy számlán 0,06–0,08%.
   - A díj főleg a sok kis megbízásból jön: félméretes vétel, majd feltöltés, gyors ki-be. A 3N vételi kör több
     megbízást ad. A tartási határon belüli vétel ezt csökkenti, lásd `FORGAS.md`.
2. **Egész darab: kevesebb befektetett tőke.**
   - Átlagosan a papíronkénti célérték néhány százaléka készpénzben marad. Drága papírnál ez sokkal több: egy ~1700
     USD-s keretbe 1 db 900 USD-s részvény fér.
   - Az átlagos kitettség 5000 USD-nél 78–83%, nagy számlán 80–84%.
   - Emelkedő piacon ez hozamba kerül, eséskor véd. Átlagosan évi néhány tized pont.
3. **Súlyzaj.** A kerekítés miatt a 3 papír súlya nem egyenlő. Ez évente jellemzően ±1–2 pontos eltérést okoz.
   Egy drága, nagyot emelkedő papírnál több is lehet: 2024-ben az NVDA −3,3 pont.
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

- **Számolj évi 0,6–1,4 pont (átlagosan ~0,9 pont) lemaradással egy nagy számlához képest.**
- **A kerekítés miatt évente ±1–2 pont eltérés is jöhet a backtesthez képest.** Egy drága, nagyot emelkedő papírnál
  ennél több.
- **A díj a tőke ~0,6%-a, a csúszással együtt ~0,9%-a évente** (v6.x vételi kör). Szinte mind minimumdíj.
- **10–20 ezer USD fölött a különbség elhanyagolható.**
