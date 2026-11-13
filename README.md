# a11y-piaui

Ferramenta de linha de comando que avalia a acessibilidade da página inicial dos
portais das prefeituras do Piauí. Abre cada portal no Chromium (Playwright),
executa o axe-core 4.10.2 com os critérios de nível A e AA do WCAG 2.0 e 2.1 e
guarda os resultados em SQLite.

Desenvolvida para o TCC *Acessibilidade digital em portais municipais do Piauí:
um diagnóstico automatizado de conformidade com o WCAG 2.1* (Análise e
Desenvolvimento de Sistemas, IFPI, 2026).

## Resultados da pesquisa (outubro de 2026)

- 222 dos 224 municípios tiveram o portal avaliado; 221 (99,5%) têm ao menos
  uma violação detectável, num total de 888 violações e 8.351 elementos afetados.
- Barreiras mais comuns: contraste insuficiente (96,4% dos portais), links sem
  texto (83,8%), botões sem nome acessível (65,3%) e imagens sem texto
  alternativo (51,8%).
- Uma segunda coleta, uma semana depois, repetiu o mesmo conjunto de regras
  violadas em 97,7% dos portais.

Os dados derivados das coletas estão em [`dados/`](dados/) (dicionário em
[`dados/LEIAME.md`](dados/LEIAME.md)).

## Instalação

Requer Python 3.12 ou mais recente.

```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1   |   Linux/macOS: source .venv/bin/activate
pip install -e ".[dev,analise]"
python -m playwright install chromium
cp .env.example .env
```

## Uso

```bash
a11y-piaui auditoria iniciar 2027-03-15     # cria a auditoria com as 224 URLs de referência
a11y-piaui auditoria executar 2027-03-15    # avalia os portais (algumas horas)
a11y-piaui auditoria repescar 2027-03-15    # em outro dia, reavalia só as falhas
a11y-piaui auditoria relatorio 2027-03-15   # CSVs, gráficos e painel HTML
```

Os portais mudam com o tempo: uma nova auditoria descreve a situação na data em
que for feita e não reproduz a de 2026. Configuração, demonstração sem acessar
portais e demais comandos estão no [guia de uso](docs/USO.md).

## Reproduzir os números do artigo

Sem banco e sem rede, a partir de `dados/`:

```bash
python analises/regressao.py   # confere todos os valores do artigo
python analises/tabelas.py     # gera as tabelas e a Figura 2
```

Para rodar os testes: `pytest` (o teste de integração exige o Chromium instalado).

## Documentação

- [Guia de uso](docs/USO.md): instalação, configuração, comandos, testes e política de acesso
- [Reprodução](docs/REPRODUCAO.md) e [análises do artigo](analises/README.md)
- [Arquitetura](docs/ARCHITECTURE.md), [modelo de dados](docs/DATA_MODEL.md) e [decisões](docs/DECISIONS.md)
- [Verificação das URLs](docs/VERIFICACAO_URLS.md)

## Uso de inteligência artificial

O código, os testes e a documentação foram desenvolvidos com o apoio do Claude
Code (Anthropic), sob supervisão do autor, como registrado na Declaração de uso
de inteligência artificial do TCC.

## Como citar

> LIMA, Wadson Tardelle Dias de. **a11y-piaui**: ferramenta de auditoria
> automatizada de acessibilidade dos portais municipais do Piauí. Versão 0.1.0.
> Teresina, 2026. Disponível em: https://github.com/wadson2005/a11y-piaui.

Os metadados estão em [`CITATION.cff`](CITATION.cff).

## Licença

Código sob a licença [MIT](LICENSE); dados de `dados/` sob a [CC BY 4.0](dados/LICENSE);
axe-core (`vendor/`) da Deque Systems, sob a MPL-2.0. Ver [`docs/LICENCA.md`](docs/LICENCA.md).
