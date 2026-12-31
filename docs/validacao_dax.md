# Validação das medidas DAX contra o SQL

Gerado por `scripts/validate_dax.py` em 31/12/2026 03:15: as medidas foram consultadas no
modelo aberto no Power BI Desktop (instância local do Analysis Services, via ADOMD.NET) e comparadas
com as views do PostgreSQL carregadas a partir dos mesmos CSV gold. Dados de demonstração.

**25 de 25 comparações iguais dentro da tolerância** (valores em R$: 0.01; percentuais das views, arredondados em 4 casas: 6e-05).

| Comparação | Itens | Maior diferença | Resultado |
|---|---:|---:|---|
| Receita Líquida por ano | 3 | 0 | OK |
| Margem % por ano | 3 | 4.96569e-05 | OK |
| Receita Líquida YoY % por ano | 3 | 1.73293e-05 | OK |
| Pedidos por ano | 3 | 0 | OK |
| Ticket Médio por ano | 3 | 0.0031 | OK |
| Clientes Ativos por ano | 3 | 0 | OK |
| Meta por ano | 3 | 0 | OK |
| % Atingimento por ano | 3 | 0 | OK |
| Taxa de Devolução por ano | 3 | 0 | OK |
| Atraso Médio (dias) por ano | 3 | 0 | OK |
| Receita Líquida por mês (36 meses) | 36 | 0 | OK |
| Margem % por mês | 36 | 4.99345e-05 | OK |
| YoY % por mês | 36 | 4.9561e-05 | OK |
| Clientes Ativos por mês | 36 | 0 | OK |
| Clientes Novos por mês | 36 | 0 | OK |
| Clientes Perdidos por mês | 36 | 0 | OK |
| Meta por vendedor e ano | 29 | 0 | OK |
| Realizado por vendedor e ano | 29 | 0 | OK |
| % Atingimento por vendedor e ano | 29 | 0 | OK |
| Metas mensais batidas por vendedor e ano | 29 | 0 | OK |
| Receita Líquida por região e ano | 11 | 0 | OK |
| YoY % por região e ano | 11 | 4.59025e-05 | OK |
| % acumulado ABC por produto, em tabela com a categoria (104) | 104 | 4.85017e-07 | OK |
| Classe ABC por produto (104) | 104 | 0 | OK |
| Produtos classe A / % da receita na classe A | 2 | 3.31126e-06 | OK |

## Fechamento anual

| Ano | Receita líquida (DAX) | Receita líquida (SQL) | Margem % (DAX / SQL) | YoY % (DAX / SQL) | % Atingimento (DAX / SQL) |
|---|---:|---:|---|---|---|
| 2024 | 5,460,199.53 | 5,460,199.53 | 19.8294% / 19.83% | — / — | 105.6949% / 105.6949% |
| 2025 | 5,985,526.88 | 5,985,526.88 | 19.6850% / 19.69% | 9.6210% / 9.62% | 94.8127% / 94.8127% |
| 2026 | 6,948,494.43 | 6,948,494.43 | 20.3639% / 20.36% | 16.0883% / 16.09% | 101.4157% / 101.4157% |
