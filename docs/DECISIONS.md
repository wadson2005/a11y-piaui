# Decisões técnicas (ADR resumido)

## ADR-001 — Linguagem: Python (em vez de Node.js)

**Contexto.** O artigo do TCC descreve "Node.js + Puppeteer". Os exemplos de CLI
do enunciado e o perfil do desenvolvedor são Python.

**Decisão.** Python 3.12+. O texto da metodologia será ajustado (troca de
tecnologia) pelo autor.

**Consequência.** `axe-core` (biblioteca JS) continua sendo executado **no
navegador**, injetado como script — portanto a mudança de linguagem do
*driver* não altera o motor de avaliação nem os resultados.

## ADR-002 — Navegador: Playwright (em vez de Puppeteer)

**Decisão.** Playwright for Python (Chromium headless).

**Justificativa.** Auto-waiting mais robusto, suporte oficial a Python,
isolamento por `BrowserContext`, e ferramental de teste. Puppeteer não tem
binding Python de primeira parte.

**Impacto no TCC.** Uma frase da seção de metodologia ("Puppeteer" → "Playwright").
O DOM renderizado e o axe-core permanecem idênticos.

## ADR-003 — Persistência: SQLAlchemy 2.0 + Alembic (em vez de Django)

**Decisão.** SQLAlchemy 2.0 (uso síncrono) + Alembic + SQLite por padrão
(Postgres suportado via `DATABASE_URL`). CLI em Typer.

**Justificativa.** O sistema é um *batch pipeline* com consultas analíticas
pesadas (agregações por regra, impacto, WCAG, evolução temporal). Django traria
admin e `manage.py` "de graça", mas o ORM do Django é menos flexível para essas
agregações e o peso do framework não se paga sem um dashboard (adiado). Camadas
explícitas favorecem SOLID/KISS e testes com pytest. Emparelha naturalmente com
FastAPI quando a API/dashboard entrar.

**Uso síncrono.** O gargalo de concorrência está no navegador (I/O de rede). As
escritas são curtas e feitas **uma transação por município** (`session_scope`),
o que dá persistência incremental e `resume`.

## ADR-004 — axe-core vendorizado e versão fixa

**Decisão.** `vendor/axe-core/axe.min.js` @ 4.10.2, versão registrada por
avaliação (`site_evaluations.axe_version`, `raw_axe_results.axe_test_engine`).
Fallback: baixar da CDN (jsDelivr, versão fixada) se o arquivo faltar.

**Justificativa.** Reprodutibilidade — nenhuma atualização silenciosa de regras
entre execuções. `scripts/fetch_axe_core.py <versão>` troca a versão de forma
explícita e rastreável.

## ADR-005 — Escopo: apenas a homepage

**Decisão.** Avalia-se somente a página inicial de cada portal. O crawler **não
segue links**.

**Justificativa.** Decisão explícita do TCC: "O escopo será delimitado à
homepage de cada portal". `config_snapshot.scope = "homepage"` registra isso em
cada execução.

## ADR-006 — Descoberta de URLs: heurística + busca + validação + revisão manual

**Contexto.** Não existe registro oficial legível por máquina dos sites das
prefeituras do Piauí.

**Decisão.** Pipeline com procedência auditável:
1. Municípios da **API do IBGE** (UF 22) — fonte documentada; a contagem é
   comparada com o esperado (~224) e uma divergência gera aviso, não é assumida.
2. Candidatas por **heurística de domínio** (`{slug}.pi.gov.br`,
   `www.{slug}.pi.gov.br`, `pm{slug}.pi.gov.br`, …).
3. **Busca** opcional (provider plugável: DuckDuckGo padrão, Google CSE
   opcional, `none`) com *blocklist* de domínios não-oficiais e preferência por
   `.pi.gov.br` > `.gov.br`.
4. **Validação HTTP** (DNS, SSL, timeout, redirect, `<title>`).
5. **Pontuação de confiança** 0–1 (`discovery/scoring.py`, determinística).

**Três eixos independentes (§7 do briefing), nunca colapsados num só:**
`discovery_score` (força da evidência) × `validation_status` (a URL responde?)
× `confirmation_status` (é oficial?).

`confirmation_status`: `no_url → needs_manual_review → auto_selected →
manually_confirmed` (+ `rejected`). **Score ≥ `DISCOVERY_CONFIDENCE_THRESHOLD`
(0,6) ⇒ no máximo `auto_selected`** — a URL fica *avaliável* mas o sistema
**nunca** a apresenta como oficialmente confirmada. Só ação humana
(`discovery set-url` / `discovery import-seed`) produz `manually_confirmed`,
gravando `confirmed_at` + `confirmation_source`. `discovery reject-url` marca
`rejected` (registrado). `url_candidates.status` espelha esse ciclo por
candidata; decisões humanas não são reabertas pela descoberta automática.

Cada `SiteEvaluation` guarda `site_confirmation_status` (snapshot), e
`metrics summary` separa sucessos sobre URL confirmada × auto-selecionada.
`evaluate run --only-confirmed` restringe à passada oficial estrita.

**O sistema nunca promove a "oficial" uma URL não validada.** Toda tentativa
fica registrada em `url_candidates` (o que foi tentado, o resultado e o porquê).

**Validação empírica.** Numa amostra de 6 municípios, a heurística sozinha
confirmou 6 URLs `.pi.gov.br` reais com confiança 0,90.

## ADR-007 — `incomplete` separado de `violations`

**Decisão.** `incomplete` é contado em coluna própria e **nunca** somado a
`violations`. Reportado como "indicador de risco".

**Justificativa.** Alinhamento direto à metodologia do TCC e à natureza do
axe-core (itens que exigem verificação humana).

## ADR-008 — Bruto × normalizado × métrica

**Decisão.** Três níveis distintos:
- **Bruto** (`raw_axe_results`): payload integral de `axe.run()`, gzip.
- **Normalizado** (`rule_results`, `rule_result_nodes`): consultável; tags
  preservadas verbatim; HTML de nó truncado (íntegro no bruto).
- **Métrica** (`metrics/queries.py`): **calculada sob demanda**, nunca
  materializada de forma que impeça o recálculo. Há teste que recomputa as
  contagens a partir do bruto e compara com o materializado.

## ADR-009 — Camada de interpretação WCAG separada

**Decisão.** `wcag_criteria` (mapa `axe_tag → critério`, curado do W3C) é a
**única** classificação criada pelo sistema, e fica isolada. As tags originais
do axe-core permanecem em `rule_results.tags`.

**Justificativa.** Exigência metodológica: separar "resultado da ferramenta" de
"interpretação do pesquisador". As métricas rotulam explicitamente o que é
interpretação.

## ADR-010 — Robustez e responsabilidade

- Isolamento total por município: exceção vira `CrawlError` tipado; a execução
  não para (teste cobre o caso "município N falha, N+1..224 seguem").
- Timeout por avaliação (`asyncio.wait_for`), retry com backoff só para falhas
  transitórias (timeout, conexão, browser).
- Concorrência limitada (1–16, padrão 4); `USER_AGENT` identificado; `SETTLE_MS`.
- **Nenhuma** técnica ofensiva: só navegação/GET necessários para rodar o axe.
- `resume` (retoma execução interrompida) e `retry-failed` (nova execução só com
  os que falharam) preservam o histórico.

## ADR-011 — Migração inicial via `create_all`

**Decisão.** `migrations/versions/0001_initial_schema.py` cria o schema com
`Base.metadata.create_all` (fonte única de verdade = os modelos). Alterações
**após o início da coleta** usam `alembic revision --autogenerate`.

**Justificativa.** Projeto *greenfield*; o schema é congelado antes da coleta.
`create_all` garante que a migração inicial nunca diverge dos modelos. Durante o
desenvolvimento, recriar o banco (`rm a11y_piaui.db && a11y-piaui db upgrade`).
A garantia de "não sobrescrever resultados" é sobre linhas de `EvaluationRun` /
`SiteEvaluation`, não sobre DDL.

## Pontos que dependem de decisão acadêmica

1. **Confirmação da lista de 224 URLs.** A descoberta só chega a
   `auto_selected`; a passagem para `manually_confirmed` é decisão humana e
   depende de definir a **fonte de confirmação** (portal gov.br, contato com a
   prefeitura, diário oficial). Fica registrada em `confirmation_source` +
   `confirmed_at`. Pendência: quem confirma e com que critério.
   - Sub-questão: **avaliar ou não** os municípios em `needs_manual_review`
     (hoje o `evaluate run` os inclui com a URL de melhor palpite; `dns_error`
     nesses casos é evidência fraca de "sem presença digital"). `--only-confirmed`
     dá a passada estrita.
2. **Limiar de confiança** (`DISCOVERY_CONFIDENCE_THRESHOLD`, hoje 0,6): calibrar
   com base na amostra real do Piauí.
3. **Tratamento de HTTP ≥ 400 com página renderizada.** Hoje: registra
   `http_error` mas **preserva** os dados do axe. Definir se entram ou não na
   análise de conformidade.
4. **Provider de busca.** DuckDuckGo é *best-effort*. Se a cobertura for baixa,
   considerar Google CSE (com chave) — decisão de custo/method.
5. **Versão do axe-core** a fixar para toda a coleta (hoje 4.10.2; última
   estável 4.13.x).
