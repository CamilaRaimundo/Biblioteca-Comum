# Biblioteca comum do portfólio

Código que mais de um projeto do
[Portfólio de Ciência de Dados](https://github.com/CamilaRaimundo/Portfolio-Ciencia-de-Dados)
usa. Só entra aqui o que já apareceu repetido em dois projetos. Regra de
negócio fica no projeto dela, para o domínio de cada um continuar visível.

## Módulos

| Módulo | O que resolve |
| --- | --- |
| `semente` | mesma base gerada duas vezes: todo número de README pode ser reproduzido |
| `ficticio` | dado pessoal claramente falso (o Faker gera CPF válido, que pode ser de alguém) |
| `calendario` | tabela de datas contínua, com dia útil e feriado, para modelo estrela e DAX |
| `qualidade` | checagens que dizem o que foi descartado e por quê, em vez de filtrar calado |
| `indicadores` | divisão segura e variação: todo KPI é uma razão, e todo denominador pode ser zero |
| `conexoes` | PostgreSQL, SQL Server e DuckDB, com credencial só do ambiente |
| `banco_central` | cliente do SGS do Banco Central (inadimplência e IPCA reais) |
| `arquivos` | Parquet determinístico: o mesmo dado gera o mesmo arquivo |
| `registro` | log JSON com id de execução, para saber de que etapa veio cada linha |
| `execucao` | métricas Prometheus de cada execução de pipeline ou modelo |
| `resultados` | grava o `resultados.json` que o site lê, recusando NaN |

## Quem usa

Os onze projetos do portfólio, do
[MIS de Recuperação de Crédito](https://github.com/CamilaRaimundo/MIS-Recuperacao-de-Credito) ao
[Robô de Conciliação](https://github.com/CamilaRaimundo/Robo-de-Conciliacao). Cada um
instala esta biblioteca direto do GitHub, presa a uma versão:

```toml
[tool.uv.sources]
shared = { git = "https://github.com/CamilaRaimundo/Biblioteca-Comum", tag = "v1.0.0" }
```

## Como rodar

```bash
uv sync --all-groups
uv run pytest -m "not integration and not live"   # testes rápidos
uv run ruff check . && uv run mypy src            # estilo e tipos
```

Os testes `integration` precisam de PostgreSQL em contêiner, e os `live`
chamam a API do Banco Central.

## Testes

327 testes rápidos, 97,65% de cobertura de linha e de ramo. O CI roda lint,
`mypy --strict`, testes, gitleaks no histórico, `pip-audit`, Semgrep e Bandit
em todo push para `main` e `develop`.

## Licença

[MIT](LICENSE). Camila Pereira Raimundo,
[LinkedIn](https://www.linkedin.com/in/camila-pereira-raimundo).
