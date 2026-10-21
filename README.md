# a11y-piaui — Coleta e avaliação automatizada de acessibilidade (WCAG 2.1 / axe-core)

Pipeline que cataloga os **224 municípios do Piauí**, descobre a URL oficial de
cada portal de prefeitura, acessa a **homepage** de cada um com navegador
automatizado (**Playwright**), executa o **axe-core real** sobre o DOM
renderizado e persiste os resultados em banco, com **histórico** para análises e
comparações ao longo do tempo.

> Apoio à implementação do TCC *"Acessibilidade digital em portais municipais do
> Piauí: um diagnóstico automatizado de conformidade com o WCAG 2.1"*.

## Sumário

- [Arquitetura](docs/ARCHITECTURE.md)
- [Modelo de dados](docs/DATA_MODEL.md)
- [Decisões técnicas (ADR)](docs/DECISIONS.md)
- [Observações para a escrita do TCC](docs/OBSERVACOES_TCC.md)
- [Limitações conhecidas](#limitações-conhecidas)

## Stack

| Camada | Tecnologia |
|---|---|
| Linguagem | Python ≥ 3.12 |
| Navegador | Playwright (Chromium headless) |
| Motor de acessibilidade | axe-core 4.10.2 (vendorizado em `vendor/axe-core/`) |
| Banco / ORM | SQLAlchemy 2.0 + Alembic (SQLite por padrão; Postgres suportado) |
| CLI | Typer + Rich |
| Descoberta de URLs | httpx + BeautifulSoup + provider de busca plugável |
| Testes | pytest (sem dependência de rede) |

## Instalação

```bash
python -m venv .venv
# Windows PowerShell:  .venv\Scripts\Activate.ps1
# bash:                source .venv/bin/activate

pip install -e ".[dev]"
python -m playwright install chromium

cp .env.example .env          # ajuste se necessário
a11y-piaui db upgrade         # cria o schema e carrega o mapeamento WCAG
```

## Fluxo de execução

```
IBGE (224 municípios)
   → catálogo (municipality / municipality_site)
   → descoberta de URLs (heurística + busca + validação + score)
   → [revisão manual das URLs de baixa confiança]
   → crawler (Playwright, 1 contexto isolado por município)
   → axe-core sobre o DOM
   → payload bruto (gzip) + normalização (rule_results / rule_result_nodes)
   → banco (nova EvaluationRun a cada execução; histórico preservado)
   → métricas (recalculáveis a partir do bruto)
   → exportação CSV/JSON
```

### Passo a passo

```bash
# 1. Catalogar municípios (fonte: API do IBGE, UF 22)
a11y-piaui discovery ibge

# 2. Descobrir e validar URLs oficiais
a11y-piaui discovery urls               # todos os pendentes
a11y-piaui discovery urls --limit 10    # amostra

# 3. Confirmar URLs (a descoberta só chega a "auto_selected", nunca a "oficial")
a11y-piaui discovery review                       # pendentes de confirmação humana
a11y-piaui discovery review --include-auto-selected
a11y-piaui discovery set-url teresina https://pmt.pi.gov.br --note "conferido no portal gov.br"
a11y-piaui discovery reject-url teresina https://errada.com --note "domínio de terceiros"
#   ou em lote:
a11y-piaui discovery import-seed data/municipios_piaui.seed.csv
#   triagem por risco para conferir as URLs (nao altera o catalogo):
a11y-piaui discovery audit-urls   # -> exports/auditoria_urls.csv

# 4. Avaliar
a11y-piaui evaluate run --limit 5       # validação controlada
a11y-piaui evaluate run                 # execução completa (nova EvaluationRun)
a11y-piaui evaluate run --only-confirmed   # só URLs confirmadas manualmente

# 5. Retomar / reprocessar
a11y-piaui evaluate resume 1            # continua a execução 1 de onde parou
a11y-piaui evaluate retry-failed 1      # nova execução só com os que falharam
#   página avaliada não é o portal (verificação manual) -> fora das métricas (ADR-023):
a11y-piaui evaluate exclude 1 boqueirao-do-piaui --motivo "página 'Site em migração'"
a11y-piaui evaluate exclude 1 boqueirao-do-piaui --desfazer

# 6. Consultar (métricas incluem as repescagens; sem id = última execução principal)
a11y-piaui status
a11y-piaui metrics summary
a11y-piaui metrics rules --limit 15
a11y-piaui metrics wcag
a11y-piaui metrics municipio teresina
a11y-piaui metrics compare 1 2

# 7. Presença digital (4 categorias; inclui as repescagens da execução)
a11y-piaui metrics presenca 1
a11y-piaui metrics presenca 1 --detalhes

# 8. Exportar (avaliações, regras e presença digital)
a11y-piaui export run 1 --format csv

# 9. Figuras do artigo (PNG, 300 DPI) e painel HTML acessível
a11y-piaui export charts 1        # -> exports/figures/run_1_*.png
a11y-piaui export dashboard 1     # -> exports/dashboard/run_1.html
```

O painel é um HTML autocontido (abre sem servidor) gerado pelas mesmas consultas
da CLI. Cada gráfico tem descrição textual gerada a partir dos dados e uma tabela
completa logo abaixo; as tabelas funcionam sem JavaScript (o script só acrescenta
ordenação e filtro).

Saída aproximada de `evaluate run`:

```
[001/224] Acauã -> https://acaua.pi.gov.br
  ok 001/224 Acauã [success] violations=8 incomplete=3 passes=91 (14832ms)
[002/224] Água Branca -> https://aguabranca.pi.gov.br
  ok 002/224 Água Branca [success] violations=12 incomplete=5 passes=87 (16210ms)
...
```

## Testes

```bash
pytest                 # suíte completa (sem rede/navegador)
pytest --cov=a11y_piaui
```

## Atualizar o axe-core

```bash
python scripts/fetch_axe_core.py 4.10.3   # baixa e fixa a versão em vendor/
# ajuste AXE_CORE_VERSION / AXE_CDN_URL no .env
```

## Como lidar com falhas

- **Um município falha** → registrado como `SiteEvaluation` com `status` de erro
  (`dns_error`, `timeout`, `ssl_error`, `http_error`, `connection_error`,
  `blocked`, `browser_error`, `axe_failed`, …). A execução **não para**.
- **Execução interrompida** (Ctrl+C, queda) → `evaluate resume <run_id>`.
- **Muitos erros de rede** → `evaluate retry-failed <run_id>` cria nova execução
  só com os que falharam, preservando o histórico. **Rode a repescagem em outro
  dia**: um município só é classificado como `indisponivel` após falhar em duas
  tentativas em dias distintos (ver `metrics presenca`).
- **Vários portais no mesmo servidor** → acessos ao mesmo IP são feitos um por
  vez, com `HOST_MIN_INTERVAL_S` (padrão 180 s) entre eles, para não acionar
  bloqueio temporário do IP de origem (ADR-019). A execução completa leva
  algumas horas; servidores diferentes continuam em paralelo.
- **Tela de verificação anti-bot** ("Um momento, por favor…", "Just a
  moment…") → registrada como `blocked` (`error_type=bot_challenge`), sem rodar
  o axe; entra em (d) na presença digital (ADR-020).
- **Certificado SSL inválido** → o site é avaliado mesmo assim (ignorando o erro
  de certificado) e marcado com `ssl_invalid`. Confira manualmente uma amostra:
  o Chromium pode rejeitar cadeias incompletas que o Chrome desktop aceita.
- **Banco criado antes desta versão** → `a11y-piaui db upgrade` (migração 0002).
- **URL errada / mudou** → `discovery set-url <slug> <url>` e reavalie o
  município: `evaluate run --municipio <slug>`.

## Limitações conhecidas

1. **Cobertura de URLs.** Não existe registro oficial legível por máquina dos
   sites das prefeituras do Piauí. A descoberta modela **três eixos separados**:
   `discovery_score` (força da evidência), `validation_status` (a URL responde?)
   e `confirmation_status` (é oficial?). Um score acima do limiar produz no
   máximo `auto_selected` — **nunca** "oficialmente confirmada": isso exige
   `discovery set-url` / `import-seed` (ação humana, com `confirmation_source` e
   data). O sistema nunca inventa nem promove uma URL a oficial sozinho.
2. **axe-core é avaliação automatizada** e cobre parte dos critérios WCAG.
   Os resultados **não** expressam conformidade formal nem "percentual de
   acessibilidade". `incomplete` é reportado como indicador de risco, nunca
   somado a `violations` (alinhado à metodologia do TCC).
3. **Escopo = homepage.** Apenas a página inicial de cada portal é avaliada
   (decisão explícita do TCC). O crawler não segue links.
4. **DuckDuckGo** como provedor de busca padrão é *best-effort* e pode ser
   limitado; nesse caso a descoberta segue só com heurística + revisão manual.
   Há suporte opcional ao Google Custom Search (`DISCOVERY_SEARCH_PROVIDER=google_cse`).
