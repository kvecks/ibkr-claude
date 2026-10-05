# Kronos-értékelés (v6.2)

*2026-10-05; kód: `kutatas/kronos_ertekeles.py`; eredmény: `kutatas/kronos_ertekeles.json`*

## Röviden

- **A Kronos ma nem vesz részt a kereskedési döntésben.**
  - Az előre rögzített szabály szerint csak akkor kerülhet a vételi döntésbe (szűrőként), ha a tiszta időszakon a b)
    vagy a c) rang-IC legalább 0,05, és a t-érték legalább 2.
  - Ez még nem teljesült, mert **a Kronos-mérés nem futott le**.
- **Miért nem futott le:** a Kronos súlyai a Hugging Face-en vannak. A fejlesztői felhőkörnyezetben a `huggingface.co`
  tiltott (403), egy új sessionben is.
  - A mérés kész, és lefuttatható a saját gépeden vagy egy olyan környezetben, ahol a Hugging Face elérhető. A
    parancsok lent vannak.
  - A szabály addig zárva tartja a kaput: a `kutatas/kronos_ertekeles.json` szerint `"passed": false`.
- **Ami elkészült és ellenőrzött:**
  - **Döntési kapu a szerverben** (`kronos_verdict`, `kronos_decision_on`).
    - A szűrő csak akkor élhet, ha az értékelés lefutott, átment, és ugyanarra a beállításra szól (modell, mintaszám,
      horizont).
    - Ha ez nem teljesül, a `kronos` profil döntései bitre azonosak a `lendulet`-tel.
  - **A v6.1-es Kronos-felhasználások kikerültek a döntésből:** a súlyozott rangsor, a −10% alatti zárási javaslat és
    az inverz volatilitású méretezés.
  - **Gyorsított mintavétel** (KV-gyorsítótár).
    - Ugyanazzal a maggal ugyanazokat a mintákat adja, mint az eredeti eljárás.
    - CPU-n a Kronos-small mérete mellett papíronként ~0,8 mp a korábbi ~28 helyett.
    - Így a teljes mérés 4 magon ~8 óra (napokig tartott volna).
  - **A kontrollok és a volatilitás-összevetés** lefutott a tiszta időszakon.
  - **Viszonyító szimuláció:** mennyit érne a `lendulet`-nek egy 0,05-ös IC-jű szűrő.
  - **Stresszteszt a bothoz** válság-forgatókönyveken, Kronos-generált pályákhoz előkészítve.

## Miért nem a stratégia hozamán ítélünk

- **A szórás miatt.** A szűrt és a szűretlen 3 papíros stratégia hozama évi ~8%-os szórással tér el egymástól. Évi
  0,5 pont javulás kimutatásához (t = 2) kb. (2 × 8 / 0,5)² ≈ 1000 év kellene.
- **Ehelyett a jel minőségét mérjük:** a 20 napos előrejelzett hozam rang-IC-jét (Spearman) a tényleges 20 napos
  hozamhoz képest, naponta, papíronként.

## Tiszta időszak

- **A Kronos 2025 augusztusában jelent meg** (arXiv 2508.02739). A tanítóadatok végét nem publikálták, ezért a korábbi
  időszak nem tiszta: a modell láthatta azokat az árakat.
- **Értékelt napok:** 2025-08-01 – 2026-09-02, 274 kereskedési nap.
  - A PIT-adat 2026-10-01-ig tart. Az utolsó értékelt nap az, amelyre a 20 napos tényleges hozam már ismert.
  - 20 napos horizonton ez csak ~14 független időszak. A mérés tehát rövid, és ezt a döntési szabály szigorúsága
    ellensúlyozza.

## Módszer

- **Univerzum:** az időpont-helyes S&P 500 tagok, a kiesett papírokkal együtt (`pit_backtest.py`).
  - **a) teljes univerzum:** minden tag, amelynek legalább 260 napnyi áradata van (~500 papír).
  - **b) a 30 jelölt:** a `lendulet` vehető papírjai (likviditás, ár, pozitív 12 havi hozam) közül a 12-1 momentum
    szerinti első 30. Ez a szűrő bemenete is.
  - **c) momentumra kontrollálva:** részleges rang-IC. Az előrejelzés és a tényleges hozam rangját a 12-1 momentum
    rangjára regresszáljuk, és a maradékok korrelációját mérjük, a teljes univerzumon.
  - **c′) ugyanez a 30 jelölt között.** Csak kiegészítés, a döntésben nem számít.
- **Előrejelzés:** pontosan úgy, ahogy a szerver számolná.
  - Kronos-small, 20 minta, 400 napi gyertya (OHLCV, osztalékkal korrigálva), 20 napos horizont.
  - A várható hozam a minták záróárának átlaga osztva a mai záróval, mínusz 1.
- **Tényleges hozam:** a teljes hozam (korrigált záró) t és t+20 között.
- **Napi IC és t-érték:** naponta Spearman-korreláció. A napi IC-sor átlagának t-értéke Newey–West-szórással, 20
  kereskedési napos késleltetéssel számolva, mert a 20 napos hozamok átfednek.
  - Az a) és a c) halmazon minden 5. nap. Ez 27 000 előrejelzés a 137 000 helyett, 20 napos horizonton közel ugyanannyi
    információval.
  - Ott a késleltetés 4 megfigyelés, ami szintén 20 nap.
- **Kontrollok ugyanerre az időszakra:**
  - véletlen előrejelzés 200 maggal;
  - a 12-1 momentum;
  - a 21 napos visszafordulás (az elmúlt 21 nap hozamának ellentettje).
- **Volatilitás:**
  - **A Kronos előrejelzése:** a mintautak napi log-hozamának szórása, évesítve.
  - **Mihez mérjük:** a következő 20 nap tényleges volatilitásához.
  - **Összehasonlítás:** a múltbeli 20 és 60 napos volatilitás és az EWMA (λ = 0,94).
  - **Mutatók:** RMSE, MAE, torzítás, QLIKE és keresztmetszeti rang-IC.

## Előre rögzített döntési szabály

- **A Kronos csak akkor kerülhet a vételi döntésbe, ha a b) vagy a c) IC ≥ 0,05 ÉS a t-értéke ≥ 2.**
  - Csak a `kronos` profilban, csak szűrőként: a 30 jelöltből az előrejelzés szerinti alsó 30% nem vehető.
  - Különben a kereskedési döntésekben nem használjuk.
- **A küszöbök, a horizont, a mintaszám és a szűrő alakja a mérés előtt rögzített.** Ugyanazon az adaton más
  beállítást nem próbálunk.
- **A szerver önállóan ellenőriz:** nem csak a fájl `passed` mezőjét nézi.
  - Újraellenőrzi a számokat és a beállítást is.
  - Hiányzó, sérült vagy részleges fájlnál zárva marad a kapu.

## Eredmények

### Kronos

**Nem futott** (lásd fent). A `kutatas/kronos_ertekeles.json` ezt rögzíti: `"status": "nem_futott"`, `"passed": false`.

### Kontrollok (lefutott, 2025-08-01 – 2026-09-02)

| jel | halmaz | IC | t (Newey–West) | napok |
|---|---|---:|---:|---:|
| 12-1 momentum | a) teljes univerzum | +0,037 | +0,93 | 274 |
| 12-1 momentum | b) 30 jelölt | +0,089 | +1,78 | 274 |
| 21 napos visszafordulás | a) teljes univerzum | −0,001 | −0,03 | 274 |
| 21 napos visszafordulás | b) 30 jelölt | −0,095 | −1,60 | 274 |
| 21 napos visszafordulás | c) momentumra kontrollálva | +0,004 | +0,15 | 55 |

Véletlen előrejelzés, 200 maggal:

| halmaz | átlagos IC | szórás | legnagyobb | t ≥ 2 | a szabályon átmenne |
|---|---:|---:|---:|---:|---:|
| a) | +0,000 | 0,006 | +0,019 | 4,5% | 0% |
| b) | +0,001 | 0,012 | +0,036 | 5,0% | 0% |
| c) | +0,000 | 0,006 | +0,017 | 4,0% | 0% |

**Mit jelent:**
- **A szabály szigorú.** Még a stratégia saját jele, a 12-1 momentum sem teljesítené a 30 jelölt között ezen a 14
  hónapon: IC +0,089, de a t-érték csak 1,78.
- **A véletlen nem megy át.** A t-próba a véletlen jelek ~5%-ánál ad t ≥ 2-t, ahogy kell. Az IC ≥ 0,05 feltétellel
  együtt viszont a 200 véletlen jelből egy sem ment át.
- **A visszafordulás a 30 jelölt között negatív** (−0,095): ezen az időszakon a legerősebb rövid távú emelkedők
  folytatták az emelkedést.

### Volatilitás (20 napos, évesített; a Kronos-oszlop a méréssel együtt készül el)

| halmaz | előrejelzés | RMSE | MAE | torzítás | QLIKE | rang-IC |
|---|---|---:|---:|---:|---:|---:|
| b) 30 jelölt | múltbeli 20 nap | 0,276 | 0,165 | −0,007 | 0,445 | +0,64 |
| | múltbeli 60 nap | 0,242 | 0,148 | −0,012 | 0,316 | +0,69 |
| | EWMA 0,94 | 0,259 | 0,151 | −0,005 | 0,337 | +0,68 |
| a) teljes univerzum | múltbeli 20 nap | 0,163 | 0,103 | +0,002 | 0,417 | +0,61 |
| | múltbeli 60 nap | 0,139 | 0,088 | +0,004 | 0,282 | +0,68 |
| | EWMA 0,94 | 0,150 | 0,094 | +0,005 | 0,326 | +0,65 |

**Ezt kell a Kronosnak megvernie:** a múltbeli 60 napos volatilitást. Ezen az időszakon ez volt a legjobb egyszerű
módszer: az RMSE és a QLIKE a legkisebb, a rang-IC a legnagyobb.

### Viszonyítás: mennyit érne a lendulet-nek egy 0,05-ös IC-jű szűrő?

- **Módszer.** Szintetikus előrejelzést készítünk a 30 jelöltre adott rang-IC-vel: a tényleges 20 napos hozam
  rangjából és zajból kevert pontszám (`kronos_ertekeles.py szimulacio`).
  - Ezt a `lendulet` kapja szűrőként (az alsó 30% nem vehető), a válságvédelemmel, 1997–2026, a v6.x vételi körrel.
  - 10 véletlen maggal fut, mert a zaj miatt minden mag más eredményt ad.

| szűrő | évi hozam (a magok átlaga; tartomány) | különbség az alaphoz | max. visszaesés | Sharpe |
|---|---|---:|---:|---:|
| nincs szűrő (alap) | 22,8% | – | −49,6% | 0,76 |
| IC 0 (véletlen kizárás) | 22,4% (21,4…24,3%) | −0,4 pont | −49,1% | 0,75 |
| IC 0,05 | 23,0% (21,9…25,2%) | +0,2 pont | −49,1% | 0,77 |
| IC 0,10 | 23,5% (22,3…24,7%) | +0,7 pont | −49,2% | 0,78 |

**Mit jelent:**
- **Kicsi a nyereség.** Egy 0,05-ös IC-jű szűrő évi ~+0,2 pontot ad a szűrő nélküli `lendulet`-hez. A véletlen
  szűrőhöz képest ez ~+0,6 pont, mert a véletlen kizárás néha a legjobb momentumú papírt veszi el.
- **A visszaesés nem változik.** Ez egyezik az előzetes becsléssel (évi ~0,5–1 pont, a visszaesés változatlan).
- **A magok közötti szórás nagyobb a hatásnál** (~0,9 pont): ugyanaz az IC más szerencsével ±1 pontot is jelenthet.
  Ezért nem a hozamon mérünk.
- **Ha a Kronos átmegy a szabályon, akkor is csak kis javítás várható.** A 3 papíros momentum fő kockázata (a
  visszaesés) ettől nem változik.

## Hogyan futtasd a Kronos-mérést

```
pip install torch einops "huggingface_hub>=0.33" safetensors pyarrow
set PIT_DATA=C:\ibkr\pit_adat                                  (Linux: export PIT_DATA=...)
python kutatas/pit_adat.py %PIT_DATA%                          # ~170 MB a GitHubról, pár perc
python kutatas/kronos_ertekeles.py elorejelzes --kor jeloltek  # b) és c′): 274 nap × 30 papír, ~2 óra (4 mag)
python kutatas/kronos_ertekeles.py elorejelzes --kor mind      # a) és c): 55 nap × ~500 papír, ~6 óra
python kutatas/kronos_ertekeles.py osszesit                    # -> kutatas/kronos_ertekeles/elorejelzesek.csv.gz
python kutatas/kronos_ertekeles.py ertekel                     # tábla + kutatas/kronos_ertekeles.json
```

- **Megszakítás után folytatható:** a kész napokat a szkript kihagyja.
- **Az első futás letölti a súlyokat** a Hugging Face-ről (Kronos-small és Kronos-Tokenizer-base, rögzített
  revízióval).
- **GPU-val** (`IBKR_KRONOS_DEVICE` nem kell, a szkript magától választ) jóval gyorsabb.
- **Az eredmény a `kutatas/kronos_ertekeles.json`.** Ha a git-ben is frissül, a szerver a következő induláskor ebből
  dönt.
- **Ha átmegy, a szűrő magától él a `kronos` profilban.** A profilt továbbra is te választod, jelszóval.

## Stresszteszt válság-forgatókönyvekkel (akkor is hasznos, ha a szűrő nem megy át)

- **`kutatas/kronos_stressz.py`: SPY-pályák a bot stressztesztjéhez.**
  - **`--forras kronos`:** a Kronos 2008- és 2020-szerű folytatásai a válság előtti kontextusból (2008-09-12-ig, illetve
    2020-02-19-ig). Sok mintából a legnagyobb visszaesésűek maradnak; a fájl: `tests/adat/stressz_kronos.npz`.
  - **`--forras bootstrap`:** blokkos újramintavétel a valódi válságablakok napi hozamaiból, Kronos nélkül.
- **`tests/test_stressz.py`:** a pályát a mai SPY-szint után illeszti, a papírokat béta × SPY + zaj szerint mozgatja, és
  a bot döntési ciklusán végigjátssza a kulcsnapokat.
  - **Mindig fut:** 2 bootstrap-pálya válságtípusonként. A Kronos-fájl, ha megvan, további pályákat ad.
  - **A jel utáni napon** minden momentum-pozícióra eladás megy a záróáron, vétel nincs, és Telegram-riasztás megy.
  - **KINT alatt** egyetlen vétel sincs.
  - **A vészfék** csak a profil küszöbénél kapcsol be, és akkor üzen.
  - **Visszatérés után** teljes méretű vételek jönnek a tartási határon belülről.

## A v6.1-es vizsgálat

- **A stratégiaszintű összevetés** (súlyozott rangsor, havi előrejelzés, kontroll): `EREDMENYEK_KRONOS.md`.
  - Ott is a hálózati tiltás miatt maradt el a valódi Kronos-futás.
  - A módszer azóta kicserélődött: a hozam helyett a jel minőségét mérjük.
