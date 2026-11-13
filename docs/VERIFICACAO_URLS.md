# Verificação individual das URLs oficiais

**Data:** 26/10/2026. **Arquivo de dados:** `exports/verificacao_urls_2026-10-26.csv` (arquivo privado da pesquisa; 224 linhas, uma por município, separador `;`).

Este documento registra a conferência, município a município, das 224 URLs do catálogo (`municipality_sites`), em substituição à confirmação em lote por `discovery_score` (204 URLs) descrita em [OBSERVACOES_TCC.md](historico/OBSERVACOES_TCC.md) §3.7. **O banco não foi alterado.**

## 1. Fontes usadas

1. **Catálogo e coleta** (`a11y_piaui.db`): URL catalogada, URL final avaliada e título da página na avaliação final de cada município (execução 9 + repescagem 10).
2. **HTML capturado na coleta de 19/10/2026**: o resultado bruto do axe-core guarda o HTML de cada elemento avaliado (aprovado, violado, *incomplete* ou não aplicável). Desse conjunto foram extraídos o nome do município, os CNPJs (validados pelos dígitos verificadores) e créditos de desenvolvimento.
3. **Triagem de 20/10/2026** (`exports/auditoria_urls.csv`, ADR-021): título e CNPJs obtidos por requisição HTTP simples.
4. **Cadastro CNPJ**: cada CNPJ encontrado nas páginas foi consultado em 26/10/2026 no serviço cnpj-api.com (razão social, município, UF, natureza jurídica e situação cadastral).
5. **Domínio**: `.pi.gov.br` é o subdomínio estadual do domínio governamental `.gov.br`. *Correção (26/10/2026):* a versão anterior deste documento citava o art. 14 da Resolução CGI.br/RES/2008/008/P como regra vigente de restrição; esse artigo foi reescrito pela Resolução CGI.br/RES/2017/031 e a regra atual não foi confirmada. O critério C1 é tratado apenas como indício, não como prova normativa.

**Limitação de procedimento.** Os portais não puderam ser reabertos em 26/10/2026 a partir do ambiente usado na verificação (bloqueio de rede/robots). A conferência do conteúdo, por isso, usa o que a ferramenta capturou na coleta de 19/10 e na triagem de 20/10. Como o que interessa ao diagnóstico é a página efetivamente avaliada, essa é a evidência pertinente; a verificação não atesta o estado atual dos portais.

## 2. Critérios

| Critério | Como foi verificado |
|---|---|
| C1. Domínio governamental | host termina em `.pi.gov.br` |
| C2. Nome no domínio | o host contém o nome normalizado do município e não casa melhor com outro município (ex.: `cocal` × `cocaldosalves`) |
| C3. Identificação no título | o título da página cita o município, sem citar outro |
| C4. Identificação no conteúdo | o HTML capturado na coleta contém o nome do município |
| C5. CNPJ | o CNPJ exibido na página pertence, no cadastro, a “MUNICÍPIO DE <nome>” (natureza jurídica 1244 – Município, ou órgão do Executivo municipal) |

Classificação:

- **Confirmada: domínio, conteúdo e CNPJ** — C1, C2, C4 e C5 (C3 também, salvo título genérico).
- **Confirmada: domínio e conteúdo** — C1, C2 e C4; a página não exibe CNPJ.
- **Domínio correto; página exibida não era o portal** — o domínio é do município, mas a página avaliada era de erro ou provisória.
- ~~Subdomínio de transparência do município~~ — classe extinta em 26/10/2026 (ADR-024): os 3 casos passaram a "Confirmada: domínio, conteúdo e CNPJ".

## 3. Resultado

| Classificação | Municípios |
|---|---|
| Confirmada: domínio, conteúdo e CNPJ | 121 |
| Confirmada: domínio e conteúdo | 101 |
| Domínio correto; página exibida não era o portal | 2 |
| **Total** | **224** |

- **Nenhuma URL pertence a outro município ou a terceiros.** Todas as 224 estão sob `.pi.gov.br` com o nome do município no domínio; 214 títulos citam o município, e o HTML capturado cita o município em 223 das 224 páginas (a exceção é Passagem Franca do Piauí, cuja página era de erro).
- Foram encontradas nas páginas **124 sequências com formato e dígitos verificadores de CNPJ**, em 122 municípios. Destas, **121 existem no cadastro e todas pertencem exatamente ao município da URL** (nenhuma divergência; uma delas é da Secretaria Municipal de Saúde de Floresta do Piauí). As outras 3 não existem no cadastro (coincidências numéricas) e foram desconsideradas (Dom Expedito Lopes e Paulistana, que também exibem o CNPJ correto, e Porto Alegre do Piauí).
- As 222 URLs avaliadas na análise estão confirmadas (121 com CNPJ e 101 por domínio e conteúdo). Os 2 municípios excluídos (ADR-023) correspondem à última classe.

Casos de risco **já resolvidos** (histórico): Campinas do Piauí (URL em lote era o portal de São José do Peixe; corrigida e reavaliada durante a execução 9, em 19–20/10/2026) e as seleções automáticas de agregador e de Cristalândia/TO tratadas na ADR-015.

### 3.1 Observações por município

| Município | URL avaliada | Observação |
|---|---|---|
| Antônio Almeida | https://www.antonioalmeida.pi.gov.br/ | Título genérico "Home" (mesmo modelo de site de outros 7 municípios); o conteúdo nomeia o município. |
| Bom Jesus | https://bomjesus.pi.gov.br/ | Título genérico "Home" (mesmo modelo de site de outros 7 municípios); o conteúdo nomeia o município. |
| Bom Princípio do Piauí | https://bomprincipiodopiaui.pi.gov.br/ | Título genérico "Home" (mesmo modelo de site de outros 7 municípios); o conteúdo nomeia o município. |
| Boqueirão do Piauí | https://boqueiraodopiaui.pi.gov.br/ | Domínio oficial do município; na coleta a página exibida não era o portal (página provisória "Site em migração"). Excluída da análise (ADR-023). |
| Buriti dos Montes | https://buritidosmontes.pi.gov.br/ | Título genérico "Home" (mesmo modelo de site de outros 7 municípios); o conteúdo nomeia o município. |
| Campinas do Piauí | https://campinasdopiaui.pi.gov.br/ | URL corrigida durante a execução 9 (19/10/2026): a URL confirmada em lote era o portal de São José do Peixe; o município foi reavaliado na mesma execução com o endereço correto. |
| Campo Maior | https://www.campomaior.pi.gov.br/ | Título genérico "Home" (mesmo modelo de site de outros 7 municípios); o conteúdo nomeia o município. |
| Canto do Buriti | https://cantodoburiti.pi.gov.br/ | Título genérico "Home" (mesmo modelo de site de outros 7 municípios); o conteúdo nomeia o município. |
| Caridade do Piauí | http://transparencia.caridade.pi.gov.br/caridade/portalnoticias | Subdomínio transparencia.* do próprio município (CNPJ confere), mesma plataforma /portalnoticias de outros 46 portais; conteúdo de portal em 07, 14 e 19/10/2026. Reincluído na análise (ADR-024). |
| Cocal dos Alves | https://cocaldosalves.pi.gov.br/ | Título genérico "Home" (mesmo modelo de site de outros 7 municípios); o conteúdo nomeia o município. |
| Corrente | http://transparencia.corrente.pi.gov.br/corrente/portalnoticias | Subdomínio transparencia.* do próprio município (CNPJ confere), mesma plataforma /portalnoticias de outros 46 portais; conteúdo de portal em 07, 14 e 19/10/2026. Reincluído na análise (ADR-024). |
| Curral Novo do Piauí | http://transparencia.curralnovo.pi.gov.br/curralnovo/portalnoticias | Subdomínio transparencia.* do próprio município (CNPJ confere), mesma plataforma /portalnoticias de outros 46 portais; conteúdo de portal em 07, 14 e 19/10/2026. Reincluído na análise (ADR-024). |
| Floresta do Piauí | https://florestadopiaui.pi.gov.br/florestadopiaui/portalnoticias | CNPJ exibido é o da Secretaria Municipal de Saúde (órgão do município). |
| Landri Sales | https://landrisales.pi.gov.br/ | Título genérico "Home" (mesmo modelo de site de outros 7 municípios); o conteúdo nomeia o município. |
| Palmeira do Piauí | https://palmeiradopiaui.pi.gov.br/ | Título da página "Portal da Transparência", mas a página inicial contém notícias e o CNPJ do município: trata-se do portal institucional. |
| Passagem Franca do Piauí | https://passagemfranca.pi.gov.br/unidade-gestora-invalid | Domínio oficial do município; na coleta a página exibida não era o portal (página de erro "Acesso Indisponível - Unidade Gestora"). Excluída da análise (ADR-023). |
| Picos | https://www2.picos.pi.gov.br/ | Domínio redireciona para www2.picos.pi.gov.br. |
| Ribeira do Piauí | https://ribeiradopiaui.pi.gov.br/ | Página sem título (<title> vazio); identificação pelo conteúdo, que nomeia o município. |

### 3.2 Subdomínios de transparência (Caridade do Piauí, Corrente, Curral Novo do Piauí)

Os três endereços pertencem aos respectivos municípios (CNPJ confere) e são subdomínios `transparencia.*` acessados por HTTP, que redirecionam para `/<município>/portalnoticias` — a mesma plataforma usada por outros 46 portais incluídos (49 no total). As páginas exibiram conteúdo de portal (título da prefeitura, notícias, menus) nas coletas de 07/10, 14/10 e 19/10/2026, com resultados idênticos em 14 e 19/10, e a combinação de violações dos três é a mais comum da plataforma. Na descoberta, `caridade.pi.gov.br` também respondia com a mesma página. **Reincluídos na análise em 26/10/2026 (ADR-024).**

## 4. Subproduto: créditos de desenvolvimento nas páginas

No HTML capturado, 40 páginas exibem crédito ou contato de desenvolvedor: Fornecedor A em 21; Fornecedor B em 8; Fornecedor C (identificado apenas por um endereço de e-mail pessoal) em 8; Fornecedor D em 2; Fornecedor E em 1. Os 8 portais do Fornecedor C têm **exatamente a mesma combinação de violações** (`button-name`, `color-contrast`, `link-name`).

> **Nota (09/11/2026).** Os nomes das empresas e o e-mail foram substituídos por rótulos nesta versão; os rótulos seguem `analises/creditos.py` e o mapeamento fica apenas no arquivo local da pesquisa. A contagem acima (40) é a de 26/10/2026. A recontagem com script versionado (`analises/creditos.py`, critério “desenvolvido por” com falsos positivos removidos) encontra **42 páginas**: A = 21, B = 8, C = 8 e 5 de outros fornecedores; é esse o número usado no artigo. É evidência parcial a favor da hipótese de fornecedores comuns ([OBSERVACOES_TCC.md](historico/OBSERVACOES_TCC.md) §4.5): cobre 40 dos 219 portais e baseia-se apenas em elementos que o axe-core registrou.

## 5. Avaliação crítica do método (26/10/2026)

O que a verificação **sustenta**: que a página efetivamente avaliada pertence ao município e o identifica (nenhum caso de outro município, agregador ou terceiro), com evidência forte nos 121 portais com CNPJ conferido.

O que ela **não sustenta**:

1. **Não houve visita ao vivo.** Os portais não puderam ser reabertos; usou-se o HTML gravado na coleta. Isso atesta a página avaliada, não o estado atual.
2. **Circularidade parcial.** O critério C2 (nome no domínio) é a própria heurística de descoberta `{slug}.pi.gov.br`; atendê-lo não é evidência independente.
3. **Evidência mais fraca sem CNPJ.** Nos 101 portais sem CNPJ, a confirmação depende de domínio e conteúdo. Uma página da Câmara, de uma secretaria ou um portal antigo/abandonado do mesmo município também passaria.
4. **Unicidade não testada.** Não se verificou se o município tem outro endereço institucional mais adequado (o caso dos subdomínios `transparencia.*` mostra que isso ocorre).
5. **HTML parcial.** O conteúdo usado é o dos elementos registrados pelo axe-core, não a página inteira.
6. **Fonte do CNPJ secundária.** A consulta usou cnpj-api.com, não a Receita Federal diretamente.

Complemento recomendado: abrir no navegador os 101 portais sem CNPJ (ou uma amostra aleatória) e registrar, para cada um, se é o portal da prefeitura e se há outro endereço institucional.

## 7. Inspeção visual pelo autor (28/10/2026)

**Arquivo:** `exports/verificacao_manual_urls_2026-10-28.csv` (arquivo privado da pesquisa), exportado da ferramenta `exports/verificar_portais.html` (exportação às 22h30 UTC; o campo `verificador` ficou preenchido com "pendentes_verificados", e a verificação foi feita pelo autor).

**Escopo.** Os 104 municípios prioritários: os 101 portais sem CNPJ na página (incluindo Alto Longá), Coronel José Dias (falhou na coleta de 26/10) e os 2 excluídos (Passagem Franca, Boqueirão). Os 120 portais com CNPJ conferido não foram inspecionados visualmente. Todos os 104 foram abertos antes de classificados; o intervalo mediano entre classificações foi de 38 s (nenhum abaixo de 5 s), o que indica inspeção efetiva.

**Resultado.**

| Decisão | Municípios |
|---|---|
| Portal oficial correto | 102 (101 marcados + Buriti dos Montes, ver abaixo) |
| Fora do ar ou com erro | 2 (Passagem Franca do Piauí, Boqueirão do Piauí) |
| Existe endereço melhor | 0 |
| Não é o portal | 0 |

- **Buriti dos Montes** foi marcado como "fora do ar", mas a observação descreve um site que abre, com notícias antigas e posts "Novo site institucional da Prefeitura no ar" sem link para um site novo. Canto do Buriti, no mesmo modelo de site e com o mesmo resultado (6 violações nas execuções 9 e 11), apresenta a mesma situação e foi marcado como correto. **Decisão do autor (28/10/2026): reclassificado como portal oficial com conteúdo desatualizado; permanece na análise.**
- Passagem Franca: a página mostra "Esta unidade gestora não está disponível no momento devido a questões contratuais, administrativas ou de configuração". Boqueirão: "site em migração". Confirmam a exclusão (ADR-023).
- **Conteúdo desatualizado** em 9 portais oficiais inspecionados: Buriti dos Montes e Canto do Buriti (posts antigos sobre "novo site" sem link), Sigefredo Pacheco (últimas publicações de 2022), Guadalupe (2024), Guaribas, Jaicós, São Félix do Piauí e São João da Serra (2025) e Joca Marques (página de notícias vazia). Elesbão Veloso abre com lentidão.

**Consolidação.** Dos 222 portais da análise, 102 foram confirmados por inspeção visual e 120 pelo CNPJ do município exibido na página. Nenhuma URL foi alterada.

## 6. Como reproduzir

> **Nota (09/11/2026).** Os scripts que geraram `exports/verificacao_urls_2026-10-26.csv` e `exports/verificar_portais.html` **não foram preservados**. O procedimento abaixo descreve o que foi feito, mas não há código original para reexecutá-lo. O CSV e a exportação da inspeção manual estão preservados no arquivo local da pesquisa. Ver `docs/REPRODUCAO.md`.

- Extração das evidências do HTML capturado: consulta aos `raw_axe_results` da avaliação final de cada município (execução 9 + 10), concatenação do campo `html` de todos os nós e busca por nome, CNPJ (`\d{2}.\d{3}.\d{3}/\d{4}-\d{2}`, validado pelos dígitos verificadores) e créditos (“desenvolvido por”, “powered by”).
- Consulta do CNPJ: `https://cnpj-api.com/en/cnpj/<14 dígitos>` (razão social e natureza jurídica estão nas colunas `razao_social_receita` e `natureza_juridica` do CSV).
