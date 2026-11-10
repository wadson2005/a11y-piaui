# Licença: situação e proposta de regularização

**Situação (10/11/2026): pendente.** O `pyproject.toml` declara `MIT`, mas o
repositório não tem arquivo `LICENSE`. Nada foi decidido nem publicado; o
repositório é privado.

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

## Outros conteúdos a decidir

- **`dados/`**: o conjunto derivado é um dado de pesquisa, não código. Pode ficar
  sob a mesma licença do código ou ter licença própria para dados (por exemplo,
  CC BY 4.0). Decisão do autor.
- **Mapa WCAG** (`src/a11y_piaui/data/wcag_2_1.csv`): traz números e títulos dos
  critérios de sucesso do WCAG 2.1 (W3C). A data registrada (`2026-01-15`)
  marca o início das atividades do TCC, não necessariamente o dia da consulta
  ao W3C; ver `docs/DATA_MODEL.md`.

## Para finalizar (somente após confirmação do autor)

1. Criar `LICENSE` na raiz com o texto abaixo.
2. Em `pyproject.toml`, trocar `license = { text = "MIT" }` por
   `license = "MIT"` e `license-files = ["LICENSE"]` (se a versão do hatchling
   aceitar), ou manter como está.
3. Trocar a seção "Licença" do README por: "Código sob a licença MIT (ver
   `LICENSE`). O axe-core em `vendor/` é da Deque Systems, sob a MPL-2.0."
4. Decidir a licença de `dados/` e registrá-la em `dados/LEIAME.md`.

### Texto proposto para `LICENSE`

```
MIT License

Copyright (c) 2026 Wadson Tardelle Dias de Lima

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
