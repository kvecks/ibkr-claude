# awesome-systematic-trading – átnézés és két őszinteségi ellenőrzés

*2026-10-08.*
- *Forrás: [wangzhe3224/awesome-systematic-trading](https://github.com/wangzhe3224/awesome-systematic-trading),
  a 2026-10-06-i állapot. A repó linkgyűjtemény: 364 link, kód nincs benne (a `src/` csak a lista karbantartó szkriptje).*
- *Módszer: 6 párhuzamos ügynök a lista 6 szakaszán. A linkelt repókat elolvasták, a kódjukat nem futtatták. A jelölteket
  egy-egy külön, cáfolni próbáló ügynök ellenőrizte.*
- *Linkenkénti ítélet és indoklás: `awesome_atnezes.csv`.*

## Ítélet: a botba nem kerül semmi

**A mostani `lendulet` marad.** Öt jelölt jött ki a 364 linkből, mind az öt elbukott az ellenőrzésen, mielőtt előre
regisztrált tesztet kaptak volna. Egy kutatási szkript került be (`faktorok.py`, lásd lent).

| ítélet | linkek |
|---|---:|
| nem illik (kripto, napon belüli, kínai piac, LLM-döntés, marketing, árazókönyvtár) | 310 |
| már megvan nálunk | 15 |
| már elvetettük korábban (vagy annak közeli rokona) | 17 |
| eszköz-ötlet (nem kereskedési szabály) | 17 |
| jelölt kereskedési szabályra | 5 |

## A jelöltek, és miért buktak

1. **Turbulencia-megerősített piaci kiszállás** (Kritzman–Li turbulenciaindex, a FinRL kockázati kapcsolójából).
   - Lényegében a már elvetett napi SMA200-kiszállás egy stresszkapuval (`VALSAGVEDELEM.md`, „Elvetett változatok”).
   - 1997 óta a SPY 97-szer esett az SMA200 alá, ebből 77-szer visszajött a 0,95-ös szint előtt. A korai kiszállás csak
     akkor nyerne, ha a turbulencia a hamis eséseket négyszer jobban szűrné, mint a valódiakat. 2010 után sok hamis esés
     épp turbulens időszakra esett (2011, 2014, 2016, 2023).
   - A legnagyobb visszaesésen (2000 tavasza) nem segít, mert akkor a SPY végig az átlaga fölött volt.
2. **Készpénz parkolása UCITS T-bill ETF-ben (IB01) a KINT idején** (a ThetaGang „cash management” ötlete).
   - Nincs mit tesztelni, ez számtan: napi T-bill-kamattal, IBKR-díjjal, 5000 USD-n évi +0,24 pont (1997–2026),
     de 2010–2025-ben csak +0,07 pont, ami évi kb. 3–12 USD.
   - Második tőzsde (London), elszámolási csúszás és fedezeti kockázat jönne vele. A haszon ezt nem éri meg.
   - Ha kell: KINT-jelzéskor kézzel is parkolhatsz IB01-be, a bot a kézi papírokhoz nem nyúl. A BENT-jelzés előtt el kell
     adni.
3. **Gyorsjelentés-reakció szűrő (EAR)** – két klaszter is javasolta (ValueInvest, Jansen: ML for Trading, SEC EDGAR).
   - A 30 lendület-jelölt közül a legrosszabb gyorsjelentés-reakciójú 30% nem vehető.
   - Az ellenőrző ügynök valódi SEC-adaton (511 papír, 43 743 bejelentés, 2005–2026) megnézte: a kizártak a következő
     hónapban **jobban** teljesítettek (+0,25%/hó, t = 1,1). Ugyanaz a minta, mint a lottó- és a béta-szűrőnél
     (`REPOK.md`): a lendület-listán belül a kizártak rendre jobbak.
   - Az irodalom szerint 2006 után a nem mikro cégeknél nincs gyorsjelentés utáni sodródás (Martineau 2022).
   - Mivel az ügynök már megnézte az eredményt, vakon előre regisztrálni sem lehet többé.
4. **Bennfentes nettó eladás szűrő** (Cohen–Malloy–Pomorski-féle „opportunista” bennfentesek, SEC Form 4).

   - Az ingyenes SEC Form 3/4/5 adat 2006-tól van meg, az osztályozáshoz 3 év előzmény kell, így csak 2009–2026 tesztelhető.
   - A felderítő ügynök szerint is gyenge az előzetes várakozás: nagy cégeknél a bennfentes eladás többnyire
     javadalmazás vagy előre rögzített terv, az irodalom szerint az eladási oldal a gyengébb jel.
   - Élesben napi Form 4 XML-feldolgozás kellene, ez ellentmond a „nincs nehéz függőség a botban” szabálynak.
   - **Szinte soha nem szólna bele.** Az első ellenőrző ügynök letöltötte mind a 83 negyedéves SEC-fájlt (2006–2026), és
     2009–2026 minden hónapvégére kiszámolta a jelzést a 30 lendület-jelöltre (hozamot nem nézett, hogy a vak teszt
     lehetősége megmaradjon).
     - A 6313 jelöltből 36-nál (0,57%) kapcsolna be.
     - A tényleges top-3 vételek közül 17,7 év alatt kb. egyet tiltott volna le (REGN, 2020 június, a Sanofi
       részesedés-eladása, tehát nem informált vezetői eladás).
     - Ennyi esetből semmilyen próba nem tud hatást kimutatni.
   - **Az irodalom sem támogatja.** A második ügynök a cikkeket nézte át.
     - A hivatkozott havi 0,82% a vásárlásokból jön; az eladási oldal magában nem szignifikáns (t ≈ −0,5).
     - Későbbi vizsgálatok szerint az eladásnál a besorolás nem ad hozzá semmit (Ali–Hirshleifer 2017), 2010 után pedig
       az árfolyam az eladások után tovább emelkedett.
     - A lendület-nyertesek kb. 58%-ánál a bennfentesek nettó eladók, és ezek a papírok mégis jól teljesítettek.

## Eszközök a rendszer köré

| ötlet | forrás | döntés |
|---|---|---|
| **Faktor-felbontás** (SPY, Fama–French 3 + momentum) | Ken French adatkönyvtár | **beépítve:** `faktorok.py` |
| **Szektorcímke-robusztusság** (a régi papírok becsült szektora jövőbe lát) | Hudson & Thames ONC | **beépítve:** `faktorok.py` |
| Kétforrású árellenőrzés vétel és piaci kiszállás előtt (IB és Yahoo), ugrásvizsgálattal | pysystemtrade, yfinance | javasolt, a botba; külön kérésre |
| Várható sáv a heti jelentésben („normális-e ez a lemaradás?”) | Jansen, ML4T 26. fejezet | javasolt, a heti jelentésbe; külön kérésre |
| Kísérletnapló és valódi próbaszámmal deflált Sharpe, Hansen SPA a teljes változatcsaládra | VARRD, Lacuna | opcionális, kutatáshoz |
| Momentum-faktor egészségmonitor | alphalens | opcionális, kutatáshoz |
| quantstats, pyfolio, ffn tearsheet | – | nem kell: a mutatók és a riportok megvannak |
| Lacuna könyvtár magában | – | nem kell a repóba (alfa szoftver, Rust-wheel) |

A bot kódjához ebben a körben nem nyúltam. A két „javasolt” bot-oldali eszköz védekező jellegű, de a bot működését
érinti, ezért csak külön kérésre, tesztekkel együtt.

## Két őszinteségi ellenőrzés a mostani stratégián

### 1. Mennyit ad a lendulet a piacon és a momentum-faktoron túl?

Napi többlethozam regressziója, Newey–West t-vel (`python kutatas/faktorok.py`). Az alfa a napi átlagból évesített érték.
A bot nagy ingadozása miatt a kamatosan ténylegesen megkapott többlet ennél jóval kisebb.

| időszak | alfa a SPY-hoz | béta | alfa a FF3 + momentumhoz | momentum-kitettség |
|---|---|---:|---|---|
| 1997–2009 | +25,4 pont/év (t = 2,9) | 0,63 | +18,4 pont/év (t = 2,5) | 0,89 (t = 14) |
| 2010–2026 | +9,9 pont/év (t = 1,4) | 0,86 | **+6,8 pont/év (t = 1,1)** | 0,84 (t = 12) |
| teljes | +17,5 pont/év (t = 3,2) | 0,73 | +11,8 pont/év (t = 2,4) | 0,85 (t = 17) |

- **A bot hozamát nagyrészt a piac és a momentum-faktor magyarázza.** A momentum-kitettség minden időszakban erős,
  0,84–0,89.
- **2010 óta a faktorokon túli többlet statisztikailag nem különböztethető meg a nullától** (t = 1,1).
- **Az 1997–2009-es többlet** a hiányos régi adaton mért szám (a csődbe ment cégek egy része hiányzik), ezért felfelé
  torzít.

### 2. Torzítja-e az eredményt, hogy a régi papírok szektora becsült?

A régi, kiesett papírok szektorát a motor a teljes időszak hozamkorrelációjából becsüli, ami jövőbe látás. A mai tagoknál
a mai GICS-szektort vetíti vissza (pl. a GOOGL és a META 2018 előtt is „kommunikáció”).

| | évi hozam | legnagyobb visszaesés | Sharpe | 1997–2009 | 2010–2026 |
|---|---:|---:|---:|---:|---:|
| mostani (szektoronként 2) | 22,8% | −49,6% | 0,758 | 0,85 | 0,68 |
| szektorlimit nélkül | 23,6% | −49,9% | 0,768 | 0,86 | 0,69 |
| 20 véletlen szektorcímkézés (limit 2) | medián 23,6% | | 0,75–0,79, medián 0,767 | | medián 0,69 |

- **A szektorcímkék nem húzzák fel az eredményt:** a valódi címkékkel kicsit rosszabb, mint véletlen címkékkel
  (a 21-ből a 19. hely) vagy limit nélkül.
- **Nem változtatunk:** a különbség (0,01 Sharpe) zajon belüli, és a szektorlimit a koncentráció elleni védelem, nem
  hozamforrás.

## Futtatás

```
PIT_DATA=... python kutatas/faktorok.py       # a French-adatot a PIT_DATA/ff mappába tölti le (egyszer)
python -m pytest -q tests/test_faktorok.py    # szintetikus adaton, hálózat nélkül
```
