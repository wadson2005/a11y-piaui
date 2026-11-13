# Conjunto de dados derivado da pesquisa

Resultados das coletas de outubro de 2026 usados no artigo, extraídos do banco
da pesquisa por `analises/exportar_dados.py`. Permitem recalcular os números,
as tabelas e a Figura 2 do artigo sem o banco (`python analises/regressao.py`
e `python analises/tabelas.py`).

**Origem:** `ORIGEM.txt` registra o SHA-256 do banco congelado e do log da
coleta usados na geração. O banco e o log não estão no repositório.

**O que ficou de fora:** o HTML capturado dos portais e o resultado bruto do
axe-core (contêm e-mails, telefones e outros dados de terceiros publicados nas
páginas), os seletores e o HTML de cada elemento afetado, os nomes dos
fornecedores encontrados nos créditos e os endereços IP dos servidores.

Arquivos em UTF-8, separados por vírgula, com cabeçalho. Datas em UTC.

**Licença:** CC BY 4.0 (ver [`LICENSE`](LICENSE)). Ao usar estes dados,
cite o autor e o trabalho de origem.

## `municipios.csv` — 224 municípios

| Coluna | Conteúdo |
|---|---|
| `ibge_code`, `municipio`, `slug` | Código e nome do IBGE; identificador usado na ferramenta |
| `microrregiao`, `mesorregiao` | Divisão regional do IBGE (API de Localidades) |
| `url_referencia` | URL do portal usada na coleta de referência |
| `confirmacao`, `fonte_confirmacao` | `lote` (pontuação da descoberta) ou `individual`, e a fonte registrada |
| `situacao_coleta_referencia` | Classificação de presença digital na execução 9: `avaliado` (222) ou `indisponivel` (2) |

Este arquivo também é a lista de referência de `a11y-piaui auditoria iniciar`.

## `execucoes.csv` — 11 execuções

`execucao`, `rotulo`, `tipo` (`full`, `single`, `retry_failed`),
`execucao_origem` (para repescagens), `status`, `inicio_utc`, `fim_utc`,
`alvos`, `concluidas`, `falhas`, `configuracao` (JSON com os parâmetros da
coleta), `versoes` (JSON: Python, Playwright, Chromium, axe-core) e `notas`
(intervenções manuais). As execuções 1 a 8 são de calibração; o artigo usa a 9
(19/10/2026) com a repescagem 10 (21/10) e a 11 (26/10).

## `avaliacoes.csv` — 1.005 avaliações (uma por município e execução)

| Coluna | Conteúdo |
|---|---|
| `avaliacao`, `execucao`, `ibge_code` | Identificadores |
| `url_solicitada`, `url_final`, `http_status`, `titulo_pagina` | Navegação |
| `status`, `tipo_erro`, `mensagem_erro` | `success` ou o tipo de falha; primeira linha da mensagem |
| `inicio_utc`, `fim_utc`, `duracao_ms`, `tentativas` | Tempo |
| `versao_axe`, `janela`, `certificado_invalido`, `confirmacao_url` | Condições da avaliação |
| `regras_violadas`, `nos_violacao`, `incomplete`, `aprovadas`, `nao_aplicaveis` | Contagens do axe-core |
| `exclusao_manual`, `exclusao_manual_em` | Motivo e data da exclusão manual (ADR-023) |
| `nas_metricas_da_execucao` | Número da execução principal em cujas métricas a avaliação entra (avaliação final do município na execução e nas repescagens, sem falhas nem exclusões); vazio se não entra |

Para a coleta de referência, filtre `nas_metricas_da_execucao = 9` (222
avaliações). Para a segunda coleta, `= 11` (222 avaliações, incluindo Passagem
Franca e Boqueirão, cuja exclusão manual foi registrada só na execução 9; o
artigo compara os 220 municípios presentes nas duas).

## `regras.csv` — resultados por regra

`avaliacao`, `grupo` (`violations` ou `incomplete`), `regra` (id do axe-core),
`impacto` (`minor`, `moderate`, `serious`, `critical`, atribuído pelo axe-core a
cada regra), `nos` (elementos afetados) e `tags` (tags do axe-core, separadas
por `;`). As regras aprovadas e não aplicáveis aparecem só como contagens em
`avaliacoes.csv`.

## `criterios_wcag.csv` — mapa tag → critério

Curadoria do projeto (`src/a11y_piaui/data/wcag_2_1.csv`), só níveis A e AA. A
coluna `data_consulta_registrada` reproduz o valor gravado no banco
(`2026-01-15`). Essa data marca o início das atividades de pesquisa,
planejamento e desenvolvimento do TCC (estudos sobre acessibilidade digital,
pesquisa de ferramentas e escolha das tecnologias), e não necessariamente o dia
exato em que a especificação do WCAG foi consultada, que não foi registrado. O
nome da coluna foi mantido para não alterar o conjunto de dados; ver
`docs/DATA_MODEL.md`.

## `creditos_desenvolvedor.csv` — 42 páginas

`avaliacao`, `fornecedor` (rótulo `Fornecedor A` a `G`) e `tipo` (`empresa` ou
`e-mail`), para a coleta de referência. Os rótulos são atribuídos pelo número de
páginas; no empate, empresa antes de e-mail. O nome real de cada fornecedor não
é publicado. O HTML guardado cobre só os elementos avaliados pelo axe-core,
então a contagem é um limite inferior.

## `enderecos_ip.csv` — URLs por endereço IP

`execucao`, `rotulo_ip` e `urls`: quantas das 224 URLs acessadas na execução 9
resolviam para o mesmo endereço IPv4 (só IPs com duas ou mais URLs). Obtido do
log do espaçamento de acessos (`crawler/host_throttle.py`). Um IP compartilhado
não identifica servidor físico, provedor nem fornecedor.
