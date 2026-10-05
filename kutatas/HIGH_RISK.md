# Nagy kockázatú („high-alpha”) stratégiák vizsgálata (2026-10)

**Cél:** évi 40–60% hozam, akár −70…−80%-os visszaeséssel, de úgy, hogy egy válság ne nullázza le a számlát.
**Röviden: a 40–60% egyik vizsgált megközelítéssel sem érhető el tartósan.** A legjobb, válságot túlélő beállítás
1997–2026 között évi ~27%-ot hozott. Ebből ~4 százalékpont a 2026-os félév félvezető-rallyja: 2025 végéig évi ~22%.

## Módszer

- **Adat:** időpont-helyes S&P 500 (1997–2026, a kiesett papírokkal, amennyire az ingyenes adat engedi) és ETF-ek
  (SPY, QQQ, SOXX, TLT…), lásd `EREDMENYEK.md`.
- **Szintetikus 3x ETF:** a TQQQ/UPRO/SOXL csak 2009–2010 óta létezik, ezért a görbéjüket a mögöttes ETF-ből
  számoltuk. Napi újrasúlyozás, finanszírozás kincstárjegy + 0,5%, díj évi 0,95% (`hr_common.py`).
- **Végrehajtás:** jel a zárón, kötés a következő záróáron.
- **Kiválasztás csak a mintán belül (1997–2011).** A feltétel: legnagyobb hozam úgy, hogy a visszaesés jobb −80%-nál.
  A mintán kívüli rész (2012–2026) csak ellenőrzés.
- **Ellenőrzés:** minden családot egy második, független ágens újraírt és reprodukált, előretekintő hibát nem talált.
  Összesen ~1180 beállítást próbáltunk ki, ezért a többszörös tesztelés miatti torzítás valós.

| család | szkript | beállítás | eredmény |
|---|---|---:|---|
| A) tőkeáttételes rezsim-ETF | `hr_tokeattetes.py` | 373 | **ez nyert** (hibrid formában) |
| B) koncentrált Kelly + szűk ATR-stop | `hr_kelly.py` | 466 | nem jobb a `lendulet`-nél |
| C) 10–55 napos volumen-kitörés | `hr_kitores.py` | 345 | gyenge, mintán kívül veszteséges |

## A) Tőkeáttételes rezsim-ETF

**A kért szabály szó szerint** (SPY vs SMA200 naponta, risk-on 100% 3x, risk-off készpénz vagy 3x inverz):

| | évi hozam | max. visszaesés |
|---|---:|---:|
| 3x SPY (UPRO), risk-off készpénz | 15.9% | −59% |
| 3x QQQ (TQQQ), risk-off készpénz | 18.2% | **−82%** |
| 3x SOXX (SOXL), risk-off készpénz | 14.5% | **−92%** |
| 3x QQQ, risk-off **3x inverz (SQQQ)** | −6.8% | −98% |
| 3x SPY, risk-off **3x inverz (SPXU)** | −2.7% | −92% |
| összehasonlítás: 3x QQQ tartva 1999-től | – | −100% |

- **Az inverz 3x ETF kockázatkerülő eszközként tönkreteszi a számlát.** Az SMA200 körüli ki-be ugrálás és az inverz
  ETF napi újrasúlyozásból eredő értékvesztése együtt: 50 változatból egyik sem működött.
- **Ami működött:**
  - **Lassú jel:** SMA50 > SMA200, csak hetente ellenőrizve (~1–2 váltás évente).
  - **TLT a készpénz helyett:** 2000–02-ben és 2008-ban emelkedett (2022-ben viszont az is esett).
  - **Napi volatilitás-fék:** ha a 20 napos volatilitás a 3 éves medián 2-szerese fölé megy, kiszáll. A Covid-esést
    így −76% helyett −14%-kal úszta meg a 3x SPY.
  - **Félvezető-ETF-nél kettős feltétel:** a SPY ÉS a SOXX is legyen emelkedő trendben.
- **A legjobb tiszta tőkeáttételes változat sem lett jobb a meglévő `lendulet`-nél.** Ami javított, az a keverés: a
  tőkeáttételes rész mellé a `lendulet` papírjai.

## B) Koncentrált Kelly és szűk ATR-stop

- A mintán belül kiválasztott beállítás (1 papír, teljes Kelly, 45% stop, SPY < SMA200 esetén készpénz): évi 25.0%,
  −69%, Sharpe 0.73.
- Mintán kívül azonban csak évi 22.0%, 2012–2025-ben 12.7%: **rosszabb a `lendulet`-nél.**
- **A szűk csúszó stop rombol:**
  - 1×ATR stoppal évi ~78 stop-kilépés és ~73-szoros éves forgalom.
  - A költség évi 4.4%.
  - A hozam mediánja 12.2%-ról 9.8%-ra esik.
- Az eredmény néhány ügyleten múlik: a legjobb 5 ügylet nélkül évi ~8–10%.
- A Kelly itt csak kisebb pozíciót ad (nem tőkeáttétel), és a Monte Carlo véletlenszáma ±2–4 pontot mozgat rajta.

## C) Kinetikus kitörés (volumennel)

- A 342 beállítás mediánja évi 2.2%, a legjobbé 12.1%.
- A mintán belüli nyertes mintán kívül évi −8.6%-ot hozott, −85%-os visszaeséssel.
- A szűk ATR-stopok itt is rontanak. **Nem javasolt.**

## A beépített két profil (`ibkr_mcp_v5.py` v5.3, csak PAPER számlán)

Az alábbi számok már a szerverbe épített szabályokkal készültek, a kötelező 45%-os vészstoppal és a valós
végrehajtási késleltetéssel (a stop után a rész másnap visszavásárol, ha a jel még risk-on;
agressziv_alpha: 4 stop-kilépés 30 év alatt, tokeattetes_mag: 0):

| | évi hozam 1997–2026 | 1997–2025 | 2012–2025 | max. visszaesés | Sharpe | legrosszabb évek |
|---|---:|---:|---:|---:|---:|---|
| **agressziv_alpha** | **26.7%** | 22.3% | 29.2% | −59.7% | 0.74 | 2018 −30%, 2010 −30%, 2000 −22% |
| **tokeattetes_mag** | 22.3% | 20.9% | 25.2% | **−42.1%** | **0.77** | 2022 −22%, 2000 −22%, 2011 −18% |
| lendulet (összehasonlítás) | 20.7% | 17.5% | 21.8% | −66.0% | 0.67 | 2008 −47%, 2000 −35%, 2018 −32% |
| SPY | 10.0% | 9.9% | 14.8% | −55.2% | 0.59 | 2008 −37% |

Válságokban (a csúcstól a mélypontig):

| | dotcom 2000–02 | 2008 | Covid 2020 | 2022 |
|---|---:|---:|---:|---:|
| agressziv_alpha | −33% | −42% | −53% | −24% |
| tokeattetes_mag | −33% | −22% | −18% | −23% |
| lendulet | −63% | −56% | −29% | +23% |
| SPY | −48% | −55% | −34% | −24% |

**Működési szabályok**

- **agressziv_alpha** – két rész:
  - **A számla 50%-a:** a hét utolsó kereskedési napjának záróárán risk-on, ha a SPY ÉS a SOXX SMA50-e is az SMA200
    fölött van. Risk-on: SOXL (3x félvezető). Risk-off: TLT.
  - **A számla másik 50%-a:** a `lendulet` szabályai (3 papír, nyers 12-1 momentum, 45% vészstop, havi forduló,
    SPY < SMA200 esetén fél méret), papíronként a számla ~17%-a.
  - **Visszaigazítás:** ha a tőkeáttételes rész 10 pontnál többel eltér a céltól; a hónap első 7 napján már 3 pontnál.
  - **Veszteségfék:** csúcsról −70%, napi −25%, heti −40%.
- **tokeattetes_mag:**
  - **A számla 70%-a:** UPRO (3x S&P 500), ha a SPY SMA50-e az SMA200 fölött van (heti), ÉS a SPY 20 napos
    volatilitása nem haladja meg a 3 éves mediánja 2-szeresét (ezt naponta nézi). Egyébként TLT.
  - **A számla 30%-a:** 3 momentum-papír, papíronként ~10%.
  - **Veszteségfék:** csúcsról −55%, napi −18%, heti −30%.
- **Mindkét profilra:**
  - A napi rutin csak javasol (zárás, vétel, részleges eladás); a jóváhagyás a jelszóval történik.
  - Éles porton a kockázati kapu minden vételt tilt, és a profilra váltani sem enged.

## Fontos korlátok

- **Szintetikus ETF-ek 2010 előtt.** Nincs bennük nyomkövetési hiba, napon belüli NAV-rés, alap-megszűnés vagy
  fordított split.
- **A félvezető-rész 2000–02-es farokkockázata alulbecsült.** A SOXX csak 2001-től létezik, előtte a teszt 3x SPY-t
  tartott. Egy félvezető-kosárral visszaszámolva az agressziv_alpha mintán belüli visszaesése ~−77%, a valódi SOX
  pedig még ennél is többet esett.
- **A 2026-os félév** (SOXX +92%, SOXL-szerű rész +230%) erősen húzza a mintán kívüli számokat.
- **EU-s (magyar) lakossági számlán a SOXL / UPRO / TLT a PRIIPs-szabály miatt jellemzően nem vehető.** UCITS 3x
  ETP-k léteznek (pl. 3USL, QQQ3), de a szerver jelenleg csak USD-ben jegyzett amerikai papírt kezel.
- **Megbízáslimit:** az `IBKR_MAX_ORDER_VALUE_USD` alapból 10 000 USD. Nagyobb számlán ezt emelni kell, különben az
  ETF-vételt ez korlátozza.

## Miért vettük ki a profilokat a v6.0-ban?

A v6.0-ban az `agressziv_alpha` és a `tokeattetes_mag` profil is kikerült a szerverből. A kutatási szkriptek
(`hr_*.py`) archívként megmaradtak, és a `kutatas/archiv/ibkr_mcp_v53.py` (a v5.3-as szerver másolata) révén ma is
futnak.

**Független stressztesztből származó számok.** Szintetikus 3x S&P 500, ugyanazokkal a szabályokkal, az S&P 500
adataival 1928-tól. A modell 1997–2026-ra kalibrálva évi 19,6%-ot és −50,4%-os legnagyobb visszaesést adott; ez
egyezik a mi 20,3% / −50,3%-unkkal (a tiszta 3x S&P rész, vol-fékkel).

- **`tokeattetes_mag`-szerű keverék (70% 3x + 30% S&P):**
  - 1929–2026: évi 14,7%, de a legnagyobb visszaesés **−85%** (1937–42).
  - 1987. augusztus–december: **−64%**, ebből 1987. október 19-én egyetlen nap alatt **−46%**. A volatilitás-fék egy
    nappal később jelzett, vagyis a legnagyobb esés előtt nem véd.
  - Kisebb tőkeáttétellel sem biztonságos: 70% 2x esetén −72%, 50% 3x esetén −78%.
- **`agressziv_alpha` félvezető-része** (9 papíros kosár, 3x): 2000–02-ben **−94%**. Az 50/50 keverék legnagyobb
  visszaesése −72%, 2020-ban egy hónap alatt −60%.
- **Mindkét profil amerikai ETF-eket használt** (SOXL, UPRO, TLT). Ezek EU-s lakossági számlán (PRIIPs) nem vehetők
  meg, így a profilok élesben nem is lettek volna használhatók.

**Következtetés:**
- A mi 1997–2026-os adatsorunk két olyan eseményt nem tartalmaz, amely a 3x-os konstrukciót gyakorlatilag
  lenullázza: az 1929–42-es sorozatot és az 1987-es egynapos összeomlást.
- A napi újrasúlyozású 3x ETF-nél egyetlen −33%-os index-nap elég a teljes tőkeáttételes rész elvesztéséhez, és ez
  ellen sem a heti trendjel, sem a napi vol-fék nem véd.
- A hozamtöbblet (évi +2…6 pont a `lendulet`-hez képest) nem éri meg ezt a farokkockázatot.

