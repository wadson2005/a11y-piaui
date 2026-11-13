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
(outro banco poderia ser indicado em `DATABASE_URL`, mas só o SQLite foi
usado e testado). CLI em Typer.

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

## ADR-012 — Escopo de regras do axe-core restrito ao WCAG 2.1 A/AA

**Decisão.** `axe.run()` com `runOnly` pelas tags `wcag2a`, `wcag2aa`,
`wcag21a`, `wcag21aa` (configurável em `AXE_RUN_TAGS`).

**Justificativa.** Sem o filtro, o axe executa também ~30 regras
`best-practice` (ex.: `region`, `landmark-one-main`, `page-has-heading-one`),
que não são critérios WCAG, e regras do WCAG 2.2 (`target-size`). Elas
inflariam as contagens de "violações do WCAG 2.1". A tag usada fica registrada
no `config_snapshot` e no payload bruto (`toolOptions`).

## ADR-013 — Reinício do navegador sem derrubar avaliações concorrentes

**Decisão.** O reinício periódico (`BROWSER_RESTART_EVERY`) é coordenado por
`asyncio.Condition`: novas páginas aguardam, as abertas terminam, e só então o
navegador é fechado e reaberto, por uma única tarefa.

**Justificativa.** Antes, com concorrência 4, o reinício fechava o navegador
com até 3 páginas abertas, gerando `browser_error` artificiais.

## ADR-014 — Orçamento de timeout coerente com os retries

**Decisão.** Espera do evento `load` separada (`LOAD_STATE_TIMEOUT_MS`, 10 s) e
`EVALUATION_TIMEOUT_MS` padrão 180 s, com validação na configuração de que o
timeout total cobre todas as tentativas.

**Justificativa.** Com 90 s totais e até ~61 s por tentativa, a 2ª/3ª
tentativa era cortada e o site registrado como `timeout`.

## ADR-015 — Pontuação de URLs: nome no domínio, UF e unicidade

**Decisão.** Na pontuação: penalidade quando o nome do município não aparece no
domínio (`name_not_in_host`, −0,30) e quando o domínio é `.gov.br` de outra UF
(`other_uf_gov_br`, −0,50). Ao fim da descoberta, URLs `auto_selected` cujo
domínio pertence a mais de um município voltam para `needs_manual_review`.

**Justificativa.** A execução real selecionou automaticamente um agregador
(prefeituras.org) para 3 municípios, a prefeitura de Cristalândia/TO para
Cristalândia do Piauí e o portal de São José do Peixe para Campinas do Piauí.
Portais legítimos cujo domínio não contém o nome (ex.: `pmt.pi.gov.br`) passam
a exigir confirmação manual, o que é o comportamento desejado.

## ADR-016 — Certificado SSL inválido: registrar e avaliar mesmo assim

**Decisão.** Se a navegação falha por certificado inválido (`net::ERR_CERT_*`,
`net::ERR_SSL_*`), a avaliação é refeita no mesmo município com
`ignore_https_errors=True`; o resultado recebe `ssl_invalid = true`
(coluna em `site_evaluations`, migração `0002`). Desligável com `SSL_FALLBACK=false`.

**Justificativa.** O certificado inválido já é uma barreira (alerta de segurança
antes do portal) e é reportado à parte; excluir esses portais enviesaria a
amostra, pois municípios menores tendem a ter certificados mal configurados.
O conteúdo avaliado é o mesmo que o cidadão vê ao prosseguir.

**Correção associada.** A classificação de erros usava o padrão genérico `SSL`
(sem distinção de maiúsculas), que casava com a URL presente na mensagem
(ex.: `...badssl.com`). Passou a usar apenas códigos de erro do Chromium.

## ADR-017 — Classificação de presença digital em quatro categorias

**Decisão.** `metrics presenca <run>` (e o arquivo `run_<id>_presenca.csv` da
exportação) classifica todos os municípios, combinando a execução com suas
repescagens (`retry-failed`, via `parent_run_id`):

| Categoria | Critério |
|---|---|
| (a) `avaliado` | homepage carregada e axe-core executado |
| (b) `sem_site_identificado` | sem URL oficial, ou URL rejeitada na revisão |
| (c) `indisponivel` | falha de acesso em ≥ 2 tentativas em dias distintos (UTC) |
| (d) `bloqueio_acesso_automatizado` | `blocked` ou HTTP 401/403/429 — conferir manualmente |

Situações transitórias, que devem estar zeradas na análise final:
`indisponivel_aguarda_2a_tentativa`, `url_pendente_de_revisao` (avaliação sobre
URL não confirmada), `erro_da_ferramenta` e `nao_avaliado_na_execucao`.
Páginas com HTTP 404/5xx não entram nas métricas de acessibilidade (o axe
estaria avaliando a página de erro).

## ADR-018 — Painel HTML acessível gerado pelo pipeline

**Decisão.** `export dashboard <run>` gera um único HTML autocontido a partir de
`metrics/queries.py` e `metrics/presence.py` (sem agregação própria), em vez de
um painel com servidor ou biblioteca de gráficos.

- **Rastreabilidade:** o painel é refeito por comando a partir do banco; o
  rodapé registra a execução e o momento da geração.
- **Acessibilidade (o próprio objeto do TCC):** gráficos em HTML/CSS com
  `role="img"` + `aria-label`, descrição textual visível gerada dos dados e
  tabela equivalente; tabelas com `caption`, `th scope` e `aria-sort`;
  severidade sempre em texto, não só em cor; funciona sem JavaScript.
- **Sem nova dependência.** Fontes Atkinson Hyperlegible via Google Fonts, com
  fallback do sistema quando offline.

**Limitação.** Assim como as figuras, as métricas são de uma única execução; as
repescagens (`retry-failed`) só entram na classificação de presença.

## ADR-019 — Espaçamento mínimo entre acessos ao mesmo servidor

**Contexto.** Na execução 6 (2026-10-14), 44 dos 45 timeouts resolviam para o
mesmo IP (endereço omitido nesta versão; consta dos logs locais da
execução). Na repescagem 7 (2026-10-19, concorrência 1), os
dois primeiros portais desse servidor foram avaliados e **todos** os seguintes
deram `ERR_CONNECTION_TIMED_OUT`; logo depois, os mesmos portais responderam
HTTP 200 a uma requisição simples. Conclusão: o servidor bloqueia
temporariamente o IP de origem após uma rajada de conexões (cada homepage no
Chromium dispara dezenas de requisições). Sem tratamento, esses municípios
seriam classificados erroneamente como `indisponivel`.

**Decisão.** `HostThrottle` (`crawler/host_throttle.py`) agrupa os alvos pelo IP
resolvido; em cada grupo há uma avaliação por vez e, entre o fim de uma e o
início da próxima, ao menos `HOST_MIN_INTERVAL_S` segundos (padrão 180).
Servidores diferentes seguem em paralelo (`CRAWLER_CONCURRENCY`). A espera fica
fora do semáforo global e do `EVALUATION_TIMEOUT_MS`. O valor entra no
`config_snapshot`.

**Justificativa.** É desaceleração, não contorno: mesmo User-Agent
identificado, mesmo IP, sem disfarce de navegador. Coerente com a regra de
"respeitar limites razoáveis de requisições". Custo: a execução completa passa
a durar aproximadamente (nº de portais do maior servidor) × 3 min.

**Rastreabilidade associada.** `tool_versions` passa a registrar a versão do
navegador (`browser`). Execuções até a 6 registraram `playwright: "unknown"`.

## ADR-020 — Página de verificação anti-bot não é avaliada

**Contexto.** Na execução 6, 46 portais devolveram a tela "Um momento, por
favor…" (verificação anti-bot) com a página carregada normalmente. O axe-core
avaliou essa tela e os municípios entraram como `success` com 0 violações. Na
execução 9 (com ADR-019), os mesmos portais carregaram a homepage real. **Os
dados da execução 6 não devem ser usados.**

**Decisão.** `load_homepage` verifica o título após o carregamento; se casar com
um padrão conhecido de verificação (`Um momento`, `Just a moment`,
`Attention Required`, `Checking your browser`, `Verificando seu navegador`,
`DDoS-Guard`), lança `CrawlError(BLOCKED, error_type="bot_challenge")`. O axe
não roda, não há retry, e o município cai em (d) `bloqueio_acesso_automatizado`
(ADR-017).

**O que não se faz.** Não se espera o desafio se resolver nem se tenta
superá-lo: isso seria contornar a proteção do site. O carregamento já espera o
evento `load` mais `SETTLE_MS`.

**Validação.** Sobre os títulos gravados: 46/46 detectados na execução 6 e
0 falsos positivos nos 222 sucessos da execução 9.

**Limitação.** A detecção é por título; uma verificação com título diferente
dos padrões passaria despercebida. Conferir títulos repetidos entre municípios
antes da análise final.

## ADR-021 — Triagem automática das URLs para conferência humana

**Contexto.** 204 das 224 URLs foram confirmadas em lote pelo
`discovery_score`, e uma delas (Campinas do Piauí) era o portal de outro
município. Uma amostra com valor estatístico exigiria conferir cerca de 134
URLs, então a decisão foi conferir todas, priorizando as suspeitas.

**Decisão.** `discovery audit-urls` acessa a URL atual de cada município
(requisição HTTP simples, intervalo por servidor via `HostThrottle`) e gera
`exports/auditoria_urls.csv` ordenado por risco, com os motivos:

| Risco | Motivos |
|---|---|
| ALTO | inacessível; HTTP ≥ 400; página de erro/provisória; título cita outro município; nome do município ausente da página |
| MÉDIO | nome ausente do título ou do domínio; título repetido em outro município; subdomínio `transparencia.*`; sem HTTPS |
| BAIXO | CNPJ repetido em outro município (costuma ser o da empresa fornecedora); sem CNPJ na página |

O CNPJ é extraído da página e validado pelos dígitos verificadores. Quando o
nome do município está contido no nome de outro (Cocal × Cocal dos Alves), a
citação ao nome mais longo é sinalizada.

**O que não faz.** Não confirma, não rejeita e não altera o catálogo. A
decisão continua sendo `discovery set-url` / `discovery reject-url`, com a
fonte registrada. As colunas `conferido`, `decisao` e `observacao` do CSV são
para o registro da conferência.

**Limitação.** Requisição HTTP sem JavaScript: portais renderizados no
cliente podem aparecer sem título ou sem o nome do município (falso positivo,
que a conferência humana resolve).

## ADR-022 — Métricas consolidam as repescagens

**Contexto.** Após `retry-failed 9` (execução 10), `metrics presenca 9`
mostrava 224 avaliados, mas `summary`, `rules`, `wcag`, as figuras e o painel
liam só a execução 9 (222 portais). O percentual das regras e a presença
usavam bases diferentes. Além disso, sem `run_id`, os comandos de métricas
pegavam a execução mais recente, que era a repescagem com apenas 2 portais.

**Decisão.** As consultas agregadas de `metrics/queries.py` filtram pela
avaliação final de cada município na cadeia execução + repescagens
(`final_evaluation_ids`), com o mesmo critério de `presence_report` (a mais
recente). Sem `run_id`, a CLI usa a última execução principal
(`parent_run_id` nulo). `compare_runs`, `municipality_history` e `export run`
continuam por execução, porque comparam ou exportam execuções individuais.

**Consequência.** Os números da execução 9 publicados antes de 2026-10-21
(222 portais) passam a 224 com a execução 10. Consultar uma repescagem
diretamente (`summary 10`) continua mostrando só ela.

## ADR-023 — Exclusão manual de páginas que não são o portal

**Contexto.** Na conferência de `exports/auditoria_urls.csv` (2026-10-21), o
autor decidiu tirar da análise 5 avaliações com status `success`. Em Passagem
Franca e Boqueirão, a página avaliada era de erro ou provisória ("Acesso
Indisponível", "Site em migração"). Em Caridade, Corrente e Curral Novo, a
verificação manual de 2026-10-21 mostrou só uma mensagem de serviço
temporariamente indisponível, embora o resultado bruto de 2026-10-19 tenha
conteúdo de portal. O axe-core rodou nas 5 e nada no sistema as distinguia dos
portais reais.

**Decisão.** `site_evaluations` ganha `manual_exclusion_reason` e
`manual_exclusion_at` (migração 0003), preenchidos por
`evaluate exclude <run_id> <slug> --motivo ...` (desfeito com `--desfazer`) na
avaliação final do município na cadeia execução + repescagens. Só avaliações
com sucesso podem ser excluídas. `_success_filter` passa a ignorar as
excluídas, de modo que todas as métricas, figuras e o painel deixam de
contá-las, inclusive no denominador. Na presença digital, elas entram em (c)
indisponível, com o motivo em `exclusao_manual`. Os dados brutos e normalizados
não são alterados, e `export run` traz o motivo em `manual_exclusion_reason`.

**Alternativa descartada.** Apagar as avaliações ou alterar o `status`:
perderia o registro do que o axe-core de fato avaliou e misturaria decisão do
pesquisador com resultado da ferramenta.

**Consequência.** A execução 9 consolidada passa de 224 para 219 portais
avaliados. A exclusão dos 3 subdomínios `transparencia.*` é exceção ao critério
de duas falhas em dias distintos (ADR-017) e precisa ser declarada na
metodologia como decisão do autor, não como erro da ferramenta.

## ADR-024 — Reinclusão de Caridade do Piauí, Corrente e Curral Novo do Piauí

**Contexto.** A ADR-023 excluiu essas três avaliações com base em uma verificação manual de 2026-10-21, na qual os endereços `transparencia.*` exibiam apenas mensagem de serviço temporariamente indisponível. A reavaliação de 2026-10-26 mostrou que: (i) as três páginas exibiram conteúdo de portal (título da prefeitura, notícias, menus) nas coletas de 07/10, 14/10 e 19/10, com resultado idêntico em 14 e 19/10; (ii) usam a plataforma `/<município>/portalnoticias`, a mesma de outros 46 portais incluídos, e apresentam a combinação de violações mais comum dessa plataforma; (iii) o CNPJ exibido é o do próprio município; (iv) a exclusão contrariava o critério de duas falhas em dias distintos (ADR-017) e o tratamento dado a Alto Longá, mantido porque vale o estado da página no momento da coleta.

**Decisão.** Desfazer a exclusão manual das avaliações #727, #744 e #747 da execução 9 (equivalente a `evaluate exclude 9 <slug> --desfazer`; aplicado diretamente no SQLite em 2026-10-26 e registrado em `evaluation_runs.notes`). Passagem Franca e Boqueirão continuam excluídos: a página de erro/migração foi registrada em pelo menos duas coletas em dias distintos (07/10 e 19/10; 07, 14 e 19/10), o que já atende à ADR-017.

**Consequência.** A execução 9 consolidada passa de 219 para 222 portais avaliados e 2 indisponíveis: 888 violações, 8.351 nós (6.576 graves, 1.775 críticos), 31 regras, 221 portais com violação, 322 *incomplete*. Figuras, painel e CSVs da execução 9 regenerados. Backup anterior: `backups/a11y_piaui_2026-10-26_antes-reinclusao-adr024.db`.

## Registro de 09/11/2026 — organização do repositório

- O banco da pesquisa foi congelado (cópia de 27/10/2026, SHA-256
  `7b85f3e6…40c8b7567`) e guardado, com backups, exportações e logs, num arquivo
  local fora do repositório. Nada no banco foi alterado.
- Os cálculos do artigo que não estavam no repositório (teste entre
  mesorregiões, sensibilidade, créditos de desenvolvedor, contagem por IP,
  integridade) passaram para `analises/`, com a mesma seleção de avaliações
  da ferramenta. Os resultados conferem com os do artigo.
- A estabilidade (seção 5.5 do artigo) compara os 220 portais avaliados nas
  duas coletas. O resumo da ferramenta para a execução 11 inclui Passagem
  Franca e Boqueirão, porque a exclusão manual só foi registrada na execução 9.
- Os scripts que geraram a verificação das URLs de 26/10/2026 e a página de
  inspeção manual de 28/10/2026 não foram preservados (ver `REPRODUCAO.md`).
- A data em `WCAG_RETRIEVED_AT` (`db/seed.py`), `2026-01-15`, foi esclarecida
  pelo autor em 09/11/2026: marca o início das atividades de pesquisa,
  planejamento e desenvolvimento do TCC, e não necessariamente o dia exato da
  consulta à especificação do WCAG, que não foi registrado. Valor mantido; ver
  `DATA_MODEL.md`, seção 6.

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
