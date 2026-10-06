# Éjszakai lendület („C modell”) – a végleges, előre regisztrált teszt

*2026-10-06.*
- *Előzetes regisztráció: `EJSZAKAI_ELOREGISZTRACIO.md`, a teszt előtt commitolva (`c439391`).*
- *Kód: `kutatas/ejszakai.py`, a futás előtt commitolva (`53a9d5a`).*
- *Nyers eredmény: `ejszakai_eredmeny.csv` és `.json`.*
- *Adat: időpont-helyes S&P 500, 1997-01-02 – 2026-10-01, 6 bp/oldal, ha nincs másképp jelölve.*

## Ítélet: NEM MENT ÁT (K4, K6, K7 bukott)

**A mostani `lendulet` marad, a C modellt nem építjük be.**

- **A javulás szinte csak 1997–2009-ből jön.**
  - 1997–2009: évi 27,7% → 35,4%.
  - 2010–2026: 18,9% → 19,2%, a Sharpe 0,68 → 0,69. Ez gyakorlatilag semmi.
  - 2015-ös és 2020-as kezdéssel a C kifejezetten rosszabb, nagy számlán is.
- **A keresztmetszetben nincs éjszakai többlet.** Havi Fama–MacBeth regresszióban az éjszakai lendület együtthatója a
  12-1 mellett −0,05%/hó (t = −0,8). A 3 papíros portfólió javulása tehát nem egy széles, mérhető piaci hatásból jön.
- **A súly-szomszédság nem stabil.** 0,75-ös súllyal a Sharpe 0,74, rosszabb a mostaninál.
- **Ami mellette szól, az is gyenge.**
  - A teljes időszakos különbséget a bootstrap nem tudja megkülönböztetni a véletlentől: a 90%-os sáv −2,4 és +9,4
    pont között van.
  - A legnagyobb visszaesés javulása 1 vagy 5 napos jel-késéssel eltűnik.
  - A független reprodukció szerint a −41%-os visszaesés a holtversenyek ábécérendű feloldásán múlik. Más szabállyal
    −42% és −51% között szór (14. szakasz).

| | feltétel | eredmény | |
|---|---|---|---|
| K1 | Sharpe nagyobb a teljes időszakban és mindkét félidőben | 0,76 → 0,86; 0,85 → 1,07; 0,68 → 0,69 | teljesül (2010 után épphogy) |
| K2 | kisebb legnagyobb visszaesés | −49,6% → −41,4% | teljesül |
| K3 | a 20 zajkeverék 90. percentilise fölött | 0,86 > 0,66 (a 20-ból mind alatta) | teljesül |
| K4 | Fama–MacBeth: az éjszakai együttható t ≥ 2, mindkét félidőben pozitív | −0,05%/hó, t = −0,8 | **nem teljesül** |
| K5 | 15 bp-vel és 5 napos késéssel is jobb Sharpe | 0,73 → 0,82; 0,72 → 0,86 | teljesül |
| K6 | kis számla (5000 USD): 3 kezdésből legalább 2-ben jobb | 2010: 0,67 → 0,68; 2015: 0,71 → 0,66; 2020: 0,74 → 0,61 | **nem teljesül** |
| K7 | 0,25-ös és 0,75-ös súllyal is jobb | 0,85 és 0,74 (a mostani 0,76) | **nem teljesül** |
| K8 | 12 véletlen részuniverzumból legalább 9-ben jobb | 12/12 | teljesül |

## Honnan jött az előzetes mérés látszólagos többlete

Az előzetes mérés `lendulet`-re évi 28,5%-ot, −37%-os visszaesést és 2010 után is 26%-ot mutatott. A végleges
szabály két ponton tér el tőle (lásd az előzetes regisztrációt). A diagnózis szerint a különbség szinte teljesen az
egyikből jön (`python kutatas/ejszakai.py --diagnozis`):

| változat (`lendulet` + válságvédelem) | évi hozam | max. visszaesés | Sharpe | 1997–2009 | 2010–2026 |
|---|---:|---:|---:|---:|---:|
| mostani (12-1) | 22,8% | −49,6% | 0,76 | 27,7% | 18,9% |
| mostani + csak „régi” tag | 22,2% | −41,7% | 0,81 | 21,4% | 22,5% |
| C (végleges) | 26,2% | −41,4% | 0,86 | 35,4% | 19,2% |
| C, de rang az összes papír között | 25,6% | −43,5% | 0,84 | 34,3% | 19,0% |
| C, de éjszakai hozam csak tagsági napokon | 28,4% | −35,7% | 0,96 | 28,6% | 27,9% |
| előzetes mérés (mindkét eltérés) | 28,4% | −37,5% | 0,96 | 29,0% | 27,6% |

- **Rejtett szűrő:** ha az éjszakai hozam csak tagsági napokon számít, egy papírnak legalább 200 tagsági nap kell az
  ablakban. Ez **kizárja a frissen indexbe került papírokat** kb. 10 hónapig. A 12-1 top-10 kb. 19%-a ilyen új tag.
- **A két hatás ellentétes félidőkben dolgozik:**
  - a „régi tag” szűrő önmagában 2010 után javított (18,9% → 22,5%), 1997–2009-ben rontott (27,7% → 21,4%);
  - az éjszakai jel pont fordítva.

  Együtt mindkét félidőben szépnek látszottak. Ez a tipikus adatbányászati csapda: két, egymástól független,
  félidőnként működő hatás összeadva robusztusnak tűnik.
- **A „régi tag” szűrő** (az indexbe került papírok utólagos alulteljesítése) mint ötlet nem lett szabályosan
  tesztelve. Véletlenül, ugyanezen az adaton bukkant fel, és a félidőkben ellentétesen hat. Csak saját előzetes
  regisztrációval érdemes elővenni.

## 1. Profilok (a félidők ugyanabból a futásból)

| profil | válságvédelem | mostani: évi / max. DD / Sharpe | C: évi / max. DD / Sharpe | 1997–2009 | 2010–2026 |
|---|---|---|---|---|---|
| lendulet | igen | 22,8% / −49,6% / 0,76 | 26,2% / −41,4% / 0,86 | 27,7% → 35,4% | 18,9% → 19,2% |
| lendulet | nem | 20,7% / −65,8% / 0,67 | 25,6% / −54,3% / 0,80 | 15,7% → 27,4% | 24,4% → 23,9% |
| momentum | igen | 20,0% / −43,7% / 0,77 | 21,0% / −36,5% / 0,83 | 27,3% → 29,6% | 14,4% → 14,4% |
| momentum | nem | 19,6% / −56,9% / 0,72 | 20,9% / −51,3% / 0,77 | 19,2% → 23,2% | 19,7% → 19,0% |
| mag | igen | 15,9% / −35,3% / 0,81 | 16,7% / −31,9% / 0,86 | 16,3% → 17,9% | 15,5% → 15,7% |
| mag | nem | 15,1% / −52,5% / 0,72 | 16,1% / −50,1% / 0,76 | 12,0% → 14,7% | 17,3% → 17,0% |
| SPY | – | 10,0% / −55,2% / 0,59 | | 4,9% | 14,1% |

- **Külön futás** (`lendulet` + válságvédelem):
  - 2005-től: 17,3% / −45,1% / 0,65 → 22,7% / −41,4% / 0,80;
  - 2010-től: 18,8% / −45,1% / 0,67 → 18,9% / −41,4% / 0,68.
- **Mindhárom profilban ugyanaz a minta:** 2010 előtt javít, 2010 után nem.

## 2. Válságablakok (`lendulet` + válságvédelem, a csúcstól a mélypontig)

| ablak | mostani | C | SPY |
|---|---:|---:|---:|
| dotcom, 2000–02 | −18,8% | −2,4% | −47,5% |
| pénzügyi válság, 2007–09 | −6,7% | +5,2% | −55,2% |
| 2009-es fellendülés | +5,1% | +3,6% | +57,8% |
| 2011 nyara | −6,5% | +1,2% | −18,6% |
| 2018 Q4 | −22,7% | −25,0% | −19,3% |
| Covid, 2020 | −17,3% | −14,3% | −33,7% |
| 2022 | +8,2% | −10,8% | −24,5% |

## 3. Évenként és gördülő ablakokban (`lendulet` + válságvédelem)

| év | mostani | C | SPY | | év | mostani | C | SPY |
|---|---:|---:|---:|---|---|---:|---:|---:|
| 1997 | +51% | +62% | +33% | | 2012 | +27% | +26% | +16% |
| 1998 | +147% | +134% | +29% | | 2013 | +31% | +26% | +32% |
| 1999 | +159% | +78% | +20% | | 2014 | +30% | +32% | +13% |
| 2000 | +5% | +30% | −10% | | 2015 | +10% | +8% | +1% |
| 2001 | +0% | +0% | −12% | | 2016 | +61% | +41% | +12% |
| 2002 | +4% | +5% | −22% | | 2017 | +48% | +49% | +22% |
| 2003 | +41% | +40% | +28% | | 2018 | −33% | −22% | −5% |
| 2004 | +6% | +10% | +11% | | 2019 | +25% | +37% | +31% |
| 2005 | +28% | +58% | +5% | | 2020 | +15% | +13% | +18% |
| 2006 | −9% | +31% | +16% | | 2021 | −3% | −12% | +29% |
| 2007 | +23% | +63% | +5% | | 2022 | +2% | −13% | −18% |
| 2008 | +1% | −0% | −37% | | 2023 | +14% | +11% | +26% |
| 2009 | +5% | +8% | +26% | | 2024 | +65% | +41% | +25% |
| 2010 | −0% | +31% | +15% | | 2025 | −12% | −19% | +18% |
| 2011 | −14% | −4% | +2% | | 2026 (okt. 1-ig) | +144% | +180% | +13% |

- **A C 15 évben jobb, 15-ben rosszabb.**
  - A nagy nyereség 2000-ben, 2005–2007-ben és 2010-ben van. 1999-ben viszont 159% helyett csak 78%-ot hozott.
  - 2020 és 2025 között minden évben rosszabb. A 2026-os többletet egyetlen rally adja.
- **Gördülő 1 éves ablakok:** a C az esetek 56%-ában jobb a mostaninál; a SPY-t 71%-ban, a mostani 62%-ban veri.
- **Gördülő 3 éves ablakok:** ugyanez 58%, 73% és 69%.

## 4. Paraméter-szomszédság (`lendulet` + válságvédelem; minden változat, nem válogatva)

| változat | évi hozam | max. visszaesés | Sharpe | 1997–2009 | 2010–2026 |
|---|---:|---:|---:|---:|---:|
| súly 0 (csak a 12-1 rangja, de éjszakai adat is kell) | 22,8% | −49,6% | 0,76 | 27,7% | 18,9% |
| súly 0,25 | 26,3% | −50,5% | 0,85 | 36,3% | 18,8% |
| **súly 0,5 (a C)** | **26,2%** | **−41,4%** | **0,86** | 35,4% | 19,2% |
| súly 0,75 | 21,6% | −56,1% | 0,74 | 31,2% | 14,3% |
| súly 1 (csak éjszakai) | 22,3% | −55,1% | 0,76 | 27,3% | 18,2% |
| ablak 6-1 | 19,3% | −43,8% | 0,71 | 23,9% | 15,6% |
| ablak 12-0 | 28,1% | −44,4% | 0,89 | 35,4% | 22,4% |
| legalább 150 érvényes nap | 26,2% | −41,4% | 0,86 | 35,4% | 19,2% |
| elavult nyitóár kihagyva | 25,4% | −41,4% | 0,85 | 33,6% | 19,1% |

- **A súly mentén nincs sima felület.** 0,25-nél a visszaesés nem javul, 0,75-nél minden rosszabb. A 0,5-ös csúcs
  nagyrészt egy szerencsés útvonal.
- **A 12-0 ablak** (a legutóbbi hónappal együtt) jobbnak látszik. Ez utólagos, nem regisztrált változat, és a 3 papíros
  pályák zajában semmit nem bizonyít.

## 5. Kontrollok

- **Napközbeni keverék** (0,5 · 12-1 + 0,5 · napközbeni 12-1): évi 10,0%, −56,5%, Sharpe 0,47. Sokkal rosszabb a
  mostaninál és a zajnál is.
  - A napközbeni hozam tehát valóban a trend ellen dolgozik, ez a „kötélhúzás” egyik fele.
  - Az éjszakai rész viszont nem ad hozzá többet a 12-1-hez (lásd 11.).
- **20 véletlen zajkeverék** (ugyanolyan szerkezetű, 231 napos gördülő összeg fehér zajból):
  - Sharpe: medián 0,58, 90. percentilis 0,66, maximum 0,72;
  - évi hozam: medián 11,9%; legnagyobb visszaesés: medián −46,8%.
  - A C (0,86) mindegyiknél jobb. Bármilyen zaj bekeverése rontja a 12-1-et, az éjszakai jel nem.
  - Ez azonban kevés: a mostanit is meg kellene vernie, és azt 2010 után nem teszi.

## 6. Részuniverzumok (12 véletlen, 75%-os; a rang a részuniverzumon belül)

- **A C mind a 12 részuniverzumban jobb** Sharpe-ban, évi hozamban és visszaesésben is.
- **Sharpe:** a mostani 0,55–0,85, a C 0,66–0,92.
- **Ez a teszt a teljes, 1997–2026-os időszakot nézi,** amelyet az 1997–2009-es többlet ural. A 2010 utáni gyengeséget
  ezért nem cáfolja.

## 7. Túlélési torzítás (a mai tagok listájával; szándékosan torz)

- **Mostani:** 46,2% / −47,1%. **C:** 45,3% / −62,4%.
- A torz listán a C semmit nem ad hozzá. A „mai tagok” mindegyike utólag nyertes, ezért itt a rangsor finomítása nem
  számít.

## 8. Végrehajtás (`lendulet` + válságvédelem)

| | mostani | C |
|---|---|---|
| 15 bp/oldal | 21,4% / −49,6% / 0,73 | 24,7% / −41,6% / 0,82 |
| 30 bp/oldal | 19,1% / −49,6% / 0,67 | 22,2% / −45,7% / 0,76 |
| 1 napos jel-késés | 23,3% / −49,3% / 0,77 | 24,5% / −51,3% / 0,82 |
| 5 napos jel-késés | 20,8% / −49,7% / 0,72 | 27,0% / −54,3% / 0,86 |

- **A költséget és a késést a Sharpe-előny túléli.**
- **A visszaesés-előny viszont nem:** késéssel a C visszaesése rosszabb (−51%, −54%). A −41%-os érték tehát egy
  konkrét útvonal eredménye, nem a jel tulajdonsága.

## 9. Kis számla (egész darab, IBKR Pro díj + 3 bp; `lendulet` + válságvédelem)

Évi hozam / legnagyobb visszaesés / Sharpe:

| kezdés | 5000 USD: mostani | 5000 USD: C | 1 millió USD: mostani | 1 millió USD: C |
|---|---|---|---|---|
| 2010 | 18,4% / −45,0% / 0,67 | 18,7% / −41,2% / 0,68 | 19,2% / −44,8% / 0,68 | 19,3% / −41,4% / 0,69 |
| 2015 | 21,2% / −45,0% / 0,71 | 18,5% / −41,1% / 0,66 | 22,3% / −44,8% / 0,73 | 19,2% / −41,4% / 0,67 |
| 2020 | 24,9% / −40,6% / 0,74 | 17,3% / −39,4% / 0,61 | 25,5% / −40,8% / 0,75 | 18,4% / −41,4% / 0,62 |

- **2015-től kb. 3, 2020-tól 7–8 ponttal rosszabb a C, nagy számlán is.** Ez nem díjhatás, hanem a jel gyengesége a
  friss években.
- **2020-tól a C díja kb. kétszeres:** 5000 USD-n 0,99% a 0,57% helyett, mert többször cserél.
- **2500 USD-n** 36 drága jelöltet hagy ki, a mostani csak 2-t.

## 10. Forgás (`lendulet` + válságvédelem)

| | vétel / év | zárás / év | stop / év | zárás 4 / 6 napon belül | medián tartás | költség / év |
|---|---:|---:|---:|---|---:|---:|
| mostani | 22 | 23 | 0,13 | 30% / 36% | 13 nap | 0,78% |
| C | 24 | 24 | 0,07 | 30% / 37% | 12 nap | 0,94% |

## 11. Keresztmetszet (havi Fama–MacBeth, 1998–2026)

- **Módszer:** a következő havi hozamot a standardizált rangokra regresszáljuk. A tábla az együtthatót mutatja %/hóban,
  egy szórásnyi rangra, Newey–West t-értékkel (6 késés).
- **Univerzum:** az akkori S&P 500 tagok, 5 USD fölötti árral, likviditási szűrővel.

| modell | 1998–2026 | 1998–2009 | 2010–2026 |
|---|---|---|---|
| 12-1 (+ visszafordulás + méret) | +0,02 (t = 0,2) | −0,09 (t = −0,4) | +0,11 (t = 1,1) |
| éjszakai, a 12-1 mellett (**K4**) | **−0,05 (t = −0,8)** | −0,03 (t = −0,3) | −0,06 (t = −0,9) |
| éjszakai / napközbeni felbontás | −0,00 / +0,03 | −0,05 / −0,09 | +0,03 / +0,12 |

- **Az S&P 500-on belül a 12-1 momentum havi keresztmetszeti prémiuma is gyenge** (t = 0,2). A `lendulet` hozama a
  szélső 3 papírból, a puffer-szabályból és a válságvédelemből jön, nem egy széles faktorprémiumból.
- **Kettős rendezés a 12-1 felső ötödében**, a felső és az alsó éjszakai harmad különbsége:
  - 1998–2026: +0,29%/hó (t = 1,1);
  - 1998–2009: +0,51 (t = 0,9);
  - 2010–2026: +0,13 (t = 0,6).
- **Egyszerű havi top-3** (keverék mínusz 12-1, puffer nélkül):
  - 1998–2026: +0,56%/hó (t = 1,7);
  - 1998–2009: +1,20 (t = 2,3);
  - 2010–2026: +0,10 (t = 0,3).

  A top-10-nél ugyanez +0,18 (t = 1,3).
- **Összkép:** halvány, 2010 előtti hatás a legszélső papíroknál, 2010 után semmi.

## 12. Statisztika

- **Páros blokk-bootstrap** a napi hozamokon (átlagos blokkhossz 63 nap, 2000 ismétlés), a C mínusz a mostani:

  | mérőszám | medián | 90%-os sáv | P(a C jobb) |
  |---|---:|---|---:|
  | évi hozam | +3,4 pont | [−2,4; +9,4] | 83% |
  | legnagyobb visszaesés | +6,6 pont | [−5,3; +18,8] | 82% |
  | Sharpe | +0,10 | [−0,03; +0,24] | 90% |

  Mindhárom sáv tartalmazza a nullát: a különbség hagyományos szinten nem szignifikáns.
- **Deflated Sharpe Ratio:** 0,998 (30 kísérlettel), illetve 0,992 (100-zal). Ez csak annyit mond, hogy a C Sharpe-ja
  nem nulla. A kérdés viszont az, hogy jobb-e a mostaninál, és arra a bootstrap és a 2010 utáni számok a válasz.

## 13. Adatminőség

- **Elavult nyitóár** (a nyitó megegyezik az előző zárással) a tagsági napokon: 1997-ben 22%, 2001-ben 14%, 2005-ben
  11%, 2009 után 2–5%.
- **A 2010 előtti éjszakai jel ezért adathibás is lehet,** és a C többlete pont ebből az időszakból jön.
- **Ha az elavult nyitóárakat kihagyjuk**, az eredmény alig változik (25,4% / −41,4% / 0,85). Az adathiba tehát nem
  magyarázza meg a többletet, de az sem zárható ki, hogy a régi nyitóárak más módon torzak.
- **Előretekintés nincs:** a `tests/test_ejszakai.py` szerint a t. napi pontszám nem változik, ha a t utáni árakat
  átírjuk.

## 14. Független reprodukció

Egy második ágens a specifikációból, ennek a kódnak az olvasása nélkül újraírta a jelet. Pandas gördülő összeggel
dolgozott, és ezt egy numpy-változattal, valamint 3036 véletlen cellán nyers ciklussal is ellenőrizte.

**A fő számok napra pontosan egyeznek:**
- mostani: 22,82% / −49,58% / 0,76; C: 26,23% / −41,43% / 0,86;
- félidők: 27,68% → 35,44%, illetve 18,91% → 19,23%.

**Fama–MacBeth** (344 hónap, átlagosan 420 papír), az éjszakai együttható:
- 1998–2026: −0,050%/hó (t = −0,87);
- 1998–2009: −0,026 (t = −0,27);
- 2010–2026: −0,067 (t = −0,97);
- egyedüli magyarázóként: +0,010 (t = 0,13).

Öt éves blokkokban az előjel váltakozik, és egyik blokkban sem éri el az |t| az 1,7-et.

**Új megállapítások, amelyek tovább gyengítik a C-t:**
1. **A legnagyobb visszaesés javulása a holtversenyek feloldásán múlik.**
   - A pontszám két egész rang átlaga, ezért gyakori a pontos egyezés: a 3./4. hely határán a napok 10,9%-ában, a
     6./7. helynél 11,6%-ában.
   - A motor ilyenkor az oszlopsorrend, vagyis a ticker ábécérendje szerint választ.
   - 8 másik feloldási szabállyal (12-1 vagy éjszakai rang szerint, fordított ábécé, 5 véletlen sorrend) az évi hozam
     25,8–27,2%, de a legnagyobb visszaesés −42,3% és −50,9% között szór. A 2010–2026-os hozam 18,0–19,8%, a
     mostanié 18,9%.
   - A −41,4% tehát az ábécérend véletlen terméke. Ezzel a K2 sem robusztus.
2. **Szűk súlycsúcs.** 0 / 0,2 / 0,35 / 0,5 / 0,65 / 0,8 / 1 éjszakai súllyal:
   - évi hozam: 22,8 / 23,5 / 24,9 / 26,2 / 21,3 / 21,6 / 22,3%;
   - legnagyobb visszaesés: −49,6 / −51,0 / −51,0 / −41,4 / −52,9 / −56,6 / −55,1%.
3. **Néhány év és ügylet viszi.**
   - A C végső vagyona 2,25-szöröse a mostaninak (log-különbség +0,81). Ebből +0,77 1997–2009-ből jön, ezen belül
     2006 és 2007 egyedül +0,64.
   - Például a VLO 2006-ban +165%-ot hozott a C-ben, +32%-ot a mostaniban.
   - 1999-ben viszont a C 80 ponttal maradt le.
4. **A napi hozamkülönbség nem szignifikáns:**
   - teljes időszak: +2,1%/év, Newey–West t = 0,68;
   - 1997–2009: +4,9%/év (t = 0,97);
   - 2010–2026: 0,0%/év.
5. **Adatminőségi zavaró tényező.** 1997–2001-ben „kitöltő” nyitóár (= előző záró) a napok
   - 11,5%-ában volt a C vételeinél;
   - 21,2%-ában a rangsor-halmazban;
   - 17,7%-ában a mostani stratégia vételeinél.

   A C tehát pont abban az időszakban billen a tisztább nyitóár-adatú papírok felé, amelyikből a többlete jön.
6. **Kontroll a 12-1-gyel azonos rangkorrelációjú zajjal** (60 változat): átlag 11,4%, maximum 19,9%, egyik sem éri el
   a mostanit.
   - Az éjszakai jel tehát nem ártalmatlan zaj: nagyrészt ugyanazokat a top-momentum papírokat választja.
   - Ez a kontroll azonban nem tudja szétválasztani a valódi többletinformációt attól, hogy a rangsor tetején az
     éjszakai jel szorosabban együtt mozog a 12-1-gyel.
7. **Előretekintés nincs.** A kezdőhónap 1997-en belüli eltolása sem változtat érdemben.

**Adathibák a PIT-adatban:**
- A hibákat a panelben ellenőriztem:
  - PBG, 2001-12-04/05: kétszer rögzített split, ami hamis +102%-os ugrást ad a korrigált árban;
  - EXPE, 2011-12-21: hibás spin-off-korrekció, hamis −25%;
  - JCI, 2007-07-02: hamis −45%.
- A két stratégiát egyformán érintik (a PBG-t mindkettő ugyanúgy vette), így a C-ítéletet nem változtatják.
- A mostani `lendulet` számait viszont kis mértékben szennyezik. Külön feladatként érdemes javítani.

## Mit tanultunk

- **Az előzetes regisztráció működött.** Az előzetes mérés látszólag +6 pontos évi többletet és −12 pontos
  visszaesés-javulást mutatott. A szigorú teszt ebből a 2010 utáni időszakra semmit nem tudott megerősíteni, és a
  diagnózis megtalálta a hamis többlet forrását is.
- **A „kötélhúzás” egyik fele valós:** a napközbeni hozam a trend ellen dolgozik (a kontroll erősen rontott). Az
  éjszakai rész viszont az S&P 500 nagy papírjainál nem ad hozzá érdemben a 12-1-hez.
- **3 papíros portfóliónál** egy-egy jel-változat évi ±3–6 pontot mozgathat pusztán azon, hogy más útvonalat jár be.
  Ezért kell a keresztmetszeti teszt, a részuniverzumok és az időbeli felezés együtt.

## Futtatás

```
PIT_DATA=... python kutatas/ejszakai.py              # a teljes tesztsor (~10 perc)
PIT_DATA=... python kutatas/ejszakai.py --diagnozis  # az előzetes mérés többletének forrása
python -m pytest tests/test_ejszakai.py              # a jel egységtesztjei (PIT-adat nélkül)
```
