# Arquitetura

## Visão geral

Pipeline em lote (*batch*), executado por CLI, dividido em camadas com
responsabilidade única e acopladas por DTOs (não por ORM).

```
                 ┌──────────────┐
   IBGE  ───────▶│  discovery   │  catálogo + URLs candidatas + validação + score
                 └──────┬───────┘
                        ▼
                 ┌──────────────┐
                 │   evaluation │  orquestra a execução (run), concorrência, resume
                 └──────┬───────┘
                        ▼
        ┌───────────────┼─────────────────┐
        ▼               ▼                 ▼
  ┌───────────┐   ┌────────────┐   ┌──────────────┐
  │  crawler  │   │accessibility│  │ persistence  │
  │ Playwright│──▶│  axe-core   │─▶│ repositories │
  │  browser  │   │ normalizer  │  │  raw_store   │
  └───────────┘   └────────────┘   └──────┬───────┘
                                          ▼
                                   ┌──────────────┐
                                   │   database   │  SQLAlchemy 2.0 + Alembic
                                   └──────┬───────┘
                                          ▼
                                   ┌──────────────┐
                                   │   metrics    │  consultas analíticas (recalculáveis)
                                   └──────────────┘
```

## Estrutura de diretórios

```
src/a11y_piaui/
├── config.py            Configuração (pydantic-settings). Único lugar de parâmetros.
├── enums.py             Vocabulário controlado (status, grupos, impacto).
├── dto.py               DTOs entre camadas (dataclasses, sem ORM).
├── logging_conf.py      Logging (console Rich + arquivo rotativo, opcional JSON).
├── data/wcag_2_1.csv    Mapa tag axe-core → critério WCAG (curadoria do sistema).
├── db/
│   ├── base.py          Engine, sessão, session_scope, TypeDecorator EnumStr.
│   ├── models.py        Modelos ORM (ver DATA_MODEL.md).
│   └── seed.py          Carga de wcag_criteria.
├── discovery/
│   ├── ibge.py          Municípios do Piauí (API IBGE, UF 22) + slugify.
│   ├── candidates.py    Heurística de domínio ({slug}.pi.gov.br, ...).
│   ├── search.py        SearchProvider (DuckDuckGo / Google CSE / Null) + blocklist.
│   ├── validator.py     Validação HTTP (DNS/SSL/timeout/redirect) + <title>.
│   ├── scoring.py       discovery_score 0–1 (puro, determinístico).
│   └── service.py       sync IBGE; descoberta; 3 eixos (score/validação/
│                        confirmação); set-url/reject-url/import-seed; revisão.
├── crawler/
│   ├── browser.py       Ciclo de vida do Playwright; 1 contexto isolado por município.
│   ├── page_loader.py   Navegação até a homepage (timeout, retry, settle).
│   └── errors.py        Taxonomia de falhas + classify_exception().
├── accessibility/
│   ├── axe_runner.py    Injeta axe-core vendorizado e executa axe.run().
│   └── normalizer.py    Payload bruto → NormalizedAxeResult (regras + nós).
├── evaluation/
│   ├── site_evaluator.py  Avalia UM município (Protocol + impl Playwright + fakes nos testes).
│   └── service.py         Execução: concorrência limitada, isolamento, resume, retry.
├── persistence/
│   ├── repositories.py   Escrita/leitura; regras de idempotência e histórico.
│   ├── raw_store.py      Payload bruto gzip (db ou file).
│   └── export.py         Exportação CSV/JSON de uma execução.
├── metrics/queries.py    Resumo, top regras, impacto, WCAG, comparação entre execuções.
└── cli/
    ├── main.py           App Typer (db / discovery / evaluate / status / metrics / export).
    └── db_ops.py         Migrações Alembic + bootstrap.
```

## Fluxo de uma execução (`evaluate run`)

1. `EvaluationService.run_full` monta a lista de `EvaluationTarget` a partir do
   catálogo (`MunicipalitySite`).
2. Cria uma `EvaluationRun` com snapshot de configuração e versões de ferramentas.
3. `_run_loop`: `asyncio.Semaphore(CRAWLER_CONCURRENCY)` limita a concorrência;
   cada município roda em um `worker` isolado.
4. `PlaywrightSiteEvaluator.evaluate` (envolvido por `asyncio.wait_for` com
   `EVALUATION_TIMEOUT_MS`):
   - novo `BrowserContext` isolado → `page.goto` (retry/backoff) → *settle* →
     `axe_runner.run(page)` → `normalize_axe_payload`.
   - qualquer exceção → `CrawlError` tipado → `EvaluationOutcome` de falha.
5. Cada `EvaluationOutcome` é persistido **em transação própria** logo que
   termina (`session_scope`), o que dá persistência incremental e permite
   `evaluate resume`.
6. Ao final, `finish_run` agrega contagens e marca a execução como
   `completed` / `aborted`.

## Concorrência e recursos

- **1 processo de navegador** reutilizado; **1 contexto + 1 página por município**,
  sempre fechados no `finally`.
- Navegador reiniciado a cada `BROWSER_RESTART_EVERY` avaliações (contém memória).
- Concorrência padrão 4 (limitada a 1–16 pela validação de config) — suficiente
  para ~224 sites sem gerar carga anormal nos servidores públicos.
- `SETTLE_MS` e `USER_AGENT` identificado tornam o acesso previsível e educado.

## Testabilidade

- `SiteEvaluator` é um `Protocol`: os testes injetam um `FakeEvaluator` e
  exercitam orquestração, isolamento de falhas, `resume` e `retry-failed` sem
  rede nem navegador.
- `validate_url` aceita `transport=` (httpx `MockTransport`).
- `normalizer`, `scoring`, `candidates`, `errors` são puros.
- Nenhum teste depende de internet.
