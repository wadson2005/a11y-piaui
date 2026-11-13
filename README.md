# a11y-piaui

Ferramenta de linha de comando que avalia, de forma automatizada, a
acessibilidade das páginas iniciais dos portais das prefeituras do Piauí em
relação aos critérios de nível A e AA do WCAG 2.0 e 2.1 que o axe-core consegue
verificar. Abre cada página no Chromium (Playwright), executa o axe-core 4.10.2
sobre o DOM renderizado e guarda o resultado bruto e normalizado em SQLite, com
histórico de execuções.

Desenvolvida para o TCC *Acessibilidade digital em portais municipais do Piauí:
um diagnóstico automatizado de conformidade com o WCAG 2.1* (ADS, IFPI, 2026).
O artigo usa a coleta de 19/10/2026 (execução 9, com a repescagem 10) e a de
26/10/2026 (execução 11). Os dados derivados dessas coletas estão em
[`dados/`](dados/); o texto do artigo (LaTeX) fica fora deste repositório.

## 1. Instalação

Python ≥ 3.12 (a coleta usou 3.14.4; a instalação foi testada com 3.13 e 3.14).

```bash
python -m venv .venv
# Windows PowerShell:  .venv\Scripts\Activate.ps1
# Linux/macOS:         source .venv/bin/activate

pip install -e ".[dev,analise]"
python -m playwright install chromium
```

O último comando baixa o Chromium do Playwright (cerca de 170 MB, de
`cdn.playwright.dev`); sem esse download a ferramenta instala e os testes rodam,
mas não é possível avaliar páginas. Para conferir:
`a11y-piaui --help` e `pytest`.

Para o mesmo ambiente da coleta da pesquisa:
`pip install -r requirements-coleta.txt && pip install --no-deps -e .`
(e `pip install scipy` para as análises).

## 2. Configuração

```bash
cp .env.example .env
```

Os valores de `.env.example` são os da coleta (janela 1366×768, `load` até 10 s
\+ 1,5 s, até 3 tentativas, 4 avaliações em paralelo, 180 s entre acessos ao
mesmo IP, tags `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`). Não é preciso
alterá-los.

- **Banco:** `DATABASE_URL` (padrão `sqlite:///a11y_piaui.db`). Caminhos
  relativos são resolvidos a partir da raiz do projeto, não do diretório atual.
  Qualquer comando aceita `--banco <arquivo.db>` para usar outro banco.
- **axe-core:** `vendor/axe-core/axe.min.js`, conferido por versão e SHA-256
  (`vendor/axe-core/SHA256`) antes de cada avaliação. Não há download
  automático; para trocar de versão, `python scripts/fetch_axe_core.py <versão>`
  e atualizar `AXE_CORE_VERSION`.
- **Log:** `LOG_DIR` (padrão `logs/`).

## 3. Nova auditoria

Cada auditoria tem pasta e banco próprios em `auditorias/<nome>/` (ignorada pelo
Git); nada é gravado nos dados da pesquisa. O nome padrão é a data do dia.

```bash
a11y-piaui auditoria iniciar 2027-03-15     # cria o banco e carrega as 224 URLs de dados/municipios.csv
a11y-piaui auditoria executar 2027-03-15 --limite 3    # teste rápido (acessa a rede)
a11y-piaui auditoria executar 2027-03-15               # todos os municípios
a11y-piaui auditoria repescar 2027-03-15               # em outro dia: só as falhas
a11y-piaui auditoria relatorio 2027-03-15              # CSVs, figuras e painel
```

- `iniciar` recusa um nome já usado; `--referencia <csv>` usa outra lista de URLs
  (mesmas colunas de `dados/municipios.csv`).
- `executar` aceita `-m <slug>` (repetível) e `--concorrencia N`. Uma execução
  completa leva algumas horas por causa do intervalo de 180 s por IP; se for
  interrompida, `a11y-piaui --banco auditorias/<nome>/a11y_piaui.db evaluate resume <id>`.
- A variável `A11Y_AUDITORIAS` muda a pasta base.

**Resultados diferentes são esperados.** Os portais mudam de conteúdo, de modelo
e de endereço, saem do ar e voltam. Uma nova auditoria descreve os portais na
data em que for feita: pode ser comparada com a de outubro de 2026, mas não a
reproduz nem a corrige. As URLs de referência são as de outubro de 2026 e
**devem ser conferidas de novo** antes de uma auditoria real
(`a11y-piaui --banco auditorias/<nome>/a11y_piaui.db discovery review`,
`discovery set-url`, `discovery audit-urls`). Ver
[`docs/REPRODUCAO.md`](docs/REPRODUCAO.md).

### Relatórios

`auditoria relatorio <nome>` grava em `auditorias/<nome>/resultados/execucao_<id>/`:

- `painel.html`: painel acessível com resumo, severidade, regras, critérios WCAG
  e lista de municípios (abrir no navegador);
- `run_<id>_evaluations.csv` (uma linha por município), `run_<id>_rules.csv`
  (regras por município) e `run_<id>_presenca.csv` (presença digital);
- `figuras/`: cinco gráficos PNG.

Os arquivos já consideram a repescagem (vale a avaliação mais recente de cada
município). Para consultar no terminal:

```bash
a11y-piaui --banco auditorias/<nome>/a11y_piaui.db metrics summary 1
a11y-piaui --banco auditorias/<nome>/a11y_piaui.db metrics rules 1
a11y-piaui --banco auditorias/<nome>/a11y_piaui.db metrics wcag 1
```

### Demonstração com uma página local

Para mostrar a ferramenta funcionando sem acessar nenhum portal, use a página de
teste em `tests/fixtures/auditoria_local/`, que tem seis violações propositais.
São necessários três terminais na raiz do projeto, com o ambiente ativado.

```bash
# terminal 1: servidor da página "Municipio Teste Um"
python -m http.server 8765 --bind 127.0.0.1 -d tests/fixtures/auditoria_local

# terminal 2: auditoria (o "Municipio Teste Dois", porta 8766, ainda está fora do ar)
a11y-piaui auditoria iniciar demo --referencia tests/fixtures/auditoria_local/referencia.csv
a11y-piaui auditoria executar demo        # 1 avaliado, 1 falha (connection_error)

# terminal 3: põe o "Municipio Teste Dois" no ar
python -m http.server 8766 --bind 127.0.0.1 -d tests/fixtures/auditoria_local

# terminal 2
a11y-piaui auditoria repescar demo        # a falha é reavaliada com sucesso
a11y-piaui auditoria relatorio demo       # 2 portais, 12 violações, 14 elementos
```

Como as duas URLs estão no mesmo IP, a segunda espera o intervalo de 180 s da
política de acesso. Só na demonstração, para não esperar, defina antes
`HOST_MIN_INTERVAL_S=0` (PowerShell: `$env:HOST_MIN_INTERVAL_S="0"`; bash:
`export HOST_MIN_INTERVAL_S=0`). Para recomeçar, apague `auditorias/demo/`.

### Comandos de baixo nível

Os subcomandos usados na pesquisa continuam disponíveis e operam sobre o banco de
`DATABASE_URL` ou `--banco`:

```bash
a11y-piaui db upgrade                         # cria/atualiza o banco
a11y-piaui discovery ibge                     # municípios (API do IBGE)
a11y-piaui discovery urls                     # descoberta e validação de URLs
a11y-piaui discovery review | set-url | reject-url | confirm-auto | import-seed | audit-urls
a11y-piaui evaluate run | resume <id> | retry-failed <id> | exclude <id> <slug> --motivo "..."
a11y-piaui status
a11y-piaui metrics summary <id> | rules <id> | wcag <id> | presenca <id> | compare <a> <b>
a11y-piaui export run <id> --format csv | charts <id> | dashboard <id>
```

`a11y-piaui <grupo> --help` lista as opções. O formato do CSV aceito por
`discovery import-seed` está em [`exemplos/municipios_seed.csv`](exemplos/municipios_seed.csv).

## 4. Resultados da pesquisa

`dados/` é o conjunto derivado das coletas, sem dados pessoais: municípios e
URLs, execuções e parâmetros, avaliações (status, contagens), regras por
avaliação, critérios WCAG, créditos de desenvolvedor e contagem por IP
(anonimizados). Dicionário em [`dados/LEIAME.md`](dados/LEIAME.md); hashes do
banco e do log de origem em `dados/ORIGEM.txt`.

Recalcular os números do artigo (não precisa do banco nem de rede):

```bash
python analises/regressao.py      # confere todos os valores do artigo; erro se algum divergir
python analises/tabelas.py        # Tabelas 1 a 4 e Figura 2 -> analises/saidas/
python analises/mesorregioes.py   # Kruskal-Wallis e sensibilidade (seção 5.4 do artigo)
```

Saídas de referência em `analises/saidas/`; valores esperados em
`analises/valores_artigo.json`. A correspondência afirmação → script está em
[`analises/README.md`](analises/README.md).

O banco bruto da pesquisa (`a11y_piaui_congelado_2026-10-27.db`, SHA-256
`7b85f3e6…8b7567`) e o log da coleta **não** estão no repositório (o HTML
capturado tem e-mails e telefones de terceiros). Ficam no arquivo privado do
autor; com eles, `analises/integridade.py`, `creditos.py`, `enderecos_ip.py` e
`exportar_dados.py` (que regenera `dados/`) podem ser executados.

## 5. Testes

```bash
pytest
ruff check src tests analises
```

192 testes. 191 não usam rede nem navegador (banco temporário, dados sintéticos
e um avaliador simulado); incluem a regressão dos números do artigo a partir de
`dados/` e uma verificação de que os CSVs não têm e-mails, telefones, IPs nem
HTML. O teste `tests/test_integracao_navegador.py` faz uma auditoria real
(Playwright, Chromium, axe-core, banco e relatório) da página local de
demonstração, servida em 127.0.0.1; é pulado se o Chromium não estiver
instalado.

## 6. Estrutura

```
src/a11y_piaui/
  config.py              parâmetros (.env); banco ancorado na raiz do projeto
  data/wcag_2_1.csv      mapa tag do axe-core -> critério WCAG
  db/                    modelos e sessão (SQLAlchemy)
  discovery/             IBGE, descoberta e validação de URLs, lista de referência
  crawler/               navegador, carregamento, erros, espaçamento por IP
  accessibility/         injeção e verificação do axe-core, normalização
  evaluation/            avaliação de um município e coordenação da execução
  persistence/           repositórios, resultado bruto, exportação
  metrics/  reporting/   consultas, presença digital, figuras e painel
  cli/                   comandos (auditoria.py = nova auditoria)
dados/                   conjunto derivado da pesquisa (versionado, CC BY 4.0)
exemplos/                exemplo de CSV para discovery import-seed
analises/                cálculos do artigo e saídas de referência
tests/                   pytest
migrations/              Alembic
vendor/axe-core/         axe-core 4.10.2 (MPL-2.0) e SHA-256
scripts/fetch_axe_core.py
docs/                    arquitetura, modelo de dados, decisões (ADRs),
                         verificação de URLs, reprodução; historico/ guarda
                         o caderno de observações da coleta
requirements-coleta.txt  versões exatas do ambiente da coleta
```

## 7. Política de acesso aos portais

Só páginas públicas e só a página inicial; *User-Agent* identificado
(`a11y-piaui-tcc/0.1; +pesquisa academica de acessibilidade WCAG`); uma URL por
vez em cada IP, com 180 s de intervalo; nenhum formulário preenchido. Telas
anti-robô são registradas como bloqueio, sem tentativa de contorno.

O `robots.txt` não é consultado. A ferramenta não rastreia o site: acessa uma
única página pública por município (a página inicial do portal oficial, que a
Lei Brasileira de Inclusão obriga a ser acessível), em baixa frequência e com
identificação de pesquisa no *User-Agent*, o mesmo acesso de um visitante comum.

## 8. Limitações

- A avaliação automatizada cobre só parte dos critérios do WCAG: ausência de
  violação não é conformidade. Itens `incomplete` exigem revisão humana e não
  são somados às violações.
- O impacto (*minor* a *critical*) é fixado pelo axe-core por regra.
- Só a página inicial, versão para computador, no Chromium.
- Os portais mudam: uma nova coleta não reproduz os resultados de outubro de
  2026. Os scripts da verificação manual das URLs (26 e 28/10/2026) não foram
  preservados ([`docs/VERIFICACAO_URLS.md`](docs/VERIFICACAO_URLS.md)).

## Uso de inteligência artificial

O desenvolvimento contou com o apoio do Claude Code (Anthropic), sob supervisão
do autor, na escrita e revisão do código, na geração dos testes automatizados e
dos scripts de `analises/` e na documentação, como registrado na Declaração de
uso de inteligência artificial do TCC. Os dados vêm da execução da ferramenta
sobre os portais, e as decisões de método e de tratamento dos dados são do autor.

## Como citar

Use os metadados de [`CITATION.cff`](CITATION.cff) (no GitHub, botão *Cite this
repository*). Em ABNT:

> LIMA, Wadson Tardelle Dias de. **a11y-piaui**: ferramenta de auditoria
> automatizada de acessibilidade dos portais municipais do Piauí. Versão 0.1.0.
> Teresina, 2026. Disponível em: https://github.com/wadson2005/a11y-piaui.

## Licença

- **Código:** licença MIT (ver [`LICENSE`](LICENSE)).
- **Dados** (`dados/`): Creative Commons Atribuição 4.0 Internacional (CC BY 4.0)
  (ver [`dados/LICENSE`](dados/LICENSE)).
- **axe-core** (`vendor/axe-core/`): Deque Systems, sob a Mozilla Public License 2.0,
  redistribuído sem alteração.

Licenças das dependências em [`docs/LICENCA.md`](docs/LICENCA.md).
