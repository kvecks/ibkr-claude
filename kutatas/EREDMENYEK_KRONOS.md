# Kronos a `kronos` profilban (v6.1) – vizsgálat

*2026-10-05*

> **2026-10-07:** a valódi Kronos-mérés lefutott, és nem ment át: a 30 jelölt között az IC −0,187 (t = −3,51), momentumra kontrollálva +0,004. A Kronos a momentum ellen jelez, így nem kerül a döntésbe. Részletek: [KRONOS.md](KRONOS.md).
>
> **v6.2:** a Kronos értékelése és az előre rögzített döntési szabály a [KRONOS.md](KRONOS.md)-ben van (rang-IC a tiszta időszakon). Az itt leírt súlyozott rangsor, Kronos-zárás és inverz volatilitású méretezés kikerült a döntésből; a `kronos` profilban a Kronos csak szűrőként élhet, és csak ha az értékelés átment.

## Röviden

- **A Kronos valódi előrejelzésével itt nem futott backtest.** A Kronos súlyai a Hugging Face-en vannak, és ebből a
  fejlesztői környezetből a Hugging Face, az arXiv és a modell-tükrök (ModelScope stb.) hálózati szinten tiltottak.
  Más forrásból (PyPI, GitHub-forkok) sem sikerült a súlyokat beszerezni.
  - Ezért ez a dokumentum **nem állítja, hogy a Kronos javít a `lendulet`-en**, és azt sem, hogy ront.
  - A te gépeden a lenti két parancs lefuttatja a valódi összevetést.
- **Ami elkészült és ellenőrzött:**
  - integráció a szerverbe (profil, eszközök, rutin, PDF, backtest);
  - időpont-helyes backtest-motor havi Kronos-gyorsítótárral és kontrollal;
  - a futásidő mérése valódi méretű modellel;
  - tesztek.
  - A saját mintavevőnk átlaga véletlen súlyú modellen pontosan egyezik a Kronos eredeti `KronosPredictor` kimenetével.
- **Ami itt mérhető volt – a mérce a Kronos számára:** a `lendulet` és egy véletlen pontszámú kontroll. A kontroll
  ugyanúgy átrendezi a jelölteket, kihagyja a „negatív” várható hozamúakat, és zárást javasol, csak véletlen
  számokkal.
  - A véletlen szűrés a `lendulet`-hez képest évi ~7–9 pontot ront.
  - A Kronosnak tehát nem elég „valamit tudnia”: a `lendulet`-et kell megvernie a tiszta időszakon.
- **Futásidő:** Kronos-small CPU-n (4 mag) **~30 mp papíronként**; a napi rutin Kronos-lépése (6–9 papír)
  **~3–5 perc**. Kronos-base: ~110 mp papíronként.
- **Javaslat:**
  - A `kronos` profil maradjon kísérleti, csak paper számlán.
  - Élesbe csak akkor, ha a te gépeden futtatott tiszta időszaki (2024-07-től) összevetésben egyszerre veri a `lendulet`-et és a kontroll 90. percentilisét is.
  - 27 hónap ehhez kevés. Reálisan a következő 1–2 év paper-futása dönt.

## A „szennyezett” és a „tiszta” időszak

- **A Kronos előtanító adatai 2024 júniusáig tartanak.** A Kronos-cikk (Shi és mtsai., [arXiv:2508.02739](https://arxiv.org/abs/2508.02739))
  közvetlenül nem volt elérhető. Az időpontot egy azt idéző munka ([arXiv:2607.26792](https://arxiv.org/pdf/2607.26792)) adja meg: „the Kronos
  pretraining corpus ends in June 2024”. A korpusz több mint 12 milliárd gyertya, 45 tőzsde, 7 idősík (percestől
  a heti adatig), részvények is.
- **Szennyezett:** 2024-06-30-ig. A modell ezeket az árfolyamokat (vagy nagyon hasonlókat) láthatta a tanításkor,
  ezért az itt mért előny felfelé torzít.
- **Tiszta:** 2024-07-01-től. Ez valódi, mintán kívüli teszt, de csak ~27 hónap.
- **A szerver `run_backtest` eszköze** a `kronos` profilnál a két időszakot külön is kiírja, figyelmeztetéssel.

## Módszer (időpont-helyes, a `pit_backtest.py` motorjával)

- **Univerzum és szabályok:** S&P 500 a kiesett papírokkal, a `lendulet` minden szabályával:
  - 3 papír, 45% vészstop;
  - havi forduló;
  - félméret SMA200 alatt, feltöltéssel;
  - szektor- és korrelációs limit;
  - vételi kör a tartási határon belül.
- **Havi előrejelzés** minden hónap utolsó kereskedési napjának záróárán (a forduló döntési pontja):
  - a vehető papírok momentum-rangsorának első 12 helyére;
  - az utolsó 400 napi gyertyából (O, H, L, C, volumen);
  - 20 minta, 21 kereskedési nap.
- **A `kronos` profil:**
  - pontszám = 0,5 · z(12-1 momentum) + 0,5 · z(Kronos várható hozam), a jelöltek között számolva;
  - negatív várható hozamú jelöltet nem vesz;
  - −10% alatti várható hozamú tartott papírra zárást javasol.
- **Változat:** `kronos` + inverz volatilitás: a Kronos-volatilitás mediánjánál volatilisabb papír max. pozíciója
  arányosan kisebb, a profil limitjein belül.
- **Kontroll** ugyanezzel a csővezetékkel, véletlen pontszámmal, 20 véletlen maggal (medián és 10–90. percentilis):
  - valódi Kronos-gyorsítótár mellett a Kronos saját értékeit keveri össze a jelöltek között (ugyanannyi kihagyás);
  - anélkül N(0, 6%) véletlen várható hozamot használ.
- **Nincs paraméter-optimalizálás:** a súly (0,5), a küszöb (−10%), a mintaszám és a horizont előre rögzített; ugyanazon
  az adaton más beállítást nem próbáltunk.

## Eredmények (2015-01 – 2026-09, a tiszta időszak külön futásként, nulláról indulva)

| időszak | változat | évi hozam | Sharpe | max. visszaesés | 2025 vámsokk |
|---|---|---:|---:|---:|---:|
| szennyezett 2015-01 – 2024-06 | SPY | 12,8% | 0,77 | −33,7% | – |
| | `lendulet` | 20,5% | 0,72 | −45,1% | – |
| | kontroll, medián (10–90%) | 11,4% (7,5…17,9%) | 0,50 | −47,6% | – |
| | `kronos` | *nem futott* | | | |
| | `kronos` + inverz vol. | *nem futott* | | | |
| tiszta 2024-07 – 2026-09 | SPY | 17,6% | 1,07 | −18,8% | −18,8% |
| | `lendulet` | 69,5% | 1,20 | −41,4% | −28,3% |
| | kontroll, medián (10–90%) | 62,1% (42,9…76,9%) | 1,21 | −38,3% | −26,7% |
| | `kronos` | *nem futott* | | | |
| | `kronos` + inverz vol. | *nem futott* | | | |

Medvepiacok a szennyezett időszakban:

| | 2018 Q4 | 2020 Covid | 2022 |
|---|---:|---:|---:|
| `lendulet` | −27,0% | −27,9% | +30,0% |
| kontroll, medián | −33,1% | −26,5% | +19,1% |

**Megjegyzések:**
- A tiszta időszak hozamát a 2026-os félvezető-rally húzza fel (lásd `EREDMENYEK.md`), ezért ez a szám nem várható hozam.
- A kontroll 10–90%-os sávja a tiszta időszakon 43–77%. 27 hónap alatt tehát puszta szerencsével is ±17 pont a különbség.
- Egy évi néhány pontos Kronos-előnyt ez a hossz statisztikailag nem tud kimutatni.

A kód útvonalát véletlen súlyú modellel is végigfuttattuk:
- a gyorsítótár építése és a `futtat` mód is lefut;
- a kapott számok értelmetlenek, ezért nem közöljük őket.

## Futásidő

Mérés: Intel Xeon 2,1 GHz, 4 logikai mag, torch 2.14 (CPU), 400 napi gyertya, 21 nap, 20 minta (`kutatas/kronos_meres.py`):
- A futásidő a modell méretétől függ, a súlyoktól nem, ezért a véletlen súlyú mérés a valódi modellre is érvényes.
- A modell első letöltése és betöltése nincs benne.

| | egy papír | egy napi rutin Kronos-lépése |
|---|---:|---:|
| Kronos-small (24,7M paraméter) | ~30 mp (28–36) | 6 papír: 168 mp; 9 papír: ~4,6 perc |
| Kronos-base (102,3M) | ~110 mp | 6 papír: ~11 perc |
| a napi rutin Kronos nélkül | – | gyorsítótárból <1 mp; az első napi letöltés (~500 papír, Yahoo) a hálózattól függően 1–3 perc |

- **Darabszám:** a `kronos` profil napi rutinja a tartási határon belüli jelöltekre (havi fordulón 3, egyébként 6) és
  a tartott papírokra (≤3) számol, átfedéssel, összesen 3–9 papírra.
- **Gyorsítótár:** az előrejelzés az adatnapra szól (`state/kronos_cache`), így a nap második rutinja már azonnali.
- **GPU:** CUDA-s kártyával (`IBKR_KRONOS_DEVICE=cuda`) várhatóan sokkal gyorsabb; ezt itt nem mértük.
- **Backtest:** a szerver 24 hónapos `kronos` backtestje hónaponként 3–6 előrejelzés. CPU-n small modellel ez
  ~1 óra, ezért a háttérben fut.

## Hogyan futtasd a saját gépeden

```
pip install torch einops "huggingface_hub>=0.33" safetensors        # Windows CPU: lásd az ibkr_mcp_v5.py fejlécét
python kutatas/kronos_meres.py                                     # futásidő a valódi súlyokkal (első futáskor letölt)
python kutatas/kronos_pit.py cache --modell small --tol 2015-01-01 # havi előrejelzések (CPU-n ~1700 db x 30 mp ≈ 14 óra;
                                                                   # folytatható; --tol 2024-07-01: csak a tiszta rész, ~2,5 óra)
python kutatas/kronos_pit.py futtat --modell small                 # a fenti táblázat a kronos-sorokkal
```

A `cache` lépés a `kutatas/kronos_cache/` mappába ír. Ha a kész gyorsítótárat feltöltöd, a táblázat ugyanígy
reprodukálható.

## Korlátok

- **Napi gyertya, nagy amerikai papírok:** a cikk eredményei a publikált összefoglalók szerint több piacra és
  idősíkra vonatkoznak, összesítve. A 21 napos, napi gyertyás S&P 500-előrejelzésre külön publikált eredményt nem
  találtunk; ezt csak a fenti teszt tudja megmutatni.
- **Szennyezettség:** a 2024 közepe előtti eredmény még jó tiszta teljesítmény mellett is optimista.
- **Mintaszám:** 20 minta mellett a várható hozam becslésének szórása is számottevő (a mintautak szórása / √20). A
  negatív / pozitív határ közelében ez maga is véletlen kihagyást okoz.
- **A kontroll is drága:** a véletlen kihagyás a legerősebb momentum-papírokat is kiveheti. Ezért a Kronos-szűrő csak
  akkor ér valamit, ha a kihagyott papírok a következő hónapban ténylegesen rosszabbul teljesítenek.
