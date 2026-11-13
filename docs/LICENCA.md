# Licenças

- **Código** (tudo, exceto `dados/` e `vendor/`): MIT, em [`LICENSE`](../LICENSE).
- **Conjunto de dados** (`dados/`): CC BY 4.0, em [`dados/LICENSE`](../dados/LICENSE).
- **axe-core** (`vendor/axe-core/`): MPL-2.0, da Deque Systems (ver abaixo).

Decisão do autor registrada em 13/11/2026.

## Componentes de terceiros

Só o axe-core é **redistribuído** neste repositório. As demais dependências são
baixadas pelo `pip` na instalação e não estão no repositório. Todas as licenças
abaixo permitem o uso e são compatíveis com a distribuição deste código sob MIT.

| Componente | Versão de referência | Licença | Observação |
|---|---|---|---|
| axe-core (Deque Systems) | 4.10.2 | MPL-2.0 | Em `vendor/axe-core/axe.min.js`, sem alteração e com o aviso de copyright e licença no cabeçalho. A MPL-2.0 exige manter o arquivo sob MPL-2.0 e o aviso; não impõe licença ao restante do projeto. |
| Playwright | 1.62.0 (coleta) | Apache-2.0 | O Chromium é baixado pelo usuário (`playwright install`), não é distribuído aqui. |
| Chromium | 151 (coleta) | BSD-3-Clause e outras | Baixado pelo Playwright. |
| SQLAlchemy, Alembic | 2.x, 1.x | MIT | |
| Typer, Rich | | MIT | |
| httpx | | BSD-3-Clause | |
| Beautiful Soup 4 | | MIT | |
| lxml | | BSD-3-Clause | |
| pydantic, pydantic-settings | | MIT | |
| python-dotenv | | BSD-3-Clause | dependência de pydantic-settings |
| matplotlib | | Licença matplotlib (estilo PSF) | |
| numpy, scipy (análises) | | BSD-3-Clause | |
| pytest, pytest-cov, ruff (desenvolvimento) | | MIT | |
| pytest-asyncio (desenvolvimento) | | Apache-2.0 | |

Licenças conferidas nos metadados dos pacotes instalados em 10/11/2026.

## Observação sobre o mapa WCAG

`src/a11y_piaui/data/wcag_2_1.csv` traz números e títulos dos critérios de
sucesso do WCAG 2.1 (W3C), usados apenas como referência para classificar as
regras do axe-core. A data registrada (`2026-01-15`) marca o início das
atividades do TCC, não necessariamente o dia da consulta ao W3C; ver
`docs/DATA_MODEL.md`.
