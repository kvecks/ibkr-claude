# Kronos – forrás és licenc

- **Eredeti projekt:** <https://github.com/shiyu-coder/Kronos> (Shi Yu és mtsai., „Kronos: A Foundation Model for
  the Language of Financial Markets”, arXiv:2508.02739).
- **Licenc:** MIT, Copyright (c) 2025 ShiYu – a teljes szöveg: [`LICENSE`](LICENSE).
- **Átvett fájlok** (commit `67b630e`, 2026-10):
  - `model/kronos.py` – módosítás: relatív import (`from .module import *`) a `sys.path.append("../")` helyett, és a
    `tqdm` opcionális (csak a folyamatjelzőhöz kellett). A modell logikája változatlan.
  - `model/module.py` – változatlan (a sorvégek LF-re alakítva).
  - `model/__init__.py` – csak a három osztály exportja.
- **Saját kód:** `elorejelzes.py` – a mintavétel a Kronos `auto_regressive_inference` függvényét követi, de a mintákat
  nem átlagolja (a 10–90%-os sávhoz és az emelkedési valószínűséghez minden mintaút kell). Egy véletlen súlyú,
  Kronos-small méretű modellel ellenőrizve: a minták átlaga megegyezik a `KronosPredictor.predict` kimenetével.
- **Súlyok:** nem részei a repónak. Első használatkor a Hugging Face-ről töltődnek le:
  `NeoQuasar/Kronos-small` (24,7M paraméter) vagy `NeoQuasar/Kronos-base` (102,3M), és a közös
  `NeoQuasar/Kronos-Tokenizer-base`. A `small` és a tokenizer revíziója rögzített (a Kronos saját regressziós
  tesztjének revíziói), így a letöltés reprodukálható.
