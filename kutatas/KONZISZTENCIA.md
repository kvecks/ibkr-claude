# A bot és a kutatási motor egyezése (konzisztencia-teszt)

*2026-10-06; kód: `tests/konzisztencia.py`, tesztek: `tests/test_konzisztencia.py`*

## Mit vizsgál

- **A kérdés:** ugyanarra a napra ugyanazt a döntést hozza-e a szerver napi rutinja (`daily_plan`), mint a kutatási
  motor (`kutatas/pit_backtest.py`, `Sim`).
  - A paper bot a szerver döntési függvényeit hívja.
  - A hozamokra vonatkozó minden állításunk a kutatási motorból jön.
  - Ha a kettő eltérne, a backtest nem a botot mérné.
- **Egy vizsgált nap (t):**
  1. **A motor döntése.** A motor végigfut 1997-től (válságvédelemmel, a v6.x vételi körrel), és a t. nap zárója után
     rögzíti az állapotát: tőke, készpénz, pozíciók, félméretes pozíciók. Rögzíti a döntését is: zárás, vétel,
     feltöltés, méret.
  2. **A szerver ugyanezt a t+1. nap délelőttjén látja**, hamis IB-vel:
     - a t. napig tartó, lezárt napi gyertyák a PIT-adatból, a múlt korrigálva, a t. napi záró a tényleges ár (ahogy
       az élő adatforrás adja);
     - az akkori S&P 500 tagok a szektorukkal;
     - a motor pozíciói és készpénze;
     - a félméretes pozíciók a szerver állapotfájljában.
  3. **Összevetés:**
     - a zárások, a vételek és a feltöltések halmaza egyezik-e;
     - a méretek ±10%-on belül vannak-e.
- **A napok kiválasztása:**
  - a fele olyan nap, amikor a motor döntött (zárás, vétel, feltöltés);
  - a másik fele véletlen nap 1999 és 2026 között (ilyenkor jellemzően nincs teendő, és ennek is egyeznie kell).

## Eredmény

| profil | napok | egyező nap | a motor döntései ezeken a napokon | méret (szerver / motor) |
|---|---:|---:|---|---|
| `lendulet` (ezt futtatja a bot) | 200 | **200** | 70 zárás, 71 vétel, 1 feltöltés | medián 0,9999; 0,9993 … 1,0000 |
| `momentum` | 100 | **100** | 35 zárás, 45 vétel, 1 feltöltés | medián 0,9999; 0,9991 … 1,0000 |

- **Nincs megmagyarázatlan eltérés.**
- **A méretek közötti különbség** (átlagosan 0,01%) csak az egész darabos kerekítés: a szerver darabszámot javasol,
  a motor tört darabbal számol.

**Szintetikus piacon** (bika, enyhe medve félmérettel, válság piaci kiszállással) ugyanez a teszt minden futásnál
lefut, PIT-adat nélkül is, tehát a CI-ben is. Ha a két kód közül az egyik változik a másik nélkül, a teszt jelez.

## Szándékos különbségek (a teszt ezekben egy irányba állítja a kettőt)

1. **Likviditási küszöb.**
   - A motor a régi években a tagok forgalmának mediánjához skálázza: 1997-ben a 20 M USD-s napi forgalom a
     papírok nagy részét kizárta volna.
   - A szerver fix 20 M USD-t használ, és a motor küszöbe ma is ennyi.
   - A teszt az adott napi motor-küszöböt állítja be a szervernek. Élesben nincs különbség.
2. **Megbízásonkénti USD-limit** (a szerverben alapból 10 000 USD).
   - A motorban nincs ilyen, ezért a teszt kikapcsolja.
   - Egy 5000 USD-s számlán nem köt.
   - Nagy számlán a szerver kisebb pozíciót javasolna, mint a backtest.
3. **Gyorsjelentés-tiltás.**
   - A szerver nem vesz olyan papírt, amelynek pár napon belül gyorsjelentése van; a motor ezt nem modellezi.
   - A teszt nem ad gyorsjelentés-dátumot.
   - Élesben ez néha a következő jelöltre tereli a vételt. Szándékos kockázatcsökkentés.

## Ami a teszten kívül eshet élesben

- **Kerekítés és díj kis számlán:** egész darab, IBKR-díj és megfizethetetlen jelölt. Ezt a kutatási motor kis
  számla módja modellezi, lásd `KISSZAMLA.md`.
- **A LOC-megbízás teljesülése:**
  - a záróár a limiten kívül esik;
  - a bot 15:40 és a zárás közötti árral számol.
- **A heti Telegram-jelentés** ezeket hétről hétre számszerűsíti: kötési ár, díj, ki nem teljesült megbízás, időzítés.

## Futtatás

```
set PIT_DATA=C:\ibkr\pit_adat                     (Linux: export PIT_DATA=...)
python tests/konzisztencia.py --napok 200          # lendulet, ~5 perc
python tests/konzisztencia.py --napok 100 --profil momentum --mag 2
pytest tests/test_konzisztencia.py                 # szintetikus piacon mindig; PIT-adattal IBKR_KONZ_NAPOK (20) napon
```
