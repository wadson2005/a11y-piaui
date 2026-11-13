# Análises do artigo

Scripts que recalculam os números do
artigo que não saem diretamente dos comandos `a11y-piaui metrics`: o teste entre
mesorregiões, as análises de sensibilidade, os créditos de desenvolvedor, a
contagem de URLs por endereço IP e a verificação de integridade do banco.
O script `regressao.py` reúne tudo e compara com os valores citados no texto.

`regressao.py`, `tabelas.py` e `mesorregioes.py` leem o conjunto derivado de
[`../dados/`](../dados/) e não precisam do banco. `integridade.py`,
`creditos.py`, `enderecos_ip.py` e `exportar_dados.py` (que gera `dados/`)
leem o banco congelado. Nenhum script acessa a rede; o banco é aberto em modo
imutável (`immutable=1`), sem gravar nada nele. A seleção das avaliações é a mesma da
ferramenta (`metrics.queries.final_evaluation_ids` + `_success_filter`).

## Como executar

```bash
pip install -e ".[analise]"          # ou: pip install -r requirements-coleta.txt scipy

# a partir de dados/ (sem banco)
python analises/regressao.py
python analises/tabelas.py
python analises/mesorregioes.py

# a partir do banco congelado (arquivo privado)
export A11Y_BANCO_CONGELADO=/caminho/a11y_piaui_congelado_2026-10-27.db
python analises/integridade.py
python analises/creditos.py
python analises/enderecos_ip.py --log /caminho/logs/a11y_piaui.log
python analises/exportar_dados.py --log /caminho/logs/a11y_piaui.log
```

O banco congelado tem SHA-256
`7b85f3e61cb9250e3e1530bf029ce604653946354c487819406f58840c8b7567`. Ele e o log
da coleta não fazem parte do repositório (contêm dados de terceiros); ver
`docs/REPRODUCAO.md`.

## Afirmação do artigo → script → saída

| Seção | Afirmação | Script | Saída |
|---|---|---|---|
| 5.2–5.3 | 222 portais, 888 violações, 8.351 nós, 31 regras, regras mais recorrentes, critérios WCAG | `regressao.py` (lê `dados/`) | `saidas/regressao.txt` |
| 5.4 | Médias por mesorregião; H = 18,95, 3 gl, p < 0,001; η²H ≈ 0,07; nós: H = 5,33, p = 0,15 | `mesorregioes.py` | `saidas/mesorregioes.txt` |
| 5.4 | Sensibilidade: 92 perfis, H = 2,47, p = 0,48; sem os 37 portais dos três fornecedores, H = 20,26 | `mesorregioes.py` | `saidas/mesorregioes.txt` |
| 5.4 | 58 combinações; a mais frequente em 46; 157 portais em combinações com 5 ou mais; título "Home" em 8, 7 idênticos | `regressao.py` | `saidas/regressao.txt` |
| 5.4 | Ao menos 42 páginas com crédito; 21 de um fornecedor (11 combinações); 8 de outro; 8 com um mesmo e-mail (1 combinação) | `creditos.py` | `saidas/creditos.txt` |
| 5.4 | IP mais frequente com 49 das 224 URLs; oito IPs com 118 | `enderecos_ip.py` | `saidas/enderecos_ip.txt` |
| 5.5 | 220 portais pareados; 215 com o mesmo conjunto; 883 violações e 8.277 nós na segunda coleta; percentuais da Tabela 4 | `regressao.py` | `saidas/regressao.txt` |
| 5.2–5.5 | Tabelas 1 a 4 e Figura 2 | `tabelas.py` | `saidas/tabelas.md`, `saidas/figura2_criterios_wcag.png` |
| — | Bruto = normalizado = resumo em 446 avaliações (execuções 9, 10 e 11) | `integridade.py` | `saidas/integridade.txt` |

`valores_artigo.json` guarda os valores esperados. `regressao.py` termina com
erro se algum divergir.

## Observações de método

- **Tamanho de efeito.** η²H = (H − k + 1)/(n − k). Como H é calculado sobre
  postos, o valor coincide com o ε² ajustado de uma ANOVA sobre os postos; o
  script confere a identidade. O teste de permutação, o teste de Levene e as
  comparações par a par aparecem na saída como verificação, mas não são citados
  no artigo.
- **Sensibilidade por perfis.** Conta uma observação por combinação idêntica de
  regras violadas em cada mesorregião. Muda a unidade de análise (perfis, não
  portais) e não substitui o teste original.
- **Créditos.** A busca por "desenvolvido por" é feita em cada elemento
  registrado pelo axe-core; o HTML guardado não é a página inteira, então o
  número é um limite inferior. A contagem de 26/10/2026 (script não
  preservado) chegou a 40 páginas: os mesmos fornecedores A a E, sem F e G, que
  têm uma página cada. Uma verificação de 06/11/2026 que juntava o HTML de
  vários elementos chegava a 44, com falsos positivos (texto de notícia e
  "powered by" sem nome).
- **Endereços IP.** A contagem vem das esperas registradas no log pelo
  espaçamento por servidor (`crawler/host_throttle.py`): URLs por IP = esperas + 1.
  Usa o primeiro endereço IPv4 de cada host na execução 9 e cobre as 224 URLs
  acessadas (inclusive as dos dois municípios indisponíveis e a URL errada de
  Campinas do Piauí, depois corrigida). Um IP compartilhado não identifica
  servidor físico, provedor nem fornecedor.
- **Estabilidade.** Compara os 220 portais avaliados nas duas coletas. O resumo
  da própria ferramenta para a execução 11 (`a11y-piaui metrics summary 11`)
  dá 222 avaliações, 884 violações e 8.278 nós porque inclui Passagem Franca e
  Boqueirão, cuja exclusão manual só foi registrada na execução 9.

## Rótulos anonimizados

As saídas versionadas não trazem nomes de fornecedores, e-mails nem endereços IP.

- **Fornecedor A, B, C…** — grupos de páginas com o mesmo texto de crédito,
  ordenados pelo número de páginas; no empate, empresa antes de endereço de
  e-mail. A coluna "tipo" diz se o crédito é um nome de empresa ou só um e-mail.
- **IP-1, IP-2…** — endereços IP ordenados pelo número de URLs.

O mapeamento rótulo → nome/endereço é gravado em `saidas/privado/`, ignorada
pelo Git, e fica apenas no arquivo local da pesquisa.

## Origem dos scripts

Estes scripts substituem os usados na revisão do artigo em 06/11/2026
(`stats_meso.py`, `stats_extra.py`, `creditos.py`, `integridade.py` e um
comando avulso para os IPs), preservados no arquivo local da pesquisa. Os
resultados são os mesmos. A seleção das avaliações passou a usar a função da
ferramenta, e a busca de créditos passou a ser feita por elemento.
