# IBKR paper bot

A bot minden New York-i kereskedési napon magától futtatja a szerver (`ibkr_mcp_v5.py`) stratégiáját.
- **Csak paper számlán kereskedik.** Éles módja nincs, és nincs olyan kapcsoló, ami bekapcsolná.
- **A szerver kódját könyvtárként használja,** nem az MCP-n át.
- **Ugyanazokon a limiteken megy át,** mint a chat: kockázati kapu (`risk_check_buy`), veszteségfék, vészfék.
- **A chat jelszavát nem használja és nem tárolja.**

## Mit csinál egy nap

1. **Indulás:** a Windows Feladatütemező hétköznap **15:35-kor** (budapesti idő) indítja.
   - A bot kiszámolja a New York-i célidőt: **15:40**, rövidített napon (13:00-s zárás) **12:40**, és addig vár.
   - Ünnepnapon azonnal kilép.
   - A New York-i 15:40 általában 21:40 Budapesten. Évente kb. 3 hétig (március közepe–vége, valamint
     október utolsó hete) 20:40, mert az USA és az EU nem ugyanakkor áll át nyári időre.
2. **Napi rutin a tegnapi záróárakból,** mint a backtest: rezsim, momentum-rangsor, javaslatok, zárási javaslatok.
   - A bot a szerver **aktív profiljával** fut: amit a chatben jelszóval beállítottál (`set_risk_profile`). Tervezve:
     `lendulet`.
   - A bot a profilt sosem állítja át. Ha nem `lendulet`, Telegramon és a napi összefoglalóban figyelmeztet; a
     `python bot_preflight.py` is jelzi.
   - A chat „javaslatok” listáját nem írja felül.
3. **Zárások:** limit-on-close (LOC) SELL, limit az aktuális ár −3%.
   - Előtte törli vagy átméretezi a régi védő stopot, ahogy a `prepare_close_position` is.
   - A LOC mellé ugyanazon az áron új GTC védő stopot tesz, egy **OCA-csoportban**: ha a LOC teljesül, az IB a stopot
     törli; ha nem teljesül (a záróár a limit alatt van), a stop megmarad. Így a pozíció egy percre sem marad védelem
     nélkül.
4. **Vételek és feltöltések:** LOC BUY (limit az aktuális ár +1%) a hozzá kötött GTC védő stoppal, ugyanazzal a
   méretezéssel, mint a „vétel N”.
5. **Hiányzó védő stopok pótlása:** ha egy pozíció mögött nincs stop, a bot beteszi.
6. **Összefoglaló Telegramon**, napló a `bot/naplo/` mappába.
7. **Zárás után:** ha ma megbízás ment ki, a bot a zárás után 5 percig vár (New York 16:05, általában 22:05
   Budapesten). Ekkor a mai teljesüléseket díjjal a `bot/naplo/kotesek.csv`-be írja.
   - A TWS a végrehajtásokat alapból csak a mai napra adja vissza, ezért ezt másnap már nem lehetne pótolni.
   - A díjat az IB a teljesülés után külön küldi; a bot ezt a tényleges díjat rögzíti.

A LOC megbízások **legkésőbb 15:45-ig** (rövidített napon 12:45-ig) mennek ki, és a mai záróáron teljesülnek. Ha az IB
a LOC típust nem fogadja el, a bot 15:45-kor piacképes limittel küldi újra.

## Piaci szabály (válságvédelem, v6.2)

- **KINT:** ha a SPY 5%-nál mélyebben az SMA200 alá zár, a következő napi futás:
  - minden momentum-pozícióra LOC-eladást küld (a mai záróáron);
  - törli a függő vételeket;
  - KINT alatt nem vesz.
- **BENT újra:** ha a SPY az SMA200 fölé zár, a következő futás újra vesz a rangsor elejéről.
- **Telegram:**
  - állapotváltáskor azonnali üzenet: mi történt (SPY, SMA200, arány), mit csinál a bot és melyik záróáron, és mi
    kell a visszatéréshez;
  - a napi összefoglalóban egy sor, pl. „Piaci szabály: BENT - a kiszállásig még 4,1% esés kell”;
  - szintén a napi összefoglalóban: a számla hozama az indulás óta, a SPY árfolyamához mérve (osztalék nélkül). Az
    alap az első valódi futás napja; új alaphoz (pl. a paper számla visszaállítása után) töröld a `"start"` kulcsot a
    `bot/naplo/allapot.json` fájlból.
- **Hatókör:** KINT alatt csak a stratégia papírjait adja el. A kézzel tartott egyéb papírokhoz (pl. GLD, VOO) és
  az ETF-maghoz nem nyúl.
- **Vészfék (kill switch):**
  - bekapcsoláskor azonnali üzenet;
  - amíg aktív, naponta emlékeztető: visszaesés a csúcstól, a piaci szabály állapota, hány napja aktív, és a
    teendő;
  - kikapcsolni csak te tudod, a chatben a jelszóval. A bot soha nem kapcsolja ki, és jelszót nem kér.
- **Részletek:** `kutatas/VALSAGVEDELEM.md`.

## Biztonsági szabályok

- **Paper-zár:** csak akkor kereskedik, ha a port **7497 vagy 4002**, ÉS a számlaszám **„DU”-val** kezdődik.
  Különben azonnal leáll, semmit nem küld be, és Telegramon jelez.
  - A paper-zárat minden megbízás előtt újra ellenőrzi.
  - Az `IBKR_ALLOW_LIVE` változót figyelmen kívül hagyja.
- **Vészfék (kill switch):** új vétel nincs. A zárások és a védő stopok kezelése továbbra is megy, és azonnal
  jelzést küld. A veszteségfékek (napi / heti / csúcsról) ugyanazok, mint a chatben.
- **Napi limit:** legfeljebb 10 zárás + vétel (egy vétel a hozzá kötött védő stoppal egynek számít; a pótolt védő
  stop nem számít bele), és a vételek összértéke legfeljebb a számla 100%-a.
  - A számlálók és a beküldött azonosítók a `bot/naplo/ÉÉÉÉ-HH-NN.json` fájlban vannak, így egy újraindítás sem
    nullázza őket.
  - Amit ma már beküldött (és pl. kézzel törölted), azt aznap nem küldi újra.
- **Határidő:** közvetlenül minden beküldés előtt újra ellenőrzi. 15:45 után (rövidített napon 12:45 után) semmit
  nem küld be, kivéve a pótolt védő stopot.
- **Adatellenőrzés:**
  - ha a SPY adata nem friss, vagy az univerzum több mint 10%-ára nincs ár, aznap nem kereskedik (csak a védő
    stopokat pótolja);
  - azt a jelöltet, amelynek az ára egy nap alatt több mint 50%-ot mozdult, kihagyja.
- **Dupla küldés ellen:**
  - minden megbízásnak napi és papíronkénti azonosítója van (`BOT-20261014-NVDA-VET`, `-ZAR`, `-STOP`);
  - beküldés előtt a bot megnézi a nyitott megbízásokat és a teljesüléseket, így újraindítás után sem küld kétszer.
- **Egy példány:** a `bot/bot.lock` fájlzár miatt egyszerre csak egy bot futhat.
- **Vészleállítás:** ha a `bot/STOP` fájl létezik, a bot semmit nem küld be. A tervet ilyenkor is elküldi
  Telegramon. Törléssel újra engedélyezed.

## Beállítás (egyszer)

### 1. TWS vagy IB Gateway (paper)

- **Bejelentkezés paper módban:** a TWS bejelentkezőablakában a *Paper Trading* mód. A paper számla száma DU-val kezdődik.
- **API beállítások** (*Global Configuration → API → Settings*; a Gatewayben *Configure → Settings → API → Settings*):
  - **Enable ActiveX and Socket Clients:** bekapcsolva;
  - **Read-Only API:** KIKAPCSOLVA (különben nem tud megbízást küldeni);
  - **Socket port:** 7497 (TWS paper) vagy 4002 (IB Gateway paper);
  - **Trusted IPs:** 127.0.0.1.
- **A paper számla egyenlege legyen 5000 USD:** a Client Portalban (*Settings → Paper Trading Account → Reset Paper
  Trading Account*) állítható be a kezdő egyenleg. Ez újraindítja a paper számlát.
- **Automatikus bejelentkezés:** [IBC](https://github.com/IbcAlpha/IBC) indítja és jelentkezteti be a TWS-t vagy a
  Gatewayt naponta.
  - A `config.ini`-ben: `TradingMode=paper`, `IbLoginId` / `IbPassword` a paper-felhasználóhoz.
  - Indítsd a Feladatütemezővel 15:30 előtt, pl. 15:20-kor.
  - A bot 15:35-től a célidőig percenként újrapróbálja a kapcsolatot.

### 2. Python-csomagok

```
pip install "mcp>=1.10" ib_async numpy pandas yfinance tzdata
```

A Kronos-profilhoz kell a torch is, lásd az `ibkr_mcp_v5.py` fejlécét.

### 3. Telegram

1. A Telegramban a **@BotFather**-nél: `/newbot`, majd kapsz egy tokent (`123456:ABC...`).
2. Írj egy üzenetet (pl. „szia”) az új botodnak.
3. Futtasd: `python bot/telegram_beallitas.py`
   - bekéri a tokent;
   - a `getUpdates`-ből kiolvassa a chat-azonosítót;
   - küld egy próbaüzenetet;
   - elmenti a `bot/telegram.local.json` fájlba.
4. Ez a fájl a `.gitignore`-ban van: a token soha nem kerül a gitbe, és a naplóba sem (ott `***` látszik).

**Napi összefoglaló:**
- zárások és vételek (darab, limit, állapot), feltöltések, pótolt stopok;
- teljesülések és elsült stopok;
- pozíciók;
- számlaérték, csúcstól mért visszaesés, napi eredmény, piaci rezsim.

**Azonnali jelzés:** hiba, elérhetetlen TWS, veszteségfék, vészfék, adatprobléma, nem paper számla.

**Heti jelentés** (a hét első futásakor, az előző hétről):
- **Hozam:** a paper számla hozama az elmúlt héten és az indulás óta, a SPY mellett.
  - Mindkettő az előző tőzsdenap záróáraiból számol (a futáskor a mai záró még nincs meg), mint a backtest.
- **A szerver saját backtestje ugyanarra az időszakra:** `window_backtest` a bot indulási napjától, a szerver
  szabályaival.
- **A különbség okai:**
  - kötési ár: a teljesülés a napi záróárhoz képest;
  - díj: a tényleges, a backtestbelihez mérve;
  - ki nem teljesült LOC-megbízások (csak azokról a napokról, amelyekről van zárás utáni rögzítés);
  - időzítés: a backtest havi periódusokban számol, a bot naponta dönt.
- **Szabálykövetés:** piaci szabály, vészfék, védő stopok, beküldött megbízások.
- **Pár hét alatt nem a hozam a mérce,** hanem hogy a bot a szabályok szerint működik-e.
- **Forrás:**
  - `bot/naplo/kotesek.csv`: minden teljesülés díjjal;
  - a napi állapotfájlok (`bot/naplo/ÉÉÉÉ-HH-NN.json`);
  - a számlaérték-napló (`bot/naplo/allapot.json`).

### 4. Feladatütemező

```
powershell -ExecutionPolicy Bypass -File bot\telepites.ps1 -DryRun        # az első 2-3 nap: PRÓBAÜZEM
powershell -ExecutionPolicy Bypass -File bot\telepites.ps1                # utána: valódi paper-kereskedés
powershell -ExecutionPolicy Bypass -File bot\telepites.ps1 -Torles        # eltávolítás
```

Opciók: `-Python "C:\...\python.exe"`, `-Ido 15:35`. A profilt nem itt, hanem a chatben, jelszóval állítod be.

### 5. A gép ne aludjon el 15:30 és 22:15 között

- *Gépház → Rendszer → Energiagazdálkodás:* alvás „Soha” (legalább hálózati tápról), vagy:
  ```
  powercfg /change standby-timeout-ac 0
  powercfg /change hibernate-timeout-ac 0
  ```
- A feladat `WakeToRun` beállítással fut, ezért a gép alvásból felébred. Ehhez a *Vezérlőpult → Energiagazdálkodási
  lehetőségek → Ébresztési időzítők engedélyezése* legyen bekapcsolva.
- A TWS / Gateway alvás közben elveszti a kapcsolatot. Legegyszerűbb, ha a gép ebben az idősávban nem alszik.
- **22:15-ig** azért, mert a bot a zárás után 5 percig vár, és csak utána rögzíti a teljesüléseket.
  - Ha a gép előbb elalszik, a díjak hiányoznak a kötésnaplóból; a heti jelentés becsült díjjal számol, és jelzi, melyik
    napról nincs rögzítés.
  - Tartalék: ha a TWS Trade Log beállításában („Show trades for …”) több nap látszik, az API is több napot ad
    vissza, és a bot másnap pótolja a kimaradt teljesüléseket.

### 6. Indulás előtti ellenőrzés

```
python bot_preflight.py                  # minden pontra egy sor: OK / FIGY. / HIBA; Telegram-tesztüzenettel
python bot_preflight.py --nincs-uzenet   # tesztüzenet nélkül
python bot_preflight.py --nincs-tws      # TWS / IB Gateway nélkül (port, számla és élő adat kimarad)
```

- **Paper port és számla:** 7497 vagy 4002, és `DU` kezdetű számla.
- **Telegram:**
  - megvan-e a token és a chat-azonosító;
  - a tesztüzenet csak a beállított chatre megy ki;
  - a bot nem olvas és nem válaszol bejövő üzenetre;
  - a token nincs a gitben.
- **Adat:** SPY- és S&P 500 tagsági adat.
- **Állapot:** a piaci szabály és a vészfék.
- **Profil:** az aktív profil (figyelmeztet, ha nem `lendulet`).
- **Időzítés:** a mai vagy a következő tőzsdenap, rövidített nap, a Feladatütemező feladata.
- **Mappák és lemezhely:** a naplómappák írhatók, és van szabad hely.
- **Kilépési kód:** 1, ha van HIBA. Ilyenkor a botot ne indítsd.

### Tesztek és CI

- Minden pushnál a GitHub Actions lefuttatja az összes tesztet (`.github/workflows/tesztek.yml`).
  - Hálózat és titkos kulcs nélkül, a hamis IB-vel.
  - A Telegram-token és a jelszó soha nem kerül a repóba vagy a CI-ba.
- Helyben: `pip install -r requirements-test.txt`, majd `python -m pytest`.

## Napi használat

- **Próbaüzem:** `python bot/ibkr_bot.py --dry-run`. Mindent kiszámol, semmit nem küld be, a tervet Telegramon
  küldi.
  - Az első 2–3 napot így futtasd, és nézd meg, hogy a terv egyezik-e azzal, amit a chat „rutin” mutat.
- **Kézi próba azonnal:** `python bot/ibkr_bot.py --most --dry-run`. Nem várja meg a 15:40-et; a beküldési
  határidő ekkor is él.
- **Vészleállítás:** hozd létre a `bot/STOP` fájlt (pl. `type nul > bot\STOP`). Törléssel újra engedélyezed.
- **Napló:**
  - `bot/naplo/ÉÉÉÉ-HH-NN.log`: a futás részletei;
  - `bot/naplo/donesek.csv`: döntési tábla (dátum, a rangsor eleje, javaslat, beküldött megbízás, teljesülés, ár, ok).
  - `bot/naplo/kotesek.csv`: a teljesülések díjjal (a heti jelentés kötési ár / díj elemzéséhez).
- **Chat és bot együtt:**
  - Ugyanazt az állapotot használják: napi tradeszám, vészfék, félméretes pozíciók, csúcsérték.
  - A bot megbízásai a chatből is láthatók és törölhetők (`status`, `cancel_order`), mert ugyanazzal az IB-ügyfélazonosítóval
    (`IBKR_CLIENT_ID`, alap 7311) mennek ki.
  - 15:40 és 15:45 között ne adj a chatből megbízást. A bot ilyenkor kapcsolódik, és ugyanazt a clientId-t használja.

## Korlátok

- **A LOC megbízás a záróáron teljesül,** ezért az eredményt a napi összefoglaló még nem tartalmazza.
  - A bot a zárás után 5 perccel rögzíti a teljesüléseket.
  - A következő napi összefoglaló sorolja fel őket, az elsült stopokkal együtt.
- **Ha a LOC zárás nem teljesül** (a záróár a limit alatt van), a pozíció megmarad a mellé tett védő stoppal. Másnap
  a napi rutin újra eldönti, kell-e zárni.
- **A `kronos` profillal** a rutin a Kronos-előrejelzések miatt percekig tarthat. A bot ezért a várakozás elején
  (15:35 Budapest) előre kiszámolja és gyorsítótárba teszi őket.
- **Opciós pozíciót a bot nem kezel,** csak jelez; ezt a chatben zárd.
