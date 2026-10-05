# Válságvédelem: kétlépcsős piaci szabály (v6.2)

*2026-10-05; reprodukálás: `python kutatas/valsagvedelem.py`*

## A szabály

- **1. lépcső (változatlan):** ha a SPY a 200 napos átlaga (SMA200) alatt zár, az új pozíciók fél méretűek. Fölötte
  a napi rutin feltöltést javasol.
- **2. lépcső (új), állapotgép** a SPY osztalékkal korrigált napi záróárán és az SMA200-on (az utolsó 200 lezárt
  nap, a mai zárással együtt):
  - **BENT → KINT**, ha a záró < 0,95 × SMA200;
  - **KINT → BENT**, ha a záró > 1,00 × SMA200.
  - Hiszterézises: a két küszöb között az állapot az előzménytől függ.
  - Az állapotot mindig a teljes elérhető előzmény végigjátszásából számolja, BENT kezdőállapotból, csak lezárt
    gyertyákkal.
- **KINT alatt:**
  - minden momentum-pozíció zárul a következő kereskedési nap záróárán. Momentum-pozíció az univerzum (S&P 500)
    tagja, onnan kikerült tagja, vagy a megszűnt tőkeáttételes profilok ETF-je; a kézzel tartott egyéb papírokhoz
    (pl. GLD, VOO) és az ETF-maghoz a szabály nem nyúl;
  - új vétel és feltöltés tilos;
  - a függő vételi megbízások törlődnek;
  - a `mag` profil kézzel kezelt ETF-magjához nem nyúl, de nem is javasolja a visszatöltését.
- **Időzítés:** döntés a t. nap zárója alapján, végrehajtás a t+1. nap záróárán.
- **Hatókör:** mindegyik momentum-profilban alapból be van kapcsolva (`mag`, `momentum`, `lendulet`, és így a
  `kronos` is).
  - Kikapcsolás: `IBKR_MARKET_EXIT=0`.
  - Küszöbök: `IBKR_MARKET_EXIT_BELOW` (0,95), `IBKR_MARKET_EXIT_ABOVE` (1,00).
- **Ismeretlen állapot:** ha nincs SPY-adat, kevesebb mint 400 nap van, vagy az utolsó gyertya 3 kereskedési
  napnál régebbi. Ilyenkor nincs új vétel, nincs kényszereladás, és figyelmeztetés megy.

## Reprodukálás (időpont-helyes S&P 500, 1997-01-02 – 2026-10-01, 6 bp/oldal, a készpénz nem kamatozik)

A jel 1997 óta 20-szor szállt ki, és az idő 18,2%-ában volt KINT. A váltási dátumok napra pontosan egyeznek a
megadottakkal; a `tests/test_valsagvedelem.py` ezt a tárolt SPY-soron ellenőrzi.

A megadott elvárt értékek a v5.3-as top-3N vételi körrel készültek. Azzal napra pontosan megjönnek.

**v5.3-as vételi kör (top-3N):**

| profil | alap: évi hozam / max. visszaesés | válságvédelemmel | 1997–2011 | 2012–2026 |
|---|---|---|---|---|
| lendulet | 20,7% / −66,0% | **23,0% / −49,9%** | 13,5% → 22,5% | 28,2% → 23,3% |
| momentum | 18,6% / −60,1% | **19,3% / −41,6%** | 16,0% → 21,3% | 21,2% → 17,3% |
| mag | 15,2% / −53,0% | **15,5% / −37,3%** | 11,5% → 14,0% | 18,8% → 17,0% |

**A mai (v6.x) vételi kör (a tartási határon belül; ez fut a szerverben):**

| profil | alap: évi hozam / max. visszaesés | válságvédelemmel | 1997–2011 | 2012–2026 |
|---|---|---|---|---|
| lendulet | 20,7% / −65,8% | **22,8% / −49,6%** | 13,3% → 22,3% | 28,4% → 23,2% |
| momentum | 19,6% / −56,9% | **20,0% / −43,7%** | 17,5% → 22,4% | 21,6% → 17,4% |
| mag | 15,1% / −52,5% | **15,9% / −35,3%** | 11,4% → 14,4% | 18,8% → 17,4% |

Az eltérés a megadott számoktól mindenhol 0,5 pont alatt van; a v6.x-es vételi kör csak a kiinduló értékeket változtatja.

**A mag ETF-magja KINT alatt:** a fenti `mag`-sorokban a kutatási motor KINT alatt is visszaigazítja a SPY-magot, ha
10 pontnál többel eltér a céltól (a megadott elvárt számok így készültek). Az élő szerver KINT alatt nem javasolja a
mag visszatöltését. Így modellezve a különbség kicsi:
- v5.3-as vételi kör: 15,4% / −36,1%;
- v6.x-es vételi kör: 16,0% / −34,2%.

## Válságablakok (lendulet, a csúcstól a mélypontig mért ablakok hozama, alap → válságvédelemmel)

| ablak | v5.3 vételi kör | v6.x vételi kör |
|---|---|---|
| dotcom, 2000-03 – 2002-10 | −63,0% → **−19,0%** | −62,8% → **−18,8%** |
| 2008, 2007-10 – 2009-03 | −56,2% → **−6,7%** | −56,1% → **−6,7%** |
| 2009-es fellendülés, 2009-03 – 09 | +3,4% → +5,0% | +3,5% → +5,1% |
| 2011 nyara | −15,6% → −6,5% | −15,6% → −6,5% |
| 2018 Q4 | −27,0% → −22,7% | −27,0% → −22,7% |
| Covid, 2020-02 – 03 | −28,8% → −18,5% | −27,9% → −17,3% |
| 2022 | +23,4% → **+8,7%** | +30,0% → **+8,2%** |

## Évenként (lendulet, v6.x vételi kör: válságvédelemmel mínusz alap, százalékpontban)

- **A legdrágább évek:**
  - 1998: −54,6 (V-alakú esés: augusztusban eladott, októberben drágábban vett vissza);
  - 2025: −29,4;
  - 2022: −26,6;
  - 2015: −15,2;
  - 2010: −8,8 és 2026: −8,5.
- **A legtöbbet ezekben hozta:**
  - 2008: +47,6;
  - 2000: +39,9;
  - 2016: +22,4 (ez a megadott listán nem szerepelt, de a mi futásunkban a harmadik legnagyobb nyereség);
  - 2002: +18,3;
  - 2009: +12,6.
- **A többi év:**
  - 1999: +1,2; 2001: +6,2; 2003: −4,2; 2011: −4,2; 2012: +0,8;
  - 2018: −1,0; 2019: −6,6; 2020: −2,6; 2021: −1,2; 2023: +1,1;
  - a többi év 0.

## Őszinte korlátok

- **Biztosítás, és ára van:** bikapiacban évi kb. 5 pontba kerül (2012–2026: lendulet 28,4% helyett 23,2%). A
  nyereség a nagy medvepiacokból jön (2000–02, 2008), amelyek ritkák.
- **V-alakú zuhanásnál** (1998, 2020, 2025) alacsonyan ad el, és drágábban vesz vissza.
- **Nem véd a 3 papíros portfólió egyedi összeomlásai ellen.** 2000 tavaszán −50% 2,5 hónap alatt, miközben a SPY
  még az átlaga fölött volt; a legnagyobb visszaesés ezért is −50% körüli.
- **A szerver `run_backtest`-je egyszerűsít:** havi periódusokban számol, ezért KINT után a visszatérést a következő
  havi fordulón modellezi. Élesben a BENT jelzés utáni napi rutin már vesz.

**Külső ellenőrzések** (nem itt reprodukáltuk):
- 1929–1996, S&P 500 index: vedd és tartsd −84% / évi 9,8%, a szabállyal −57% / évi 9,4%;
- 12 véletlen, 75%-os részuniverzumon a visszaesés-mutató mindig javult;
- 15 bp költséggel és egy nap késéssel is megmarad az előny.

**Elvetett változatok** (ne próbáld újra):
- napi SMA200-kiszállás (17%, −53%, túl sok ki-be);
- 12 havi abszolút momentum: az ellenőrzési nap 3–15 napos eltolása −55…−58%-ra rontotta, 0%-os küszöbbel −69%;
- saját volatilitás-célzás;
- 25–40%-os követő stop;
- kill switch automatikus visszatéréssel;
- „pánikszűrő”: 1997–2026-ban jónak látszott, 1929–1996-ban semmit nem javított;
- gyorsabb visszatérés SMA50 fölött.

## A vészfék (kill switch) és a piaci szabály

- **A vészfék működése nem változott:**
  - a profil csúcsról számolt veszteségküszöbén magától bekapcsol;
  - tiltja a vételt, de a zárás és a stopok kezelése marad;
  - kikapcsolni csak a felhasználó tudja, a jelszóval.
- **A paper bot sosem kapcsolja ki.**
  - Bekapcsoláskor azonnal üzen.
  - Amíg aktív, naponta emlékeztet ezzel a rögzített szöveggel: „A kill switch vészfék, nem stratégia-jel. Ha nincs
    technikai hiba (adat, megbízások, kapcsolat), és a piaci szabály BENT, kapcsold ki a jelszóval (a csúcs
    nullázódik). A teszt szerint, ha soha nem kapcsolod vissza, a lendulet évi ~23% helyett ~8%-ot hozott volna; ha
    néhány napon belül visszakapcsolod, gyakorlatilag semmit nem veszítesz.”

## A vételi kör javítása (a feladat opcionális része)

Már a v6.0-ban elkészült ([PR #3](https://github.com/kvecks/ibkr-claude/pull/3)): a napi rutin csak a tartási
határon belülről vesz (havi fordulón top-N, egyébként top-2N), a kutatási motorban `entry_pool="lim"`.

A számok az `EREDMENYEK.md` 5. szakaszában vannak:
- **A vételt követő 4 napon belüli zárások aránya** (top-3N → tartási határ):
  - lendulet: 32% → 23%;
  - momentum: 45% → 26%;
  - mag: 44% → 26%.
- **Zárások évente:**
  - lendulet: 32 → 28;
  - momentum: 68 → 49;
  - mag: 67 → 49.
- **Évi hozam:** lendulet változatlan (20,7%), momentum 18,6% → 19,6%, mag 15,2% → 15,1%.
- Külön commit nem kellett hozzá: a javítás már a main-ben van.
