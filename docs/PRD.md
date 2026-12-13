# PRD + Technical Spec — Inspeção de Infraestrutura Viária + GIS (Asfalto e Rodovias)

| Campo | Valor |
|---|---|
| Codinome | `asfalto` (pacote Python `asfalto`, repositório GitHub `alissonpef/road_inspection_gis`) |
| Versão do documento | 1.0 — 2026-12-13 |
| Modelo de execução | Spec-Driven Development: agentes de código executam **uma fase por vez** (Seção 8) e só avançam quando **todos** os critérios de aceite da fase passam |
| Restrições invioláveis | Custo R$ 0 · DGX só para treino/export · serviço roda local (CPU ou GPU modesta) · CI sem GPU e sem datasets grandes |
| Idioma do código | Identificadores em inglês; docs/README em pt-BR |

### Convenções deste documento
- **[VERIFICADO]**: fato conferido na web em 2026-12-13 (fonte na Seção 10).
- **[NÃO VERIFICADO]**: não foi possível confirmar; o agente deve confirmar antes de depender disso.
- **[META PRÓPRIA]**: alvo definido por este PRD, não é número publicado.
- **[PUBLICADO]**: número reportado por terceiros, com fonte. Não é diretamente comparável com nossos splits salvo indicação.
- Palavras normativas: **DEVE** (obrigatório), **NÃO DEVE** (proibido), **PODE** (opcional).
- Prioridades: **P0 = MVP** (Fase 1), **P1 = v1** (Fase 2/3), **P2 = v2** (pós-roadmap, opcional).

---

## 1. Visão de Produto & Escopo

### 1.1 Problema
Prefeituras, concessionárias e órgãos rodoviários (no Brasil, p.ex. DNIT/DERs e secretarias municipais de obras) ainda inspecionam pavimento majoritariamente por vistoria visual manual ou por veículos instrumentados caros. O resultado é: (a) levantamentos pouco frequentes; (b) cadastro de defeitos sem coordenada confiável; (c) nenhuma série histórica comparável para priorizar manutenção (tapa-buraco vs. recapeamento); (d) baixa confiança em classificações automáticas sem revisão humana.

### 1.2 Usuário-alvo
| Persona | Necessidade | Como usa o produto |
|---|---|---|
| **Gestor(a) de manutenção viária** (prefeitura/concessão) | Saber *onde* estão os piores trechos e *como evoluem* | Mapa de saúde (ISP por trecho), filtros por classe/severidade/data, export GeoJSON |
| **Técnico(a) revisor(a)** (HITL) | Validar rapidamente o que a IA detectou | Fila de revisão: aceitar/rejeitar/reclassificar detecções |
| **Operador(a) de coleta** | Gravar a via com celular/dashcam e subir os dados | Upload de fotos com EXIF GPS ou vídeo + trilha GPX |
| **Engenheiro(a) de ML** (o próprio autor) | Treinar, comparar e promover modelos com rastreabilidade | DGX → bundle ONNX → MLflow Registry → API |

### 1.3 Proposta de valor
Produto **end-to-end, open-source e de custo zero** que transforma imagens de via (celular/dashcam/Mapillary) em um **mapa georreferenciado de defeitos e de saúde do pavimento**, com **histórico por defeito**, **validação humana** e **modelos com licença limpa** (Apache-2.0 por padrão) rodando em **CPU** via ONNX Runtime.

### 1.4 In-Scope (o que o produto FAZ)
1. Detecção de defeitos em imagens RGB de câmera frontal/veicular: trinca longitudinal, trinca transversal, trinca jacaré (couro de jacaré), buraco (panela). **Remendo** é classe P1 condicionada a dados (ver 3.4 e R-11).
2. Segmentação semântica de **pista (área trafegável)**, trinca e buraco, usada para (a) descartar detecções fora da pista e (b) estimar fração danificada da pista.
3. Controle de qualidade de imagem (blur, sub/superexposição) com descarte/flag de frames inúteis.
4. Privacidade: borrar rostos e placas antes de persistir imagens capturadas pelo usuário (P1; no MVP, recorte de ROI da pista + flag `privacy_blurred=false`).
5. Georreferenciamento por EXIF GPS, por trilha GPX + timestamp, por metadados Mapillary, ou **sintético** (rotulado como tal) para demonstração com datasets sem GPS.
6. Deduplicação de detecções do mesmo defeito em frames consecutivos e entre inspeções (histórico).
7. Índice de Saúde do Pavimento (**ISP**, índice próprio 0–100) por trecho de 50 m.
8. API REST (FastAPI) + PostGIS + export GeoJSON + dashboard de mapa (P1).
9. Human-in-the-Loop: fila de revisão, decisões auditáveis, export do conjunto revisado para re-treino (P1).
10. MLOps: tracking e registry no MLflow; comparação de modelos; benchmark PyTorch vs ONNX Runtime FP32/FP16/INT8.

### 1.5 Out-of-Scope / Anti-Goals (NÃO fazer)
| # | Anti-goal | Motivo |
|---|---|---|
| AG-01 | **Não** calcular PCI oficial (ASTM D6433) nem IGG/DNIT normativo | Exigem medição de área/extensão em campo e levantamento normatizado; o ISP é um índice próprio e DEVE ser rotulado como tal |
| AG-02 | **Não** medir profundidade de buraco nem largura de trinca em mm | Requer calibração/estéreo/LiDAR; fora do custo zero |
| AG-03 | **Não** fazer inferência em tempo real embarcada no veículo, app mobile nativo ou edge (Jetson etc.) | Inflaria o escopo; upload em lote cobre o caso de uso |
| AG-04 | **Não** hospedar nenhum serviço na DGX | Restrição do usuário |
| AG-05 | **Não** usar Celery/Redis/Kafka/Kubernetes | `BackgroundTasks` + tabela `jobs` no Postgres bastam para o volume previsto |
| AG-06 | **Não** construir ferramenta de anotação do zero | Revisão HITL é aceitar/rejeitar/reclassificar; anotação de caixas novas é feita em ferramenta externa open-source (p.ex. CVAT/Label Studio) se necessário |
| AG-07 | **Não** usar datasets "non-commercial" (Cityscapes, DeepCrack, CFD) para treinar o **modelo servido** | Mantém a cadeia de licenças limpa; podem ser usados só como benchmark acadêmico, isolados |
| AG-08 | **Não** colocar LLM/VLM no caminho crítico da inferência | Latência, cota e privacidade; VLM é P2 opcional (triagem assistida) |
| AG-09 | **Não** implementar autenticação de usuários completa (OAuth/RBAC) | MVP usa `X-API-Key` simples para rotas de escrita |
| AG-10 | **Não** fazer map-matching avançado (HMM/OSRM) | MVP usa trajetória própria; v1 usa snap simples por distância a segmentos importados |
| AG-11 | **Não** treinar mais de 3 famílias de detector e 3 de segmentador | Evita explosão combinatória de experimentos |

---

## 2. Benchmark de Mercado & Projetos Open-Source Existentes

| # | Produto/Repo | Tipo | O que faz bem | Lacunas técnicas (para nós) | Como `asfalto` se diferencia |
|---|---|---|---|---|---|
| 1 | **Vaisala RoadAI** ([vaisala.com](https://www.vaisala.com/en/blog/2023-01/how-road-condition-analysis-computer-vision-changing-cities-and-transportation-departments)) | Comercial (SaaS) | Vídeo de smartphone; Vaisala afirma detectar **11 tipos de defeito** e calcular **PCI por trecho**; interface de mapa e export para GIS/gestão de ativos [VERIFICADO — material de marketing do fornecedor; sem benchmark independente] | Fechado, pago, modelos e métricas não auditáveis; sem dados abertos | Pipeline e métricas abertas e reprodutíveis; avaliação explícita em domínio brasileiro |
| 2 | **RoadBotics → Michelin (Mobility Intelligence / DDi "Safer Roads")** ([CMU news](https://www.cs.cmu.edu/news/2022/michelin-acquires-roadbotics)) | Comercial | Smartphone + IA para avaliar asfalto/concreto; adquirida pela Michelin em 07/2022; mapeou infraestrutura para ~250 governos [VERIFICADO — imprensa] | Produto integrado a dados de condução Michelin; fechado; estado atual pós-2022 **não verificado** | Foco em defeito individual com histórico + HITL, sem dependência de telemetria proprietária |
| 3 | **vialytics** ([vialytics.de](https://www.vialytics.de/en/system)) | Comercial (municípios) | Celular no para-brisa tira foto a cada ~4 m; IA com **15 classes**; anonimiza rostos/placas (LGPD/DSGVO-like); app de ordens de serviço georreferenciadas [VERIFICADO — site/app store] | Fechado; nº de clientes varia por fonte (300 a 1000+ municípios) | Mesmo fluxo (foto periódica + anonimização + mapa) com stack aberta e custo zero; workflow HITL explícito |
| 4 | **sekilab/RoadDamageDetector** ([GitHub](https://github.com/sekilab/RoadDamageDetector)) | Repo/dataset acadêmico | Fonte oficial do RDD2018/2020/2022; links de download por país; classes D00/D10/D20/D40; imagens CC BY-SA 4.0; modelos pré-treinados só para versões antigas (SSD/TF) [VERIFICADO] | É um dataset + modelos legados; sem GIS, sem API, sem histórico | Usamos como fonte de dados; adicionamos produto GIS completo |
| 5 | **oracl4/RoadDamageDetection** ([GitHub](https://github.com/oracl4/RoadDamageDetection)) | Repo demo | App Streamlit com YOLOv8 (Ultralytics) treinado em RDD2022; imagem/vídeo/webcam [VERIFICADO] | Sem georreferenciamento, sem DB, sem MLOps; README admite lentidão em vídeo; herda AGPL-3.0 do Ultralytics | Detector com licença permissiva, ONNX otimizado, PostGIS, dedup e histórico |
| 6 | **iWatchRoad** (arXiv 2508.10945, [arxiv.org](https://arxiv.org/abs/2508.10945)) | Acadêmico | Pipeline ponta a ponta: YOLO (Ultralytics) em >7.000 frames de dashcam na Índia; **OCR do timestamp do vídeo sincronizado com log GPS** para geotag; mapa web sobre OSM [VERIFICADO] | Código-fonte não linkado explicitamente; licença do dataset não declarada; sem HITL/registry | Reaproveitamos a ideia de sincronizar timestamp↔GPX (sem OCR no MVP, via metadados do arquivo); adicionamos HITL, histórico e licenças limpas |

**Lacunas que o mercado aberto não cobre (= diferenciais concretos):**
1. Nenhum repo aberto verificado combina **detecção + segmentação de pista + PostGIS + histórico por defeito + HITL + registry**.
2. Repos populares usam Ultralytics (AGPL-3.0); `asfalto` serve por padrão **RF-DETR (Apache-2.0)** e trata Ultralytics como baseline isolado.
3. **Avaliação em domínio brasileiro** com dataset aberto CC BY 4.0 (DNIT) — nenhum dos repos acima reporta isso.
4. **Inferência CPU-first** com metas de latência mensuráveis e benchmark FP32/FP16/INT8 versionado no MLflow.

---

## 3. Datasets Públicos & Fontes de Dados (Verificados)

### 3.1 Inventário

| ID | Dataset / Fonte | URL / ID exato | Tamanho aprox. | Licença | Formato / Classes | Limitações | Uso |
|---|---|---|---|---|---|---|---|
| D1 | **RDD2022** (CRDDC'2022) | [figshare 21431547](https://figshare.com/articles/dataset/RDD2022_-_The_multi-national_Road_Damage_Dataset_released_through_CRDDC_2022/21431547) e [sekilab/RoadDamageDetector](https://github.com/sekilab/RoadDamageDetector); paper [arXiv:2209.08538](https://arxiv.org/abs/2209.08538) | **47.420 imagens**, 6 países (JP, IN, CZ, NO, US, CN), **>55.000 instâncias** [VERIFICADO]. Arquivos por país: Japan 1022,9 MB; India 502,3 MB; Czech 245,2 MB; **Norway 9,9 GB**; United States 423,8 MB; China MotorBike 183,1 MB; China Drone 152,8 MB (só train) [VERIFICADO no README] | **CC BY-SA 4.0** (imagens, conforme README sekilab) [VERIFICADO]. A página do figshare retornou 403 e não pôde ser lida diretamente | PASCAL VOC XML (.jpg + .xml). Classes centrais: **D00** trinca longitudinal, **D10** transversal, **D20** jacaré, **D40** buraco; alguns subsets têm D43/D44 (sinalização apagada) e D50 (tampa de bueiro) [VERIFICADO]. Instâncias no train público: D00 26.016; D10 11.830; D20 10.617; D40 6.544 [VERIFICADO, tabela do paper] | Sem GPS (não mencionado) [VERIFICADO: ausência no README]. Rótulos de teste públicos: **[NÃO VERIFICADO]** → assumir que só o train é rotulado e criar split próprio. Desbalanceamento (D40 ≈ 12% das instâncias). Domain shift entre países/câmeras. Rostos/placas borrados por inspeção visual [VERIFICADO]. ShareAlike: derivados do dataset devem manter CC BY-SA | **MVP**: JP+IN+CZ+US (+China MotorBike), ≈2,4 GB. **v1**: + Norway (alta resolução, 9,9 GB). China Drone: **excluir** (ponto de vista aéreo) |
| D2 | **Cracks and Potholes in Road Images** (Brasil, DNIT) | Mendeley Data DOI [10.17632/t576ydh9v8.4](https://data.mendeley.com/datasets/t576ydh9v8/4); espelho [Dataset Ninja](https://datasetninja.com/cracks-and-potholes-in-road) | **2.235 imagens** de rodovias do ES, RS e DF (2014–2017), do Veículo de Diagnóstico Rodoviário do DNIT; ~197 MB (versão Supervisely); amostras ~1024×640 px [VERIFICADO] | **CC BY 4.0** [VERIFICADO] | 3 máscaras PNG binárias por imagem: **road (faixa), crack, pothole**. Objetos: road 2.235; cracks 1.921; pothole 564 [VERIFICADO] | Sem splits predefinidos; frames de vídeo (risco de vazamento entre splits); máscara de trinca **não distingue** longitudinal/transversal/jacaré; sem GPS (não mencionado) | **MVP**: treino/val/teste do **segmentador** (road/crack/pothole) + **teste de domínio BR** do detector (bboxes derivadas das máscaras) |
| D3 | **BR-AsPaveDam** (pavimento urbano BR) | Zenodo DOI [10.5281/zenodo.16291115](https://doi.org/10.5281/zenodo.16291115); paper SBC ([sol.sbc.org.br](https://sol.sbc.org.br/index.php/ssv/article/download/39495/39267)) | 2.167 imagens, 3.918 defeitos anotados com bbox por especialistas seguindo diretrizes DNIT (segundo resumo de busca) — **[NÃO VERIFICADO]** (Zenodo retornou HTTP 500; o PDF lido não traz os números) | **[NÃO VERIFICADO]** | bbox; classes **[NÃO VERIFICADO]** | Licença e classes desconhecidas | **v1 condicional**: só entra se licença ∈ {CC BY, CC BY-SA, CC0, MIT, Apache}; alto valor para domínio urbano BR e possivelmente para "remendo" |
| D4 | **CRACK500** | [fyangneil/pavement-crack-detection](https://github.com/fyangneil/pavement-crack-detection) (links Google Drive/OneDrive/Baidu no README) | 500 imagens com máscara de trinca, split 250/50/200 (fontes secundárias) | **Sem licença declarada** (README só pede citação) [VERIFICADO: ausência] | Máscara binária de trinca | Licença indefinida → tratar como "somente pesquisa" | **v2 opcional**: benchmark de segmentação de trinca; **não** usar no modelo servido |
| D5 | **DeepCrack** | [yhlleo/DeepCrack](https://github.com/yhlleo/DeepCrack) | 537 imagens, 544×384 | **Uso restrito a pesquisa não comercial e educação** (README) [VERIFICADO] | Máscara binária | Non-commercial | **v2 opcional**: só benchmark acadêmico isolado (AG-07) |
| D6 | **CrackForest (CFD)** | [cuilimeng/CrackForest-dataset](https://github.com/cuilimeng/CrackForest-dataset) | 118 imagens 480×320 (iPhone 5, Pequim) | **Non-commercial research only** (README) [VERIFICADO via espelho] | Máscara de trinca | Minúsculo; non-commercial | **v2 opcional**: só benchmark (AG-07) |
| D7 | **GAPs** (German Asphalt Pavement Distress) | TU Ilmenau (`tu-ilmenau.de/neurob/data-sets-code/gaps/`), pacote PyPI `gaps-dataset` | 1.969 imagens em escala de cinza (2017) → 2.468 imagens 1920×1080 (2019); classes incluem trincas, buracos, **remendo embutido/aplicado**, juntas abertas; ~89,7% das imagens são pavimento intacto [VERIFICADO via papers] | **[NÃO VERIFICADO]** (exige registro) | Patches/rótulos próprios | Câmera top-down especializada, cinza → forte domain shift | **v2 condicional** para classe remendo |
| D8 | **Mapillary API v4** | [mapillary.com/developer/api-documentation](https://www.mapillary.com/developer/api-documentation) | Imagens de rua mundiais via API | Imagens **CC BY-SA** salvo indicação contrária; Termos admitem exceções (p.ex. CC BY-NC-SA) [VERIFICADO] | Campos: `geometry`, `computed_geometry` (GeoJSON Point), `captured_at` (ms), `compass_angle`, `thumb_1024_url`, `thumb_2048_url`, `thumb_original_url`, `sequence`. Busca `GET https://graph.mapillary.com/images?bbox=...` com bbox **< 0,01 grau²**, `limit` ≤ 5000; 10.000 req/min em busca; token obrigatório [VERIFICADO] | Sem rótulos; qualidade/câmera variada; atribuição obrigatória "Images from Mapillary, CC BY-SA, by @username" | **MVP (demo geo real)**: 200–500 imagens de 1 bairro BR, sem rótulo → inferência + HITL. **v1**: conjunto de teste BR rotulado via HITL |
| D9 | **KartaView** | [wiki OSM KartaView](https://wiki.openstreetmap.org/wiki/KartaView) | Imagens de rua | **CC BY-SA 4.0** [VERIFICADO] | API exige conta + chave; rate limits não documentados [VERIFICADO] | Documentação oficial da API não localizada | **v2** alternativa ao Mapillary |
| D10 | **Mapillary Vistas** | — | 25k imagens segmentadas | Gratuito para pesquisa; **uso comercial requer licença paga** [VERIFICADO via imprensa 2017/paper] | Segmentação de cena | Restrição comercial | **Não usar** (D2 já fornece máscara de pista) |
| D11 | **Cityscapes** | [cityscapes-dataset.com/license](https://www.cityscapes-dataset.com/license/) | — | **Non-commercial**, proíbe redistribuição, exige registro [VERIFICADO] | — | — | **Excluído** (AG-07) |
| D12 | **Pothole datasets Roboflow Universe/Kaggle** | p.ex. espelhos em `universe.roboflow.com` | Centenas a poucos milhares de imagens | **Varia por uploader** (CC BY 4.0, MIT, PD…); são re-uploads de terceiros; páginas Roboflow retornaram 403 → **[NÃO VERIFICADO]** individualmente | YOLO/COCO export | Duplicatas entre si e com RDD; licença declarada pelo uploader pode não ser a original | **v1 opcional** para reforçar D40; só entra com licença registrada em `data/sources.yaml` |
| D13 | **Five-class road damage dataset** (IEEE DataPort) | [ieee-dataport.org/documents/five-class-road-damage-dataset](https://ieee-dataport.org/documents/five-class-road-damage-dataset) | 460 imagens, 5 classes incl. pothole, formato YOLOv8 | CC BY 4.0 (segundo snippet de busca) — **[NÃO VERIFICADO]** na página | YOLO | Pequeno; IEEE DataPort pode exigir login | **v2 opcional** |

### 3.2 Decisão MVP vs v1
| Tarefa | MVP (Fase 1) | v1 (Fase 2) |
|---|---|---|
| Detecção (4 classes) | **D1 RDD2022** subset JP+IN+CZ+US+CN-MotorBike | + Norway; + D12/D3 se licença ok; + revisões HITL |
| Segmentação (road/crack/pothole) | **D2 Brasil DNIT** | + imagens Mapillary BR rotuladas via HITL (máscara opcional) |
| Teste de domínio BR (detecção) | D2 (bbox derivada de máscara, nível super-classe) | + D3 se licença ok; + "BR-Mapillary-test" (≥ 300 imagens revisadas) |
| Georreferenciamento real | Mapillary (D8) em 1 bairro BR + fotos próprias com EXIF | + vídeo próprio + GPX |
| Remendo (`patch`) | **desabilitado** | habilitado somente se ≥ 300 instâncias com licença ok (D3/D7/HITL) |

### 3.3 Mapeamento de classes (canônico)
Taxonomia interna em dois níveis. Arquivo versionado: `configs/classes.yaml`.

| `canonical_id` | Classe canônica | Super-classe | RDD2022 | D2 Brasil (máscara) | D12 Pothole | Peso ISP `w_c` [META PRÓPRIA] |
|---|---|---|---|---|---|---|
| 0 | `crack_longitudinal` | `crack` | D00 | — (vai para `crack`) | — | 1,0 |
| 1 | `crack_transverse` | `crack` | D10 | — | — | 1,0 |
| 2 | `crack_alligator` | `crack` | D20 | — | — | 3,0 |
| 3 | `pothole` | `pothole` | D40 | `pothole` | `pothole`/`Pothole` | 5,0 |
| 4 | `patch` (P1, desabilitada) | `patch` | — | — | — | 2,0 |
| — | ignorar | — | D43, D44, D50, outras | — | outras | — |

Regras:
1. Classes não mapeadas são **descartadas** (não viram background implícito nas métricas — imagens que ficarem sem anotação são mantidas como negativas apenas se a imagem original não tinha nenhuma anotação descartada; caso contrário são **removidas** para evitar falsos negativos rotulados).
2. Avaliação no D2 é feita no nível **super-classe** (`crack`, `pothole`): predições finas são colapsadas para a super-classe.
3. Conversão de máscara D2 → bbox: componentes conexos (OpenCV `connectedComponentsWithStats`, 8-conectividade), descartar componentes com área < 0,05% da imagem; trincas: dilatação 5×5 antes de componentes para unir fragmentos.
4. Segmentação semântica (D2) com 4 classes por prioridade de pixel: `pothole(3) > crack(2) > road(1) > background(0)`.

### 3.4 Estratégia de georreferenciamento
Todo frame tem `geo_source ∈ {exif, gpx, mapillary, manual, synthetic}` persistido e exposto no GeoJSON. Camadas do mapa **NÃO DEVEM** misturar `synthetic` com fontes reais por padrão (filtro `include_synthetic=false`).

| Fonte | Como obter coordenadas | Precisão esperada | Fase |
|---|---|---|---|
| `exif` | Ler `GPSLatitude/GPSLongitude/GPSImgDirection/DateTimeOriginal` (Pillow) de fotos de celular | 3–10 m típico de GPS de celular **[NÃO VERIFICADO, valor de referência]** | P0 |
| `mapillary` | `computed_geometry` (fallback `geometry`), `compass_angle`, `captured_at` | depende do upload | P0 |
| `gpx` | Vídeo + trilha GPX (app de GPS gratuito no celular). Frames amostrados a cada `sample_every_m` (padrão 5 m) ou 2 fps; posição por **interpolação linear no tempo** entre pontos GPX; offset de relógio `clock_offset_s` configurável | idem GPS + erro de sincronização | P1 |
| `manual` | Usuário informa lat/lon no upload | — | P0 |
| `synthetic` | Para imagens de D1/D2 (sem GPS): distribuir frames ao longo de uma rota `LineString` de `data/demo/route_*.geojson` (desenhada sobre OSM, ODbL) com espaçamento fixo via `shapely.LineString.interpolate(distance)`; `heading` = azimute do segmento | N/A (simulado) | P0 (demo) |

**Posição do defeito** (não da câmera): MVP usa a posição da câmera (`defect_geom = camera_geom`, erro documentado). P1: projeção para frente com homografia de solo plano configurável (`camera_height_m`, `pitch_deg`, `hfov_deg`) usando o centro inferior da bbox, deslocando o ponto ao longo do `heading`; limitado a 30 m.

---

## 4. Requisitos Funcionais (RF) e Não-Funcionais (RNF)

### 4.1 Requisitos Funcionais
| ID | Prioridade | Requisito |
|---|---|---|
| RF-01 | P0 | Ingerir e converter D1 (VOC XML) e D2 (máscaras PNG) para o formato canônico interno **COCO JSON** (detecção) e **PNG de índice de classe** (segmentação), aplicando `configs/classes.yaml` |
| RF-02 | P0 | Gerar splits determinísticos (seed=42) com agrupamento anti-vazamento (pHash) e manifesto com SHA-256 (`data/splits/<dataset>/manifest.json`) |
| RF-03 | P0 | Treinar detector (RF-DETR) e segmentador (U-Net) na DGX a partir de YAML de config, logando no MLflow (ou bundle offline) |
| RF-04 | P0 | Exportar modelos para ONNX (opset fixado no config) com `model_card.json` e teste de paridade PyTorch×ONNX |
| RF-05 | P0 | Registrar bundle no MLflow Model Registry local com alias `challenger`/`champion` |
| RF-06 | P0 | `POST /v1/predict`: inferência stateless em 1 imagem → JSON com qualidade, detecções, resumo de segmentação, tempos |
| RF-07 | P0 | `POST /v1/predict/overlay`: retorna PNG com bboxes + máscara sobreposta (OpenCV) |
| RF-08 | P0 | Avaliar qualidade da imagem (variância do Laplaciano, brilho médio, % pixels saturados) e marcar `is_usable` |
| RF-09 | P0 | Criar inspeção e enviar frames (`multipart`) com georreferência por EXIF, manual ou synthetic |
| RF-10 | P0 | Persistir frames, observações e defeitos no PostGIS (SRID 4326) |
| RF-11 | P0 | Deduplicar observações dentro de uma inspeção (mesma super-classe, ≤ `eps_m`=5 m, Δt ≤ 10 s) e fundir com defeitos existentes (≤ 5 m, mesma super-classe) → histórico |
| RF-12 | P0 | Filtrar detecções cujo centro inferior está fora da máscara de pista (flag `inside_road=false`, excluídas do ISP) |
| RF-13 | P0 | Calcular ISP por trecho de 50 m da trajetória de cada inspeção |
| RF-14 | P0 | `GET /v1/defects` e `GET /v1/segments` em GeoJSON com filtro por bbox/classe/status/data |
| RF-15 | P0 | Script de demo `scripts/demo_seed.py` que popula o banco com rota sintética + imagens de fixture/D2 |
| RF-16 | P1 | Fila de revisão HITL (`GET /v1/review/queue`) e decisão (`POST /v1/review/{observation_id}`) com auditoria |
| RF-17 | P1 | Export do conjunto revisado em COCO para re-treino (`GET /v1/export/training`) |
| RF-18 | P1 | Ingestão de vídeo + GPX (job assíncrono) com amostragem por distância |
| RF-19 | P1 | Ingestão Mapillary por bbox (`python -m asfalto.ingest.mapillary --bbox ...`) com atribuição CC BY-SA persistida |
| RF-20 | P1 | Privacidade: borrar rostos/placas com EgoBlur (Apache-2.0) antes de persistir imagem/derivado |
| RF-21 | P1 | Dashboard Next.js + TypeScript + MapLibre GL JS: camadas de defeitos e trechos ISP, filtros, painel de detalhe com histórico, tela de revisão |
| RF-22 | P1 | Comparação de modelos (3 detectores, 3 segmentadores) e benchmark de runtime (PyTorch, ORT FP32/FP16/INT8) logados no MLflow |
| RF-23 | P1 | Segmentos persistentes importados de GeoJSON (p.ex. export Overpass/OSM, ODbL) e associação defeito→segmento por distância (≤ 15 m) |
| RF-24 | P1 | Status de defeito `repaired_suspected` quando uma inspeção posterior cobre o local (trajetória a ≤ 10 m) e não re-observa o defeito em 2 inspeções consecutivas |
| RF-25 | P1 | `/metrics` em formato Prometheus e logs JSON com `request_id` |
| RF-26 | P2 | Triagem assistida por VLM (Ollama local, p.ex. `qwen3-vl`) como "segunda opinião" na fila HITL, opt-in |
| RF-27 | P2 | Deploy de demo no Cloud Run (modo stateless + GeoJSON estático) |
| RF-28 | P2 | Classe `patch` habilitada (condicional a dados, ver 3.2) |

### 4.2 Requisitos Não-Funcionais
Máquina de referência local **CPU**: x86-64, ≥ 4 núcleos físicos com AVX2, 16 GB RAM. **GPU modesta**: NVIDIA com ≥ 4 GB VRAM, CUDA via NVIDIA Container Toolkit. Todos os alvos abaixo são **[META PRÓPRIA]**.

| ID | Prioridade | Requisito | Como medir |
|---|---|---|---|
| RNF-01 | P0 | **Latência CPU**: `POST /v1/predict` (imagem 1920×1080 JPEG, detector + segmentador, ORT FP32, `intra_op_num_threads=4`) **p95 ≤ 2,0 s**; com INT8 (P1) **p95 ≤ 1,2 s** | `scripts/bench_api.py --n 100 --warmup 10` |
| RNF-02 | P1 | **Latência GPU modesta** (ORT CUDA EP, FP16): p95 ≤ 250 ms | idem com `--profile gpu` |
| RNF-03 | P0 | **Memória**: contêiner `api` RSS ≤ 3 GB em CPU; VRAM ≤ 3,5 GB em GPU | `docker stats --no-stream` após bench |
| RNF-04 | P0 | **Startup**: `/ready` = 200 em ≤ 30 s com modelos em cache | `scripts/wait_ready.sh` |
| RNF-05 | P0 | **Reprodutibilidade**: `uv.lock` commitado; seeds fixas; manifesto de split com SHA-256; re-treino com mesmo config/seed reproduz mAP@50 de validação com variação ≤ ±1,5 p.p. | 2 runs na DGX comparadas no MLflow |
| RNF-06 | P0 | **Reprodutibilidade de serviço**: `docker compose up -d` em máquina limpa sobe db+mlflow+api sem passos manuais além de `.env` (copiado de `.env.example`) | Critério de aceite Fase 1 |
| RNF-07 | P0 | **Paridade ONNX**: FP32 com `max_abs_diff ≤ 1e-3` em saídas brutas (boxes/logits) em 20 imagens; queda de mAP@50 ≤ 0,5 p.p. (FP32), ≤ 1,5 p.p. (FP16), ≤ 3,0 p.p. (INT8) | `tests/model/test_onnx_parity.py` (marcado `slow`) |
| RNF-08 | P0 | **Consulta espacial**: `GET /v1/defects?bbox=` com 100.000 defeitos p95 ≤ 300 ms e plano com `Index Scan`/`Bitmap Index Scan` no índice GIST | `tests/integration/test_spatial_index.py` + `scripts/bench_spatial.py` |
| RNF-09 | P0 | **Privacidade (MVP)**: imagens persistidas apenas como recorte ROI inferior (pista) quando `PRIVACY_MODE=roi_crop`; nenhuma imagem é enviada a serviços externos | revisão de código + teste `test_privacy_roi_crop` |
| RNF-10 | P1 | **Privacidade (v1)**: com `PRIVACY_MODE=egoblur`, 100% das imagens persistidas têm `privacy_blurred=true`; recall de rosto/placa em 50 imagens de amostra revisadas manualmente ≥ 0,95 | checklist manual + teste de flag |
| RNF-11 | P0 | **Licenças**: API recusa carregar modelo cujo `model_card.license` ∉ `ALLOWED_MODEL_LICENSES` (padrão `Apache-2.0,MIT,BSD-3-Clause`) salvo `ALLOW_AGPL=true` | `tests/unit/test_model_license_guard.py` |
| RNF-12 | P0 | **CI**: pipeline ≤ 10 min, sem GPU, sem downloads > 50 MB, sem segredos | GitHub Actions |
| RNF-13 | P1 | **Cobertura** ≥ 80% de linhas em `src/asfalto` (excluindo `training/`, `data/download.py`) | `pytest --cov` |
| RNF-14 | P1 | **Observabilidade**: logs JSON (1 linha/req) com `request_id`, `route`, `status`, `latency_ms`, `model_versions`; métricas Prometheus `asfalto_inference_seconds` (histogram), `asfalto_detections_total{cls}` | teste + `curl /metrics` |
| RNF-15 | P0 | **Segurança**: rotas de escrita exigem `X-API-Key` se `API_KEY` definido; upload limitado a 15 MB e MIME `image/jpeg|image/png` (vídeo: 500 MB, P1) | testes de integração |
| RNF-16 | P0 | **Portabilidade**: roda em Linux e Windows (Docker Desktop/WSL2); paths via `pathlib` | CI Linux + smoke manual Windows |
| RNF-17 | P0 | **Throughput de lote CPU**: 200 frames (≈1 km a cada 5 m) processados em ≤ 8 min | `scripts/bench_batch.py` |

---

## 5. Arquitetura Técnica & Contratos

### 5.1 Diagrama ponta a ponta

```mermaid
flowchart LR
  subgraph DGX["NVIDIA DGX — SOMENTE treino/fine-tuning/export (nenhum serviço hospedado)"]
    A1[data/raw: RDD2022, BR-DNIT] --> A2[asfalto.data: convert + split + manifest]
    A2 --> A3[asfalto.training: RF-DETR / U-Net / baselines]
    A3 --> A4[asfalto.eval: mAP, F1, IoU, Dice]
    A4 --> A5[asfalto.export: ONNX + model_card + paridade]
    A5 --> A6[(Run bundle .tar.zst)]
  end

  A6 -- "rsync/scp (ou cliente MLflow via túnel SSH -R)" --> B1

  subgraph LOCAL["Máquina local (CPU ou GPU modesta) — docker compose"]
    B1[asfalto.mlops.import_bundle] --> B2[(MLflow Tracking + Registry\nbackend: Postgres 'mlflow'\nartifacts: volume)]
    B2 -- "models:/asfalto-detector@champion" --> C0
    subgraph API["FastAPI (onnxruntime CPU/CUDA EP)"]
      C0[Model loader + license guard] --> C3
      C1[Upload: foto/EXIF, vídeo+GPX, Mapillary] --> C2[Qualidade: Laplaciano/brilho]
      C2 --> C2b[Privacidade: ROI crop / EgoBlur]
      C2b --> C3[Detector ONNX]
      C2b --> C4[Segmentador ONNX]
      C3 --> C5[Fusão: inside_road, severidade]
      C4 --> C5
      C5 --> C6[Geo: EXIF/GPX/synthetic + projeção]
      C6 --> C7[Dedup intra-inspeção + merge histórico]
      C7 --> C8[ISP por trecho 50 m]
    end
    C8 --> D1[(PostgreSQL + PostGIS\nSRID 4326, GIST)]
    D1 --> E1[GET /v1/defects, /v1/segments GeoJSON]
    E1 --> F1[Dashboard Next.js + MapLibre]
    F1 --> G1[Revisor HITL]
    G1 -- "POST /v1/review" --> D1
    D1 -- "GET /v1/export/training (COCO revisado)" --> H1[(dataset revisado)]
  end

  H1 -- "rsync para DGX → re-treino" --> A2
```

### 5.2 Stack exata e trade-offs

| Camada | Escolha | Alternativa descartada | Justificativa |
|---|---|---|---|
| Linguagem/env | Python 3.12, **uv** (`uv.lock`) | pip-tools/poetry | Lock rápido e reprodutível; versões exatas ficam no lock (não fixadas neste PRD) |
| Detector servido (padrão) | **RF-DETR Small** (`rfdetr`, código Apache-2.0; pesos Nano/Small/Medium/Large Apache-2.0) [VERIFICADO] | Ultralytics YOLO11/YOLO26 | Licença permissiva; COCO AP50:95 53,0 (Small) a 3,5 ms T4/TensorRT FP16 [PUBLICADO, README rf-detr]; export ONNX nativo (`pip install "rfdetr[onnx]"`, `model.export()`) [VERIFICADO]. **NÃO** usar tamanhos Atto/Femto/Pico/XL/2XL (licença PML 1.0) |
| Detector baseline 1 | **Ultralytics YOLO26s** (AGPL-3.0) | — | Baseline de referência mais usado na literatura RDD; YOLO26 tem head NMS-free e export ONNX [VERIFICADO]. **Isolado** em `third_party_baselines/ultralytics/` com LICENSE AGPL-3.0, **não importado** por `src/`; pesos derivados são AGPL por padrão [VERIFICADO] → bloqueados pelo guard (RNF-11) |
| Detector baseline 2 | **D-FINE-S** (Apache-2.0; COCO AP 48,5, 3,49 ms T4) [VERIFICADO/PUBLICADO] | RT-DETRv2 (Apache-2.0, também viável), YOLOX | Export ONNX oficial (`tools/deployment/export_onnx.py`); **não** usar checkpoints `*_obj365`/`*_obj2coco` (termos do Objects365) [VERIFICADO] |
| Segmentador | **U-Net** via `segmentation_models_pytorch` (MIT, com ressalva de arquivos com outras licenças) [VERIFICADO] encoder ResNet-34 | — | Simples, rápido em CPU, export ONNX documentado |
| Segmentador comparação | **DeepLabV3+** (smp); **SegFormer-B0** (smp/HF) | — | SegFormer: pesos NVIDIA `mit-b*` licença "other" → NVIDIA Source Code License, **não comercial** [VERIFICADO] → só benchmark, bloqueado no serving |
| Runtime | **ONNX Runtime** (CPU EP; CUDA EP em profile `gpu`); quantização `quantize_static` (CNN) / `quantize_dynamic` (transformers) [VERIFICADO na doc ORT]; FP16 via `onnxconverter_common.float16` | TensorRT | ORT roda em CPU e GPU com o mesmo artefato; TensorRT exige GPU NVIDIA local |
| Visão clássica | OpenCV (`opencv-python-headless`) | scikit-image | Blur (Laplaciano), overlays, componentes conexos |
| Privacidade | **EgoBlur** (Meta; face + placa; Apache-2.0; Faster R-CNN ResNeXt ~400 MB/~104 M parâmetros cada) [VERIFICADO] | Detectores leves sem licença verificada | Licença permissiva; pesado em CPU → rodar só em frames persistidos, em lote (P1) |
| API | FastAPI + Pydantic v2 + Uvicorn | Flask | Contratos tipados, OpenAPI automático |
| DB | PostgreSQL + PostGIS, imagem `postgis/postgis:17-3.5` (tag oficial listada) [VERIFICADO] | SpatiaLite | Índices GIST, `ST_DWithin` geography, `ST_AsGeoJSON` |
| ORM/migração | SQLAlchemy 2 + GeoAlchemy2 + Alembic; driver psycopg 3 | SQL cru | Migrações versionadas e testáveis |
| Geo em Python | Shapely 2, pyproj (UTM por ponto p/ métricas), gpxpy | GeoPandas | Dependências mínimas na API |
| MLOps | **MLflow** server local: `--backend-store-uri postgresql://...` e `--artifacts-destination` (artifact proxy ativo por padrão) [VERIFICADO na doc]; Registry com **aliases** `champion`/`challenger` | W&B (não é custo zero garantido) | Self-hosted, gratuito |
| Front (P1) | Next.js + TypeScript + **MapLibre GL JS** + tiles vetoriais **OpenFreeMap** (sem chave, sem limite declarado na instância pública, atribuição OSM) [VERIFICADO] | Leaflet + tiles OSM padrão | Vetorial, performático; tile server padrão do OSM tem política de uso própria **[NÃO VERIFICADO o texto]** — evitar |
| Testes/qualidade | pytest, pytest-cov, httpx, ruff (lint+format), mypy (só `src/asfalto/api` e `schemas`) | — | — |
| CI | GitHub Actions (ubuntu-latest), service container PostGIS | — | Gratuito para repos públicos |
| Treino DGX | Contêiner PyTorch (p.ex. NGC `nvcr.io/nvidia/pytorch:<tag>` — tag escolhida pelo usuário, **[NÃO VERIFICADO]**) ou venv `uv` | — | Sem serviços; só jobs batch |

**Licenças de bibliotecas de infraestrutura** (FastAPI, Pydantic, SQLAlchemy, Shapely, pyproj, OpenCV, ONNX Runtime, MLflow, MapLibre, Next.js): todas open-source permissivas amplamente conhecidas; **não re-verificadas individualmente nesta pesquisa**. O agente DEVE gerar `THIRD_PARTY_LICENSES.md` na Fase 3 com `pip-licenses`/`license-checker`.

### 5.3 Árvore de diretórios do repositório

```text
road_inspection_gis/
├── .github/workflows/
│   ├── ci.yml                      # lint + unit + integration (PostGIS service) + build
│   └── docker.yml                  # build das imagens (sem push no MVP)
├── configs/
│   ├── classes.yaml                # taxonomia canônica + mapeamentos por dataset
│   ├── severity.yaml               # limiares de severidade por classe
│   ├── isp.yaml                    # pesos w_c, lambda, tamanho do trecho
│   ├── quality.yaml                # limiares de blur/brilho
│   ├── data/rdd2022_mvp.yaml       # países, split, seed
│   ├── data/br_dnit.yaml
│   ├── train/det_rfdetr_s.yaml
│   ├── train/det_dfine_s.yaml
│   ├── train/seg_unet_r34.yaml
│   ├── train/seg_deeplabv3p_r34.yaml
│   ├── train/seg_segformer_b0.yaml # research-only
│   └── export/onnx.yaml            # opset, input size, dynamic axes
├── data/                           # (gitignored, exceto demo/ e splits/)
│   ├── raw/ processed/ interim/
│   ├── splits/<dataset>/{train,val,test}.txt + manifest.json
│   ├── demo/route_demo.geojson     # rota sintética (≤ 2 km) commitada
│   └── sources.yaml                # origem, URL, licença, sha256 de cada fonte
├── docker/
│   ├── api.Dockerfile              # python:3.12-slim + onnxruntime (CPU)
│   ├── api-gpu.Dockerfile          # onnxruntime-gpu (profile gpu)
│   ├── mlflow.Dockerfile
│   ├── web.Dockerfile              # P1
│   └── initdb/01_mlflow_db.sql     # cria database 'mlflow'
├── docker-compose.yml
├── .env.example
├── migrations/                     # Alembic
│   └── versions/0001_initial.py
├── models/                         # cache local de ONNX (gitignored)
├── notebooks/                      # exploração (não importados por src)
├── scripts/
│   ├── demo_seed.py  bench_api.py  bench_batch.py  bench_spatial.py
│   ├── wait_ready.sh  make_fixtures.py
│   └── dgx/train_all.sh            # executa na DGX
├── src/asfalto/
│   ├── __init__.py
│   ├── settings.py                 # pydantic-settings (env)
│   ├── schemas/                    # contratos Pydantic (5.4)
│   │   ├── common.py  inference.py  inspection.py  review.py  model_card.py  geojson.py
│   ├── data/
│   │   ├── download.py  convert_rdd.py  convert_br_dnit.py  classmap.py
│   │   ├── split.py  manifest.py  coco.py  masks.py
│   ├── training/                   # só roda na DGX
│   │   ├── detect_rfdetr.py  detect_dfine.py  segment_smp.py  callbacks_mlflow.py
│   ├── eval/
│   │   ├── detection.py (pycocotools/torchmetrics)  segmentation.py  report.py
│   ├── export/
│   │   ├── onnx_export.py  quantize.py  parity.py  model_card.py
│   ├── inference/
│   │   ├── session.py              # ORT session factory (providers, threads)
│   │   ├── adapters/{base,rfdetr,dfine,yolo_e2e,canonical}.py
│   │   ├── segmenter.py  pipeline.py  overlay.py
│   ├── quality/blur.py
│   ├── privacy/{roi.py, egoblur.py}
│   ├── geo/
│   │   ├── exif.py  gpx.py  synthetic.py  projection.py  utm.py  dedup.py  isp.py
│   ├── ingest/{video.py, mapillary.py}
│   ├── db/
│   │   ├── models.py  session.py  repository.py
│   ├── mlops/{registry.py, import_bundle.py, tracking.py}
│   └── api/
│       ├── main.py  deps.py  errors.py  logging.py  metrics.py
│       └── routers/{health,predict,inspections,defects,segments,review,export,models,jobs}.py
├── third_party_baselines/ultralytics/   # AGPL-3.0, isolado, só DGX
│   ├── LICENSE  train_yolo26.py  export.py  README.md
├── tests/
│   ├── conftest.py
│   ├── fixtures/                   # ≤ 5 MB no total, gerados por scripts/make_fixtures.py
│   │   ├── images/ (12 JPG sintéticos 640×384, 2 com EXIF GPS)
│   │   ├── masks/  gpx/track_small.gpx  voc/  rdd_sample/  br_dnit_sample/
│   │   └── onnx/{dummy_detector.onnx, dummy_segmenter.onnx} + model_card.json
│   ├── unit/  integration/  model/ (slow/gpu)  e2e/
├── web/                            # P1 Next.js
├── pyproject.toml  uv.lock  ruff.toml  Makefile  README.md  LICENSE (Apache-2.0)
└── THIRD_PARTY_LICENSES.md         # Fase 3
```

### 5.4 Contratos Pydantic (código normativo)

```python
# src/asfalto/schemas/common.py
from __future__ import annotations
from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

class DefectClass(StrEnum):
    CRACK_LONGITUDINAL = "crack_longitudinal"
    CRACK_TRANSVERSE = "crack_transverse"
    CRACK_ALLIGATOR = "crack_alligator"
    POTHOLE = "pothole"
    PATCH = "patch"  # P1/P2, desabilitada por configuração

class SuperClass(StrEnum):
    CRACK = "crack"
    POTHOLE = "pothole"
    PATCH = "patch"

class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

class GeoSource(StrEnum):
    EXIF = "exif"
    GPX = "gpx"
    MAPILLARY = "mapillary"
    MANUAL = "manual"
    SYNTHETIC = "synthetic"

class ReviewStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    RELABELED = "relabeled"
    AUTO_ACCEPTED = "auto_accepted"   # score >= AUTO_ACCEPT_THRESHOLD

class DefectStatus(StrEnum):
    OPEN = "open"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    REPAIRED_SUSPECTED = "repaired_suspected"

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=False)

class BBox(Strict):
    """Coordenadas normalizadas [0,1], origem no canto superior esquerdo."""
    x1: float = Field(ge=0, le=1)
    y1: float = Field(ge=0, le=1)
    x2: float = Field(ge=0, le=1)
    y2: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _check(self) -> "BBox":
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("bbox degenerada: x2>x1 e y2>y1 obrigatórios")
        return self

class GeoPoint(Strict):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0)
    heading_deg: float | None = Field(default=None, ge=0, lt=360)

class QualityReport(Strict):
    blur_laplacian_var: float = Field(ge=0)
    brightness_mean: float = Field(ge=0, le=255)
    saturated_ratio: float = Field(ge=0, le=1)
    is_usable: bool
    reasons: list[Literal["blurry", "too_dark", "too_bright", "saturated"]] = []
```

```python
# src/asfalto/schemas/inference.py
from pydantic import Field
from .common import (Strict, BBox, DefectClass, SuperClass, Severity,
                     QualityReport, GeoPoint, GeoSource)

class Detection(Strict):
    cls: DefectClass
    super_cls: SuperClass
    score: float = Field(ge=0, le=1)
    bbox: BBox
    severity: Severity
    inside_road: bool | None = None   # None se segmentador indisponível

class SegmentationSummary(Strict):
    road_ratio: float = Field(ge=0, le=1)          # pixels de pista / pixels da imagem
    crack_ratio: float = Field(ge=0, le=1)
    pothole_ratio: float = Field(ge=0, le=1)
    damaged_road_ratio: float = Field(ge=0, le=1)  # (crack+pothole) / road (0 se road=0)

class PredictResponse(Strict):
    image_width: int = Field(gt=0)
    image_height: int = Field(gt=0)
    quality: QualityReport
    detections: list[Detection]                    # vazio se quality.is_usable=False e SKIP_UNUSABLE=true
    segmentation: SegmentationSummary | None
    model_versions: dict[str, str]                 # {"detector": "asfalto-detector/3", "segmenter": "..."}
    timings_ms: dict[str, float]                   # {"quality":..,"detector":..,"segmenter":..,"total":..}

class FrameResult(PredictResponse):
    frame_id: str
    inspection_id: str
    captured_at: str | None                        # ISO-8601
    location: GeoPoint | None
    geo_source: GeoSource | None
    observation_ids: list[str]
```

```python
# src/asfalto/schemas/inspection.py
from datetime import datetime
from typing import Literal
from pydantic import Field
from .common import Strict, GeoSource

class InspectionCreate(Strict):
    name: str = Field(min_length=1, max_length=200)
    source: Literal["smartphone", "dashcam", "mapillary", "dataset"]
    started_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)

class Inspection(InspectionCreate):
    id: str
    status: Literal["open", "processing", "done", "failed"]
    n_frames: int = 0
    n_observations: int = 0
    created_at: datetime

class FrameUploadMeta(Strict):
    """Campos de formulário do multipart junto com o arquivo 'image'."""
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    heading_deg: float | None = Field(default=None, ge=0, lt=360)
    captured_at: datetime | None = None
    geo_source: GeoSource | None = None   # se None: EXIF > manual(lat/lon) > erro 422

class JobStatus(Strict):
    id: str
    kind: Literal["video_ingest", "mapillary_ingest", "recompute_isp"]
    status: Literal["queued", "running", "done", "failed"]
    progress: float = Field(ge=0, le=1)
    error: str | None = None
```

```python
# src/asfalto/schemas/review.py
from datetime import datetime
from typing import Literal
from pydantic import Field, model_validator
from .common import Strict, DefectClass, BBox

class ReviewItem(Strict):
    observation_id: str
    defect_id: str | None
    frame_id: str
    image_url: str                  # GET /v1/frames/{id}/image (com overlay opcional)
    cls: DefectClass
    score: float
    bbox: BBox
    captured_at: datetime | None
    lat: float | None
    lon: float | None

class ReviewDecision(Strict):
    action: Literal["accept", "reject", "relabel"]
    new_cls: DefectClass | None = None
    reviewer: str = Field(min_length=1, max_length=100)
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _relabel_needs_cls(self):
        if (self.action == "relabel") != (self.new_cls is not None):
            raise ValueError("new_cls é obrigatório se e somente se action='relabel'")
        return self
```

```python
# src/asfalto/schemas/model_card.py
from typing import Literal
from pydantic import Field
from .common import Strict

class ModelCard(Strict):
    name: str                                   # "asfalto-detector"
    task: Literal["detection", "segmentation"]
    family: Literal["rfdetr", "dfine", "yolo_e2e", "smp_unet", "smp_deeplabv3p",
                    "segformer", "canonical"]   # "canonical" = fixtures de CI
    version: str                                # semver ou "mlflow:<n>"
    license: str                                # SPDX, ex. "Apache-2.0", "AGPL-3.0"
    weights_origin: str                         # ex. "rfdetr-small COCO -> RDD2022 mvp"
    classes: list[str]                          # ordem = índices de saída
    input_size: tuple[int, int]                 # (H, W)
    input_name: str = "images"
    normalize_mean: tuple[float, float, float] = (0.485, 0.456, 0.406)
    normalize_std: tuple[float, float, float] = (0.229, 0.224, 0.225)
    resize_mode: Literal["letterbox", "stretch"] = "stretch"
    opset: int = Field(ge=13)
    precision: Literal["fp32", "fp16", "int8"]
    score_threshold: float = Field(default=0.35, ge=0, le=1)
    metrics: dict[str, float]                   # ex. {"val_map50": 0.51, ...}
    dataset_manifest_sha256: str
    git_sha: str
    onnx_sha256: str
```

**Contrato de saída dos adapters** (`src/asfalto/inference/adapters/base.py`): todo adapter DEVE retornar `list[RawDet]` com `RawDet(cls_idx:int, score:float, x1,y1,x2,y2: float normalizados)`. Família `canonical` (fixtures de CI) tem saídas ONNX fixas: `boxes: float32[1,N,4]` (xyxy normalizado), `scores: float32[1,N]`, `labels: int64[1,N]`. Segmentador: saída `logits: float32[1,C,H,W]` com `C=4` (bg, road, crack, pothole).

### 5.5 Endpoints FastAPI

Base: `http://localhost:8000`. Erros seguem `{"detail": "<msg>", "code": "<ERROR_CODE>"}`. Rotas de escrita exigem `X-API-Key` quando `API_KEY` está definido (401 caso contrário).

| Método | Rota | Request | Response (200 salvo indicação) | Fase |
|---|---|---|---|---|
| GET | `/health` | — | `{"status":"ok"}` (sempre, liveness) | P0 |
| GET | `/ready` | — | `{"status":"ready","db":true,"models":{"detector":"<ver>","segmenter":"<ver>"}}`; 503 se db/modelo ausente | P0 |
| GET | `/v1/models` | — | `list[ModelCard]` carregados | P0 |
| POST | `/v1/predict` | multipart `image` (jpeg/png ≤ 15 MB); query `score_threshold?` | `PredictResponse` | P0 |
| POST | `/v1/predict/overlay` | idem | `image/png` com bboxes + máscara (alpha 0,4) | P0 |
| POST | `/v1/inspections` | `InspectionCreate` (JSON) | 201 `Inspection` | P0 |
| GET | `/v1/inspections/{id}` | — | `Inspection`; 404 | P0 |
| POST | `/v1/inspections/{id}/frames` | multipart `image` + campos `FrameUploadMeta` | 201 `FrameResult`; 422 `NO_GEOREFERENCE` se sem EXIF e sem lat/lon | P0 |
| POST | `/v1/inspections/{id}/finalize` | — | `Inspection` (roda dedup final + ISP) | P0 |
| GET | `/v1/frames/{id}/image` | query `overlay=bool` | `image/jpeg` | P0 |
| GET | `/v1/defects` | query `bbox=minLon,minLat,maxLon,maxLat` (obrig.), `cls?`, `status?`, `min_score?`, `since?`, `include_synthetic=false`, `limit≤5000` | `application/geo+json` FeatureCollection (5.7) | P0 |
| GET | `/v1/defects/{id}` | — | Feature + `properties.observations[]` (histórico) | P0 |
| GET | `/v1/segments` | query `bbox`, `inspection_id?` | FeatureCollection de LineString com ISP | P0 |
| GET | `/v1/export/geojson` | query `inspection_id` | arquivo `.geojson` (`Content-Disposition`) | P0 |
| POST | `/v1/inspections/{id}/track` | multipart `gpx` | 201 `{"n_points":int,"start":iso,"end":iso}` | P1 |
| POST | `/v1/inspections/{id}/video` | multipart `video` (mp4 ≤ 500 MB), `sample_every_m=5`, `clock_offset_s=0` | 202 `JobStatus` | P1 |
| GET | `/v1/jobs/{id}` | — | `JobStatus` | P1 |
| GET | `/v1/review/queue` | query `limit≤100`, `cls?`, `min_score?`, `max_score?` | `list[ReviewItem]` (ordem: score asc dentro de [0,25; 0,60], depois mais recentes) | P1 |
| POST | `/v1/review/{observation_id}` | `ReviewDecision` | `{"observation_id":..., "review_status":..., "defect_status":...}`; 409 se já revisada (salvo `?force=true`) | P1 |
| GET | `/v1/export/training` | query `format=coco`, `since?` | `application/zip` (imagens + `annotations.json` com obs aceitas/reclassificadas) | P1 |
| GET | `/metrics` | — | texto Prometheus | P1 |

### 5.6 Esquema SQL / PostGIS (DDL normativa — Alembic `0001_initial`)

```sql
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE inspections (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name          text NOT NULL,
    source        text NOT NULL CHECK (source IN ('smartphone','dashcam','mapillary','dataset')),
    status        text NOT NULL DEFAULT 'open' CHECK (status IN ('open','processing','done','failed')),
    started_at    timestamptz,
    track         geometry(LineString, 4326),          -- trajetória (GPX ou derivada dos frames)
    notes         text,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_inspections_track ON inspections USING GIST (track);

CREATE TABLE model_versions (
    id            serial PRIMARY KEY,
    name          text NOT NULL,
    task          text NOT NULL CHECK (task IN ('detection','segmentation')),
    version       text NOT NULL,
    family        text NOT NULL,
    license       text NOT NULL,
    mlflow_uri    text,
    onnx_sha256   char(64) NOT NULL,
    card          jsonb NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (name, version)
);

CREATE TABLE frames (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    inspection_id      uuid NOT NULL REFERENCES inspections(id) ON DELETE CASCADE,
    seq                integer NOT NULL,                       -- ordem na inspeção
    captured_at        timestamptz,
    geom               geometry(Point, 4326),
    geo_source         text CHECK (geo_source IN ('exif','gpx','mapillary','manual','synthetic')),
    gps_accuracy_m     real,
    heading_deg        real CHECK (heading_deg >= 0 AND heading_deg < 360),
    image_uri          text NOT NULL,                          -- file:///data/frames/<inspection>/<sha>.jpg
    image_sha256       char(64) NOT NULL,
    width              integer NOT NULL,
    height             integer NOT NULL,
    blur_var           real NOT NULL,
    brightness_mean    real NOT NULL,
    is_usable          boolean NOT NULL,
    privacy_mode       text NOT NULL CHECK (privacy_mode IN ('none','roi_crop','egoblur')),
    privacy_blurred    boolean NOT NULL DEFAULT false,
    attribution        text,                                   -- ex. 'Images from Mapillary, CC BY-SA, by @user'
    external_id        text,                                   -- id Mapillary
    created_at         timestamptz NOT NULL DEFAULT now(),
    UNIQUE (inspection_id, image_sha256),
    UNIQUE (inspection_id, seq)
);
CREATE INDEX ix_frames_geom ON frames USING GIST (geom);
CREATE INDEX ix_frames_insp_time ON frames (inspection_id, captured_at);

CREATE TABLE road_segments (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    inspection_id  uuid REFERENCES inspections(id) ON DELETE CASCADE,  -- NULL se source='osm'/'manual'
    source         text NOT NULL CHECK (source IN ('trajectory','osm','manual')),
    seq            integer,
    geom           geometry(LineString, 4326) NOT NULL,
    length_m       real NOT NULL CHECK (length_m > 0),
    isp            real CHECK (isp >= 0 AND isp <= 100),
    isp_class      text CHECK (isp_class IN ('bom','regular','ruim')),
    n_defects      integer NOT NULL DEFAULT 0,
    computed_at    timestamptz
);
CREATE INDEX ix_segments_geom ON road_segments USING GIST (geom);
CREATE INDEX ix_segments_geog ON road_segments USING GIST ((geom::geography));

CREATE TABLE defects (
    id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    cls              text NOT NULL,
    super_cls        text NOT NULL CHECK (super_cls IN ('crack','pothole','patch')),
    geom             geometry(Point, 4326) NOT NULL,          -- média ponderada por score das observações
    status           text NOT NULL DEFAULT 'open'
                     CHECK (status IN ('open','confirmed','rejected','repaired_suspected')),
    max_severity     text NOT NULL CHECK (max_severity IN ('low','medium','high')),
    max_score        real NOT NULL,
    n_observations   integer NOT NULL DEFAULT 1,
    first_seen_at    timestamptz,
    last_seen_at     timestamptz,
    is_synthetic     boolean NOT NULL DEFAULT false,
    segment_id       uuid REFERENCES road_segments(id) ON DELETE SET NULL,
    updated_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_defects_geom ON defects USING GIST (geom);
CREATE INDEX ix_defects_geog ON defects USING GIST ((geom::geography));   -- para ST_DWithin em metros
CREATE INDEX ix_defects_cls_status ON defects (super_cls, status);

CREATE TABLE observations (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    frame_id          uuid NOT NULL REFERENCES frames(id) ON DELETE CASCADE,
    defect_id         uuid REFERENCES defects(id) ON DELETE SET NULL,
    cls               text NOT NULL,
    super_cls         text NOT NULL,
    score             real NOT NULL CHECK (score >= 0 AND score <= 1),
    x1 real NOT NULL, y1 real NOT NULL, x2 real NOT NULL, y2 real NOT NULL,  -- normalizados
    severity          text NOT NULL CHECK (severity IN ('low','medium','high')),
    inside_road       boolean,
    geom              geometry(Point, 4326),
    model_version_id  integer NOT NULL REFERENCES model_versions(id),
    review_status     text NOT NULL DEFAULT 'pending'
                      CHECK (review_status IN ('pending','accepted','rejected','relabeled','auto_accepted')),
    created_at        timestamptz NOT NULL DEFAULT now(),
    CHECK (x2 > x1 AND y2 > y1)
);
CREATE INDEX ix_obs_geom ON observations USING GIST (geom);
CREATE INDEX ix_obs_review ON observations (review_status, score);
CREATE INDEX ix_obs_frame ON observations (frame_id);

CREATE TABLE reviews (
    id              bigserial PRIMARY KEY,
    observation_id  uuid NOT NULL REFERENCES observations(id) ON DELETE CASCADE,
    action          text NOT NULL CHECK (action IN ('accept','reject','relabel')),
    old_cls         text NOT NULL,
    new_cls         text,
    reviewer        text NOT NULL,
    comment         text,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE jobs (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind        text NOT NULL,
    status      text NOT NULL DEFAULT 'queued',
    progress    real NOT NULL DEFAULT 0,
    payload     jsonb NOT NULL DEFAULT '{}'::jsonb,
    error       text,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);
```

**Consultas normativas:**

```sql
-- (Q1) bbox do mapa (usa ix_defects_geom)
SELECT id, cls, status, max_severity, max_score, n_observations, last_seen_at, ST_AsGeoJSON(geom)::json AS geometry
FROM defects
WHERE geom && ST_MakeEnvelope(:min_lon, :min_lat, :max_lon, :max_lat, 4326)
  AND (:include_synthetic OR NOT is_synthetic)
  AND status <> 'rejected'
LIMIT :limit;

-- (Q2) merge com histórico: defeito existente mais próximo, mesma super-classe, ≤ 5 m (usa ix_defects_geog)
SELECT id FROM defects
WHERE super_cls = :super_cls AND status <> 'rejected'
  AND ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radius_m)
ORDER BY geom::geography <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
LIMIT 1;
```

### 5.7 Algoritmos de domínio (contratos)

**Qualidade (`quality/blur.py`)** — imagem redimensionada para largura 1024 px antes do cálculo. `blur_laplacian_var = var(Laplacian(gray, CV_64F))`. Padrões em `configs/quality.yaml` [META PRÓPRIA, a calibrar na Fase 1 com 200 imagens de D1/D2 e reportar no README]: `blur_min=60.0`, `brightness_min=40`, `brightness_max=220`, `saturated_max=0.25` (fração de pixels com valor ≥ 250).

**Severidade (`configs/severity.yaml`)** [META PRÓPRIA]: `a = área_bbox_normalizada`. pothole: `low < 0.005 ≤ medium < 0.02 ≤ high`; crack_alligator: `low < 0.02 ≤ medium < 0.08 ≤ high`; cracks lineares: `low < 0.01 ≤ medium < 0.04 ≤ high`. Fator de severidade `s ∈ {low:1.0, medium:1.5, high:2.0}`.

**Dedup intra-inspeção (`geo/dedup.py`)** — `cluster_observations(obs: list[ObsPoint], eps_m=5.0, max_dt_s=10.0) -> list[list[int]]`: projeta para UTM da zona do primeiro ponto (pyproj), union-find ligando pares de mesma `super_cls` com distância ≤ `eps_m` **e** |Δt| ≤ `max_dt_s` (se `captured_at` ausente, usa |Δseq| ≤ 5). Cada cluster vira 1 defeito: `geom` = média ponderada por score, `cls` = classe de maior soma de score, `max_severity` = máximo.

**Merge histórico** — após dedup, cada cluster consulta Q2 (`radius_m=5`); se encontrado, anexa observações, incrementa `n_observations`, atualiza `last_seen_at` e `geom` (média ponderada cumulativa); senão cria defeito.

**ISP (`geo/isp.py`)** [META PRÓPRIA — índice próprio, NÃO é PCI]:
```
Para cada trecho de 50 m (trajetória da inspeção dividida com shapely.ops.substring em UTM):
  defeitos elegíveis: ST_DWithin(defeito, trecho, 8 m), inside_road != false,
                      status ∈ {open, confirmed}, max_score ≥ 0.35 (ou review accepted/relabeled)
  D = Σ_d w_cls(d) · s(d) / (length_m / 100)            # densidade ponderada por 100 m
  ISP = round(100 · exp(-λ · D), 1), λ = 0.15
  isp_class = 'bom' se ISP ≥ 80; 'regular' se 50 ≤ ISP < 80; 'ruim' se ISP < 50
```
Propriedades testáveis: ISP=100 sem defeitos; monotônico decrescente em D; ∈ [0,100].

### 5.8 Formato GeoJSON de saída (RFC 7946, WGS84 lon/lat)

```json
{
  "type": "FeatureCollection",
  "metadata": {
    "generated_at": "2026-12-13T12:00:00Z",
    "crs": "EPSG:4326",
    "model_versions": {"detector": "asfalto-detector/3", "segmenter": "asfalto-segmenter/2"},
    "isp_definition": "Indice proprio asfalto v1 (nao e PCI ASTM D6433)",
    "attribution": ["Images from Mapillary, CC BY-SA", "Map data (c) OpenStreetMap contributors"]
  },
  "features": [
    {
      "type": "Feature",
      "id": "8f1c2c1e-3b0a-4d7e-9a51-0e6f1b2a9c10",
      "geometry": {"type": "Point", "coordinates": [-46.633308, -23.550520]},
      "properties": {
        "kind": "defect",
        "cls": "pothole",
        "super_cls": "pothole",
        "status": "confirmed",
        "max_severity": "high",
        "max_score": 0.87,
        "n_observations": 4,
        "first_seen_at": "2026-11-02T14:03:11Z",
        "last_seen_at": "2026-12-10T09:41:52Z",
        "geo_source": "exif",
        "is_synthetic": false,
        "segment_id": "2d5b...",
        "thumbnail_url": "/v1/frames/1a2b.../image?overlay=true"
      }
    },
    {
      "type": "Feature",
      "id": "2d5b7c90-...",
      "geometry": {"type": "LineString", "coordinates": [[-46.6333, -23.5505], [-46.6337, -23.5509]]},
      "properties": {"kind": "segment", "length_m": 50.0, "isp": 62.4, "isp_class": "regular", "n_defects": 3}
    }
  ]
}
```
Observação: o membro `metadata` é extensão (RFC 7946 permite membros estrangeiros); clientes DEVEM ignorá-lo se não suportado.

### 5.9 MLflow: onde ficam runs e modelos

| Item | Valor |
|---|---|
| Servidor | serviço `mlflow` no compose, `mlflow server --host 0.0.0.0 --port 5000 --backend-store-uri postgresql://mlflow:${MLFLOW_DB_PASSWORD}@db:5432/mlflow --artifacts-destination /mlflow/artifacts` (artifact proxy ativo por padrão) |
| Backend store | database `mlflow` no mesmo contêiner PostGIS (criada por `docker/initdb/01_mlflow_db.sql`) |
| Artifact store | volume Docker `mlflow-artifacts` montado em `/mlflow/artifacts` |
| Experimentos | `asfalto-detection`, `asfalto-segmentation`, `asfalto-runtime-bench`, `asfalto-ci-smoke` |
| Registered models | `asfalto-detector`, `asfalto-segmenter` |
| Aliases | `challenger` (recém-importado), `champion` (servido). Promoção manual: `uv run python -m asfalto.mlops.registry promote asfalto-detector --version N` |
| Artefatos por run | `model/model.onnx`, `model/model_card.json`, `eval/metrics_per_class.json`, `eval/confusion_matrix.png`, `eval/pr_curve_<cls>.png`, `eval/samples/*.jpg` (≤ 20), `data/split_manifest.json`, `config.yaml`, `env/uv.lock` |
| Params obrigatórios | `family, size, epochs, batch, lr, img_size, seed, dataset_manifest_sha256, git_sha, pretrained_weights, license` |
| Métricas obrigatórias | detecção: `val_map50, val_map50_95, val_f1@0.5, val_ap50_<cls>, br_map50_super, br_f1_super` ; segmentação: `val_miou, val_dice, val_iou_<cls>, br_miou, br_iou_<cls>` (cls ∈ road, crack, pothole) ; runtime: `p50_ms, p95_ms, fps, peak_rss_mb, delta_map50` |
| DGX → local | **Primário**: bundle offline (`artifacts/bundles/<name>-<YYYYMMDD-HHMM>-<gitsha7>.tar.zst` com `model.onnx`, `model_card.json`, `metrics.json`, `params.json`, `eval/`, `split_manifest.json`, `SHA256SUMS`) importado por `uv run python -m asfalto.mlops.import_bundle <bundle> --register asfalto-detector --alias challenger` (re-loga params/métricas/artefatos numa run nova com tag `origin=dgx`, `dgx_run_id=<id>`). **Alternativo**: treino na DGX como *cliente* do MLflow local via túnel `ssh -R 5000:localhost:5000 <dgx>` (a DGX não hospeda nada); usar apenas se a política de rede permitir |
| API | `MODEL_SOURCE=mlflow` → baixa `models:/asfalto-detector@champion` para `/models/cache/<name>/<version>/`; `MODEL_SOURCE=local` → `MODELS_DIR/{detector,segmenter}/model.onnx` (usado no CI com fixtures) |

### 5.10 docker-compose (contrato)

| Serviço | Imagem | Porta | Healthcheck | Profile |
|---|---|---|---|---|
| `db` | `postgis/postgis:17-3.5` | 5432 | `pg_isready -U asfalto` | default |
| `mlflow` | build `docker/mlflow.Dockerfile` | 5000 | `curl -f localhost:5000/health` | default |
| `api` | build `docker/api.Dockerfile` | 8000 | `curl -f localhost:8000/health` | default |
| `api-gpu` | build `docker/api-gpu.Dockerfile` (`deploy.resources.reservations.devices: nvidia`) | 8000 | idem | `gpu` |
| `web` | build `docker/web.Dockerfile` | 3000 | `curl -f localhost:3000` | `web` (P1) |

`api` executa `alembic upgrade head` no entrypoint antes do Uvicorn. Variáveis em `.env.example`: `POSTGRES_PASSWORD, MLFLOW_DB_PASSWORD, DATABASE_URL, MLFLOW_TRACKING_URI, MODEL_SOURCE, MODELS_DIR, API_KEY, PRIVACY_MODE, ALLOWED_MODEL_LICENSES, ALLOW_AGPL, ORT_THREADS, SKIP_UNUSABLE, AUTO_ACCEPT_THRESHOLD=0.85, MAPILLARY_TOKEN (opcional)`.

### 5.11 LLM/VLM (opcional, P2, fora do caminho crítico)
- **Local (preferido)**: Ollama com modelo de visão `qwen3-vl` (registry Ollama lista tamanhos de 2B a 235B; requer Ollama ≥ 0.12.7) [VERIFICADO no registry]; uso: gerar justificativa textual curta para itens da fila HITL. Desligado por padrão (`VLM_PROVIDER=none`).
- **Gemini API Free Tier**: a página oficial de preços (2026-12-13) lista com free tier, entre outros: `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-3-flash-preview`, `gemini-2.5-flash-lite` (este último restrito a quem já usou modelos 2.5); `gemini-2.5-flash` está **depreciado** e roteia para `gemini-3.5-flash-lite` [VERIFICADO]. **Limites do free tier** [V-AI Studio: painel de rate limits do projeto do autor, 2026-12-13]: `gemini-3.5-flash-lite` e `gemini-3.1-flash-lite` = 15 RPM / 250K TPM / 500 RPD; `gemini-3.8-flash`, `gemini-3.6-flash` e `gemini-3-flash` = 5 RPM / 20 RPD. A cota é **por projeto Google Cloud**, compartilhada por todas as chaves e apps do mesmo projeto. Não criar projetos extras para multiplicar cota (contornar limites viola os termos da API). Orçamento diário padrão no `gemini-3.5-flash-lite` (soma ≤ 15 RPM / 500 RPD): **P2 vídeo = 5 RPM / 150 RPD**, **P3 memória = 8 RPM / 250 RPD**, **P4 whisper = sem limiter, uso esporádico (~100 RPD restantes)**; o P1 só usa Gemini como opção P2/v2, com a sobra. Em HTTP 429, todos caem para o modelo local. **Atenção à privacidade**: a página de preços indica que dados do free tier **são usados para melhorar produtos Google** [VERIFICADO] → só enviar imagens já anonimizadas e com opt-in explícito (`VLM_PROVIDER=gemini`, `VLM_SEND_IMAGES=true`).

### 5.12 Cloud Run (opcional, P2)
Free tier (us-central1, cobrança por requisição): 180.000 vCPU-s, 360.000 GiB-s e 2 milhões de requisições/mês; 1 GiB/mês de egress na América do Norte; free tier agregado por **conta de faturamento**; **sem free tier de GPU** (L4/RTX PRO 6000 cobradas por segundo) [VERIFICADO]. Riscos: exige conta de faturamento (cartão), cold start com modelos ONNX de dezenas/centenas de MB, sem PostGIS gratuito gerenciado. **Decisão**: deploy apenas de modo "demo" — `/v1/predict` stateless + GeoJSON estático pré-exportado; `min-instances=0`, `max-instances=1`, alerta de orçamento configurado. Não faz parte de nenhum critério de aceite obrigatório.

---

## 6. Plano de Treino, Benchmarks e Avaliação (Evals)

### 6.1 Fronteira de execução
| Etapa | Onde | Saída |
|---|---|---|
| Download/convert/split de D1 e D2 | **DGX** (e cópia leve local para demo) | `data/processed/*`, `data/splits/*` |
| Treino, avaliação, export ONNX, quantização, paridade | **DGX** | bundle `.tar.zst` |
| Import no MLflow, promoção de alias | **Local** | registry |
| Benchmark de runtime CPU/GPU-modesta | **Local** (é o hardware-alvo) | run em `asfalto-runtime-bench` |
| Serviço, DB, dashboard, HITL | **Local** | — |
| CI | GitHub Actions | sem GPU, fixtures sintéticas |

### 6.2 Splits
- **D1 RDD2022 (MVP)**: apenas imagens do *train* público dos países selecionados. Agrupamento anti-vazamento: pHash 64-bit (`imagehash`), imagens com distância de Hamming ≤ 6 caem no mesmo grupo; split por grupo estratificado por país: **80/10/10** (train/val/test-interno), seed 42. Arquivos em `data/splits/rdd2022_mvp/`.
- **D2 BR-DNIT**: frames de vídeo → agrupar por pHash (≤ 8) **e** por blocos contíguos de 20 índices (ordenação pelo nome do arquivo); split **70/15/15** por grupo, seed 42.
- **Teste de domínio BR** = D2-test (super-classe). Nunca usado para seleção de hiperparâmetros.
- Manifesto: lista de arquivos + SHA-256 de cada um + SHA-256 do manifesto (logado como param `dataset_manifest_sha256`).

### 6.3 Modelos a comparar (máx. 3 + 3, AG-11)
| Tarefa | Modelo | Licença pesos | Papel | Resolução |
|---|---|---|---|---|
| Detecção | **RF-DETR Small** (pré-treino COCO) | Apache-2.0 | **Candidato a champion (MVP)** | nativa do checkpoint (ver docs `rfdetr`; divisível por patch×windows) |
| Detecção | D-FINE-S (COCO, **sem** Obj365) | Apache-2.0 | Comparação P1 | 640 |
| Detecção | YOLO26s (Ultralytics) | AGPL-3.0 | Baseline P1, não servido | 640 |
| Segmentação | U-Net / ResNet-34 (smp) | MIT (lib); pesos ImageNet do encoder: licença **[NÃO VERIFICADO]** | **Champion MVP** | 512×832 (H×W, mantém ~16:10 de D2) |
| Segmentação | DeepLabV3+ / ResNet-34 (smp) | idem | Comparação P1 | idem |
| Segmentação | SegFormer-B0 (mit-b0 NVIDIA) | NVIDIA SCL não comercial | Só benchmark; bloqueado no serving | idem |

Hiperparâmetros iniciais (DGX) [META PRÓPRIA]: detecção 50 épocas (RF-DETR) / 100 (D-FINE/YOLO26), early stop em `val_map50` paciência 10; augmentations: flip horizontal, brilho/contraste ±20%, blur gaussiano p=0,1, JPEG quality 60–95 (simula celular), **sem** flip vertical. Desbalanceamento: oversampling de imagens com D40/D20 (fator 2×) — logado como param. Segmentação: loss = Dice + CrossEntropy (pesos de classe inverso-frequência, clip em 10), 80 épocas, AdamW lr 3e-4, cosine.

### 6.4 Métricas
| Tarefa | Métrica | Definição |
|---|---|---|
| Detecção | mAP@50, mAP@50-95 | COCO (pycocotools), macro sobre classes canônicas ativas |
| Detecção | AP@50 por classe | idem |
| Detecção | F1@IoU0.5 por classe e macro | limiar de score escolhido no val para maximizar F1 macro e salvo no `model_card.score_threshold` |
| Detecção BR | `br_map50_super`, `br_f1_super` | em D2-test, super-classes `crack`,`pothole` |
| Segmentação | IoU por classe, mIoU (sem bg), Dice | em D2-val/test |
| Runtime | p50/p95 latência (ms), FPS, pico RSS/VRAM | 100 inferências após 10 de warmup, batch 1, imagem 1920×1080 → pré-processamento incluso |
| Paridade | `max_abs_diff`, `delta_map50` | PyTorch vs ORT por precisão |

### 6.5 Metas
| Métrica | MVP (Fase 1) | v1 (Fase 2) | Tipo |
|---|---|---|---|
| `val_map50` RDD2022-mvp (4 classes) | ≥ 0,45 | ≥ 0,52 | [META PRÓPRIA] |
| `val_f1@0.5` macro | ≥ 0,50 | ≥ 0,58 | [META PRÓPRIA] |
| `br_map50_super` (D2-test) | reportar (sem meta) | ≥ 0,35 | [META PRÓPRIA] |
| IoU road (D2-test) | ≥ 0,85 | ≥ 0,90 | [META PRÓPRIA] |
| IoU pothole / crack (D2-test) | ≥ 0,40 / ≥ 0,25 | ≥ 0,50 / ≥ 0,35 | [META PRÓPRIA] |
| Referência externa | CRDDC'2022: melhor solução F1 **76%** no teste combinado dos 6 países, ensemble YOLO + Faster R-CNN | — | [PUBLICADO, arXiv:2211.11362]; **não comparável** (teste oculto, ensemble, protocolo diferente) |

### 6.6 Benchmark de runtime (local)
Matriz: {RF-DETR-S, U-Net} × {PyTorch CPU FP32 (referência), ORT CPU FP32, ORT CPU INT8, ORT CUDA FP32, ORT CUDA FP16}. INT8: `quantize_static` (QDQ, calibração com 100 imagens do val) para U-Net; para RF-DETR testar `quantize_dynamic` e reportar `delta_map50` — se > 3 p.p., INT8 é **rejeitado** para o detector (resultado válido, documentado). Comando: `uv run python -m asfalto.bench.runtime --model asfalto-detector@challenger --providers cpu,cpu-int8[,cuda,cuda-fp16] --n 100`. Loga no experimento `asfalto-runtime-bench` com tag `hardware=<cpu model>/<gpu|none>`.

### 6.7 O que roda no CI (sem GPU, sem datasets)
- Fixtures geradas por `scripts/make_fixtures.py` (determinístico, seed 0): 12 imagens 640×384 de "asfalto" sintético (ruído gaussiano cinza + textura), com elipses escuras ("buracos") e polilinhas escuras ("trincas"); nomes fixos `synthetic_pothole_01..04.jpg`, `synthetic_crack_01..04.jpg`, `synthetic_clean_01..02.jpg`; 2 delas (`synthetic_pothole_01/02`) com EXIF GPS escrito via `piexif`; 2 versões borradas `synthetic_blur_01/02.jpg` (Gaussian σ=6); `data/demo/bench_1920x1080.jpg` gerada pelo mesmo script (não commitada se > 1 MB); 1 GPX de 30 pontos (timestamps coerentes com o vídeo); 1 vídeo `video/drive_10s.mp4` (10 s, 640×384, 10 fps, gerado com OpenCV `VideoWriter` a partir das imagens sintéticas); 3 XML VOC + 3 trios de máscaras no padrão D2; `dummy_detector.onnx` (família `canonical`, construído com `onnx.helper`: retorna boxes/scores/labels constantes) e `dummy_segmenter.onnx` (retorna logits que marcam a metade inferior como `road`). Total ≤ 5 MB, commitado.
- Testes `slow`/`gpu`/`data` (que exigem datasets reais/modelos reais) são **pulados** no CI via markers e rodados na DGX/local.
- Experimento MLflow `asfalto-ci-smoke` só em teste de integração local (CI usa `MLFLOW_TRACKING_URI=file:./mlruns-ci`).

---

## 7. Riscos Técnicos, Armadilhas & Mitigações

| ID | Risco | Prob./Impacto | Mitigação objetiva | Gatilho de verificação |
|---|---|---|---|---|
| R-01 | **Licença AGPL** (Ultralytics) contaminar o produto | M/A | Baseline isolado em `third_party_baselines/` (não importado por `src/`); guard de licença no loader (RNF-11); champion padrão RF-DETR Apache-2.0; SegFormer NVIDIA bloqueado | `test_model_license_guard`; `grep -r "import ultralytics" src/` vazio no CI |
| R-02 | **ShareAlike** (RDD2022 CC BY-SA 4.0, Mapillary CC BY-SA) | M/M | Dataset processado e exports derivados de imagens são publicados (se publicados) sob CC BY-SA com atribuição; se o status jurídico de pesos treinados sob SA for relevante para uso comercial, consultar jurídico — **não resolvido por este PRD** | `data/sources.yaml` com licença por fonte; atribuição no GeoJSON |
| R-03 | **Desbalanceamento** (D40 ≈ 12% das instâncias RDD) | A/M | Oversampling 2× de imagens com D40/D20; métricas por classe obrigatórias; limiar por classe opcional | `val_ap50_pothole` logado; alerta se < 0,5 × média |
| R-04 | **Domain shift** (países, câmeras, Brasil) | A/A | Teste de domínio BR (D2) desde o MVP; v1 inclui Mapillary BR revisado via HITL e re-treino; augmentations de qualidade de celular | `br_map50_super` em todo run |
| R-05 | **Rótulos ruidosos/inconsistentes** entre datasets (trinca fina vs. jacaré) | A/M | Avaliar também no nível super-classe; matriz de confusão logada | `eval/confusion_matrix.png` |
| R-06 | **Blur/qualidade** (vibração, noite, chuva, para-brisa) | A/M | `quality` antes da inferência; limiares calibrados; frames inúteis contados mas não inferidos | `test_blur_score_*`; % `is_usable` no relatório de inspeção |
| R-07 | **GPS impreciso** e defeito ≠ posição da câmera | A/M | Raio de merge 5 m + `gps_accuracy_m`; P1 projeção por homografia de solo plano; `geo_source` exposto; nunca afirmar precisão sub-métrica | `test_projection_*`; teste com rota sintética |
| R-08 | **Duplicatas** do mesmo defeito em frames consecutivos | A/A | Dedup espaço-temporal (5 m, 10 s) + merge histórico (Q2) | `test_cluster_merges_consecutive_frames` |
| R-09 | **VRAM/latência** em máquina local fraca | M/A | Modelos Small/N; ORT CPU; INT8 onde não degradar; `ORT_THREADS`; processar 1 frame a cada 5 m (não todo frame de vídeo) | RNF-01/03/17 |
| R-10 | **Vazamento entre splits** (frames quase idênticos) | A/A | pHash + blocos contíguos; teste de vazamento | `test_split_no_phash_leakage` |
| R-11 | **Classe remendo sem dados licenciados** | A/M | Desabilitada no MVP; habilitar só com ≥ 300 instâncias licenciadas (D3/D7/HITL) | flag em `classes.yaml` |
| R-12 | **Privacidade/LGPD** em imagens de rua próprias | M/A | MVP: `roi_crop` (persiste só metade inferior/pista); v1: EgoBlur; nunca enviar imagem não anonimizada a APIs externas | RNF-09/10 |
| R-13 | **Dependência de serviços externos** (Mapillary token, OpenFreeMap, Gemini) | M/B | Todos opcionais; demo funciona offline com rota sintética e tiles podem ser substituídos | `docker compose up` sem internet passa health/predict |
| R-14 | **Export ONNX quebrar** (ops de DETR, shapes dinâmicos) | M/A | Opset fixado; shape de entrada estático no MVP; teste de paridade obrigatório antes do registro; fallback D-FINE (export oficial) | `test_onnx_parity` |
| R-15 | **Transferência DGX→local** bloqueada por rede | M/M | Bundle offline (`tar.zst` + SHA256SUMS) como caminho primário | `import_bundle` valida checksums |
| R-16 | **Mudança de APIs/limites** (Gemini, Cloud Run, Mapillary) | A/B | Isolados em P2/opcional; números documentados com data | — |
| R-17 | **Pesos ImageNet de encoders** com licença não verificada | B/M | Registrar `weights_origin` no model card; P2: avaliar encoder treinado do zero se necessário | model card |

---

## 8. Roadmap por Fases & Critérios de Aceite

**Regra de ouro:** uma fase só está concluída quando **todos** os critérios de aceite passam e o resultado foi registrado em `docs/phase_reports/phase_<n>.md` (saída dos comandos). Comandos assumem bash (Linux, WSL2 ou Git Bash) na raiz do repo, com `uv`, Docker e `jq` instalados. Marcadores: **[LOCAL]** = máquina do usuário; **[DGX]** = somente treino/export.

Estimativa total: **~190–240 h** (≈ 10–12 semanas a 20 h/semana) — nível **sênior/avançado**.

### Fase 0 — Setup & Dados (≈ 30–40 h)

**Checklist técnico**
- [ ] [LOCAL] Criar repo com a árvore 5.3, `pyproject.toml` (Python 3.12, extras: `api`, `train`, `dev`, `gpu`), `uv.lock`, `ruff.toml` (line-length 100, regras `E,F,I,B,UP,N,SIM`), `LICENSE` Apache-2.0, `.env.example`, `.gitignore` (data/, models/, mlruns*/).
- [ ] [LOCAL] `src/asfalto/schemas/*` exatamente como 5.4; `settings.py` com pydantic-settings.
- [ ] [LOCAL] `configs/classes.yaml` (3.3), `quality.yaml`, `severity.yaml`, `isp.yaml`.
- [ ] [LOCAL] `docker-compose.yml` com `db` e `mlflow` (5.10), `docker/initdb/01_mlflow_db.sql`.
- [ ] [LOCAL] Alembic + migração `0001_initial` com DDL 5.6.
- [ ] [LOCAL] `scripts/make_fixtures.py` + fixtures commitadas (6.7).
- [ ] [LOCAL+DGX] `asfalto.data.download` (RDD2022 por país a partir dos links do README sekilab; D2 Mendeley) com verificação de SHA-256 e registro em `data/sources.yaml` (url, licença, data, sha256).
- [ ] [LOCAL+DGX] `convert_rdd.py` (VOC→COCO canônico), `convert_br_dnit.py` (máscaras→PNG de índice + COCO via componentes conexos), `split.py` (6.2), `manifest.py`.
- [ ] [LOCAL] Testes unitários: schemas, classmap, conversores (com fixtures), split.
- [ ] [DGX] Executar pipeline de dados completo na DGX e salvar estatísticas (`data/processed/stats.json`: imagens e instâncias por classe/split/país).

**Critérios de aceite (todos obrigatórios)**
```bash
# A0.1 Lint e formatação
uv run ruff check . && uv run ruff format --check .            # exit 0

# A0.2 Testes unitários da fase
uv run pytest -q tests/unit/test_schemas.py tests/unit/test_classmap.py \
  tests/unit/test_convert_rdd.py tests/unit/test_convert_br_dnit.py tests/unit/test_split.py
# esperado: 0 failed. Testes mínimos obrigatórios:
#  test_bbox_rejects_degenerate, test_review_relabel_requires_new_cls,
#  test_rdd_d00_maps_to_crack_longitudinal, test_rdd_d43_is_dropped,
#  test_br_mask_to_bbox_connected_components, test_seg_mask_priority_pothole_over_road,
#  test_split_deterministic_seed42, test_split_no_phash_leakage

# A0.3 Infra sobe e fica saudável
docker compose up -d db mlflow
docker compose ps --format json | jq -r '.Health' | sort -u      # apenas "healthy"
curl -sf localhost:5000/health                                     # contém "OK"

# A0.4 Migração aplica e cria índices GIST
uv run alembic upgrade head
docker compose exec -T db psql -U asfalto -d asfalto -tAc \
 "select count(*) from pg_indexes where indexdef ilike '%USING gist%';"   # >= 7

# A0.5 (DGX) Dados processados e manifestos
uv run python -m asfalto.data.validate --dataset rdd2022_mvp       # imprime "OK" e exit 0
uv run python -m asfalto.data.validate --dataset br_dnit           # imprime "OK" e exit 0
jq '.splits.train.n_images > 0 and .splits.val.n_images > 0 and .splits.test.n_images > 0' \
  data/splits/rdd2022_mvp/manifest.json                            # true
jq '.n_images' data/splits/br_dnit/manifest.json                   # 2235 (ou nº documentado de imagens válidas com justificativa)
```

### Fase 1 — MVP Funcional (≈ 70–85 h)

**Checklist técnico**
- [ ] [DGX] Treinar RF-DETR-S (`configs/train/det_rfdetr_s.yaml`) e U-Net-R34 (`seg_unet_r34.yaml`); avaliar (6.4) incluindo D2-test; exportar ONNX FP32; rodar paridade; gerar bundles.
- [ ] [LOCAL] `asfalto.mlops.import_bundle` + `registry promote`; registrar ambos como `champion`.
- [ ] [LOCAL] `inference/session.py` (providers CPU/CUDA, threads), adapters `rfdetr` e `canonical`, `segmenter.py`, `pipeline.py` (qualidade → ROI/privacidade → detector ∥ segmentador → fusão `inside_road` + severidade), `overlay.py`.
- [ ] [LOCAL] Guard de licença (RNF-11).
- [ ] [LOCAL] `geo/exif.py`, `geo/synthetic.py`, `geo/utm.py`, `geo/dedup.py`, `geo/isp.py`; repositório DB; merge histórico (Q2).
- [ ] [LOCAL] Rotas P0 da tabela 5.5; `api.Dockerfile`; serviço `api` no compose com `alembic upgrade head` no entrypoint.
- [ ] [LOCAL] `scripts/demo_seed.py`: cria inspeção `demo-sintetica`, envia 40 imagens (D2-test ou fixtures) ao longo de `data/demo/route_demo.geojson` com `geo_source=synthetic`, finaliza (dedup + ISP).
- [ ] [LOCAL] Ingestão Mapillary mínima (script CLI, sem job): baixar ≤ 200 imagens de um bbox BR para `inspection source=mapillary` com atribuição.
- [ ] [LOCAL] Testes unitários e de integração da fase; `scripts/bench_api.py`.

**Critérios de aceite**
```bash
# A1.1 (DGX) Métricas mínimas registradas no bundle
jq '.val_map50 >= 0.45 and .["val_f1@0.5"] >= 0.50' bundle_det/metrics.json     # true
jq '.br_iou_road >= 0.85 and .br_iou_pothole >= 0.40 and .br_iou_crack >= 0.25' bundle_seg/metrics.json  # true
uv run pytest -q -m slow tests/model/test_onnx_parity.py           # 0 failed (RNF-07 FP32)

# A1.2 (LOCAL) Registry
uv run python -m asfalto.mlops.registry show asfalto-detector --alias champion   # imprime versão e license=Apache-2.0
uv run python -m asfalto.mlops.registry show asfalto-segmenter --alias champion

# A1.3 Stack completa sobe do zero
docker compose down -v && cp -n .env.example .env && docker compose up -d --build
bash scripts/wait_ready.sh 60                                       # exit 0
curl -s localhost:8000/health                                       # {"status":"ok"}
curl -s localhost:8000/ready | jq -r .status                        # ready

# A1.4 Predict stateless
curl -s -F image=@tests/fixtures/images/synthetic_pothole_01.jpg localhost:8000/v1/predict \
 | jq -e '.quality.is_usable == true and (.detections|type=="array") and .timings_ms.total > 0'   # true
curl -s -F image=@tests/fixtures/images/synthetic_blur_01.jpg localhost:8000/v1/predict \
 | jq -e '.quality.is_usable == false and (.quality.reasons|index("blurry")) != null'              # true
curl -s -o /tmp/ov.png -w '%{content_type}' -F image=@tests/fixtures/images/synthetic_pothole_01.jpg \
  localhost:8000/v1/predict/overlay                                 # image/png

# A1.5 Fluxo georreferenciado + GeoJSON
uv run python scripts/demo_seed.py --api http://localhost:8000      # imprime inspection_id e "OK"
curl -s "localhost:8000/v1/defects?bbox=-180,-90,180,90&include_synthetic=true" \
 | jq -e '.type=="FeatureCollection" and (.features|length) > 0 and (.features[0].geometry.type=="Point")'  # true
curl -s "localhost:8000/v1/segments?bbox=-180,-90,180,90" \
 | jq -e '[.features[].properties.isp] | all(. >= 0 and . <= 100)'  # true
curl -s "localhost:8000/v1/defects?bbox=-180,-90,180,90" | jq '.features|length'   # 0 (sintéticos ocultos por padrão)

# A1.6 Erros de contrato
curl -s -o /dev/null -w '%{http_code}' -X POST localhost:8000/v1/inspections \
  -H 'Content-Type: application/json' -d '{"name":"x","source":"drone"}'           # 422
curl -s -o /dev/null -w '%{http_code}' localhost:8000/v1/defects                   # 422 (bbox obrigatório)

# A1.7 Testes
uv run pytest -q tests/unit tests/integration
# obrigatórios (0 failed): test_blur_score_sharp_vs_blurred, test_quality_reasons_too_dark,
#  test_exif_gps_parsing, test_synthetic_route_spacing_5m, test_utm_zone_for_sao_paulo (EPSG:32723),
#  test_cluster_merges_consecutive_frames, test_cluster_keeps_distinct_classes_apart,
#  test_isp_is_100_without_defects, test_isp_monotonic_decreasing, test_isp_bounds,
#  test_inside_road_filter, test_severity_thresholds, test_model_license_guard_blocks_agpl,
#  test_privacy_roi_crop, test_api_health, test_api_predict_dummy_model,
#  test_api_frames_requires_georeference_422, test_api_defects_geojson_rfc7946,
#  test_merge_history_within_5m, test_spatial_index_used (EXPLAIN contém "ix_defects_geom")

# A1.8 Latência CPU (máquina de referência, modelos champion reais)
uv run python scripts/bench_api.py --url http://localhost:8000 --image data/demo/bench_1920x1080.jpg \
  --n 100 --warmup 10 --json | jq -e '.p95_ms <= 2000'               # true (RNF-01)
```

### Fase 2 — Produto Completo & Otimização (≈ 60–75 h)

**Checklist técnico**
- [ ] [DGX] Treinar D-FINE-S e YOLO26s (baseline isolado), DeepLabV3+ e SegFormer-B0; mesmos splits/manifest; tabela comparativa gerada por `asfalto.eval.report` (Markdown + MLflow).
- [ ] [DGX] Export FP16 e INT8 (6.6); paridade por precisão.
- [ ] [LOCAL] Benchmark de runtime local (CPU e, se houver, GPU) → `asfalto-runtime-bench`; escolher champion por regra: maior `val_map50` entre modelos com licença permitida e `p95_ms` CPU ≤ 2000 (empate → menor p95).
- [ ] [LOCAL] HITL: rotas review/export (P1), `AUTO_ACCEPT_THRESHOLD`, auditoria em `reviews`, atualização de `defects.status` (aceite → `confirmed`; todas observações rejeitadas → `rejected`).
- [ ] [LOCAL] Vídeo + GPX (job em `BackgroundTasks` + tabela `jobs`), amostragem por distância, `inspections.track`.
- [ ] [LOCAL] Projeção do defeito à frente (homografia de solo plano) e `repaired_suspected` (RF-24).
- [ ] [LOCAL] Segmentos persistentes importados de GeoJSON OSM (RF-23).
- [ ] [LOCAL] Privacidade EgoBlur (`PRIVACY_MODE=egoblur`), executado só para frames persistidos.
- [ ] [LOCAL] Dashboard `web/` (Next.js + TS + MapLibre + OpenFreeMap): camadas defeitos (cor por classe, tamanho por severidade) e trechos (cor por `isp_class`), filtros, painel de histórico, tela de revisão com atalhos de teclado (A=aceitar, R=rejeitar, 1–4=reclassificar).
- [ ] [DGX] Ciclo de re-treino: export COCO revisado → DGX → fine-tune → novo bundle `challenger`.

**Critérios de aceite**
```bash
# A2.1 Comparação registrada (6 modelos) e champion por regra
uv run python -m asfalto.eval.report --experiment asfalto-detection --out docs/reports/det_comparison.md
grep -c '^| ' docs/reports/det_comparison.md                         # >= 5 (cabeçalho+sep+3 modelos)
uv run python -m asfalto.eval.report --experiment asfalto-segmentation --out docs/reports/seg_comparison.md
uv run python -m asfalto.mlops.registry show asfalto-detector --alias champion | grep -E 'license=(Apache-2.0|MIT)'  # match

# A2.2 Runtime
uv run python -m asfalto.bench.runtime --model asfalto-detector@champion --providers cpu,cpu-int8 --n 100 --json \
 | jq -e '.cpu.p95_ms > 0 and (.["cpu-int8"].delta_map50 | . != null)'          # true
uv run pytest -q -m slow tests/model/test_onnx_parity.py           # FP16/INT8 dentro de RNF-07 ou INT8 marcado "rejected" no report

# A2.3 HITL
docker compose up -d --build
OBS=$(curl -s "localhost:8000/v1/review/queue?limit=1" -H "X-API-Key: $API_KEY" | jq -r '.[0].observation_id')
curl -s -X POST "localhost:8000/v1/review/$OBS" -H "X-API-Key: $API_KEY" -H 'Content-Type: application/json' \
  -d '{"action":"relabel","new_cls":"pothole","reviewer":"qa"}' | jq -r .review_status   # relabeled
curl -s -o /dev/null -w '%{http_code}' -X POST "localhost:8000/v1/review/$OBS" -H "X-API-Key: $API_KEY" \
  -H 'Content-Type: application/json' -d '{"action":"accept","reviewer":"qa"}'           # 409
curl -s -o /tmp/train.zip "localhost:8000/v1/export/training?format=coco" -H "X-API-Key: $API_KEY" \
  && unzip -l /tmp/train.zip | grep -c annotations.json                                 # 1

# A2.4 Vídeo + GPX (fixture tests/fixtures/video/drive_10s.mp4 + gpx/track_small.gpx)
INSP=$(curl -s -X POST localhost:8000/v1/inspections -H "X-API-Key: $API_KEY" -H 'Content-Type: application/json' \
  -d '{"name":"video-ci","source":"dashcam"}' | jq -r .id)
curl -s -F gpx=@tests/fixtures/gpx/track_small.gpx "localhost:8000/v1/inspections/$INSP/track" \
  -H "X-API-Key: $API_KEY" | jq -e '.n_points == 30'                                    # true
JOB=$(curl -s -F video=@tests/fixtures/video/drive_10s.mp4 -F sample_every_m=5 \
  "localhost:8000/v1/inspections/$INSP/video" -H "X-API-Key: $API_KEY" | jq -r .id)
# após poll: status "done" em <= 120 s
curl -s "localhost:8000/v1/jobs/$JOB" | jq -r .status                                    # done

# A2.5 Histórico entre inspeções
uv run pytest -q tests/integration/test_history.py
# obrigatórios: test_second_inspection_merges_same_defect (n_observations == 2),
#  test_repaired_suspected_after_two_misses, test_rejected_defect_hidden_from_map

# A2.6 Dashboard
docker compose --profile web up -d --build
curl -s -o /dev/null -w '%{http_code}' localhost:3000               # 200
cd web && npm run lint && npm run typecheck && npm run test -- --run   # 0 erros (testes: render do mapa com GeoJSON fixture, fila de revisão)

# A2.7 Privacidade
uv run pytest -q tests/integration/test_privacy.py   # test_egoblur_mode_sets_privacy_blurred_true (marcado slow se baixar pesos)
```

### Fase 3 — Testes, CI, Observabilidade e README (≈ 30–40 h)

**Checklist técnico**
- [ ] [LOCAL] `.github/workflows/ci.yml`: jobs `lint` (ruff + mypy parcial), `unit`, `integration` (service `postgis/postgis:17-3.5`, `MODEL_SOURCE=local`, `MODELS_DIR=tests/fixtures/onnx`), `docker-build` (build `api` sem push), `web` (lint/typecheck/test) — cache do uv; timeout 15 min; sem segredos.
- [ ] [LOCAL] Cobertura ≥ 80% (RNF-13) com `--cov-fail-under=80`.
- [ ] [LOCAL] Logs JSON + `request_id` (header `X-Request-ID` propagado), `/metrics` (prometheus-client), métricas de RNF-14.
- [ ] [LOCAL] `scripts/bench_spatial.py` (100k defeitos sintéticos) e `scripts/bench_batch.py`.
- [ ] [LOCAL] `README.md` (pt-BR): visão, arquitetura (Mermaid), quickstart (`docker compose up`), fronteira DGX/local, tabela de datasets/licenças/atribuições, resultados (tabelas do A2.1 e runtime), limitações (ISP ≠ PCI, precisão GPS), como contribuir; `MODEL_CARD.md` para detector e segmentador; `THIRD_PARTY_LICENSES.md`.
- [ ] [LOCAL] `docs/phase_reports/phase_{0..3}.md` com saídas dos critérios.
- [ ] [LOCAL] (P2, opcional) Cloud Run demo (5.12) — fora dos critérios.

**Critérios de aceite**
```bash
# A3.1 CI verde no GitHub (branch main)
gh run list --workflow ci.yml --branch main --limit 1 --json conclusion -q '.[0].conclusion'   # success
grep -E 'runs-on:' .github/workflows/ci.yml | grep -vc 'ubuntu-latest'                      # 0 (só runners CPU padrão)

# A3.2 Cobertura
uv run pytest -q -m "not slow and not gpu and not data" --cov=src/asfalto --cov-fail-under=80   # exit 0

# A3.3 Observabilidade
curl -s -H 'X-Request-ID: abc123' -F image=@tests/fixtures/images/synthetic_pothole_01.jpg \
  -D - -o /dev/null localhost:8000/v1/predict | grep -i 'x-request-id: abc123'                   # match
curl -s localhost:8000/metrics | grep -E '^asfalto_inference_seconds_bucket' | head -1           # linha presente
docker compose logs api --since 1m | tail -1 | jq -e '.request_id and .latency_ms'               # true

# A3.4 Performance espacial e lote
uv run python scripts/bench_spatial.py --n 100000 --json | jq -e '.p95_ms <= 300 and .uses_gist == true'  # true
uv run python scripts/bench_batch.py --frames 200 --json | jq -e '.total_s <= 480'                         # true

# A3.5 Reprodutibilidade de serviço em máquina limpa
git clone <repo> /tmp/asfalto && cd /tmp/asfalto && cp .env.example .env \
  && MODEL_SOURCE=local MODELS_DIR=./tests/fixtures/onnx docker compose up -d --build \
  && bash scripts/wait_ready.sh 120 && curl -s localhost:8000/health                            # {"status":"ok"}

# A3.6 Higiene
uv run ruff check . && uv run ruff format --check .                                              # exit 0
grep -rn "import ultralytics" src/ ; test $? -eq 1                                               # nenhum import
test -s README.md && test -s THIRD_PARTY_LICENSES.md && test -s MODEL_CARD.md                    # exit 0
```

### Resumo de esforço
| Fase | Horas | Onde |
|---|---|---|
| 0 Setup & Dados | 30–40 | Local + DGX (dados) |
| 1 MVP | 70–85 | DGX (treino 2 modelos) + Local (API/DB/geo) |
| 2 Produto & Otimização | 60–75 | DGX (4 modelos extras, export) + Local (HITL, vídeo, web, bench) |
| 3 CI/Obs/README | 30–40 | Local + GitHub |
| **Total** | **~190–240 h** | |

---

## 9. Itens não verificados (consolidado)
1. Licença e conteúdo exato do **BR-AsPaveDam** (Zenodo 16291115 retornou erro 500).
2. Licença do **GAPs** e do **CRACK500** (README sem licença).
3. Se os rótulos de **teste do RDD2022** são públicos (assumido que não).
4. Licenças individuais de datasets **Roboflow Universe/Kaggle** (páginas retornaram 403).
5. Licença do dataset **IEEE DataPort five-class** (apenas snippet de busca).
6. ~~Limites numéricos do free tier do Gemini~~ → **resolvido** [V-AI Studio: painel de rate limits do projeto do autor, 2026-12-13] (ver 5.11). Continua não verificado se os limites mudam sem aviso: revalidar no AI Studio antes de cada fase que use Gemini.
7. Página figshare do RDD2022 (403) — licença confirmada via README oficial do sekilab.
8. Texto da política de uso do tile server do OSM.
9. Licença dos pesos ImageNet dos encoders usados pelo smp/timm.
10. Tag exata do contêiner NGC PyTorch a usar na DGX.
11. Situação atual (pós-2022) do produto Michelin/RoadBotics.
12. Precisão típica de GPS de celular (3–10 m é valor de referência, não medido).

---

## 10. Referências (verificadas em 2026-12-13)

**Datasets**
- RDD2022 — paper: https://arxiv.org/abs/2209.08538 · figshare: https://figshare.com/articles/dataset/RDD2022_-_The_multi-national_Road_Damage_Dataset_released_through_CRDDC_2022/21431547 · repo: https://github.com/sekilab/RoadDamageDetector
- CRDDC'2022 (F1 76%): https://arxiv.org/abs/2211.11362
- Cracks and Potholes in Road Images (BR/DNIT): https://data.mendeley.com/datasets/t576ydh9v8/4 · https://datasetninja.com/cracks-and-potholes-in-road
- BR-AsPaveDam: https://sol.sbc.org.br/index.php/ssv/article/download/39495/39267 · https://doi.org/10.5281/zenodo.16291115
- CRACK500: https://github.com/fyangneil/pavement-crack-detection · https://arxiv.org/pdf/1901.06340
- DeepCrack: https://github.com/yhlleo/DeepCrack
- CrackForest: https://github.com/cuilimeng/CrackForest-dataset
- GAPs: https://www.tu-ilmenau.de/fileadmin/Bereiche/IA/neurob/Publikationen/conferences_int/2017/Eisenbach-IJCNN-2017.pdf · https://pypi.org/project/gaps-dataset/
- Mapillary API: https://www.mapillary.com/developer/api-documentation · licença: https://help.mapillary.com/hc/en-us/articles/115001770409-Licenses · termos: https://mapillary.com/legal
- KartaView: https://wiki.openstreetmap.org/wiki/KartaView
- Cityscapes (licença): https://www.cityscapes-dataset.com/license/
- Mapillary Vistas: https://openaccess.thecvf.com/content_ICCV_2017/papers/Neuhold_The_Mapillary_Vistas_ICCV_2017_paper.pdf
- Five-class road damage (IEEE DataPort): https://ieee-dataport.org/documents/five-class-road-damage-dataset

**Modelos e licenças**
- Ultralytics licença: https://www.ultralytics.com/license · YOLO26: https://docs.ultralytics.com/models/yolo26/
- RF-DETR: https://github.com/roboflow/rf-detr · licenças: https://roboflow.com/model-licenses/rf-detr · export: https://rfdetr.roboflow.com/latest/learn/export/
- D-FINE: https://github.com/Peterande/D-FINE
- RT-DETR: https://github.com/lyuwenyu/RT-DETR · https://huggingface.co/docs/transformers/model_doc/rt_detr_v2
- SegFormer (licença pesos): https://huggingface.co/nvidia/mit-b0
- segmentation_models_pytorch: https://github.com/qubvel-org/segmentation_models.pytorch
- EgoBlur: https://huggingface.co/projectaria/EgoBlur · https://facebookresearch.github.io/projectaria_tools/docs/open_models/egoblur
- ONNX Runtime quantização: https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html
- Ollama qwen3-vl: https://registry.ollama.ai/library/qwen3-vl

**Infra / MLOps / Mapas / Cloud**
- MLflow tracking server: https://mlflow.org/docs/latest/self-hosting/architecture/tracking-server/
- PostGIS Docker: https://github.com/postgis/docker-postgis
- OpenFreeMap: https://openfreemap.org · https://openfreemap.org/quick_start/
- Gemini modelos: https://aistudio.google.com/docs/models · preços/free tier: https://aistudio.google.com/docs/pricing · rate limits: https://aistudio.google.com/docs/rate-limits
- Cloud Run preços: https://cloud.google.com/run/pricing

**Mercado / referências de produto**
- Vaisala RoadAI: https://www.vaisala.com/en/blog/2023-01/how-road-condition-analysis-computer-vision-changing-cities-and-transportation-departments
- Michelin adquire RoadBotics: https://www.cs.cmu.edu/news/2022/michelin-acquires-roadbotics
- vialytics: https://www.vialytics.de/en/system
- oracl4/RoadDamageDetection: https://github.com/oracl4/RoadDamageDetection
- iWatchRoad: https://arxiv.org/abs/2508.10945
