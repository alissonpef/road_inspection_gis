<a id="readme-top"></a>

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
    <strong>Plataforma georreferenciada de detecção de patologias em pavimentos rodoviários com inferência ONNX Runtime, deduplicação espacial em PostGIS, cálculo de ISP por corredor, revisão humana (HITL) e console Next.js + MapLibre GL JS.</strong>
  </p>

  <p>
    <a href="#sobre-o-projeto">Sobre</a>
    &middot;
    <a href="#tecnologias-utilizadas">Tecnologias</a>
    &middot;
    <a href="#como-comecar">Como Começar</a>
    &middot;
    <a href="#uso">Uso</a>
    &middot;
    <a href="#estrutura-do-projeto">Estrutura</a>
  </p>

  <br />

  <!-- SLIDESHOW DE DEMONSTRAÇÃO -->
  <img src="docs/assets/demo-slideshow.gif" alt="Slideshow de demonstração do ViaSight: Mapa e ISP, Detalhe do Defeito, Revisão HITL e Inferência ao Vivo" width="100%" />

  <p><sub><em>Demonstração real executando inferência ONNX (<code>asfalto-detector</code>) sobre amostras rodoviárias BR-DNIT e RDD2022 na rota demo da Av. Paulista (São Paulo).</em></sub></p>
</div>

<details>
  <summary><strong>Ver capturas de tela individuais em alta resolução</strong></summary>
  <br />

| 1. Mapa Interativo & ISP (50 m) | 2. Detalhe do Defeito & Histórico |
| :---: | :---: |
| ![Mapa Interativo & ISP](docs/assets/01-mapa-isp.png) | ![Detalhe do Defeito](docs/assets/02-detalhe-defeito.png) |
| Corredor com trechos coloridos por ISP, marcadores e filtros por classe, status e severidade. | Foto com bounding boxes, severidade, coordenadas copiáveis e histórico de observações. |

| 3. Revisão Humana (HITL) | 4. Inferência ao Vivo (ONNX Runtime) |
| :---: | :---: |
| ![Revisão HITL](docs/assets/03-revisao-hitl.png) | ![Testar Imagem](docs/assets/04-testar-imagem.png) |
| Fila de incerteza com atalhos de teclado (`A`, `R`, `1`–`4`) para curadoria e exportação COCO. | Teste imediato em imagens reais com seleção de detector, limiar de confiança e overlay em canvas. |

</details>

<!-- TABLE OF CONTENTS -->
<details>
  <summary><strong>Sumário</strong></summary>
  <ol>
    <li>
      <a href="#sobre-o-projeto">Sobre o Projeto</a>
      <ul>
        <li><a href="#principais-funcionalidades">Principais Funcionalidades</a></li>
        <li><a href="#tecnologias-utilizadas">Tecnologias Utilizadas</a></li>
      </ul>
    </li>
    <li>
      <a href="#como-comecar">Como Começar</a>
      <ul>
        <li><a href="#pre-requisitos">Pré-requisitos</a></li>
        <li><a href="#instalacao">Instalação</a></li>
        <li><a href="#variaveis-de-ambiente">Variáveis de Ambiente</a></li>
      </ul>
    </li>
    <li><a href="#uso">Uso</a></li>
    <li><a href="#estrutura-do-projeto">Estrutura do Projeto</a></li>
    <li><a href="#contribuicao">Contribuição</a></li>
    <li><a href="#licenca">Licença</a></li>
    <li><a href="#contato">Contato</a></li>
  </ol>
</details>

---

## Sobre o Projeto

O **asfalto** (com interface web **ViaSight**) é uma plataforma ponta a ponta para inspeção georreferenciada de pavimentos asfálticos a partir de imagens com GPS, vídeos MP4+GPX ou coleta via Mapillary. Cada frame passa por verificação de qualidade (foco, brilho e saturação) e anonimização de privacidade (`roi_crop` ou `egoblur`) antes de ser processado pelo pipeline **ONNX Runtime** com validação automática de licenças (`ALLOWED_MODEL_LICENSES`, bloqueando modelos AGPL por padrão em tempo de execução).

As detecções (`D00` trinca longitudinal, `D10` trinca transversal, `D20` trinca jacaré e `D40` buraco) são persistidas no **PostgreSQL/PostGIS** (SRID 4326) e consolidadas na finalização da inspeção por meio de clusterização espaço-temporal intra-inspeção, mesclagem entre inspeções próximas (KNN/GIST em 5 m) e fatiamento em trechos de 50 m para cálculo do **ISP (Índice de Saúde do Pavimento)**. Observações com confiança incerta vão automaticamente para a fila de revisão **Human-in-the-Loop (HITL)** e podem ser exportadas em formato **GeoJSON** ou **COCO ZIP** para novo treinamento.

> [!NOTE]
> O **ISP (0–100)** calculado pelo `asfalto` é uma heurística proprietária configurada em `configs/isp.yaml` (`good >= 80`, `fair >= 50`, `poor < 50`) e **não** substitui o PCI ASTM D6433 nem levantamentos de campo IGG/DNIT.

### Principais Funcionalidades

- **Mapa Interativo & ISP (`Mapa & ISP`):** visualização vetorial com MapLibre GL JS + OpenFreeMap, trechos de 50 m coloridos por saúde do pavimento, filtros por classe/status/severidade e exportação GeoJSON.
- **Inventário & Histórico de Defeitos:** painel lateral do corredor com resumo de ISP médio, busca/ordenação e gaveta de detalhes com foto em overlay, coordenadas e observações deduplicadas.
- **Revisão Humana (`Revisão HITL`):** fila de incerteza com atalhos de teclado (`A` aceitar, `R` rejeitar, `1`–`4` reclassificar) que retroalimenta o ciclo de curadoria e exportação COCO.
- **Inferência ao Vivo (`Testar Imagem`):** upload ou seleção de amostras rodoviárias (BR-DNIT e RDD2022) com troca de detector, controle de limiar de confiança e renderização instantânea das bounding boxes em canvas (`Overlay`, `Original` e `Lado a lado`).
- **Isolamento de Licenças & MLOps:** integração opcional com **MLflow** para registro/carregamento de modelos, `model_card.json` com SPDX e SHA-256, e isolamento estrito de baselines AGPL (`third_party/ultralytics/`).

### Tecnologias Utilizadas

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

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

---

## Como Começar

### Pré-requisitos

- **Python** `3.12` (`.python-version`) gerenciado com [uv](https://docs.astral.sh/uv/)
- **Node.js** `22.x` (`frontend/package.json`) para o console Next.js
- **Docker** + Docker Compose para os serviços locais de PostGIS (`17-3.5`) e MLflow

### Instalação

```bash
git clone https://github.com/alissonpef/road_inspection_gis.git
cd road_inspection_gis

# Copie o template de variáveis de ambiente
cp .env.example .env

# Instale o ambiente Python travado (runtime + ferramentas de desenvolvimento)
uv sync --locked

# Extras opcionais para treino/exportação em GPU ou inferência CUDA
uv sync --locked --extra train
uv sync --locked --extra gpu

# Instale as dependências do frontend
npm --prefix frontend ci
```

### Variáveis de Ambiente

Todas as configurações são validadas em `src/asfalto/config.py` e documentadas com valores padrão em [`.env.example`](.env.example):

| Grupo | Variáveis | Obrigatória |
| :--- | :--- | :--- |
| **Banco & MLflow** | `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT`, `DATABASE_URL`, `MLFLOW_DB_PASSWORD`, `MLFLOW_TRACKING_URI` | Sim (padrões locais inclusos) |
| **Modelos & Licenças** | `MODEL_SOURCE` (`local` \| `mlflow`), `MODELS_DIR`, `MODELS_CACHE_DIR`, `MODELS_VARIANTS_DIR`, `EGOBLUR_MODELS_DIR`, `ALLOWED_MODEL_LICENSES`, `ALLOW_AGPL` | Não |
| **API & Uploads** | `API_KEY`, `API_PORT`, `CORS_ORIGINS`, `DEFAULT_API_URL`, `MAX_IMAGE_UPLOAD_MB`, `MAX_VIDEO_UPLOAD_MB` | Não |
| **Inferência, Privacidade & Geo** | `PRIVACY_MODE` (`none` \| `roi_crop` \| `egoblur`), `ROI_TOP_RATIO`, `ORT_THREADS`, `SKIP_UNUSABLE`, `AUTO_ACCEPT_THRESHOLD`, `JPEG_PERSIST_QUALITY`, `REVIEW_UNCERTAIN_MIN`, `REVIEW_UNCERTAIN_MAX`, `OSM_SNAP_RADIUS_M`, `MAP_ATTRIBUTION`, `FRAMES_DIR`, `CONFIGS_DIR` | Não |
| **Frontend (`frontend/`)** | `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_MAP_STYLE_URL` | Não |

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

---

## Uso

### Subindo a stack com Docker Compose

```bash
# Subir PostGIS, MLflow e FastAPI
docker compose --env-file .env -f docker/compose.yml up -d db mlflow api

# Subir o console web Next.js (profile frontend)
docker compose --env-file .env -f docker/compose.yml --profile frontend up -d frontend
```

Verifique a prontidão da API e popule uma rota de demonstração (ex.: Av. Paulista com amostras reais):

```bash
bash scripts/wait_ready.sh 60 http://localhost:8000/ready
uv run python -m asfalto.ingest.seed --api http://localhost:8000 --n 13 --spacing-m 40 --route configs/demo/route_demo.geojson --images-dir frontend/public/samples --name "Demo Paulista"
```

### Desenvolvimento local e verificação

Todas as tarefas são executadas via `poethepoet`:

```bash
# API FastAPI com reload automático
uv run poe dev

# Aplicar migrações Alembic
uv run poe migrate

# Frontend Next.js em modo desenvolvimento (http://localhost:3000)
npm --prefix frontend run dev

# Verificação completa (lint, mypy --strict, pytest com cobertura >= 80%, audit e checks do frontend)
uv run poe check
```

Comandos individuais úteis:

- `uv run poe format` — Formata código Python e aplica correções seguras do Ruff
- `uv run poe lint` — Executa `ruff check` e `ruff format --check`
- `uv run poe typecheck` — Executa `mypy --strict` em `src/`
- `uv run poe test` — Executa testes unitários offline com cobertura de branch >= 80%
- `uv run poe audit` — Executa `vulture`, `deptry` e `pip-audit`
- `uv run poe bench -- --help` — Executa benchmarks de latência/throughput do ONNX Runtime
- `uv run python -m asfalto.ingest.mapillary --help` — Ingere imagens do Mapillary por bbox WGS84
- `uv run python -m asfalto.geo.osm_import --help` — Importa segmentos viários do OSM/GeoJSON

Testes de integração que exigem PostGIS rodam com `pytest -m integration` (automatizados em `.github/workflows/integration.yml`).

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

---

## Estrutura do Projeto

```text
├── configs/                # Alembic, classes, severidade, qualidade, ISP, splits e configs de treino (YAML)
├── docker/                 # Dockerfiles multi-stage e compose stack (PostGIS, MLflow, API, Frontend)
├── docs/
│   ├── adr/                # Architecture Decision Records (0001..0007)
│   ├── assets/             # Capturas de tela e slideshow GIF usados no README
│   ├── benchmarks/         # Comparativos de modelos detectores
│   ├── guides/             # Guias de datasets e modelos
│   └── architecture.md     # Mapa de módulos e fluxo ponta a ponta
├── frontend/               # Console web ViaSight em Next.js 15 + MapLibre GL JS (ADR 0006)
├── scripts/                # Utilitários shell e scripts de preparo/treino DGX
├── src/asfalto/            # Pacote principal (api, geo, inference, db, ingest, data, eval, export, mlops, privacy, quality, training, bench)
├── tests/                  # Testes unitários, de integração e fixtures sintéticas compactas
├── third_party/            # Baseline AGPL isolado (ultralytics)
├── AGENTS.md               # Regras de engenharia e ponteiros de contexto para agentes
├── CLAUDE.md               # Ponteiro para AGENTS.md (Claude Code)
├── MODEL_CARD.md           # Card do modelo asfalto-detector
├── THIRD_PARTY_LICENSES.md # Registro de licenças de terceiros
├── .env.example            # Template de variáveis de ambiente
├── LICENSE                 # Licença Apache 2.0
└── README.md               # Documentação principal do projeto
```

### Configuração de Agentes (Antigravity & Claude Code)

- **Antigravity (AGY):** descobre `AGENTS.md` e skills automaticamente.
- **Claude Code:** lê `CLAUDE.md` (`@AGENTS.md`) automaticamente. Caso utilize `.agents/skills/`, você pode criar um link local (ignorado pelo Git):

```powershell
# Windows (PowerShell — Junction, sem necessidade de admin)
New-Item -ItemType Directory -Force .claude | Out-Null
New-Item -ItemType Junction -Path .claude\skills -Target (Resolve-Path .agents\skills)
```

```bash
# macOS / Linux
mkdir -p .claude && ln -s ../.agents/skills .claude/skills
```

### Documentação Adicional

- [Arquitetura](docs/architecture.md)
- [ADRs](docs/adr/0001-rdd2022-official-train-split.md)
- [Guia de Datasets e Modelos](docs/guides/datasets_and_models.md)
- [Benchmarks de Comparação](docs/benchmarks/det_comparison.md)
- [Model Card](MODEL_CARD.md)
- [Licenças de Terceiros](THIRD_PARTY_LICENSES.md)
- [Changelog](CHANGELOG.md)

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

---

## Contribuição

Contribuições são bem-vindas. Siga o fluxo abaixo:

1. Faça um fork do projeto
2. Crie sua branch de feature (`git checkout -b feature/sua-feature`)
3. Rode `uv run poe check` para garantir que lint, tipagem, testes, auditoria e frontend passem 100%
4. Faça o commit das suas alterações (`git commit -m 'feat: add xyz support'`)
5. Envie para sua branch (`git push origin feature/sua-feature`)
6. Abra um **Pull Request**

### Contribuidores

<a href="https://github.com/alissonpef/road_inspection_gis/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=alissonpef/road_inspection_gis" alt="Contribuidores do Projeto" />
</a>

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

---

## Licença

Distribuído sob a licença **Apache 2.0**. Consulte [`LICENSE`](LICENSE) para mais informações.

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

---

## Contato

**Álisson Pereira Ferreira**

- Email: [alissonpef@gmail.com](mailto:alissonpef@gmail.com)
- LinkedIn: [linkedin.com/in/alisson-pereira-ferreira](https://www.linkedin.com/in/alisson-pereira-ferreira/)
- GitHub: [@alissonpef](https://github.com/alissonpef)

Repositório: [https://github.com/alissonpef/road_inspection_gis](https://github.com/alissonpef/road_inspection_gis)

<p align="right">(<a href="#readme-top">voltar ao topo</a>)</p>

---

Feito com ❤️ por **Alisson Pereira**.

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
