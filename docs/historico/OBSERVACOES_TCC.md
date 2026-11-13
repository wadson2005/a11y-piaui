# Observações para a construção do TCC

> **Documento histórico.** Caderno de trabalho mantido durante a coleta
> (agosto a outubro de 2026). Contém resultados intermediários (por exemplo,
> 219 portais e 5 exclusões antes da ADR-024) e hipóteses que depois foram
> revistas. Os números finais estão no artigo e são recalculados pelos scripts
> de [`analises/`](../../analises/); o procedimento está em
> [REPRODUCAO.md](../REPRODUCAO.md). O texto abaixo foi mantido como registro.

Registro de observações técnicas e metodológicas levantadas durante o
desenvolvimento e a coleta, organizadas pela seção do artigo em que podem ser
usadas. Complementa [DECISIONS.md](../DECISIONS.md) (decisões de implementação) e
[ARCHITECTURE.md](../ARCHITECTURE.md).

**Estado:** 2026-10-21. **Execução de referência:** #9
(`oficial-wcag-aa-2026-10-19-espacado`), já com a correção de Campinas do Piauí,
**consolidada com a repescagem #10** (`retry-oficial-9-2026-10-21`) e com **5
exclusões manuais** (ADR-023, ver 3.9).

> **Atenção — números ainda não são resultados finais.** Há pendências
> (seção 7) que podem alterar contagens: conferência das URLs confirmadas em
> lote. O retry dos 2 pendentes foi feito
> em 2026-10-21 (execução 10) e as páginas que não são portais foram excluídas
> (ADR-023). Os
> números abaixo servem para orientar a redação; antes de citá-los no artigo,
> gere-os novamente com os comandos da seção 8.

> **Atualização 2026-10-26 (ADR-024):** Caridade do Piauí, Corrente e
> Curral Novo do Piauí foram **reincluídos**. Valem agora: 222 portais
> avaliados e 2 indisponíveis (Passagem Franca, Boqueirão); 888 violações;
> 8.351 nós (6.576 graves, 1.775 críticos); 31 regras; 221 portais com
> violação; 174 com violação crítica; 322 *incomplete* em 221 portais;
> `color-contrast` 214 (96,4%), `link-name` 186 (83,8%), `button-name` 145
> (65,3%), `image-alt` 115 (51,8%), `frame-title` 67 (30,2%), `list` 57
> (25,7%). Os números das seções 3.9 e 4 abaixo são os anteriores (219
> portais) e ficam como histórico. Verificação das URLs:
> [VERIFICACAO_URLS.md](../VERIFICACAO_URLS.md).

> **Execução 11 (2026-10-26, `completa-2026-10-26`) — teste de estabilidade.**
> Mesma configuração da 9. 222 sucessos; falhas: Alto Longá (timeout ×3) e
> Coronel José Dias (HTTP 503), ambos com sucesso na 9. Passagem Franca e
> Boqueirão repetiram erro/migração (sem exclusão manual registrada na 11).
> Nos 220 portais avaliados nas duas, 215 (97,7%) têm o mesmo conjunto de
> regras violadas; diferenças em Água Branca, Cabeceiras do Piauí, Elesbão
> Veloso, Paquetá e Simões; variação média de nós por portal 0,3. Agregados
> da 11 (n = 220): 883 violações, 8.277 nós, 31 regras; contraste 96,8%,
> link-name 84,5%, button-name 65,9%, image-alt 51,8%. A execução 9 continua
> sendo a base do artigo; a 11 aparece na seção "Estabilidade dos resultados".

> **Inspeção visual (2026-10-28):** 104 municípios prioritários conferidos
> pelo autor no navegador; 102 portais oficiais corretos (inclui Buriti dos
> Montes, reclassificado de "fora do ar" para "oficial desatualizado") e 2
> fora do ar (Passagem Franca, Boqueirão). Nenhuma URL errada. Ver
> VERIFICACAO_URLS.md §7.

Convenções usadas neste arquivo:

- **Fato** — verificado no banco, no código ou na ferramenta (com o comando ou
  a consulta que o sustenta).
- **Interpretação** — leitura do pesquisador sobre os fatos; precisa ser
  apresentada como tal no texto.
- **Pendente** — depende de execução ou decisão ainda não feita.

---

## 1. Qual base de dados usar

**Fato.** Apenas a execução **#9** deve sustentar os resultados. Histórico:

| Execução | Data (UTC) | Tipo | Situação | Observação |
|---|---|---|---|---|
| 1 | 2026-10-07 | full (5 alvos) | descartar | teste inicial, antes do filtro de regras WCAG |
| 2 | 2026-10-07 | full | descartar | antes do filtro WCAG A/AA (ADR-012): incluía regras *best-practice* |
| 3 | 2026-10-07 | retry da 2 | descartar | complementa a #2, que já foi descartada |
| 4, 5 | 2026-10-07 | single | descartar | testes pontuais |
| 6 | 2026-10-14 | full | **inválida** | 46 "sucessos" eram telas anti-bot (ver 3.6) e 44 portais bloqueados por excesso de acesso (ver 3.5) |
| 7 | 2026-10-19 | retry da 6 | descartar | confirmou o bloqueio por servidor; base para a ADR-019 |
| 8 | 2026-10-19 | piloto (4) | descartar | validação do espaçamento entre acessos: 4/4 sucesso |
| **9** | **2026-10-19** | **full** | **referência** | 222/224 sucessos; com ADR-019; sem telas anti-bot |
| **10** | **2026-10-21** | **retry da 9** | **referência (repescagem)** | 2/2 sucessos (Flores do Piauí, Sussuapara) |

**Consolidação.** Todas as métricas de uma execução (`metrics summary/rules/wcag`,
figuras e painel) incluem as repescagens dela (`parent_run_id`) e usam, para
cada município, a avaliação mais recente da cadeia, como já fazia
`metrics presenca`. Antes de 2026-10-21 só a presença era consolidada; as
demais consultas viam apenas a execução indicada. Sem `run_id`, os comandos de
métricas usam a última execução principal (não uma repescagem).

**Exclusões manuais (ADR-023).** Avaliações com sucesso cuja página o autor
constatou não ser o portal ficam fora de todas as métricas de violação e entram
na presença digital como (c) indisponível. O resultado bruto do axe-core é
preservado. Ver 3.9.

As figuras e o painel gerados para a execução 6 (`exports/figures/run_6_*`,
`exports/dashboard/run_6.html`) **não devem ser usados**.

---

## 2. Ambiente e parâmetros (seção Metodologia)

**Fato** (registrado em `evaluation_runs.tool_versions` e `config_snapshot` da
execução 9):

| Item | Valor |
|---|---|
| Linguagem | Python 3.14.4 |
| Automação do navegador | Playwright 1.62.0 |
| Navegador | Chromium 151.0.7922.34, *headless* |
| Motor de avaliação | axe-core 4.10.2 (arquivo vendorizado, versão fixa) |
| Escopo de regras | tags `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa` → **68 regras** |
| Página avaliada | somente a homepage (o crawler não segue links) |
| Viewport | 1366 × 768 (desktop) |
| User-Agent | identificado como pesquisa acadêmica (`a11y-piaui-tcc/0.1`) |
| Concorrência | até 4 portais em paralelo, **1 por servidor** |
| Intervalo entre acessos ao mesmo servidor | 180 s (ADR-019) |
| Espera após carregamento | evento `load` (até 10 s) + 1,5 s |
| Tentativas por portal | até 3 (falhas transitórias) |
| Duração da execução 9 | 2h33 (20:14 → 22:47 UTC) |
| Tempo por portal (sucessos) | mediana 7,3 s; mínimo 2,7 s; máximo 27,9 s |

A contagem de 68 regras foi obtida com `axe.getRules([...tags])` sobre o
`vendor/axe-core/axe.min.js`.

**Para o texto:** a divergência Node.js/Puppeteer (projeto antigo) ×
Python/Playwright (resumo e código) já está registrada em
`../docs/inconsistencias-conhecidas.md`. A metodologia do artigo deve
descrever a stack real acima.

---

## 3. Observações metodológicas

### 3.1 Escopo das regras: só critérios WCAG 2.0/2.1 A e AA

**Fato.** Sem filtro, o axe-core também executa regras *best-practice* (por
exemplo, `region`, `landmark-one-main`, `page-has-heading-one`), que não são
critérios de sucesso do WCAG, e regras do WCAG 2.2 (`target-size`). Elas foram
excluídas (ADR-012) para que a contagem represente apenas o WCAG 2.1 A/AA,
objeto do TCC.

**Para o texto:** deixar claro que o diagnóstico cobre os critérios A/AA do
WCAG 2.1 **que o axe-core consegue testar automaticamente**, e não todos os
critérios A/AA.

### 3.2 Por que não há violações de nível "menor" ou "moderado"

No gráfico de severidade (`run_9_severidade.png`), as colunas *Menor (minor)*
e *Moderado (moderate)* aparecem zeradas. **Isso não indica erro da
ferramenta nem que os portais não tenham problemas leves.** É consequência de
dois fatos:

1. **A severidade é atribuída pelo axe-core a cada regra, não pelo
   pesquisador.** Cada regra tem um nível de impacto fixo (ou derivado de suas
   verificações internas): *minor*, *moderate*, *serious* ou *critical*.

2. **Quase todas as regras no escopo WCAG A/AA têm impacto grave ou
   crítico.** Das 68 regras executadas (axe-core 4.10.2):

   | Impacto máximo da regra | Nº de regras |
   |---|---|
   | crítico (*critical*) | 21 |
   | grave (*serious*) | 42 |
   | moderado (*moderate*) | 3 |
   | menor (*minor*) | 2 |

   As 5 regras que podem gerar impacto menor ou moderado são
   `aria-deprecated-role` (*minor*), `server-side-image-map` (*minor*),
   `form-field-multiple-labels` (*moderate*), `html-xml-lang-mismatch`
   (*moderate*) e `no-autoplay-audio` (*moderate*).

3. **Nenhuma dessas 5 regras falhou nos 219 portais avaliados:**

   | Regra | Aprovada (*passes*) | Não aplicável |
   |---|---|---|
   | `aria-deprecated-role` | 198 | 21 |
   | `form-field-multiple-labels` | 181 | 38 |
   | `html-xml-lang-mismatch` | 4 | 215 |
   | `no-autoplay-audio` | 0 | 219 |
   | `server-side-image-map` | 0 | 219 |

**Conclusão (fato):** as colunas zeradas são esperadas para este escopo. Entre
as 104 regras do axe-core 4.10.2 (sem filtro de tags), 31 têm impacto menor ou
moderado; **23 delas são *best-practice***, excluídas por não serem critérios
WCAG (3.1). Das outras 8, só 5 estão no escopo WCAG 2.0/2.1 A/AA; as demais são
de nível AAA, WCAG 2.2 ou outra categoria.

**Para o texto, sugestões:**

- Na legenda da figura: "níveis de impacto atribuídos pelo axe-core; no escopo
  WCAG 2.1 A/AA, 63 das 68 regras avaliadas têm impacto grave ou crítico".
- Evitar a leitura "todas as falhas são graves, portanto os portais são
  piores do que se pensava": a concentração em grave/crítico é, em boa parte,
  efeito da classificação da ferramenta.
- O nível de impacto do axe-core **não é** o nível de conformidade do WCAG
  (A/AA/AAA). São classificações independentes: uma regra de nível A pode ter
  impacto *serious*.
- Os nomes em português na figura (Menor, Moderado, Grave, Crítico) são
  tradução do pesquisador; o termo original fica entre parênteses.

Verificação reproduzível: script que lista o impacto das regras por tag
(`axe.getRules` + `axe._audit.checks[id].metadata.impact`) e consulta
`rule_results` filtrando essas 5 regras na execução 9.

### 3.3 Unidades de medida — o que cada número significa

**Fato** (definições do código, `metrics/queries.py` e ADR-007):

| Termo | Significado | Cuidado na redação |
|---|---|---|
| *violation* (por portal) | **regra distinta** que falhou na página | 1 violação = 1 regra, independentemente de quantos elementos falharam |
| nós afetados | elementos do DOM que falharam numa regra | um portal pode ter 1 violação de contraste com 80 nós |
| *incomplete* | itens que o axe-core **não conseguiu decidir** | **não** somar a violações; tratar como "pontos de atenção" que exigem verificação humana |
| *passes* | regras aplicáveis em que nenhum nó falhou | não significa conformidade com o critério |
| *inapplicable* | regra sem elementos aplicáveis na página | ex.: não há vídeo, então a regra de legendas não se aplica |

**Não usar** "percentual de acessibilidade" ou "nível de conformidade" do
portal: o axe-core não mede conformidade formal (ver 5.1).

### 3.4 Mapeamento regra → critério WCAG: não somar os critérios

**Fato.** Uma regra pode estar ligada a mais de um critério de sucesso. Por
exemplo, `link-name` tem as tags `wcag244` e `wcag412` e conta tanto em 2.4.4
quanto em 4.1.2.

Consequência: na execução 9 consolidada, a soma dos nós por critério (10.126)
é **maior** que o total de nós com violação (8.198). A tabela/figura por critério mostra
quantos nós afetam cada critério; ela **não** é uma partição do total.

**Para o texto:** mencionar na legenda de `run_9_wcag.png` que um mesmo
elemento pode ser contado em mais de um critério. O mapeamento tag → critério é
curado pelo pesquisador a partir do W3C (ADR-009) e é uma camada de
interpretação separada do resultado bruto da ferramenta.

### 3.5 Coleta responsável: bloqueio por excesso de acesso ao mesmo servidor

**Fato** (execuções 6 e 7, ADR-019):

- Na execução 6, 44 dos 45 timeouts resolviam para o **mesmo IP**.
- Na execução 7 (concorrência 1), os 2 primeiros portais desse servidor
  carregaram e **todos** os seguintes deram `ERR_CONNECTION_TIMED_OUT`. Pouco
  depois, os mesmos portais responderam HTTP 200 a uma requisição simples.
- Interpretação: o servidor bloqueia temporariamente o IP de origem após uma
  rajada de conexões (cada homepage carregada no Chromium dispara dezenas de
  requisições).
- Solução: avaliar portais do mesmo servidor **um por vez, com 180 s de
  intervalo**. O piloto (execução 8) teve 4/4 sucessos e a execução 9 reduziu
  as falhas de 47 para 2.

**Para o texto:**

- Metodologia: descrever o espaçamento como medida de carga responsável. É
  desaceleração, não contorno: mesmo IP e mesmo User-Agent identificado.
- Discussão/limitações: sem esse cuidado, cerca de 20% dos municípios teriam
  sido classificados como "indisponíveis" por erro de método. Vale como
  recomendação para auditorias automatizadas de portais públicos.

### 3.6 Telas de verificação anti-bot contaminaram a execução 6

**Fato** (ADR-020):

- Na execução 6, 46 portais devolveram a tela "Um momento, por favor…" com a
  página carregada normalmente. O axe-core avaliou essa tela e os municípios
  apareceram com 0 violações.
- Na execução 9, os mesmos portais exibiram a homepage real, e 47 dos 49 que
  tinham 0 violações na #6 passaram a ter pelo menos uma.
- O sistema agora reconhece essas telas pelo título e as registra como
  `blocked` (categoria "bloqueio ao acesso automatizado"), sem rodar o axe.
  Validação: 46/46 detectadas na #6 e 0 falsos positivos nos 222 sucessos da #9.

**Para o texto (discussão/limitações):** a auditoria automatizada pode avaliar
a página errada sem dar erro. O título da página e títulos repetidos entre
municípios foram usados como controle de qualidade. A detecção é por título;
uma tela com título diferente dos padrões conhecidos não seria detectada.

### 3.7 Confirmação das URLs oficiais

**Fato** (`municipality_sites.confirmation_source`):

| Forma de confirmação | Municípios |
|---|---|
| Lote automático (`discovery_score` ≥ 0,8) | 204 |
| Conferência individual (busca web + leitura da página) | 20 |

Todas aparecem como `manually_confirmed` no banco, mas **204 não foram
conferidas individualmente**. Erros já encontrados entre elas:

- **Campinas do Piauí**: a URL confirmada em lote era o portal de São José do
  Peixe. Corrigida em 2026-10-19 para `https://campinasdopiaui.pi.gov.br`
  (domínio `.pi.gov.br` com o nome do município, título e CNPJ
  06.553.978/0001-67 na página). Na descoberta, esse domínio respondia 503.
- **Caridade do Piauí, Corrente, Curral Novo do Piauí**: a URL é o subdomínio
  `transparencia.*` por HTTP, que redireciona para `/portalnoticias`. Corrente
  e Curral Novo também respondem em `https://corrente.pi.gov.br` e
  `https://curralnovo.pi.gov.br` (mesma plataforma); Caridade não tem domínio
  alternativo acessível. **Decisão do autor (2026-10-21):** excluídos como
  indisponíveis (ADR-023, ver 3.9); a URL não foi trocada.

**Para o texto (metodologia):** é obrigatório declarar como as URLs foram
confirmadas. O texto não pode dizer que todas foram verificadas manualmente.
Duas opções (decisão do autor/orientador):

1. conferir uma amostra aleatória das 204 e relatar a taxa de acerto; ou
2. declarar a confirmação automática, com o critério de score, como
   limitação.

**Fato complementar:** todas as 219 URLs que entram na análise estão sob
`.pi.gov.br`.

**Atualização (2026-10-26):** as 224 URLs foram verificadas individualmente
(domínio `.pi.gov.br` com o nome do município, nome no conteúdo capturado e
CNPJ do município no cadastro). Resultado e método em
[VERIFICACAO_URLS.md](../VERIFICACAO_URLS.md).

### 3.8 Classificação de presença digital

**Fato** (ADR-017, `metrics presenca`): cada município cai em uma de quatro
categorias:

| Categoria | Critério |
|---|---|
| (a) portal avaliado | homepage carregada e axe-core executado |
| (b) sem portal identificado | sem URL oficial ou URL rejeitada |
| (c) indisponível | falha de acesso em ≥ 2 tentativas em **dias distintos**, ou exclusão manual da página avaliada (ADR-023) |
| (d) bloqueio ao acesso automatizado | `blocked` (inclui tela anti-bot) ou HTTP 401/403/429 |

A exigência de dois dias distintos evita classificar como "sem portal" um site
que estava fora do ar só no dia da coleta.

### 3.9 Exclusões manuais da análise (ADR-023)

**Fato** (`site_evaluations.manual_exclusion_reason`, registradas em
2026-10-21 com `evaluate exclude`, após a conferência de
`exports/auditoria_urls.csv`):

| Município | Avaliação | Página registrada na coleta | Motivo da exclusão |
|---|---|---|---|
| Passagem Franca do Piauí | #701 (exec. 9) | "Acesso Indisponível - Unidade Gestora", 19 elementos | não é o portal (página de erro) |
| Boqueirão do Piauí | #569 (exec. 9) | "Site em migração" | não é o portal (página provisória) |
| Caridade do Piauí | #727 (exec. 9) | portal `transparencia.*/portalnoticias` com conteúdo | verificação manual posterior |
| Corrente | #744 (exec. 9) | idem | verificação manual posterior |
| Curral Novo do Piauí | #747 (exec. 9) | idem | verificação manual posterior |

Efeito: 19 violações e 154 nós saem da análise; o denominador passa de 224 para
219 portais.

**Atenção — os dois grupos têm natureza diferente:**

- Passagem Franca e Boqueirão: o próprio resultado bruto mostra que a página
  avaliada não era o portal. É controle de qualidade da coleta.
- Caridade, Corrente e Curral Novo: o resultado bruto de 2026-10-19 registra a
  página com conteúdo de portal (menu, contatos, galerias "CAVALGADA 2025",
  "FOTOS MAIO 2025"; nenhuma ocorrência de "indisponível"). A exclusão é
  **decisão metodológica do autor**, com base em verificação manual feita em
  2026-10-21 no mesmo endereço `transparencia.*`, em que o portal exibia apenas
  mensagem de serviço temporariamente indisponível.
  Não descrever como falha do axe-core: os dados mostram que a ferramenta
  avaliou o que a página exibia em 19/10. Também é exceção ao critério de duas
  falhas em dias distintos (3.8) e deve ser declarada como tal na metodologia.

---

## 4. Observações para Resultados (preliminares — execução 9 + repescagem 10)

> [RESULTADO PENDENTE DE EXECUÇÃO] para a versão final: decisões da seção 7.
> Os números abaixo podem mudar levemente.

### 4.1 Cobertura

- 224 municípios; **219 portais avaliados** (97,8%) e **5 indisponíveis**
  (2,2%), todos por exclusão manual (3.9). Nenhum sem portal identificado ou
  com bloqueio ao acesso automatizado.
- Dois municípios foram avaliados na repescagem (execução 10, 2026-10-21), com
  a página real da prefeitura (título conferido no banco):
  - **Sussuapara**: `ERR_NAME_NOT_RESOLVED` (DNS) na execução 9;
  - **Flores do Piauí**: HTTP 404 na homepage na execução 9.
- Nenhum portal avaliado com certificado SSL inválido.
- Nenhum dos 219 é servido apenas por HTTP (os 3 que eram, `transparencia.*`,
  foram excluídos).

### 4.2 Visão geral das violações

| Métrica | Valor |
|---|---|
| Portais com ≥ 1 violação | 218 de 219 |
| Violações (regra × portal) | 870 |
| Nós afetados | 8.198 (6.460 graves; 1.738 críticos) |
| Regras distintas violadas | 31 (19 *serious*, 12 *critical*) |
| Violações por portal | média 3,97; mediana 4; máximo 9 |
| Nós afetados por portal | média 37,4; mediana 37; máximo 103 |
| *incomplete* (pontos de atenção) | 319, em 218 portais |

**Cuidado:** o único portal sem violação detectável é **Novo Santo Antônio**.
Isso não significa conformidade: ele tem 2 itens *incomplete*.

### 4.3 Barreiras mais recorrentes (% dos 219 portais)

| Regra | Impacto | Portais | % | Nós | Critério WCAG |
|---|---|---|---|---|---|
| `color-contrast` | grave | 211 | 96,3 | 4.082 | 1.4.3 (AA) |
| `link-name` | grave | 183 | 83,6 | 1.928 | 2.4.4 / 4.1.2 (A) |
| `button-name` | crítico | 142 | 64,8 | 340 | 4.1.2 (A) |
| `image-alt` | crítico | 112 | 51,1 | 1.308 | 1.1.1 (A) |
| `frame-title` | grave | 64 | 29,2 | 70 | 4.1.2 (A) |
| `list` | grave | 54 | 24,7 | 55 | 1.3.1 (A) |

Interpretação possível (apresentar como tal): as quatro primeiras afetam
diretamente usuários de leitor de tela (links, botões e imagens sem nome
acessível) e pessoas com baixa visão (contraste).

### 4.4 Por critério do WCAG 2.1 (nós afetados)

| Critério | Nível | Nós | Regras |
|---|---|---|---|
| 1.4.3 Contraste (mínimo) | AA | 4.082 | 1 |
| 4.1.2 Nome, função, valor | A | 2.462 | 17 |
| 2.4.4 Finalidade do link (em contexto) | A | 1.928 | 1 |
| 1.1.1 Conteúdo não textual | A | 1.321 | 2 |
| 1.3.1 Informações e relações | A | 247 | 4 |
| 1.4.1 Uso de cor | A | 68 | 1 |

Os demais critérios somam menos de 10 nós cada. Lembrar que não se deve somar
os critérios (3.4). A maior parte dos critérios violados é de **nível A**, o
nível mínimo de conformidade.

### 4.5 Padrões repetidos: indício de fornecedores comuns

**Fato:**

- Existem 58 combinações distintas de regras violadas entre os 219 portais. A
  mais comum (`button-name`, `color-contrast`, `frame-title`, `image-alt`,
  `link-name`, `list`) aparece em **43 municípios**; a segunda, em 36.
- 154 municípios estão em combinações compartilhadas por 5 ou mais portais.
- 8 portais têm o título "Home" e resultado idêntico (6 violações, 25 aprovações
  em 7 deles e 30 em Campo Maior), cada um em seu próprio domínio.
- Hospedagem (resolução DNS de 2026-10-20, não gravada no banco; inclui os 5
  excluídos): 224 URLs
  em 103 IPs distintos; o maior servidor hospeda 49 portais; 8 servidores
  hospedam 117 portais (52%).

**Interpretação (hipótese, não comprovada):** muitos portais parecem usar o
mesmo modelo de site de poucos fornecedores. Se confirmada, a correção de um
modelo resolveria barreiras em dezenas de municípios ao mesmo tempo, o que é
um bom argumento para as recomendações. **Para afirmar isso no artigo, é
preciso evidência adicional** (por exemplo, rodapé "desenvolvido por",
meta-tag `generator` ou estrutura HTML idêntica).
[INFORMAÇÃO NECESSÁRIA: identificação dos fornecedores dos portais]

### 4.6 Itens *incomplete* (pontos de atenção)

**Fato:** `color-contrast` responde pela maioria (216 portais; 4.353 nós).
Seguem `aria-valid-attr-value` (48 portais) e `link-in-text-block` (24). Em
geral, o axe-core marca contraste como *incomplete* quando não consegue
determinar a cor de fundo (imagem, gradiente ou sobreposição).
[VERIFICAR FONTE: documentação do axe-core sobre *incomplete* em
`color-contrast`]

---

## 5. Observações para Discussão e Limitações

### 5.1 Avaliação automatizada é parcial

- O axe-core testa apenas parte dos critérios WCAG; muitos exigem julgamento
  humano (qualidade do texto alternativo, ordem lógica de leitura, legendas
  corretas etc.). Resultado sem violação não equivale a conformidade.
  [VERIFICAR FONTE: estimativa de cobertura da avaliação automatizada; usar
  documentação da Deque/W3C, não números de memória]
- Os resultados indicam **não conformidade detectável**, em linha com o
  `CLAUDE.md` do projeto e com a metodologia do resumo.

### 5.2 Limites do recorte

- **Somente a homepage**: barreiras em formulários, serviços e documentos
  internos não foram avaliadas.
- **Um momento no tempo**: portais mudam. A execução 9 é uma fotografia de
  2026-10-19; mudanças posteriores (por exemplo, o site "em migração" de
  Boqueirão) não estão refletidas.
- **Desktop (1366 × 768)**: não foi avaliada a versão móvel.
- **Chromium *headless***: a renderização pode diferir da de outros navegadores.
- **Versão fixa do axe-core (4.10.2)**: garante a reprodutibilidade, mas
  versões mais recentes podem ter regras diferentes. Já existe versão 4.13.x
  (ADR "Pontos que dependem de decisão acadêmica", item 5).

### 5.3 Riscos de validade identificados e tratados

Esta lista pode virar uma subseção de "ameaças à validade":

| Risco | Como apareceu | Tratamento |
|---|---|---|
| Avaliar tela anti-bot como portal | execução 6 (46 casos) | detecção por título, ADR-020 |
| Bloqueio por excesso de acesso → falso "indisponível" | execuções 6 e 7 | espaçamento por servidor, ADR-019 |
| URL de outro município | Campinas do Piauí | correção individual + revisão de amostra (pendente) |
| Página de erro/provisória com HTTP 200 | Passagem Franca, Boqueirão | triagem de URLs + exclusão manual, ADR-023 |
| Portal indisponível em verificação posterior à coleta | Caridade, Corrente, Curral Novo | exclusão manual por decisão do autor, ADR-023 (3.9) |
| Inflação por regras fora do WCAG | antes da ADR-012 | filtro por tags WCAG A/AA |
| Somar *incomplete* a violações | — | colunas separadas, ADR-007 |
| Dupla contagem por critério | mapeamento WCAG | aviso na legenda (3.4) |

### 5.4 Possíveis recomendações (interpretação, a fundamentar)

Ligadas às barreiras mais recorrentes:

- revisar a paleta de cores dos modelos de site (contraste 1.4.3);
- garantir nome acessível em links e botões, principalmente os que contêm
  apenas ícones (2.4.4 / 4.1.2);
- exigir texto alternativo no envio de imagens pelo gerenciador de conteúdo
  (1.1.1);
- se a hipótese de 4.5 se confirmar, exigir requisitos de acessibilidade nas
  contratações dos fornecedores de portais.

---

## 6. Sugestões de figuras e legendas

| Arquivo | Sugestão de legenda / nota |
|---|---|
| `run_9_presenca.png` | "Classificação de presença digital dos 224 municípios do Piauí." Regenerada em 2026-10-21, após o retry e as exclusões. |
| `run_9_top_regras.png` | "Regras do axe-core mais recorrentes, em % dos 219 portais avaliados." |
| `run_9_severidade.png` | "Nós do DOM afetados por nível de impacto atribuído pelo axe-core. No escopo WCAG 2.1 A/AA, 63 das 68 regras têm impacto grave ou crítico" (ver 3.2). |
| `run_9_wcag.png` | "Nós afetados por critério de sucesso do WCAG 2.1. Um elemento pode ser contado em mais de um critério" (ver 3.4). |
| `run_9_dispersao.png` | "Número de regras violadas por portal (n = 219)." O eixo conta regras distintas, não nós. |

Fonte das figuras: "elaborado pelo autor a partir da execução 9 da ferramenta
a11y-piaui (axe-core 4.10.2), com repescagem na execução 10" — ajustar ao
padrão do manual do IFPI.

---

## 7. Pendências antes da redação final dos Resultados

- [x] **Retry dos pendentes:** `a11y-piaui evaluate retry-failed 9` em
  2026-10-21 → execução 10, 2/2 sucessos (Sussuapara e Flores do Piauí).
- [x] **Passagem Franca e Boqueirão:** excluídos como indisponíveis em
  2026-10-21 (ADR-023, 3.9).
- [x] **Subdomínios de transparência** (Caridade, Corrente, Curral Novo):
  excluídos como indisponíveis por decisão do autor, após verificação manual
  em 2026-10-21 (3.9).
- [x] **Alto Longá:** mantido na análise (decisão do autor, 2026-10-21). A
  triagem de 2026-10-20 deu timeout e a conferência registrou "site não
  responde", mas a execução 9 avaliou o portal real (título "Prefeitura
  Municipal de Alto Longá - PI", 2 violações). Vale o estado da página no
  momento da coleta; a instabilidade posterior pode ser citada em limitações.
- [ ] **Coluna `conferido`** de `exports/auditoria_urls.csv`: vazia nas 224
  linhas; as decisões foram escritas na coluna `decisao`.
- [x] **Verificação individual das 224 URLs** (2026-10-26): domínio,
  conteúdo capturado na coleta e CNPJ no cadastro. Nenhuma URL de outro
  município; ver [VERIFICACAO_URLS.md](../VERIFICACAO_URLS.md). Pendente: decidir
  se Corrente e Curral Novo passam aos domínios institucionais (§3.2 de lá).
- [x] Figuras e painel regenerados em 2026-10-21, após as exclusões
  (`export charts 9`, `export dashboard 9`).
- [ ] Corrigir no artigo a referência WCAG 2.2 → 2.1
  (`../docs/inconsistencias-conhecidas.md`, item 2).

---

## 8. Rastreabilidade — como reproduzir os números

```bash
a11y-piaui status                    # catálogo e execução mais recente
a11y-piaui metrics summary 9           # seção 4.2 (inclui a repescagem 10)
a11y-piaui metrics rules 9 --limit 31  # seção 4.3
a11y-piaui metrics wcag 9              # seção 4.4
a11y-piaui metrics presenca 9 --detalhes  # seções 3.8, 3.9 e 4.1 (motivo das exclusões)
a11y-piaui export run 9 --format csv # dados por município
a11y-piaui export charts 9           # figuras
a11y-piaui export dashboard 9        # painel HTML
```

Correções feitas diretamente na execução 9 ficam registradas em
`evaluation_runs.notes`. O registro removido de Campinas do Piauí está
preservado em `backups/a11y_piaui_2026-10-19_antes-correcao-campinas.db`
(não versionado). O banco anterior às exclusões da ADR-023 está em
`backups/a11y_piaui_2026-10-21_antes-exclusoes-adr023.db`.
