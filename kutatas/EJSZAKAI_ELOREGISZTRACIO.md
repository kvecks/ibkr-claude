# Éjszakai lendület („C modell”) – előzetes regisztráció

*2026-10-06. Ez a dokumentum a végleges teszt **előtt** készült és került a gitbe. A szabályokon, a paramétereken és
az elfogadási feltételeken a teszt után nem változtatunk. Az eredmény: `EJSZAKAI.md`.*

## Hipotézis

- **Lou, Polk és Skouras (2019, *A tug of war: Overnight versus intraday expected returns*, JFE):** a momentum
  hozama szinte teljes egészében éjszaka (az előző zárótól a nyitásig) keletkezik. A napközbeni rész nem folytatódik,
  sőt visszafordul.
- **Magyarázat:** két ügyfélkör húzza a papírt ellentétes irányba („kötélhúzás”). Az éjszakai és nyitási áramlás
  (hírek, lakossági és tartós kereslet) a trend irányába mutat. A napközbeni intézményi kereskedés gyakran a trend
  ellen dolgozik.
- **Következmény a rangsorra:** a záróárakból számolt 12-1 hozam összemossa a két részt. Ha a rangsorban az éjszakai
  rész külön is számít, előre kerülnek azok a papírok, amelyek emelkedését tartós kereslet hajtja.

## A szabály (pontosan)

- **Éjszakai hozam:** `on(i,u) = ln( O(i,u) / C(i,u−1) )`.
  - `O` a nyitóár, `C` az előző kereskedési nap záróára. Mindkettő splittel és osztalékkal korrigált, ugyanazzal a
    tényezővel (a motorban `P.O` és `P.C0`).
  - Csak akkor számít, ha mindkét napon van valódi gyertya.
  - A tagságtól független: a teljes árelőzményből számol, ahogy a szerver is a letöltött előzményből tenné.
- **Éjszakai lendület:** `ONM(i,t) = Σ on(i,u)`, ahol `u = t−251 … t−21`. Ez 231 nap, ugyanaz az ablak, mint a 12-1
  momentumé. Legalább 200 érvényes nap kell, különben nincs érték.
- **A mostani jel:** `MOM(i,t) = C(i,t−21) / C(i,t−252) − 1` (a motor `P.MOM`-ja).
- **Rangsor-halmaz a t. napon:** az S&P 500 akkori tagjai a SPY nélkül, amelyeknek `MOM` és `ONM` is véges.
- **Percentilis-rang a halmazon belül:** `pr(x)_i = (rang_i − 1) / (n − 1)`, 0 a legkisebb, 1 a legnagyobb.
- **Pontszám:** `score(i,t) = 0,5 · pr(MOM)_i + 0,5 · pr(ONM)_i`.
- **Minden más a `lendulet` szabálya, változatlanul:**
  - 3 papír, abszolút momentum (12 havi hozam > 0), likviditási szűrő, szektor- és korrelációs limit;
  - rangsor-puffer (top-2N, a forduló napjain top-N), vételi kör a tartási határon belül;
  - félméret SMA200 alatt, 45%-os vészstop, válságvédelem (KINT), 6 bp/oldal.
  - A pontszám a `MOM` helyébe lép a rangsorban: a vételnél és a rangsor-alapú zárásnál is.

**Rögzített paraméterek:**
- súly: 0,5;
- ablak: 252/21 nap, legalább 200 érvényes nappal;
- a rang a tagok között számol;
- az adatsor elavult nyitóárait (nyitó = előző záró) úgy használja, ahogy vannak.

## Őszinte megjegyzés az előzetes mérésről

- Az előzetes mérés (2026-10-06) már látta az adatot. A 0,25 / 0,5 / 0,75 súlyok közül a 0,5 lett a legjobb, ez a
  súly tehát nem független a teszttől.
- Az előzetes mérés két ponton máshogy számolt, mint a végleges szabály:
  - a rangot az összes papír között vette, nem csak a tagok között;
  - az éjszakai hozamot csak a tagsági napokon számolta.

  A végleges szabály a szerverben is így valósítható meg.
- Ezért a döntésben nagy súlyt kap a véletlen-kontroll, a keresztmetszeti teszt és a részuniverzumok. Ezek nem
  függnek a 3 papíros portfólió szerencsés útjától.

## A tesztsor

1. **Profilok:** `lendulet`, `momentum`, `mag`, válságvédelemmel és anélkül; 1997–2026, 1997–2009, 2010–2026. Külön
   futás 2005-től és 2010-től is.
2. **Válságablakok** (a csúcstól a mélypontig).
3. **Évenkénti hozam,** és a gördülő 1 és 3 éves ablakok nyerési aránya a mostanihoz és a SPY-hoz képest.
4. **Paraméter-szomszédság:**
   - súly 0 / 0,25 / 0,5 / 0,75 / 1;
   - ablak 6-1 és 12-0;
   - legalább 150 nap;
   - az elavult nyitóár kihagyása;
   - az előzetes mérés rangsor-definíciója.
5. **Kontrollok:**
   - a napközbeni hozammal kevert rangsor;
   - 20 véletlen zajkeverék: `0,5·pr(MOM) + 0,5·pr(zaj)`, ahol a zaj ugyanúgy 231 napos gördülő összeg, csak fehér
     zajból.
6. **Részuniverzumok:** 12 véletlen, 75%-os részuniverzum, mindegyikben újraszámolt ranggal.
7. **Túlélési torzítás:** a mai tagok listájával is (ez szándékosan torz).
8. **Végrehajtás:**
   - 15 és 30 bp/oldal költség;
   - 1 és 5 napos jel-késés.
9. **Kis számla:** 2 500 / 5 000 / 10 000 / 20 000 USD és 1 millió USD, 2010-es, 2015-ös és 2020-as kezdéssel.
10. **Forgás:** vétel és zárás évente, a vétel után 4 és 6 napon belüli zárás aránya, medián tartás.
11. **Keresztmetszet:**
    - havi Fama–MacBeth regresszió: a következő havi hozam a `MOM`, az `ONM`, az egyhavi visszafordulás és a
      dollárforgalom logaritmusa standardizált rangjain, Newey–West (6 hónap);
    - ugyanez az `ONM` + napközbeni felbontással;
    - kettős rendezés a momentum felső ötödében.
12. **Statisztika:**
    - páros blokk-bootstrap a napi hozamokon (átlagos blokkhossz 63 nap, 2000 ismétlés): az évi hozam, a legnagyobb
      visszaesés és a Sharpe különbsége;
    - Deflated Sharpe Ratio a kipróbált változatok számával.
13. **Adatminőség:**
    - az elavult nyitóárak aránya évente;
    - egységteszt arra, hogy a jövő adatának módosítása nem változtatja meg a mai pontszámot.
14. **Független reprodukció:** egy második ágens a fenti specifikációból, ennek a kódnak az olvasása nélkül újraírja a
    jelet, és reprodukálja a fő számokat.

## Elfogadási feltételek (mindnek teljesülnie kell)

| | feltétel |
|---|---|
| K1 | `lendulet` + válságvédelem: a C Sharpe-ja 1997–2026-ban nagyobb, mint a mostanié, és mindkét félidőben (1997–2009, 2010–2026, ugyanabból a futásból) is. |
| K2 | A C legnagyobb visszaesése 1997–2026-ban kisebb, mint a mostanié. |
| K3 | A C Sharpe-ja a 20 véletlen zajkeverék Sharpe-jainak 90. percentilise fölött van. |
| K4 | Fama–MacBeth (`MOM`, `ONM`, egyhavi visszafordulás, log dollárforgalom): az `ONM` együtthatója pozitív, Newey–West t ≥ 2,0 (1998–2026), és mindkét félidőben pozitív. |
| K5 | 15 bp/oldal költséggel, illetve 5 napos jel-késéssel is nagyobb a C Sharpe-ja, mint a mostanié ugyanígy. |
| K6 | Kis számlán (5000 USD, egész darab, IBKR-díj) a 2010-es, 2015-ös és 2020-as kezdésből legalább kettőben nagyobb a C Sharpe-ja. |
| K7 | 0,25-ös és 0,75-ös súllyal is nagyobb a Sharpe, mint a mostanié. |
| K8 | A 12 véletlen, 75%-os részuniverzumból legalább 9-ben nagyobb a C Sharpe-ja. |

**Döntés:**
- **Ha mind teljesül:** „átment”. A C kísérleti, csak paperen futó profilként kerülhet a szerverbe, de csak a mostani
  bot validálása után.
- **Ha bármelyik bukik:** „nem ment át”. Az `EJSZAKAI.md` megnevezi, melyik feltétel bukott.
