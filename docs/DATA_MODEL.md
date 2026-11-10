# Modelo de dados

Seis camadas, mantidas **separadas de propósito** (exigência metodológica: o
resultado do axe-core nunca se mistura com interpretação do sistema).

| # | Camada | Tabelas |
|---|---|---|
| 1 | Entidades permanentes | `municipalities`, `municipality_sites`, `url_candidates` |
| 2 | Execução | `evaluation_runs` |
| 3 | Resultado por município (histórico) | `site_evaluations` |
| 4 | Dados brutos do axe-core | `raw_axe_results` |
| 5 | Dados normalizados | `rule_results`, `rule_result_nodes` |
| 6 | Interpretação acadêmica (dado do sistema) | `wcag_criteria` |

```
municipalities 1─1 municipality_sites
      │ 1
      │ *
      ├── url_candidates            (procedência da descoberta)
      │ *
      └── site_evaluations *──1 evaluation_runs
              │ 1
              ├─1 raw_axe_results           (payload integral, gzip)
              │ *
              └── rule_results *── rule_result_nodes
```

## 1. Entidades permanentes

### `municipalities`
Município do Piauí. Fonte: **API de localidades do IBGE (UF 22)**.
`ibge_code` (único, chave natural), `name`, `slug`, `microregion`, `mesoregion`.

### `municipality_sites` (1–1 com município)
Catálogo: **URL corrente** e estado do município na coleta. Modela **três eixos
independentes** (§7 do briefing) — um não implica o outro:

| Eixo | Colunas | O que responde |
|---|---|---|
| **1. discovery_score** | `url_confidence` (0–1) | quão forte é a evidência da candidata |
| **2. validation_status** | `last_check_status`, `last_check_http_status`, `last_checked_at`, `final_url` | a URL responde? (DNS/SSL/HTTP/redirect) |
| **3. confirmation_status** | `confirmation_status`, `confirmed_at`, `confirmation_source` | **a URL é oficialmente da prefeitura?** |

`confirmation_status` ∈ `no_url | needs_manual_review | auto_selected |
manually_confirmed | rejected`.
**Um score acima do limiar produz no máximo `auto_selected`** — nunca
`manually_confirmed`. Só `discovery set-url` / `discovery import-seed` (ação
humana) produzem `manually_confirmed`, gravando `confirmed_at` e
`confirmation_source`.

Demais: `url`, `url_source` (`heuristic|search|manual|unknown`),
`needs_manual_review` (bool, derivado de `confirmation_status == needs_manual_review`),
`collection_status` (`pending|url_unconfirmed|evaluable|evaluated|failed|no_digital_presence`),
`last_evaluated_at`, `notes`.

### `url_candidates` (rastro de auditoria da descoberta)
Toda URL candidata encontrada, com procedência e resultado da validação.
`url`, `source`, `search_query`, `search_rank`, `discovered_at`, `validated`,
`validation_status`, `http_status`, `final_url`, `page_title`, `confidence`
(discovery_score), `score_breakdown` (JSON), `reason`.
- `status` (ciclo de vida, eixo separado do score/validação):
  `candidate → discovered → validated → selected` (auto) ou
  `manually_confirmed` / `rejected` (humano). Uma decisão humana **não** é
  reaberta pela descoberta automática.
- `selected` (bool), `confirmed_at`.
Único por `(municipality_id, url)` → re-rodar a descoberta **atualiza**, não duplica.

## 2. `evaluation_runs`
Uma execução em lote, com **identidade própria**. Reexecutar cria um novo
registro; nunca sobrescreve.
- `trigger` (`full|single|retry_failed|resume`), `status` (`running|completed|aborted|failed`), `parent_run_id`
- `started_at`, `finished_at`
- `config_snapshot` (JSON: concorrência, timeouts, viewport, user-agent, escopo=`homepage`, …)
- `tool_versions` (JSON: python, playwright, axe_core)
- `total_targets`, `completed_count`, `failed_count`, `skipped_count`

## 3. `site_evaluations` (histórico de avaliações)
Avaliação de um município **dentro de** uma execução.
`UniqueConstraint(run_id, municipality_id)` → idempotência ao retomar, sem
impedir novo registro em execução futura.
- `requested_url`, `final_url`, `status` (ver `SiteEvaluationStatus`), `http_status`
- `site_confirmation_status` — **snapshot** do `confirmation_status` da URL no
  momento da avaliação (reprodutibilidade: a análise sabe se a URL era
  confirmada ou apenas auto-selecionada).
- `started_at`, `finished_at`, `duration_ms`, `attempts`
- `error_type`, `error_message`
- `page_title`, `axe_version`, `user_agent`, `viewport`
- `ssl_invalid` — página avaliada ignorando certificado inválido.
- `manual_exclusion_reason`, `manual_exclusion_at` — decisão do pesquisador
  de que a página avaliada não é o portal (ADR-023). A avaliação sai das
  métricas, mas o bruto é preservado.

A ferramenta não altera uma avaliação depois de gravada, exceto pelos dois
campos de exclusão manual. O banco da pesquisa teve, porém, duas intervenções
manuais diretas, registradas em `evaluation_runs.notes` da execução 9: a
remoção da avaliação 578 (Campinas do Piauí avaliada com a URL de São José do
Peixe, 19/10/2026; o registro original está no backup do banco daquele dia) e
a reversão de três exclusões manuais diretamente no SQLite (ADR-024,
26/10/2026).
- Contagens agregadas (**recalculáveis**, materializadas só para consulta rápida):
  `violations_count`, `incomplete_count`, `passes_count`, `inapplicable_count`,
  `violation_nodes_count`.

`status` ∈ `success | skipped_no_url | no_digital_presence | load_failed |
axe_failed | timeout | dns_error | ssl_error | http_error | connection_error |
blocked | browser_error | unknown_error`.

## 4. `raw_axe_results` (1–1 com `site_evaluations`)
Payload **integral** de `axe.run()`, preservado sem redução.
- `payload_gzip` (BLOB, quando `RAW_STORAGE=db`) **ou** `file_path` (quando `file`)
- `payload_bytes`, `sha256`
- `axe_test_engine`, `axe_test_environment`, `axe_timestamp` (extraídos para consulta)

> Qualquer análise pode ser **reconstruída** a partir daqui. Métricas derivadas
> nunca são gravadas de forma que impeça o recálculo.

## 5. Dados normalizados

### `rule_results`
Uma regra do axe-core num grupo de resultado de uma avaliação.
- `result_group` (`violations|incomplete|passes|inapplicable`)
- `rule_id`, `impact` (`minor|moderate|serious|critical|NULL`)
- `description`, `help`, `help_url`
- `tags` (JSON) — **preservadas verbatim** (`wcag2a`, `wcag111`, `best-practice`,
  `EN-301-549`, …). Nenhuma classificação inventada.
- `nodes_count`

### `rule_result_nodes`
Nó do DOM afetado. Por padrão só de `violations` e `incomplete`
(`NORMALIZE_PASS_NODES` controla o resto; os demais ficam no bruto).
- `target` (JSON, seletor), `html` (truncado em `NODE_HTML_MAX_CHARS`), `html_truncated`
- `impact`, `failure_summary`, `check_messages` (JSON: any/all/none)

## 6. `wcag_criteria` (interpretação — dado do sistema, **não** do axe-core)
Mapa `axe_tag → critério WCAG`, curado da especificação do W3C.
`axe_tag` (único), `wcag_version`, `success_criterion`, `level` (A/AA/AAA),
`title`, `source` (= "W3C WCAG 2.1 - W3C Recommendation"), `source_url`
(`https://www.w3.org/TR/WCAG21/`), `retrieved_at` (data de referência).
O valor gravado, `2026-01-15`, vem da constante `WCAG_RETRIEVED_AT` de
`db/seed.py`, presente desde o primeiro commit (31/08/2026). Conforme
esclarecimento do autor (09/11/2026), a data é verdadeira e representa o início
das atividades de pesquisa, planejamento e desenvolvimento do TCC: estudos
sobre acessibilidade digital, pesquisa de ferramentas de avaliação e escolha das
tecnologias do software. Não é, necessariamente, o dia exato em que a
especificação do WCAG foi consultada; essa data exata não foi registrada. O
nome do campo e o valor foram mantidos para não alterar o esquema nem os dados
da pesquisa.
Usado por `metrics.wcag_breakdown` via *join* com `rule_results.tags`. As tags
originais permanecem intactas em `rule_results`.

## Índices relevantes para as consultas do TCC

| Consulta | Índice |
|---|---|
| resultados de uma execução | `ix_eval_status (run_id, status)` |
| histórico de um município | `ix_eval_municipality (municipality_id, created_at)` |
| regra mais frequente / por grupo | `ix_rule_group (result_group, rule_id)` |
| regras de uma avaliação | `ix_rule_eval (site_evaluation_id, result_group)` |
| distribuição por severidade | `ix_rule_impact (impact)` |
| municípios pendentes de coleta | `ix (collection_status)` |

## Perguntas do TCC → como responder

| Pergunta | Caminho |
|---|---|
| Quantos problemas o site X tinha na data Y? | `site_evaluations` filtrando `municipality_id` + `run_id` |
| O site melhorou? | `metrics.compare_runs(base, target)` / `metrics.municipality_history` |
| Quais regras continuam sendo violadas? | `metrics.top_rules` cruzando duas execuções |
| Municípios com mais violações | `metrics.top_rules` / ordenação de `site_evaluations.violations_count` |
| Problemas mais frequentes | `metrics.top_rules(group=violations)` |
| Impacto predominante | `metrics.violations_by_impact` |
| % de sites com determinada regra | `metrics.top_rules` → `pct_sites` |
| Distribuição passes/incomplete/violations | `metrics.run_summary` |
| Sites sem presença digital | `site_evaluations.status IN (skipped_no_url, no_digital_presence, dns_error)` |
