# Három külső repó (nautilus_trader, skfolio, Vibe-Trading) – előzetes regisztráció

*2026-10-08. Ez a dokumentum a teszt **előtt** készült és került a gitbe. A szabályokon, a paramétereken és az
elfogadási feltételeken a teszt után nem változtatunk. Az eredmény: `REPOK.md`.*

## Mi illik a rendszerhez (a repók átnézése alapján)

**A rendszer:** napi döntés, csak long, időpont-helyes S&P 500, 3 papír (`lendulet`), záróáras (LOC) megbízás az IBKR-nél,
5000 USD-s paper számla, egész darab.

### nautilus_trader (v2.0.0rc7, LGPL-3.0)
- **Esemény-vezérelt kereskedési platform**, Rust-maggal. A mellékelt stratégiák mind napon belüliek (FX, kripto,
  árjegyzés).
- **Nem alkalmas a rendszerhez:**
  - release candidate, Python 3.13+ kell hozzá;
  - a szimulátora nem kezel LOC/MOC megbízást, sem vállalati eseményeket és időpont-helyes univerzumot;
  - az IB-adapterében nincs paper-számla-védelem.
- **A biztonsági ötletei nálunk már megvannak:**
  - centre kerekített limitár;
  - OCA-csoport 2-es típussal, hogy részteljesülésnél a stop arányosan csökkenjen;
  - vészfék (csak eladás) és STOP-fájl (semmi);
  - duplaküldés-védelem megbízás-azonosítóval;
  - a „bizonytalan kimenetelű” hívás nem ismétlődik;
  - résnél a nyitóáron teljesülő stop a kutatási motorban.
- **Algoritmust nem veszünk át belőle.**

### skfolio (1.7.0, BSD)
- **Portfólió-optimalizáló könyvtár:** átlag–kockázat, kockázati paritás, HRP/HERC, NCO, Black–Litterman, robusztus
  CVaR, kovariancia-becslők és keresztvalidáció.
- **3 papírnál** a HRP, a HERC, az NCO és a kockázati paritás lényegében az inverz volatilitásra egyszerűsödik. A
  hozamra optimalizáló módszerek (max. Sharpe, Black–Litterman, robusztus CVaR) 3 papíron zajt illesztenek.
- **Tesztelendő:** az **inverz volatilitás szerinti súlyozás** (EWMA-varianciával), V jelölt.
- **Már elvetve:** a portfólió-szintű volatilitás-célzás (`VALSAGVEDELEM.md`).

### Vibe-Trading (HKUDS, 0.1.16)
- **LLM-ügynökös kutatási asszisztens.** A döntést az LLM hozza, ez a mi determinisztikus botunkba nem illik.
- **A példa-motorok egy része a jövő adatát használja** (Elliott-hullám, harmonikus minták, cross-market). Az
  S&P 500-teszt a mai tagokkal dolgozik, túlélési torzítással.
- **Tesztelendő**, mert napi OHLCV-ből számolható, és még nem vetettük el:
  - **lottó-szűrő** (MAX, a `retskew`/lottery javaslat alapján), M jelölt;
  - **béta-szűrő** (`academic_bab`), B jelölt;
  - **klaszter-/szektorkorlát**, S jelölt.
- **Átvesszük a túltanulás elleni statisztikát** (`quantlib/multipletesting.py` mintájára, saját kóddal):
  - a backtest-túltanulás valószínűsége (PBO, CSCV-vel);
  - a Benjamini–Hochberg-féle hamis felfedezési arány (FDR).
- **Nem illik a rendszerhez:**
  - LLM a döntésben (hír-szentiment, rajok);
  - nem OHLCV-adat (fundamentumok, opciós és alapáramlás);
  - kripto és napon belüli jelek;
  - short-ügylet (párkereskedés);
  - a rövid távú faktorkészletek (alpha101, gtja191, qlib158), mert napi forgást igényelnek.
- **Már elvetve vagy közeli változat:** mozgóátlag-keresztezés, volatilitás-percentilis, 52 hetes csúcs, felfelé és
  lefelé záró napok számlálása, volumen-kitörés.

## A négy jelölt (pontosan)

Mindegyik a mostani `lendulet` (válságvédelemmel, a tartási határon belüli vételi körrel) egyetlen módosítása.
Minden más változatlan.

- **M – lottó-szűrő:**
  - `MAX(i,t)` = a legnagyobb napi hozam a t−20 … t napokon (a korrigált záróárból).
  - A 12-1 momentum szerinti első 30 vehető jelölt közül a 30% (felfelé kerekítve) legnagyobb MAX-értékű nem vehető.
  - A meglévő pozíciót nem zárja ki.
  - Szomszédok: 20% és 40%.
- **B – béta-szűrő:**
  - `β(i,t)` = a napi hozamok OLS-bétája a SPY-ra a t−251 … t napokon, legalább 200 érvényes nappal.
  - Az első 30 jelölt közül a 30% legnagyobb bétájú nem vehető.
  - Szomszédok: 20% és 40%.
- **V – inverz volatilitás szerinti súlyozás:**
  - `σ(i,t)` = a napi log-hozamok EWMA-szórása (felezési idő 40 nap, induló torzítás korrigálva).
  - A vétel napján a súlyok a halmazon (meglévő momentum-pozíciók + a ma vett papírok) számolódnak:
    `w ∝ 1/σ`, papíronként legfeljebb 50%, a többlet arányosan szétosztva.
  - Az új papír célértéke `w × min(1, |halmaz|/3) × számlaérték`; félméret-módban a fele.
  - Ha az új célértékek összege több a szabad készpénznél, arányosan csökkennek.
  - A meglévő pozíciót nem méretezi át.
  - A feltöltés célértéke is így számolódik.
  - Szomszédok: felezési idő 20 és 60 nap.
- **S – szektorkorlát:**
  - Szektoronként legfeljebb 1 papír (most 2).
  - Szomszédok, ugyanennek az ötletnek más formái: korrelációs limit 0,80, illetve 0,70 (most 0,90), szektoronként 2
    papírral.

## A tesztsor

Az elfogadási feltételek oszlopa a lenti táblázatra utal.

| teszt | mit mér | feltétel |
|---|---|---|
| alap | 1997–2026, félidők ugyanabból a futásból (1997–2009, 2010–2026), évi hozam, legnagyobb visszaesés, Sharpe | K1, K2 |
| véletlen-kontroll, 20 maggal | **M:** 21 napos fehérzaj-maximum; **B:** 252 napos fehérzaj-átlag; **V:** a σ-k véletlen papírhoz rendelve; **S:** véletlen szektorcímkék | K3 |
| mechanizmus | **M, B:** havonta a 30 jelölt között a kizártak és a megtartottak következő havi hozamának különbsége (Newey–West, 6 késés); **V:** a stratégia napi volatilitása; **S:** a tartott papírok átlagos páronkénti korrelációja | K4 |
| költség és késés | 15 bp/oldal; 5 napos késés (a jel és a szűrő/súly is) | K5 |
| kis számla | 5000 USD, 2010-es, 2015-ös és 2020-as kezdés | K6 |
| szomszédok | lásd fent | K7 |
| részuniverzum | 12 véletlen, 75%-os | K8 |
| túltanulás | PBO (CSCV, 16 blokk) az összes nem-kontroll változatra; BH-FDR a K4 p-értékeire | csak tájékoztató |

## Elfogadási feltételek (jelöltenként, mindnek teljesülnie kell)

| | feltétel |
|---|---|
| K1 | Sharpe nagyobb, mint a mostanié, 1997–2026-ban és mindkét félidőben. |
| K2 | A legnagyobb visszaesés legfeljebb 2 ponttal rosszabb a mostaninál. |
| K3 | A Sharpe a 20 véletlen kontroll Sharpe-jainak 90. percentilise fölött van. |
| K4 | **M, B:** a kizártak hozamkülönbsége negatív, t ≤ −2 (1998–2026), és mindkét félidőben negatív. **V:** a napi volatilitás kisebb a teljes időszakban és mindkét félidőben. **S:** az átlagos páronkénti korreláció kisebb a teljes időszakban és mindkét félidőben. |
| K5 | 15 bp/oldal költséggel és 5 napos késéssel is nagyobb a Sharpe (a mostanihoz ugyanígy mérve). |
| K6 | Kis számlán (5000 USD) a 3 kezdésből legalább 2-ben nagyobb a Sharpe. |
| K7 | Mindkét szomszéd Sharpe-ja nagyobb a mostaniénál. |
| K8 | A 12 részuniverzumból legalább 9-ben nagyobb a Sharpe. |

**Döntés:**
- **Ami mind a nyolc feltételt teljesíti, átment.**
  - Csak kísérleti, paperen futó profilként kerül a szerverbe. A mostani `lendulet`-et nem módosítja, a profilt a
    felhasználó választja, jelszóval.
- **Ha több jelölt megy át, az együttesük is kap egy teljes tesztsort.** Ha az nem megy át, a legjobb egyedi jelölt
  (a 2010–2026-os Sharpe szerint) kerül be.
- **Ha egyik sem megy át,** a szerverbe nem kerül semmi. A kutatási eszközök (a szűrő- és súlyozási hook, a PBO és
  az FDR) maradnak.
