# Hosszú távú backtest és a dinamikus univerzum vizsgálata (2026-10-05)

> **Válságvédelem (v6.2):** a kétlépcsős piaci szabály vizsgálata és eredménye: [`VALSAGVEDELEM.md`](VALSAGVEDELEM.md).
> **Éjszakai lendület (C modell):** előre regisztrált teszt, nem ment át (2010 után nem javít, a keresztmetszetben nincs többlet): [`EJSZAKAI.md`](EJSZAKAI.md).
> **Három külső repó (nautilus_trader, skfolio, Vibe-Trading):** négy jelölt előre regisztrált teszttel (lottó-szűrő, béta-szűrő, inverz volatilitás szerinti súly, szektorkorlát), egyik sem ment át; a PBO és az FDR kutatási eszközként maradt: [`REPOK.md`](REPOK.md).
> **awesome-systematic-trading lista (364 link):** öt jelölt, mind elbukott az ellenőrzésen; faktor-felbontás és szektorcímke-ellenőrzés a mostani stratégián: [`AWESOME.md`](AWESOME.md).
>
> Az 1–4. szakasz a v5.3-as szabályokkal készült (vételi kör: top-3N). A v6.0 javított vételi körével mért,
> frissített számok az 5. szakaszban vannak. A `konzervativ` és az `agressziv` profil a v6.0-ban megszűnt.

## Mit és hogyan mértünk

- **Adat:** napi árfolyamok 1995-01 – 2026-10-01, ~970 papír, köztük a már kiesett vagy megszűnt S&P 500 tagok egy
  része. Ehhez időpont-helyes (point-in-time) S&P 500 tagsági lista 1996-tól.
  Forrás: [Johnbrick123/sp500-data](https://github.com/Johnbrick123/sp500-data) (Release: `prices.parquet`,
  `membership_intervals.parquet`). A mai tagok GICS-szektora: [datasets/s-and-p-500-companies](https://github.com/datasets/s-and-p-500-companies).
  A régi tagok szektorát a hozamkorrelációból becsültük.
- **Fontos korlát:** a kiesett papírok árai hiányosak (az akkori tagok közül árfolyam van: 1996-ban ~46%, 2000-ben
  ~59%, 2008-ban ~85%, 2015-től ~98%). Lehman, Bear Stearns, WaMu, Enron nincs benne. A 2005 előtti eredmény ezért
  még az időpont-helyes univerzummal is felfelé torzít.
- **Szimuláció:** `kutatas/pit_backtest.py`, napi lépésben, a v5.1 napi rutin szabályaival: jel a zárón, végrehajtás
  másnap záróáron; zárás a rangsor-puffer (top-2N), a havi forduló (a hónap első 7 napján top-N), az abszolút
  momentum és a rezsim szerint; 45%-os vészstop napon belül (résnél a nyitóáron). A méretezés, a szektor- és
  korrelációs limit, a félméret-mód a feltöltéssel és az ETF-mag (SPY) is benne van. A konzervatív és az agresszív
  profilnál a Monte Carlo-szűrő, a Kelly és a havonta újraszámolt backtest-kapu is. Költség: 6 bp/oldal.
- **Nincs benne:** minimumjutalék és egész darabszám, gyorsjelentés-tiltás, napi/heti veszteségfék, valamint a
  `IBKR_MAX_ORDER_VALUE_USD` (alapból 10 000 USD) megbízáslimit. Ez utóbbi 50 000 USD feletti számlánál a
  momentum-profilokban élesben is korlátozza a pozícióméretet.

![vagyongörbék](abrak/vagyongorbek.png)

## 1. A túlélési torzítás: ugyanaz a stratégia háromféle univerzummal (1997-01 – 2026-10)

| profil | univerzum | évi hozam | Sharpe | max. visszaesés | szorzó |
|---|---|---:|---:|---:|---:|
| momentum | **időpont-helyes S&P 500** | **18.6%** | 0.69 | -60% | 159x |
| momentum | mai S&P 500 tagok (= az új dinamikus lista) | 37.0% | 1.00 | -66% | 11 567x |
| momentum | fix 49 papír (= a régi lista) | 27.5% | 0.96 | -51% | 1 359x |
| lendulet | **időpont-helyes** | **20.7%** | 0.67 | -66% | 264x |
| lendulet | mai tagok | 49.0% | 1.11 | -66% | 138 597x |
| lendulet | fix 49 | 32.7% | 0.96 | -58% | 4 428x |
| mag | **időpont-helyes** | **15.2%** | 0.72 | -53% | 66x |
| mag | mai tagok | 25.7% | 0.97 | -61% | 883x |
| mag | fix 49 | 19.9% | 0.90 | -47% | 221x |
| SPY | – | 10.0% | 0.59 | -55% | 17x |
| egyenlő súlyú S&P 500 (időpont-helyes) | – | 11.9% | 0.66 | -58% | 28x |

**Következtetés:** a mai S&P 500 listával visszamért backtest *jobban* torzít, mint a régi 49 papíros lista. Ennek oka:
a momentum pont azokat a kisebb papírokat veszi meg, amelyek nagyot emelkedtek, és emiatt *később* kerültek be az
indexbe (PLTR, SMCI, APP, VST stb.). A mai listában ezek évekkel a felvételük előtt is szerepelnek. A szerver saját
`run_backtest` eszköze az elmúlt 46 hónapra (momentum, 10 000 USD):

| | eredmény (2022-11 – 2026-10) |
|---|---:|
| szerver, fix 49 papír (v5.1) | +391% |
| szerver, mai S&P 500 (v5.2) | **+1238%** |
| időpont-helyes szimuláció (a reális becslés) | +299% |
| SPY | +101% |

Ezért került a v5.2-ben minden backtest-kimenetbe (jegyzetek, `run_backtest` szöveg, napi PDF) a kifejezett
figyelmeztetés. A reális becsléshez ezt a kutatási szkriptet kell használni, nem a szerver backtestjét.

## 2. Melyik profil a legnyereségesebb? (időpont-helyes S&P 500)

| változat | évi hozam 97–26 | 05–26 | 10–26 | Sharpe 97–26 / 05–26 / 10–26 | max. visszaesés 97–26 / 05–26 / 10–26 |
|---|---:|---:|---:|---|---|
| SPY | 10% | 11% | 14% | 0.59 / 0.64 / **0.86** | -55% / -55% / -34% |
| **lendulet** (top3) | **21%** | 17% | **24%** | 0.67 / 0.62 / 0.77 | -66% / -60% / -45% |
| **momentum** (top5) | 19% | 16% | 19% | 0.69 / 0.65 / 0.70 | -60% / -50% / -45% |
| **mag** (50% SPY + top5) | 15% | 14% | 17% | **0.72 / 0.71** / 0.82 | -53% / -50% / **-33%** |
| momentum + teljes rezsimszűrő | 17% | 12% | 13% | **0.73** / 0.58 / 0.58 | **-40% / -40%** / -38% |
| konzervativ | 0.4% | – | – | 0.14 | -18% (átlagosan ~5%-ban befektetve) |
| agressziv | 0.2% | – | – | 0.09 | -62% |

- **A legnagyobb hozamot a `lendulet` hozza**, de a legnagyobb visszaeséssel (-66%). **Kockázatra vetítve a `mag` a
  legjobb**: 2010 óta a legkisebb visszaesés (-33%) és a SPY-hoz közeli Sharpe, évi ~3 százalékponttal magasabb
  hozammal. 2010 óta a SPY egyszerű tartása kockázatra vetítve egyik momentum-változatnál sem rosszabb.
- **A `konzervativ` és az `agressziv` profil gyakorlatilag nem működik:** a backtest-kapu a hónapok csak 24–26%-ában
  enged (a fix listán 14–15%-ában), ezért szinte sosem vásárolnak. A kapu „max. visszaesés jobb, mint -35%”
  feltétele egy 100%-ban befektetett 5 papíros portfólióra szinte sosem teljesül.
- Gördülő 3 éves ablakokban (2005-től) a momentum az esetek ~57%-ában, a mag ~61%-ában verte a SPY-t. Vagyis
  nagyjából minden harmadik-negyedik 3 éves időszakban **elmarad** a SPY-tól.

## 3. Medvepiacok (időpont-helyes S&P 500, az index csúcsától a mélypontig)

| időszak | SPY | momentum | lendulet | mag | momentum + teljes rezsimszűrő |
|---|---:|---:|---:|---:|---:|
| 2000-03 – 2002-10 (dotcom) | -48% | -56% | -63% | -52% | **-8%** |
| 2007-10 – 2009-03 (pénzügyi válság) | -55% | -48% | -56% | -50% | **-19%** |
| 2009-03 – 2009-09 (fellendülés, „momentum-összeomlás”) | **+58%** | +12% | +3% | +31% | +10% |
| 2020-02 – 2020-03 (Covid) | -34% | -29% | -29% | -33% | **-12%** |
| 2022-01 – 2022-10 (kamatemelés) | -24% | +6% | **+23%** | -11% | -5% |

A félméret-mód (a jelenlegi beállítás) a nagy medvepiacokban alig véd: a meglévő pozíciókat nem zárja, és a 45%-os
vészstop ritkán aktiválódik. A teljes rezsimszűrő (SPY < SMA200: kiszállás) a válságokban sokat véd, de 2005 óta
összességében kevesebbet hoz (évi 12% a 16% helyett), mert a fellendülések elejéről lemarad.

## 4. Paraméter-érzékenység (a `momentum` profilhoz képest, egyenként változtatva)

| változtatás | évi hozam 05–26 | max. visszaesés 05–26 | megjegyzés |
|---|---:|---:|---|
| alap | 16% | -50% | |
| vételi jelölt csak a tartási határon belülről (`pool=lim`) | 17% | -49% | lásd 5. pont |
| szektorlimit 3 / nincs szektorlimit | 18% / 19% | -48% / -49% | 500 papírnál a 2-es limit erősen köt (ma a top 15-ből 13 Tech) |
| top 8 / top 10 / top 20 | 15% / 11% / 9% | -48% / -48% / -38% | a több papír kisebb visszaesést, de kevesebb hozamot ad |
| volatilitással korrigált jel (`ram`) | 10% | -49% | 500 papíron jóval gyengébb |
| stop 25% / 35% / 50% | 15% / 16% / 16% | ~-51% | a 45–50% marad a legjobb |
| rezsimszűrő ki | 15% | -70% | |
| SMA200-szűrő papíronként | 14% | -55% | |
| havi forduló ki | 14% | -55% | |

Szándékosan nem optimalizáltuk tovább: a legjobb kombináció kiválasztása ugyanazon az adaton túlillesztés lenne.

## 5. Javítva a v6.0-ban: a vételi kör a tartási határon belül

> Frissített, külön számok (vételek évente, 4 és 6 napon belüli zárások, válságvédelemmel is, a kis számla díjterhe): [FORGAS.md](FORGAS.md).

**A hiba (v5.3-ig):** a napi rutin a rangsor első **3N** helyéről vett. A zárási javaslat viszont a havi forduló
napjain mindent zárt, ami nem volt a **top-N**-ben, egyébként pedig ami nem volt a top-2N-ben. A megvett papír egy
része így másnap zárási javaslatot kapott: a zárások ~45%-a a vétel utáni 4 napon belül történt. A szerver
`run_backtest`-je ezt nem mutatta, mert havi rotációt szimulál.

**A javítás (v6.0):** a napi rutin és a `run_backtest` is csak a tartási határon belülről vesz: a forduló napjain
top-N, egyébként top-2N (`exit_rank_limit()[0]`). A `kutatas/pit_backtest.py` alapértéke is ez (`entry_pool="lim"`).

Újrafuttatva a három megmaradt profilra (1997-01 – 2026-10, napi szimuláció). A gyors zárás a vétel utáni 4 napon
belüli zárások aránya.

| profil / univerzum | vételi kör | évi hozam | Sharpe | max. visszaesés | gyors zárás | zárás / év |
|---|---|---:|---:|---:|---:|---:|
| **mag / időpont-helyes** | **tartási határ (v6.0)** | **15.1%** | **0.72** | **-52.5%** | **26%** | **49** |
| mag / időpont-helyes | top-3N (v5.3) | 15.2% | 0.72 | -53.0% | 44% | 67 |
| **momentum / időpont-helyes** | **tartási határ (v6.0)** | **19.6%** | **0.72** | **-56.9%** | **26%** | **49** |
| momentum / időpont-helyes | top-3N (v5.3) | 18.6% | 0.69 | -60.1% | 45% | 68 |
| **lendulet / időpont-helyes** | **tartási határ (v6.0)** | **20.7%** | **0.67** | **-65.8%** | **23%** | **28** |
| lendulet / időpont-helyes | top-3N (v5.3) | 20.7% | 0.67 | -66.0% | 32% | 32 |
| mag / mai S&P 500 tagok | tartási határ | 23.8% | 0.92 | -62.1% | 25% | 42 |
| momentum / mai S&P 500 tagok | tartási határ | 35.6% | 0.98 | -66.7% | 25% | 44 |
| lendulet / mai S&P 500 tagok | tartási határ | 49.4% | 1.12 | -65.8% | 22% | 26 |
| mag / fix 49 papír | tartási határ | 19.8% | 0.89 | -48.9% | 20% | 34 |
| momentum / fix 49 papír | tartási határ | 27.6% | 0.96 | -45.9% | 20% | 36 |
| lendulet / fix 49 papír | tartási határ | 33.3% | 0.97 | -54.9% | 23% | 21 |
| SPY | – | 10.0% | 0.59 | -55.2% | – | – |

**Medvepiacok, tartási határral (időpont-helyes):**

| | dotcom | 2008 | 2009 fellendülés | Covid | 2022 |
|---|---:|---:|---:|---:|---:|
| mag | -51% | -51% | +33% | -31% | -10% |
| momentum | -52% | -47% | +12% | -28% | +8% |
| lendulet | -63% | -56% | +4% | -28% | +30% |

**Következtetés:**
- A javítás nem hozamjavító trükk, hanem a felesleges forgás megszüntetése: a gyors zárások aránya ~45%-ról ~25%-ra
  esik, évente 15–30%-kal kevesebb a zárás.
- A hozam a `momentum`-nál nő (+1 pont, kisebb visszaesés), a `mag`-nál és a `lendulet`-nél lényegében változatlan.
- A mai tagokon és a fix listán mért számok továbbra is túlélési torzítást tartalmaznak; a reális becslés az
  időpont-helyes sor.

## Futtatás

```
pip install pyarrow
python kutatas/pit_adat.py            # letölti az adatot (~160 MB) a kutatas/adat mappába, és felépíti a panelt
python kutatas/pit_backtest.py        # a három profil × univerzum × vételi kör táblázata (kb. 1 perc a panel után)
```
