/** User-facing Brazilian Portuguese (pt-BR) UI strings isolated from domain/API logic. */

export const PT_BR_CLASS_LABELS: Record<
  string,
  { code: string; label: string; shortLabel: string }
> = {
  pothole: { code: "D40", label: "Buraco", shortLabel: "Buraco" },
  crack_alligator: { code: "D20", label: "Trinca jacaré", shortLabel: "T. jacaré" },
  crack_longitudinal: { code: "D00", label: "Trinca longitudinal", shortLabel: "T. longit." },
  crack_transverse: { code: "D10", label: "Trinca transversal", shortLabel: "T. transv." },
  patch: { code: "D44", label: "Remendo", shortLabel: "Remendo" },
};

export const PT_BR_SEVERITY_LABELS: Record<string, string> = {
  high: "Alta",
  medium: "Média",
  low: "Baixa",
};

export const PT_BR_STATUS_LABELS: Record<string, string> = {
  open: "Aberto",
  confirmed: "Confirmado",
  rejected: "Rejeitado",
  repaired_suspected: "Possível reparo",
};

export const PT_BR_REVIEW_STATUS_LABELS: Record<string, string> = {
  pending: "Pendente",
  accepted: "Aceito",
  rejected: "Rejeitado",
  relabeled: "Reclassificado",
  auto_accepted: "Autoaceito",
};

export const PT_BR_GEO_SOURCE_LABELS: Record<string, string> = {
  exif: "GPS do aparelho (EXIF)",
  gpx: "Trilha GPX sincronizada",
  mapillary: "Mapillary (CC BY-SA)",
  manual: "Coordenada manual",
  synthetic: "Rota sintética (demo)",
};

export const PT_BR_QUALITY_REASON_LABELS: Record<string, string> = {
  blurry: "Imagem borrada",
  too_dark: "Muito escura",
  too_bright: "Superexposta",
  saturated: "Estouro de brilho",
};

export const PT_BR_MAP_STRINGS = {
  canvasLabel: "Mapa georreferenciado de defeitos e ISP",
  layersGroupLabel: "Camadas do mapa",
  layerSegments: "Trechos ISP",
  layerDefects: "Defeitos",
  controlsGroupLabel: "Controles de navegação do mapa",
  zoomInTitle: "Aproximar",
  zoomInLabel: "Aproximar mapa",
  zoomOutTitle: "Afastar",
  zoomOutLabel: "Afastar mapa",
  fitDataTitle: "Enquadrar dados",
  fitDataLabel: "Enquadrar todos os dados",
  legendLabel: "Legenda cartográfica ISP",
  legendTitle: "ISP (50 m)",
  goodRange: "Bom (≥80)",
  fairRange: "Regular (50–79)",
  poorRange: "Ruim (<50)",
  railLabel: "Resumo da camada e ocorrências",
  inventoryTitle: "Inventário do corredor",
  defectsWord: "defeitos",
  segmentsWord: "trechos (50 m)",
  ispHealthLabel: "Saúde do pavimento (ISP médio)",
  goodShort: "Bom",
  fairShort: "Reg.",
  poorShort: "Ruim",
  ispDisclaimer: "ISP: Índice próprio asfalto (0–100) — não é PCI ASTM D6433.",
  searchPlaceholder: "Buscar D40, buraco, trinca...",
  searchLabel: "Buscar ocorrência por classe ou código",
  sortLabel: "Ordenar ocorrências",
  sortSeverity: "Severidade",
  sortScore: "Confiança",
  sortObservations: "Observações",
  loadingDefects: "Carregando defeitos",
  emptyFilteredTitle: "Nenhuma ocorrência para estes filtros",
  emptyLoadedTitle: "Nenhum defeito carregado",
  emptyFilteredDesc:
    "Ajuste a busca ou limpe os filtros ativos para visualizar os defeitos do corredor.",
  emptyLoadedDesc:
    "Envie uma inspeção pela API ou execute uv run poe seed para popular a rota de demonstração.",
  clearFilters: "Limpar filtros",
  showMorePrefix: "Mostrar mais",
  remainingSuffix: "restantes",
};

export const PT_BR_PREDICT_STRINGS = {
  title: "Teste de Inferência ao Vivo (ONNX)",
  subtitlePrefix: "Clique em uma amostra do",
  subtitleStrong: "teste cego",
  subtitleSuffix:
    "(split nunca visto no treino) ou envie sua própria foto da via para inspecionar detecções e máscara de pista em tempo real.",
  selectDetectorLabel: "Selecionar detector",
  defaultDetector: "Detector padrão",
  thresholdLabel: "Limiar de confiança:",
  rerunBtn: "Reexecutar",
  sidebarLabel: "Envio e amostras de teste cego",
  uploadTitle: "Enviar foto da via",
  uploadHint: "Arraste um JPEG/PNG aqui ou selecione do computador",
  chooseImage: "Escolher imagem",
  samplesHeading: "Amostras de teste cego",
  samplesDescPrefix: "Imagens extraídas exclusivamente da pasta",
  samplesDescSuffix: "(fora do treino e validação). Clique para analisar ou baixe o original.",
  downloadPrefix: "Baixar",
  downloadSamplePrefix: "Baixar amostra",
  stageLabel: "Resultado da inferência",
  emptyTitle: "Selecione uma imagem para analisar",
  emptyDesc:
    "Escolha qualquer amostra do teste cego ao lado ou envie uma foto de rodovia/rua para rodar o detector ONNX.",
  viewModeLabel: "Modo de visualização",
  overlayTab: "Overlay",
  originalTab: "Original",
  splitTab: "Lado a lado",
  runningMessage: "Executando pipeline ONNX (qualidade + detecção)...",
  originalFig: "Original",
  overlayFig: "Overlay ONNX",
  detectionsLabel: "Detecções",
  occurrenceSingular: "ocorrência",
  occurrencePlural: "ocorrências",
  latencyLabel: "Latência (CPU)",
  qualityLabel: "Qualidade do frame",
  qualityApproved: "Aprovada",
  qualityRestricted: "Restrição",
  detectionsFound: "Detecções encontradas",
  localModelFallback: "modelo local",
  emptyDetectionsPrefix: "Nenhum defeito detectado acima do limiar",
  emptyDetectionsSuffix:
    "Se estiver rodando com os pesos provisórios (0.1.0-smoke), treine os modelos reais na DGX e importe os bundles no MLflow.",
  colClass: "Classe",
  colSeverity: "Severidade",
  colConfidence: "Confiança",
  colBbox: "BBox (norm.)",
};
