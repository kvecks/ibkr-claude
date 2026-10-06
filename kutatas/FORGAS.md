# Fölösleges forgás: a vételi kör a tartási határon belül

*2026-10-06; kód: `kutatas/forgas.py`; nyers eredmény: `kutatas/forgas_eredmeny.csv`*

## A hiba és a javítás

- **A hiba (v5.3-ig):**
  - A napi rutin a rangsor első **3N** helyéről vett.
  - De a havi fordulón a top-N-en, egyébként a top-2N-en kívüli papírt zárta.
  - Ami a 2N+1. … 3N. helyről jött, az gyakran már másnap zárási javaslatot kapott. Ez fölösleges ki-be, és kis
    számlán sok minimumdíj.
- **A javítás (v6.0):** a vételi jelölt csak a tartási határon belülről jön: havi fordulón top-N, egyébként top-2N.
  - A szerverben: `_entry_pool`.
  - A kutatási motorban: `entry_pool="lim"`.
  - Teszt: `tests/test_napi_rutin.py`, amely ellenőrzésként a régi top-3N viselkedést is visszajátssza.
- **Ez a dokumentum** a két vételi kört veti össze külön számokkal. Az adat az időpont-helyes S&P 500 1997–2026 között,
  6 bp/oldal költséggel.

## Válságvédelem nélkül (így készült a megadott összevetés)

| profil | vételi kör | évi hozam | max. visszaesés | vétel / év | zárás / év | zárás a vétel után ≤4 kereskedési napon | ≤6 napon | medián tartás |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| lendulet | top-3N (v5.3) | 20,7% | −66,0% | **31** | 33 | 39% | 45% | 9 nap |
| lendulet | tartási határ (v6.0) | 20,7% | −65,8% | **27** | 29 | 30% | 37% | 13 nap |
| momentum | top-3N (v5.3) | 18,6% | −60,1% | **66** | 69 | 52% | 57% | 4 nap |
| momentum | tartási határ (v6.0) | 19,6% | −56,9% | **46** | 49 | 33% | 39% | 11 nap |
| mag | top-3N (v5.3) | 15,2% | −53,0% | 64 | 67 | 51% | 56% | 4 nap |
| mag | tartási határ (v6.0) | 15,1% | −52,5% | 47 | 49 | 33% | 40% | 11 nap |

- **A megadott vételszámok napra pontosan kijönnek:** lendulet évi 31 helyett 27, momentum 66 helyett 46.
- **A hozam azonos vagy jobb.**
  - lendulet: azonos;
  - momentum: +1,0 pont;
  - mag: −0,1 pont, ez zaj.
  - A legnagyobb visszaesés mindhárom profilban kicsit kisebb.
- **A gyors zárások aránya definíciófüggő.**
  - A lendulet top-3N vételi körével a zárások 39%-a 4, 45%-a 6 kereskedési napon belül jön.
  - A megadott ~37% nagyjából a 6 naptári napon (≈4 kereskedési napon) belüli aránynak felel meg.
  - A javítás után 30%, illetve 37%.

## Válságvédelemmel (ez fut a szerverben és a botban)

| profil | vételi kör | évi hozam | max. visszaesés | vétel / év | zárás / év | ≤4 nap | ≤6 nap | medián tartás |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| lendulet | top-3N (v5.3) | 23,0% | −49,9% | 26 | 26 | 40% | 45% | 9 nap |
| lendulet | tartási határ (v6.0) | 22,8% | −49,6% | **22** | 23 | 30% | 36% | 13 nap |
| momentum | top-3N (v5.3) | 19,3% | −41,6% | 56 | 56 | 52% | 56% | 4 nap |
| momentum | tartási határ (v6.0) | 20,0% | −43,7% | **38** | 39 | 32% | 38% | 12 nap |
| mag | top-3N (v5.3) | 15,5% | −37,3% | 54 | 55 | 51% | 56% | 4 nap |
| mag | tartási határ (v6.0) | 15,9% | −35,3% | **39** | 40 | 32% | 39% | 11 nap |

- **A válságvédelem mellett is kevesebb a vétel:** a lendulet évi 26 helyett 22, a momentum 56 helyett 38.
- **A hozamkülönbség zajszintű:** a lendulet −0,2 pont, a momentum +0,7, a mag +0,4.

## A kis számla díjterhe (lendulet + válságvédelem, 5000 USD)

Egész darab, IBKR Pro fix díj + 3 bp csúszás (`KISSZAMLA.md`):

| időszak | vételi kör | megbízás / év | díj a tőke %-ában / év | csúszás / év | együtt |
|---|---|---:|---:|---:|---:|
| 2010-től | top-3N (v5.3) | 60 | 0,34% | 0,50% | 0,84% |
| 2010-től | tartási határ (v6.0) | 53 | 0,31% | 0,39% | **0,70%** |
| 2020-tól | top-3N (v5.3) | 58 | 0,69% | 0,49% | 1,18% |
| 2020-tól | tartási határ (v6.0) | 45 | 0,56% | 0,32% | **0,88%** |

A javítás a kis számla költségét évente kb. 0,15–0,3 ponttal csökkenti. 5000 USD-nél szinte minden megbízás
minimumdíjas, ezért a kevesebb megbízás egyenesen kevesebb díj.

## Futtatás

```
python kutatas/forgas.py        # a fenti táblák (kb. 10 perc a PIT-adattal)
```
