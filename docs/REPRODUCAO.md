# Reprodução dos resultados

Há três operações diferentes, que não devem ser confundidas. Só a primeira
reproduz os números do artigo.

## 1. Recalcular os resultados a partir dos dados preservados

**O que reproduz:** exatamente os números do artigo (coleta de 19/10/2026 com a
repescagem de 21/10, e segunda coleta de 26/10).

**Sem o banco (caminho padrão).** O conjunto derivado em [`../dados/`](../dados/)
basta para todos os números, tabelas e figuras do artigo:

```bash
pip install -e ".[analise]"
python analises/regressao.py      # todos os números; termina com erro se algum divergir
python analises/tabelas.py        # Tabelas 1 a 4 e Figura 2
python analises/mesorregioes.py   # detalhes da seção 5.4 do artigo
```

`dados/ORIGEM.txt` registra os hashes do banco e do log de que `dados/` foi
gerado. Os testes (`tests/test_dados_artigo.py`) repetem a regressão.

**Com o banco (conferência da origem).** Para verificar a integridade do banco
ou regenerar `dados/`, é necessário:

- O banco congelado `a11y_piaui_congelado_2026-10-27.db`
  (SHA-256 `7b85f3e61cb9250e3e1530bf029ce604653946354c487819406f58840c8b7567`).
- O log da coleta `logs/a11y_piaui.log` (para a contagem por endereço IP).
- Este repositório e as dependências (`pip install -e ".[analise]"`).

O banco e o log ficam no arquivo local da pesquisa, fora do repositório,
porque contêm dados pessoais de terceiros. Conferir o hash antes de usar:

```bash
sha256sum a11y_piaui_congelado_2026-10-27.db
```

**Como:**

```bash
export A11Y_BANCO_CONGELADO=/caminho/a11y_piaui_congelado_2026-10-27.db
python analises/integridade.py                               # bruto x normalizado x resumo
python analises/creditos.py
python analises/enderecos_ip.py --log /caminho/a11y_piaui.log
python analises/exportar_dados.py --log /caminho/a11y_piaui.log   # regenera dados/ (deve sair idêntico)
```

Os scripts de `analises/` abrem o banco em modo imutável e não gravam nada nele.
Os comandos `a11y-piaui metrics` também calculam boa parte dos indicadores, mas
abrem o banco em escrita: use-os numa **cópia** do banco congelado, nunca no
original. A tabela "afirmação → script → saída" está em
[`analises/README.md`](../analises/README.md).

**O que não pode ser regenerado:** os arquivos da verificação das URLs
(`exports/verificacao_urls_2026-10-26.csv`, com os cinco critérios e a consulta
de CNPJ, e `exports/verificar_portais.html`, usado na inspeção manual de
28/10/2026) foram produzidos por scripts que **não foram preservados**. Os
arquivos resultantes estão guardados no arquivo local da pesquisa e o método
está descrito em [`VERIFICACAO_URLS.md`](VERIFICACAO_URLS.md), mas não há o
código original para executá-lo de novo. Uma eventual reconstrução seria um
script novo, não o usado na pesquisa. A consulta de CNPJ dependeu de um
serviço externo em 26/10/2026 e não deve ser refeita sem decisão do autor.

## 2. Executar a ferramenta de novo em condições equivalentes

**O que reproduz:** o **procedimento**, não os resultados.

Condições da coleta de referência:

- código deste repositório (o commit que acompanha o artigo);
- ambiente de `requirements-coleta.txt` (Python 3.14.4, Playwright 1.62.0,
  que instala o Chromium 151.0.7922.34) e axe-core 4.10.2 de `vendor/`;
- parâmetros de `.env.example` (iguais aos registrados em
  `evaluation_runs.config_snapshot`): janela 1366×768, `load` até 10 s + 1,5 s,
  até 3 tentativas, 4 avaliações em paralelo, 180 s entre acessos ao mesmo IP,
  tags `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`;
- as 224 URLs da tabela `municipality_sites` do banco congelado;
- repescagem das falhas em outro dia (`evaluate retry-failed`).

Mesmo assim, os resultados serão diferentes: os portais mudam, saem do ar ou
trocam de modelo. Entre 19 e 26/10/2026, com tudo igual, 5 dos 220 portais
(2,3%) já mudaram o conjunto de regras violadas. Uma nova execução gera um
diagnóstico de outra data, comparável ao do artigo, mas que não o confirma
nem o refuta.

## 3. Fazer uma nova auditoria dos portais atuais

É um estudo novo: as URLs precisam ser conferidas outra vez (podem ter mudado),
as decisões manuais (exclusões, reinclusões) precisam ser refeitas com os mesmos
critérios e os números serão outros. Exige acesso à rede e aos portais, com a
política de acesso descrita no [guia de uso](USO.md#7-política-de-acesso-aos-portais). Os resultados podem ser comparados com
os de outubro de 2026 (por exemplo, com `a11y-piaui metrics compare`), mas não
servem para reproduzir o artigo.

O procedimento está pronto no comando `a11y-piaui auditoria` (seção 3 do
[guia de uso](USO.md)): cria um banco próprio em `auditorias/<nome>/`, carrega as URLs de
`dados/municipios.csv` e nunca escreve no banco da pesquisa.

## Arquivos citados nas ADRs e nas observações

`docs/DECISIONS.md`, `docs/historico/OBSERVACOES_TCC.md` e `docs/VERIFICACAO_URLS.md`
citam caminhos da época da coleta (`a11y_piaui.db`, `backups/`, `exports/`,
`logs/`). Esses arquivos nunca foram versionados e, desde 09/11/2026, estão
apenas no arquivo privado da pesquisa (`arquivo_pesquisa/`: `banco/`,
`banco/backups/`, `exports/`, `logs/`), com manifesto SHA-256.

## Intervenções manuais na base da pesquisa

Estão registradas nas ADRs e em `evaluation_runs.notes` do banco:

- 19/10/2026: a avaliação de Campinas do Piauí feita com a URL de São José do
  Peixe (avaliação 578) foi apagada, a URL corrigida e o município reavaliado
  na execução 9. A avaliação apagada está preservada no backup
  `a11y_piaui_2026-10-19_antes-correcao-campinas.db`.
- 21/10/2026 (ADR-023): exclusão manual de 5 avaliações da execução 9.
- 26/10/2026 (ADR-024): três dessas exclusões desfeitas diretamente no SQLite.
- 28/10/2026: Buriti dos Montes mantido como portal oficial após a inspeção
  manual ([`VERIFICACAO_URLS.md`](VERIFICACAO_URLS.md), seção 7); o banco não
  foi alterado.
