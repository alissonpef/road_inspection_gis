<a id="readme-top"></a>

<p align="right">
  <strong>English</strong> &middot; <a href="README.pt-BR.md">Português (BR)</a>
</p>

<!-- PROJECT SHIELDS -->
<div align="center">

[![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![License: Apache 2.0][license-shield]][license-url]
[![LinkedIn][linkedin-shield]][linkedin-url]

</div>

<!-- PROJECT HEADER -->
<br />
<div align="center">
  <h1>asfalto · ViaSight</h1>

  <p>
    <strong>Georeferenced road pavement distress detection platform featuring ONNX Runtime inference, PostGIS spatial deduplication, corridor-level ISP scoring, human-in-the-loop (HITL) review, and a Next.js + MapLibre GL JS console.</strong>
  </p>

  <p>
    <a href="#about-the-project">About</a>
    &middot;
    <a href="#built-with">Built With</a>
    &middot;
    <a href="#getting-started">Getting Started</a>
    &middot;
    <a href="#usage">Usage</a>
    &middot;
    <a href="#project-structure">Structure</a>
  </p>

  <br />

  <!-- DEMO SLIDESHOW -->
  <img src="docs/assets/demo-slideshow.gif" alt="ViaSight demo slideshow: Map and ISP, Defect Detail, HITL Review, and Live Inference" width="100%" />

  <p><sub><em>Live demo running ONNX inference (<code>asfalto-detector</code>) on BR-DNIT and RDD2022 road samples along the Av. Paulista demo route (São Paulo).</em></sub></p>
</div>

<details>
  <summary><strong>View individual high-resolution screenshots</strong></summary>
  <br />

| 1. Interactive Map & ISP (50 m) | 2. Defect Detail & History |
| :---: | :---: |
| ![Interactive Map & ISP](docs/assets/01-mapa-isp.png) | ![Defect Detail](docs/assets/02-detalhe-defeito.png) |
| Corridor segments colored by ISP score, defect markers, and filters by class, status, and severity. | Photo overlay with bounding boxes, severity, copyable coordinates, and observation history. |

| 3. Human-in-the-Loop Review (HITL) | 4. Live Inference (ONNX Runtime) |
| :---: | :---: |
| ![HITL Review](docs/assets/03-revisao-hitl.png) | ![Test Image](docs/assets/04-testar-imagem.png) |
| Uncertainty queue with keyboard shortcuts (`A`, `R`, `1`–`4`) for curation and COCO export. | Instant testing on real images with detector selection, confidence threshold, and canvas overlay. |

</details>

<!-- TABLE OF CONTENTS -->
<details>
  <summary><strong>Table of Contents</strong></summary>
  <ol>
    <li>
      <a href="#about-the-project">About the Project</a>
      <ul>
        <li><a href="#key-features">Key Features</a></li>
        <li><a href="#built-with">Built With</a></li>
      </ul>
    </li>
    <li>
      <a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
        <li><a href="#environment-variables">Environment Variables</a></li>
      </ul>
    </li>
    <li><a href="#usage">Usage</a></li>
    <li><a href="#project-structure">Project Structure</a></li>
    <li><a href="#contributing">Contributing</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#contact">Contact</a></li>
  </ol>
</details>

---

## About the Project

**asfalto** (with its **ViaSight** web interface) is an end-to-end platform for georeferenced asphalt pavement inspection from geotagged images, MP4+GPX videos, or Mapillary captures. Every frame goes through quality checks (blur, brightness, and saturation) and privacy anonymization (`roi_crop` or `egoblur`) before running through the **ONNX Runtime** pipeline with automatic license enforcement (`ALLOWED_MODEL_LICENSES`, blocking AGPL models by default at runtime).

Detections (`D00` longitudinal crack, `D10` transverse crack, `D20` alligator crack, and `D40` pothole) are stored in **PostgreSQL/PostGIS** (SRID 4326) and consolidated upon inspection completion via intra-inspection spatio-temporal clustering, cross-inspection merging (KNN/GIST within 5 m), and 50 m segment slicing to compute the **ISP (Pavement Health Index / Índice de Saúde do Pavimento)**. Uncertain observations are automatically routed to the **Human-in-the-Loop (HITL)** review queue and can be exported as **GeoJSON** or **COCO ZIP** for retraining.

> [!NOTE]
> The **ISP (0–100)** computed by `asfalto` is a proprietary heuristic configured in `configs/isp.yaml` (`good >= 80`, `fair >= 50`, `poor < 50`) and does **not** replace ASTM D6433 PCI or IGG/DNIT field surveys.

### Key Features

- **Interactive Map & ISP (`Mapa & ISP`):** vector map powered by MapLibre GL JS + OpenFreeMap, 50 m segments colored by pavement health, class/status/severity filters, and GeoJSON export.
- **Defect Inventory & History:** corridor sidebar summarizing average ISP, search/sorting, and a detail drawer displaying bounding-box overlays, coordinates, and deduplicated observations.
- **Human-in-the-Loop Review (`Revisão HITL`):** uncertainty queue with keyboard shortcuts (`A` accept, `R` reject, `1`–`4` reclassify) feeding back into dataset curation and COCO export.
- **Live Inference (`Testar Imagem`):** upload images or pick road samples (BR-DNIT and RDD2022) with detector switching, confidence threshold control, and instant canvas rendering (`Overlay`, `Original`, and `Lado a lado` / side by side).
- **License Isolation & MLOps:** optional **MLflow** integration for model registration/loading, `model_card.json` with SPDX license and SHA-256 checksum, and strict isolation of AGPL baselines (`third_party/ultralytics/`).

### Built With

- [![Python][python-shield]][python-url]
- [![FastAPI][fastapi-shield]][fastapi-url]
- [![ONNX Runtime][onnx-shield]][onnx-url]
- [![PostGIS][postgis-shield]][postgis-url]
- [![MLflow][mlflow-shield]][mlflow-url]
- [![Next.js][nextjs-shield]][nextjs-url]
- [![TypeScript][typescript-shield]][typescript-url]
- [![MapLibre][maplibre-shield]][maplibre-url]
- [![Docker][docker-shield]][docker-url]
- [![Ruff][ruff-shield]][ruff-url]
- [![Prettier][prettier-shield]][prettier-url]

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Getting Started

### Prerequisites

- **Python** `3.12` (`.python-version`) managed with [uv](https://docs.astral.sh/uv/)
- **Node.js** `22.x` (`frontend/package.json`) for the Next.js console
- **Docker** + Docker Compose for the local PostGIS (`17-3.5`) and MLflow services

### Installation

```bash
git clone https://github.com/alissonpef/road_inspection_gis.git
cd road_inspection_gis

# Copy the environment variable template
cp .env.example .env

# Install the locked Python environment (runtime + development tools)
uv sync --locked

# Optional extras for GPU training/export or CUDA inference
uv sync --locked --extra train
uv sync --locked --extra gpu

# Install frontend dependencies
npm --prefix frontend ci
```

### Environment Variables

All settings are validated in `src/asfalto/config.py` and documented with defaults in [`.env.example`](.env.example):

| Group | Variables | Required |
| :--- | :--- | :--- |
| **Database & MLflow** | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`, `DATABASE_URL`, `MLFLOW_DB_PASSWORD`, `MLFLOW_TRACKING_URI` | Yes (local defaults included) |
| **Models & Licenses** | `MODEL_SOURCE` (`local` \| `mlflow`), `MODELS_DIR`, `MODELS_CACHE_DIR`, `MODELS_VARIANTS_DIR`, `EGOBLUR_MODELS_DIR`, `ALLOWED_MODEL_LICENSES`, `ALLOW_AGPL` | No |
| **API & Uploads** | `API_KEY`, `API_PORT`, `CORS_ORIGINS`, `DEFAULT_API_URL`, `MAX_IMAGE_UPLOAD_MB`, `MAX_VIDEO_UPLOAD_MB` | No |
| **Inference, Privacy & Geo** | `PRIVACY_MODE` (`none` \| `roi_crop` \| `egoblur`), `ROI_TOP_RATIO`, `ORT_THREADS`, `SKIP_UNUSABLE`, `AUTO_ACCEPT_THRESHOLD`, `JPEG_PERSIST_QUALITY`, `REVIEW_UNCERTAIN_MIN`, `REVIEW_UNCERTAIN_MAX`, `OSM_SNAP_RADIUS_M`, `MAP_ATTRIBUTION`, `FRAMES_DIR`, `CONFIGS_DIR` | No |
| **Frontend (`frontend/`)** | `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_MAP_STYLE_URL` | No |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Usage

### Running the stack with Docker Compose

```bash
# Start PostGIS, MLflow, and FastAPI
docker compose --env-file .env -f docker/compose.yml up -d db mlflow api

# Start the Next.js web console (frontend profile)
docker compose --env-file .env -f docker/compose.yml --profile frontend up -d frontend
```

Wait for the API to become ready and seed a demo route (e.g., Av. Paulista with real road samples):

```bash
bash scripts/wait_ready.sh 60 http://localhost:8000/ready
uv run python -m asfalto.ingest.seed --api http://localhost:8000 --n 13 --spacing-m 40 --route configs/demo/route_demo.geojson --images-dir frontend/public/samples --name "Demo Paulista"
```

### Local development and verification

All tasks are run via `poethepoet`:

```bash
# FastAPI server with auto-reload
uv run poe dev

# Apply Alembic migrations
uv run poe migrate

# Next.js frontend in development mode (http://localhost:3000)
npm --prefix frontend run dev

# Full check suite (lint, mypy --strict, pytest with coverage >= 80%, audit, and frontend checks)
uv run poe check
```

Useful individual commands:

- `uv run poe format` — Format Python code and apply safe Ruff fixes
- `uv run poe lint` — Run `ruff check` and `ruff format --check`
- `uv run poe typecheck` — Run `mypy --strict` on `src/`
- `uv run poe test` — Run offline unit tests with branch coverage >= 80%
- `uv run poe audit` — Run `vulture`, `deptry`, and `pip-audit`
- `uv run poe bench -- --help` — Run ONNX Runtime latency/throughput benchmarks
- `uv run python -m asfalto.ingest.mapillary --help` — Ingest Mapillary images by WGS84 bbox
- `uv run python -m asfalto.geo.osm_import --help` — Import road segments from OSM/GeoJSON

Integration tests requiring PostGIS run with `pytest -m integration` (automated in `.github/workflows/integration.yml`).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Project Structure

```text
├── configs/                # Alembic, classes, severity, quality, ISP, splits, and training configs (YAML)
├── docker/                 # Multi-stage Dockerfiles and compose stack (PostGIS, MLflow, API, Frontend)
├── docs/
│   ├── adr/                # Architecture Decision Records (0001..0008)
│   ├── assets/             # Screenshots and demo slideshow GIF used in the README
│   ├── benchmarks/         # Detector model comparisons
│   ├── guides/             # Dataset and model guides
│   └── architecture.md     # Module map and end-to-end data flow
├── frontend/               # ViaSight web console built with Next.js 15 + MapLibre GL JS (ADR 0006)
├── models/detectors/       # ONNX weights tracked via Git LFS (ADR 0008)
├── scripts/                # Shell utilities and DGX prep/training scripts
├── src/asfalto/            # Core package (api, geo, inference, db, ingest, data, eval, export, mlops, privacy, quality, training, bench)
├── tests/                  # Unit tests, integration tests, and compact synthetic fixtures
├── third_party/            # Isolated AGPL baseline (ultralytics)
├── MODEL_CARD.md           # Model card for asfalto-detector
├── SECURITY.md             # Security policy and responsible disclosure
├── THIRD_PARTY_LICENSES.md # Third-party license registry
├── .env.example            # Environment variable template
├── LICENSE                 # Apache 2.0 license
├── README.md               # Main project documentation (English)
└── README.pt-BR.md         # Portuguese (Brazil) documentation
```

### Additional Documentation

- [Architecture](docs/architecture.md)
- [ADRs](docs/adr/0001-rdd2022-official-train-split.md)
- [Datasets and Models Guide](docs/guides/datasets_and_models.md)
- [Comparison Benchmarks](docs/benchmarks/det_comparison.md)
- [Model Card](MODEL_CARD.md)
- [Third-Party Licenses](THIRD_PARTY_LICENSES.md)
- [Changelog](CHANGELOG.md)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Contributing

Contributions are welcome. Follow the workflow below:

1. Fork the project
2. Create your feature branch (`git checkout -b feature/your-feature`)
3. Run `uv run poe check` to verify lint, typing, tests, audits, and frontend checks pass
4. Commit your changes (`git commit -m 'feat: add xyz support'`)
5. Push to your branch (`git push origin feature/your-feature`)
6. Open a **Pull Request**

### Contributors

<a href="https://github.com/alissonpef/road_inspection_gis/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=alissonpef/road_inspection_gis" alt="Project Contributors" />
</a>

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## License

Distributed under the **Apache 2.0** license. See [`LICENSE`](LICENSE) for more information.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Contact

**Álisson Pereira Ferreira**

- Email: [alissonpef@gmail.com](mailto:alissonpef@gmail.com)
- LinkedIn: [linkedin.com/in/alisson-pereira-ferreira](https://www.linkedin.com/in/alisson-pereira-ferreira/)
- GitHub: [@alissonpef](https://github.com/alissonpef)

Repository: [https://github.com/alissonpef/road_inspection_gis](https://github.com/alissonpef/road_inspection_gis)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

Made with ❤️ by **Alisson Pereira**.

<!-- MARKDOWN SHIELDS & URL REFERENCES -->

[contributors-shield]: https://img.shields.io/github/contributors/alissonpef/road_inspection_gis.svg?style=for-the-badge
[contributors-url]: https://github.com/alissonpef/road_inspection_gis/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/alissonpef/road_inspection_gis.svg?style=for-the-badge
[forks-url]: https://github.com/alissonpef/road_inspection_gis/network/members
[stars-shield]: https://img.shields.io/github/stars/alissonpef/road_inspection_gis.svg?style=for-the-badge
[stars-url]: https://github.com/alissonpef/road_inspection_gis/stargazers
[issues-shield]: https://img.shields.io/github/issues/alissonpef/road_inspection_gis.svg?style=for-the-badge
[issues-url]: https://github.com/alissonpef/road_inspection_gis/issues
[license-shield]: https://img.shields.io/badge/License-Apache_2.0-blue.svg?style=for-the-badge
[license-url]: LICENSE
[linkedin-shield]: https://img.shields.io/badge/-LinkedIn-black.svg?style=for-the-badge&logo=linkedin&colorB=555
[linkedin-url]: https://www.linkedin.com/in/alisson-pereira-ferreira/
[python-shield]: https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white
[python-url]: https://www.python.org/
[fastapi-shield]: https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white
[fastapi-url]: https://fastapi.tiangolo.com/
[onnx-shield]: https://img.shields.io/badge/ONNX_Runtime-005CED?style=for-the-badge&logo=onnx&logoColor=white
[onnx-url]: https://onnxruntime.ai/
[postgis-shield]: https://img.shields.io/badge/PostGIS-17--3.5-4169E1?style=for-the-badge&logo=postgresql&logoColor=white
[postgis-url]: https://postgis.net/
[mlflow-shield]: https://img.shields.io/badge/MLflow-0194E2?style=for-the-badge&logo=mlflow&logoColor=white
[mlflow-url]: https://mlflow.org/
[nextjs-shield]: https://img.shields.io/badge/Next.js-15-000000?style=for-the-badge&logo=nextdotjs&logoColor=white
[nextjs-url]: https://nextjs.org/
[typescript-shield]: https://img.shields.io/badge/TypeScript-5-3178C6?style=for-the-badge&logo=typescript&logoColor=white
[typescript-url]: https://www.typescriptlang.org/
[maplibre-shield]: https://img.shields.io/badge/MapLibre_GL-2D5F9A?style=for-the-badge&logo=maplibre&logoColor=white
[maplibre-url]: https://maplibre.org/
[docker-shield]: https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white
[docker-url]: https://www.docker.com/
[ruff-shield]: https://img.shields.io/badge/Linter-Ruff-D7FF64?style=for-the-badge&logo=ruff&logoColor=black
[ruff-url]: https://docs.astral.sh/ruff/
[prettier-shield]: https://img.shields.io/badge/Formatter-Prettier-F7B93E?style=for-the-badge&logo=prettier&logoColor=black
[prettier-url]: https://prettier.io/
