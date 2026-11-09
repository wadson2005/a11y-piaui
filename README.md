# a11y-piaui

Ferramenta de linha de comando que avalia, de forma automatizada, a
acessibilidade das páginas iniciais dos portais das prefeituras do Piauí em
relação aos critérios de nível A e AA do WCAG 2.0 e 2.1 que o motor axe-core
consegue verificar. Ela cataloga os municípios, descobre e registra a URL de
cada portal, abre a página inicial no Chromium com o Playwright, executa o
axe-core sobre o DOM renderizado e guarda o resultado bruto e normalizado em um
banco SQLite, com histórico de execuções.

## Contexto acadêmico

O código foi desenvolvido para o Trabalho de Conclusão de Curso *Acessibilidade
digital em portais municipais do Piauí: um diagnóstico automatizado de
conformidade com o WCAG 2.1* (Análise e Desenvolvimento de Sistemas, IFPI,
2026). O artigo usa a coleta de 19/10/2026 (execução 9, com a repescagem 10) e
uma segunda coleta de 26/10/2026 (execução 11). A pasta [`analises/`](analises/)
recalcula os números do artigo e [`docs/REPRODUCAO.md`](docs/REPRODUCAO.md)
explica o que pode e o que não pode ser reproduzido. O texto do artigo (LaTeX)
fica fora deste repositório.

## O que a ferramenta faz

- Obtém os 224 municípios do Piauí na API de Localidades do IBGE.
- Descobre candidatos a URL oficial (heurística `{município}.pi.gov.br` e busca
  na web), valida cada um por HTTP e calcula uma pontuação de 0 a 1. A
  confirmação da URL é registrada à parte (em lote, por pontuação, ou
  individualmente).
- Gera uma triagem das URLs por risco (página de erro, nome ausente do título,
  CNPJ de outro município) para conferência humana (`discovery audit-urls`).
- Avalia a página inicial de cada portal: contexto de navegador isolado por
  município, janela 1366×768, espera pelo evento `load` (até 10 s) mais 1,5 s,
  até 3 tentativas para falhas transitórias, telas anti-robô reconhecidas pelo
  título e registradas como bloqueio, certificado inválido registrado e página
  avaliada mesmo assim.
- Executa só as regras do axe-core marcadas `wcag2a`, `wcag2aa`, `wcag21a` e
  `wcag21aa` (68 regras na versão 4.10.2), sem as de boas práticas.
- Acessa um portal por vez em cada endereço IP, com 180 s entre acessos ao
  mesmo IP, e até 4 portais em paralelo no total.
- Guarda o resultado bruto (JSON compactado) e tabelas normalizadas por regra e
  por elemento; os itens `incomplete` ficam separados das violações.
- Repescagem das falhas em outra execução, retomada de execução interrompida e
  exclusão manual documentada de páginas que não são o portal.
- Métricas, classificação de presença digital, exportação CSV/JSON, figuras e
  um painel HTML.

## Tecnologias

Python ≥ 3.12 (coleta feita com 3.14.4), Playwright (Chromium em modo
*headless*), axe-core 4.10.2 incluído em `vendor/axe-core/`, SQLAlchemy 2 e
Alembic sobre SQLite, Typer e Rich (CLI), httpx e BeautifulSoup (descoberta de
URLs), matplotlib (figuras), pytest. As análises estatísticas usam numpy e scipy.

## Instalação

```bash
python -m venv .venv
# Windows PowerShell:  .venv\Scripts\Activate.ps1
# bash:                source .venv/bin/activate

pip install -e ".[dev]"                 # dependências atuais
# ou, para o mesmo ambiente da coleta:
# pip install -r requirements-coleta.txt && pip install --no-deps -e .
pip install -e ".[analise]"             # só para os scripts de analises/

python -m playwright install chromium
cp .env.example .env                    # parâmetros; os padrões são os da coleta
a11y-piaui db upgrade                   # cria o banco e carrega o mapa de critérios WCAG
```

`.env.example` lista todos os parâmetros (banco, tempos de espera,
concorrência, intervalo por IP, *User-Agent*, versão do axe-core, tags). O banco
padrão é `a11y_piaui.db` **no diretório em que o comando é executado**; rode os
comandos a partir da raiz do repositório.

## Uso

```bash
# 1. Municípios (API do IBGE, UF 22)
a11y-piaui discovery ibge

# 2. Descoberta e validação das URLs
a11y-piaui discovery urls               # todos os pendentes
a11y-piaui discovery urls --limit 10

# 3. Confirmação das URLs
a11y-piaui discovery review                        # pendentes de confirmação
a11y-piaui discovery set-url teresina https://pmt.pi.gov.br --note "conferido no portal"
a11y-piaui discovery reject-url teresina https://errada.com --note "domínio de terceiros"
a11y-piaui discovery confirm-auto --min-score 0.8  # confirmação em lote por pontuação
a11y-piaui discovery import-seed data/municipios_piaui.seed.csv
a11y-piaui discovery audit-urls                    # triagem -> exports/auditoria_urls.csv

# 4. Avaliação (cada execução é uma nova EvaluationRun)
a11y-piaui evaluate run --limit 5
a11y-piaui evaluate run
a11y-piaui evaluate run --municipio teresina
a11y-piaui evaluate resume 9                       # retoma uma execução interrompida
a11y-piaui evaluate retry-failed 9                 # nova execução só com as falhas
a11y-piaui evaluate exclude 9 boqueirao-do-piaui --motivo "página 'Site em migração'"

# 5. Consulta e exportação (as repescagens entram nas métricas da execução)
a11y-piaui status
a11y-piaui metrics summary 9
a11y-piaui metrics rules 9 --limit 15
a11y-piaui metrics wcag 9
a11y-piaui metrics presenca 9 --detalhes
a11y-piaui metrics compare 9 11
a11y-piaui export run 9 --format csv     # -> exports/
a11y-piaui export charts 9               # -> exports/figures/
a11y-piaui export dashboard 9            # -> exports/dashboard/run_9.html
```

Uma execução completa leva algumas horas por causa do intervalo de 180 s entre
acessos ao mesmo IP. Um município que falha fica registrado com o tipo de erro
(`timeout`, `dns_error`, `http_error`, `blocked` etc.) e a execução continua.
Para a categoria "indisponível", a repescagem deve ser feita em outro dia.

**Atenção:** os comandos da ferramenta abrem o banco em modo de escrita. Para
consultar o banco da pesquisa sem alterá-lo, use a cópia congelada e os scripts
de `analises/`, que abrem o arquivo em modo imutável.

## Política de acesso aos portais

A ferramenta acessa apenas páginas públicas, identifica-se com o *User-Agent*
`Mozilla/5.0 (compatible; a11y-piaui-tcc/0.1; +pesquisa academica de
acessibilidade WCAG)`, avalia uma URL por vez em cada endereço IP, com 180 s de
intervalo, e não preenche formulários nem segue links (só a página inicial).
Não consulta o `robots.txt`. Telas de verificação contra robôs são registradas
como bloqueio, sem tentativa de contorná-las, e o endereço de origem e o
*User-Agent* não foram alterados durante as coletas.

## Testes

```bash
pytest
pytest --cov=a11y_piaui
```

São 179 casos de teste, que usam banco temporário e dados sintéticos, sem rede e
sem navegador. Cobrem normalização, métricas, classificação de presença,
espaçamento por IP, descoberta, exportação, figuras e painel. Os testes verificam
o funcionamento do software; não validam os resultados da pesquisa. A
consistência dos dados reais é conferida por `analises/integridade.py` e os
números do artigo por `analises/regressao.py`.

## Estrutura

```
src/a11y_piaui/
  config.py, enums.py, dto.py, logging_conf.py
  data/wcag_2_1.csv      mapa tag do axe-core -> critério WCAG (curadoria)
  db/                    modelos, sessão, carga do mapa WCAG
  discovery/             IBGE, candidatos, busca, validação, pontuação, triagem
  crawler/               navegador, carregamento da página, erros, espaçamento por IP
  accessibility/         injeção do axe-core e normalização do resultado
  evaluation/            avaliação de um município e coordenação da execução
  persistence/           repositórios, resultado bruto, exportação
  metrics/               consultas e presença digital
  reporting/             figuras e painel HTML
  cli/                   comandos
analises/                cálculos e verificações do artigo
tests/                   testes (pytest)
migrations/              migrações Alembic
vendor/axe-core/         axe-core 4.10.2 (MPL-2.0)
scripts/fetch_axe_core.py  baixa e fixa outra versão do axe-core
docs/                    arquitetura, modelo de dados, decisões, verificação de URLs, reprodução
requirements-coleta.txt  versões exatas do ambiente da coleta
```

## Dados

O banco tem as tabelas `municipalities`, `municipality_sites` (URL e
confirmação), `url_candidates`, `evaluation_runs` (parâmetros e versões de cada
execução), `site_evaluations` (uma por município e execução), `raw_axe_results`
(resultado bruto), `rule_results` e `rule_result_nodes` (normalizados) e
`wcag_criteria` (mapa de critérios). Detalhes em
[`docs/DATA_MODEL.md`](docs/DATA_MODEL.md). `export run` gera
`run_<id>_evaluations.csv`, `run_<id>_rules.csv` e `run_<id>_presenca.csv`.

O banco da pesquisa, os logs e as exportações **não** estão no repositório: o
HTML capturado dos portais inclui dados pessoais de terceiros (e-mails e
telefones publicados nas páginas).

## Limitações

- A avaliação automatizada cobre só parte dos critérios do WCAG. Ausência de
  violação não significa conformidade, e o resultado não substitui a avaliação
  manual nem testes com usuários. Os itens `incomplete` dependem de revisão
  humana e não são somados às violações.
- O nível de impacto (*minor* a *critical*) é fixado pelo axe-core para cada
  regra, não estimado caso a caso.
- Só a página inicial, na versão para computador (1366×768), no Chromium.
- Os portais mudam com o tempo; uma nova coleta não reproduz os resultados de
  outubro de 2026.
- A descoberta de URLs depende de resultados de busca, que mudam; a lista final
  usada na pesquisa está preservada no banco.
- O banco padrão fica no diretório atual e é aberto em modo de escrita; não há
  verificação de integridade do arquivo do axe-core além da versão registrada.

## Licença

Pendente. O `pyproject.toml` declara MIT, mas o repositório ainda não tem
arquivo de licença; a decisão está em aberto. O axe-core em `vendor/` é da Deque
Systems, sob a Mozilla Public License 2.0 (aviso no próprio arquivo).
