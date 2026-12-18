# Third-Party Licenses and Attributions

The `asfalto` package is licensed under the **Apache License 2.0** ([LICENSE](LICENSE)).

## Runtime Dependencies Notice

- **PostgreSQL driver (`psycopg`, `psycopg-binary`):** Licensed under **LGPL-3.0-only**. Used via standard dynamic DBAPI driver interface without static linking or modification.
- **`certifi` and `pathspec`:** Licensed under **MPL-2.0** (file-level copyleft, unmodified).
- **Frontend image processing (`@img/sharp-win32-x64` transitive via Next.js):** Dual/combined `Apache-2.0 AND LGPL-3.0-or-later`.

## Isolated Vendor / Third-Party Baseline Code (`third_party/`)

- **`third_party/ultralytics/`** (`train_yolo26.py`, `export.py`, `LICENSE`):
  - **Origin:** Ultralytics YOLO (`https://github.com/ultralytics/ultralytics`), **AGPL-3.0** ([third_party/ultralytics/LICENSE](third_party/ultralytics/LICENSE)).
  - **Isolation policy:** Never imported by `src/asfalto/` (enforced in CI and tests). Executed strictly offline on training hardware in a separate environment for academic comparison only. Exported ONNX artifacts are tagged `license: "AGPL-3.0"` in `model_card.json` and blocked at inference serving time by default (`ALLOW_AGPL=false`).

## Datasets and Map Data Attributions

- **RDD2022** (`Japan`, `India`, `Czech`, `United_States`, `China_MotorBike`, `Norway`): **CC BY-SA 4.0** — Arya et al., Sekimoto Lab (University of Tokyo).
- **Cracks and Potholes in Road Images (BR-DNIT):** **CC BY 4.0** — Passos et al. / DNIT (Mendeley DOI `10.17632/t576ydh9v8.4`).
- **Mapillary API v4:** **CC BY-SA** — Attribution preserved per frame (`Images from Mapillary, CC BY-SA, by @username`).
- **OpenFreeMap / OpenStreetMap:** **ODbL 1.0** — `Map data (c) OpenStreetMap contributors`.
- **Meta EgoBlur:** **Apache-2.0** (`https://huggingface.co/projectaria/EgoBlur`).
