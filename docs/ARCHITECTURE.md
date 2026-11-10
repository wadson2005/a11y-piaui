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
├── config.py            Configuração (pydantic-settings, lida do .env).
├── enums.py             Vocabulário controlado (status, grupos, impacto, presença).
├── dto.py               DTOs entre camadas (dataclasses, sem ORM).
├── logging_conf.py      Logging (console Rich + arquivo rotativo, opcional JSON).
├── data/wcag_2_1.csv    Mapa tag axe-core → critério WCAG (curadoria do projeto).
├── db/
│   ├── base.py          Engine, sessão, session_scope, TypeDecorator EnumStr.
│   ├── models.py        Modelos ORM (ver DATA_MODEL.md).
│   └── seed.py          Carga de wcag_criteria.
├── discovery/
│   ├── ibge.py          Municípios do Piauí (API do IBGE, UF 22) + slugify.
│   ├── candidates.py    Heurística de domínio ({slug}.pi.gov.br, ...).
│   ├── search.py        Provedores de busca (DuckDuckGo / Google CSE / nenhum) + blocklist.
│   ├── validator.py     Validação HTTP (DNS/SSL/timeout/redirect) + <title>.
│   ├── scoring.py       discovery_score de 0 a 1 (função pura).
│   ├── url_audit.py     Triagem das URLs por risco para conferência humana (ADR-021).
│   ├── referencia.py    Carga de municípios e URLs confirmadas de dados/municipios.csv.
│   └── service.py       Sincronização com o IBGE; descoberta; confirmação; revisão.
├── crawler/
│   ├── browser.py       Ciclo de vida do Playwright; 1 contexto isolado por município.
│   ├── page_loader.py   Carregamento da página inicial (timeout, retry, espera, tela anti-robô).
│   ├── host_throttle.py Um acesso por vez a cada IP, com intervalo mínimo (ADR-019).
│   └── errors.py        Classificação das falhas (classify_exception).
├── accessibility/
│   ├── axe_runner.py    Confere versão e SHA-256 de vendor/axe-core, injeta e executa axe.run()
│   │                    com as tags configuradas; recusa se window.axe.version divergir.
│   └── normalizer.py    Resultado bruto → regras e nós normalizados.
├── evaluation/
│   ├── site_evaluator.py  Avalia um município (Protocol + implementação Playwright).
│   └── service.py         Execução: concorrência, espaçamento por IP, resume, retry-failed.
├── persistence/
│   ├── repositories.py  Escrita e leitura; exclusão manual (ADR-023).
│   ├── raw_store.py     Resultado bruto compactado (no banco ou em arquivo).
│   └── export.py        Exportação CSV/JSON de uma execução.
├── metrics/
│   ├── queries.py       Resumo, regras, impacto, critérios WCAG, comparação de execuções.
│   └── presence.py      Classificação de presença digital em quatro categorias (ADR-017).
├── reporting/
│   ├── charts.py        Figuras PNG.
│   ├── dashboard.py     Painel HTML acessível (ADR-018) + dashboard_assets/.
│   └── formatting.py    Formatação de números em pt-BR.
└── cli/
    ├── main.py          App Typer (db / discovery / evaluate / status / metrics / export /
    │                    auditoria) e opção global --banco.
    ├── auditoria.py     Nova auditoria em auditorias/<nome>/ (iniciar, executar, repescar, relatorio).
    └── db_ops.py        Migrações Alembic; usar_banco() para --banco.
```

Fora de `src/`: `dados/` (conjunto derivado da pesquisa), `analises/` (cálculos
do artigo a partir de `dados/` ou do banco congelado; não fazem parte da ferramenta), `tests/`, `migrations/`, `vendor/axe-core/` e `scripts/`.

## Fluxo de uma execução (`evaluate run`)

1. `EvaluationService.run_full` monta a lista de `EvaluationTarget` a partir do
   catálogo (`MunicipalitySite`).
2. Cria uma `EvaluationRun` com snapshot de configuração e versões de ferramentas.
3. `_run_loop`: cada município roda em um `worker` isolado. Antes de ocupar uma
   das `CRAWLER_CONCURRENCY` vagas, o worker passa pelo `HostThrottle`, que
   agrupa as URLs pelo primeiro IPv4 resolvido e garante um acesso por vez a
   cada IP, com `HOST_MIN_INTERVAL_S` (180 s) entre o fim de um e o início do
   próximo. A espera fica fora do semáforo para não bloquear outros servidores.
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
- Um acesso por vez a cada IP, com 180 s de intervalo (ADR-019): vários portais
  compartilham o mesmo IP, e acessos seguidos provocavam bloqueio temporário.
- `USER_AGENT` identifica a pesquisa; o `robots.txt` não é consultado.

## Testabilidade

- `SiteEvaluator` é um `Protocol`: os testes injetam um `FakeEvaluator` e
  exercitam orquestração, isolamento de falhas, `resume` e `retry-failed` sem
  rede nem navegador.
- `validate_url` aceita `transport=` (httpx `MockTransport`).
- `normalizer`, `scoring`, `candidates`, `errors` são puros.
- Nenhum teste depende de internet.
