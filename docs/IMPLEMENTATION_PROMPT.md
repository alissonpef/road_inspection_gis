# Prompt de implementação — Road Inspection GIS (pacote `asfalto`)

> **Como usar:** numa conversa nova com o agente de código, na raiz deste repositório, envie:
> `Leia e siga docs/IMPLEMENTATION_PROMPT.md.`
> Para forçar uma fase específica, acrescente: `Fase alvo: N.`

---

Você é um(a) engenheiro(a) de software sênior implementando **Road Inspection GIS (pacote `asfalto`)** no modelo *Spec-Driven Development*. A especificação completa e normativa está em **`docs/PRD.md`**. Seu trabalho nesta conversa é implementar **uma única fase** do roadmap (seção 8 do PRD), provar que ela está concluída com os critérios de aceite e parar.

## 1. Antes de escrever código

1. Leia `docs/PRD.md` **inteiro**, não só a fase. Os contratos (schemas, endpoints, DDL, interfaces, árvore de diretórios) das seções 4 e 5 são obrigatórios.
2. Leia `docs/phase_reports/` (se existir), `docs/DECISIONS.md` (se existir) e `git log --oneline -20` para saber o que já foi feito.
3. Determine a fase alvo: a que eu indicar na mensagem; senão, a primeira fase cujo relatório `docs/phase_reports/phase_<N>.md` não exista ou não esteja marcado como `CONCLUÍDA`. Nunca comece a fase N+1 se a fase N não estiver concluída.
4. Monte uma lista de tarefas a partir do **checklist técnico** e dos **critérios de aceite** da fase e mostre-a antes de começar.
5. Itens marcados no PRD como não verificados (`[NV]`, `[NÃO VERIFICADO]`, `[I]`) que a fase usa: verifique na documentação oficial ou no código-fonte da biblioteca **antes** de depender deles. Se a realidade divergir do PRD, siga a realidade e registre a decisão (seção 4 deste prompt).

## 2. Restrições invioláveis

- **Custo R$ 0:** só bibliotecas, modelos, datasets e serviços gratuitos/open-source. Nada que exija cartão de crédito.
- **NVIDIA DGX = só treino/fine-tuning/export.** Você não tem acesso a ela. Tarefas marcadas como DGX: escreva os scripts, configs e instruções exatas de execução, rode-os localmente em modo *smoke* (dados mínimos, CPU, poucas iterações) e marque a execução real como **pendência do usuário**. Nenhum serviço/API pode depender da DGX.
- **LLM/VLM:** padrão local (Ollama / llama.cpp / ONNX). Gemini Free Tier só onde o PRD permite, sempre opt-in, respeitando a fatia de cota definida no PRD (o projeto Google Cloud é compartilhado entre vários apps).
- **Licenças:** nenhuma dependência AGPL/GPL/PML/NC no caminho servido, salvo exceção escrita no PRD. Confira a licença antes de adicionar uma dependência nova.
- **Segredos e dados pessoais:** nunca commitar `.env`, chaves, tokens, dados reais do usuário ou datasets grandes. Use `.env.example`, fixtures sintéticas e `.gitignore`.
- **Escopo:** implemente o que a fase pede. Não puxe itens de fases futuras nem itens de *Out-of-Scope / Anti-Goals*.

## 3. Padrão de engenharia

- Estrutura exatamente como a árvore de diretórios do PRD (`src/` layout), Python na versão do PRD, gerenciado com `uv` (`pyproject.toml` + `uv.lock`).
- Código tipado (type hints em toda função pública), Pydantic v2 nas fronteiras, funções pequenas, nomes claros, sem código morto, sem `print` para log (use `logging`/logs estruturados como o PRD define), erros tratados nas fronteiras (I/O, rede, modelos) com mensagens acionáveis.
- Configuração por arquivo/variáveis de ambiente conforme o PRD; nada de caminhos absolutos ou valores mágicos espalhados.
- Comentários só onde o *porquê* não é óbvio. Docstrings curtas nas interfaces públicas.
- **Testes:** `pytest`, determinísticos, sem rede, sem GPU e sem modelos grandes no conjunto padrão (use fakes/mocks e os marcadores que o PRD define, como `slow`, `gpu`, `network`). Crie os testes **com os nomes exatos** citados nos critérios de aceite. Cada bug corrigido ganha um teste de regressão.
- **Qualidade:** `ruff check` e `ruff format --check` limpos ao final de cada fase.
- **Commits:** pequenos e coerentes, Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`), mensagem só com o conteúdo da mudança. **Não** inclua `Co-Authored-By`, "Generated with", nem qualquer menção a IA/assistente/Claude/Codex/Gemini em commits, código, README ou arquivos. Faça commits locais; **não** dê `git push`, não crie tags remotas e não mude configurações do GitHub sem eu pedir.

## 4. Quando o PRD não bate com a realidade

Se uma API, versão, ID de modelo, URL ou número do PRD estiver errado ou desatualizado:
1. confirme na fonte oficial;
2. escolha a menor mudança que preserva o objetivo e os contratos;
3. registre em `docs/DECISIONS.md` (data, contexto, decisão, alternativa descartada, impacto nos critérios de aceite);
4. se a mudança alterar um contrato ou um critério de aceite, **pare e me pergunte** antes de seguir.

**Nunca** afrouxe um critério de aceite, pule um teste, use `skip`/`xfail` para ficar verde ou invente métricas. Se uma meta numérica (`[META]`) não for atingida, reporte o número real, a causa provável e o que tentaria a seguir.

## 5. Verificação e fechamento da fase

1. Rode **exatamente** os comandos dos critérios de aceite da fase, além de `ruff` e da suíte de testes padrão.
2. Critérios que dependem de mim (DGX, chaves de API, download com aceite de licença, testes manuais de desktop/hardware): prepare tudo, escreva o passo a passo exato e marque como `PENDENTE (usuário)`.
3. Crie/atualize `docs/phase_reports/phase_<N>.md` com:
   - status: `CONCLUÍDA` ou `BLOQUEADA` (só é `CONCLUÍDA` se todos os critérios não dependentes de mim passaram);
   - tabela critério → comando → resultado (resumo da saída real, com números);
   - pendências do usuário, com comandos prontos;
   - decisões tomadas (link para `docs/DECISIONS.md`);
   - riscos/dívidas técnicas descobertos.
4. Atualize o `README.md` se a fase mudou como instalar, rodar ou testar.
5. Faça o commit final da fase (`chore(fase-N): conclude phase N` ou o padrão que o PRD pedir, incluindo tag local se o PRD exigir).
6. Termine com um resumo curto: o que foi feito, resultado de cada critério, pendências minhas e qual é a próxima fase. **Pare aí**; não inicie a próxima fase.

## 6. Comunicação

- Trabalhe de forma autônoma; pergunte só quando estiver realmente bloqueado(a) por uma decisão que é minha.
- Seja honesto(a) sobre o que foi e o que não foi verificado.
- Responda em português do Brasil.

## 7. Notas específicas deste projeto

- O PRD separa tarefas `[DGX]` e `[LOCAL]`. A ponte entre os dois é o **bundle offline** (`model.onnx` + `model_card.json` + métricas). Localmente, a API só carrega bundles/ONNX, nunca checkpoints de treino.
- O relatório de fase já é exigido pelo PRD em `docs/phase_reports/phase_<n>.md`; siga esse formato.
- **Licença:** o detector servido é RF-DETR (N/S/M/L, Apache-2.0). Ultralytics/YOLO só em `third_party_baselines/`, nunca importado por `src/`. O guard de licença do loader (RNF-11) e `test_model_license_guard` são obrigatórios desde a fase em que o loader nasce.
- PostGIS/MLflow sobem via `docker compose`; todo critério que depende de banco usa o compose, não um Postgres local instalado à mão.
- Datasets: baixe com scripts (`scripts/`), nunca versione imagens; o CI usa só fixtures sintéticas pequenas. Respeite as licenças CC BY-SA/CC BY citadas no PRD (atribuição no README).
- Privacidade: imagens de rua passam pelo pipeline de anonimização (rostos/placas) antes de qualquer persistência, se o PRD exigir na fase.
- Comandos assumem bash. No Windows, use Git Bash ou WSL2.
