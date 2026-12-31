# BI Intelligence: BI comercial de uma distribuidora (Power BI + SQL + Python)

[![CI](https://github.com/FelipeBarboza1990/bi-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/FelipeBarboza1990/bi-intelligence/actions/workflows/ci.yml)
[![Pages](https://github.com/FelipeBarboza1990/bi-intelligence/actions/workflows/pages.yml/badge.svg)](https://felipebarboza1990.github.io/bi-intelligence/)
![Power BI](https://img.shields.io/badge/Power%20BI-PBIP%20%7C%20TMDL%20%7C%20PBIR-F2C811)
![Python](https://img.shields.io/badge/python-3.12-blue)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791)
![License](https://img.shields.io/badge/license-MIT-green)

Dashboard comercial em **Power BI** para uma distribuidora de alimentos, bebidas e produtos de limpeza que
atende pequenos varejistas na Capital, na Baixada Fluminense, no Leste Fluminense e na Região Serrana do
Rio de Janeiro. O projeto vai do dado bruto ao relatório: **pipeline em Python** gera e transforma os dados
num **modelo estrela**, o mesmo modelo é carregado no **PostgreSQL** com **SQL analítico** (CTEs e funções de
janela) e o **Power BI** lê a camada gold com um modelo semântico em **TMDL**, **51 medidas DAX** e um
relatório de **5 páginas** em **PBIR**, tudo em texto versionado no Git.

> **Dados de demonstração.** A empresa ("Distribuidora Sol Fluminense"), os clientes, os vendedores, as marcas
> e todos os números são fictícios, gerados por um script com semente fixa. Só os municípios e os códigos
> IBGE são reais.

**🔗 Demo sem Power BI:** <https://felipebarboza1990.github.io/bi-intelligence/> (telas, PDF e principais
achados) · [PDF do relatório](powerbi/BI%20Comercial.pdf) · [arquivo .pbix](powerbi/BI%20Comercial.pbix)

![Visão Executiva](docs/img/01-visao-executiva.png)

*English summary at the end.*

## O problema

A diretoria comercial de uma distribuidora regional fecha o mês em planilhas: o faturamento chega pelo ERP,
as metas ficam com cada supervisor e ninguém sabe ao certo quais clientes pararam de comprar. O BI responde,
num só lugar e com a mesma definição para todos:

| Pergunta | Onde responde |
|---|---|
| Como evoluem receita, margem e pedidos contra o ano anterior? | Página **Visão Executiva** · `vw_resultado_mensal`, `vw_resultado_anual` |
| Quais produtos e categorias puxam a receita (curva ABC / Pareto)? | Página **Produtos & Curva ABC** · `vw_curva_abc`, `vw_curva_abc_anual` |
| Quais clientes são novos, recorrentes ou perdidos? Qual o ticket por cliente? | Página **Clientes** · `vw_clientes_mensal` |
| Quais vendedores bateram a meta do mês? | Página **Equipe Comercial** · `vw_atingimento_metas`, `vw_metas_anual` |
| Como o desempenho varia por região? | Página **Regional** · `vw_desempenho_regional` |
| Como estão as devoluções e os atrasos de pagamento? | Página **Regional** · `vw_devolucoes_mensal`, `vw_devolucoes_motivo`, `vw_recebimentos_mensal` |

## Principais achados (dados de demonstração)

Os números abaixo saem dos dados gerados e foram conferidos no Power BI e no SQL. Como o cenário foi
desenhado por mim (sazonalidade, reajustes, churn), eles demonstram a análise, não fatos de mercado.

- **Receita líquida de R$ 6,95 mi em 2026, +16,1% sobre 2025** (2025 cresceu 9,6% sobre 2024). Dezembro é o
  pico em todos os anos e bebidas faturam de 60% a 100% mais em janeiro e fevereiro do que em junho e julho.
- **Margem bruta de 20,4% em 2026 (+0,7 p.p.)**. Em 2025 a margem de **Alimentos caiu 2,0 p.p.** (de 14,1% para
  12,1%): o custo subiu 9,5% e a tabela só 7%.
- **35 dos 104 produtos (34%) fazem 80% da receita** (classe A). O produto que mais faturou no período, o Arroz
  Tipo 1 da marca líder, teve margem de apenas 6,6% em 2026.
- **Base de clientes cresce devagar:** em 2026 entraram 137 clientes e 102 foram perdidos (90 dias sem
  comprar), saldo de +35. Mercadinhos geram a maior receita por cliente (R$ 15,9 mil no ano).
- **Metas:** a equipe atingiu 101,4% da meta anual em 2026, mas só 55% das metas mensais foram batidas e
  4 dos 10 vendedores ficaram abaixo da meta do ano. Em 2025 a equipe fechou em 94,8%.
- **Regiões:** a Baixada Fluminense responde por 45% da receita e cresceu 19% em 2026; o Leste Fluminense
  caiu 2,8%; a Região Serrana, aberta em abril/2025, já soma R$ 0,44 mi em 2026.
- **Recebimentos:** a parcela de títulos pagos com atraso subiu de 12,7% (2024) para 15,0% (2026) e o valor
  vencido em aberto dos títulos de 2026 é R$ 73 mil. Devoluções ficam em ~1,5% da receita bruta, 43% delas por
  avaria no transporte.

## Telas (capturadas no Power BI Desktop)

| Produtos & Curva ABC | Clientes |
|---|---|
| ![Produtos](docs/img/02-produtos-curva-abc.png) | ![Clientes](docs/img/03-clientes.png) |

| Equipe Comercial (meta × realizado) | Regional, Devoluções & Recebimentos |
|---|---|
| ![Equipe](docs/img/04-equipe-comercial.png) | ![Regional](docs/img/05-regional-devolucoes-recebimentos.png) |

O projeto aberto no Power BI Desktop, com as medidas organizadas em pastas:
![Power BI Desktop](docs/img/desktop-power-bi.png)

## Arquitetura

```mermaid
flowchart LR
    G[Gerador Python<br>semente fixa] --> R[(data/raw<br>CSV do "ERP")]
    R --> T[Transformação<br>pandas] --> GD[(data/gold<br>modelo estrela em CSV)]
    GD --> PQ[Power Query<br>parâmetro PastaDados]
    PQ --> SM[Modelo semântico<br>TMDL + 51 medidas DAX]
    SM --> RP[Relatório PBIR<br>5 páginas]
    RP --> PBIX[.pbix + PDF + PNG]
    GD --> PG[(PostgreSQL<br>schema bi)]
    PG --> V[Views analíticas<br>CTE + window functions]
    V -. confere .- SM
    PBIX --> GP[GitHub Pages]
```

Modelo de dados, decisões e definições em [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Stack:** Python 3.12 · pandas · NumPy · PostgreSQL 16 · psycopg 3 · Power BI Desktop (PBIP, TMDL, PBIR) ·
DAX · Power Query (M) · pytest · jsonschema · Ruff · GitHub Actions · GitHub Pages.

## O modelo no Power BI

- **Estrela:** fatos `Vendas` (grão: item do pedido), `Devoluções`, `Metas` (vendedor × mês) e `Recebimentos`
  (título); dimensões `Calendário` (marcada como tabela de datas), `Produto`, `Cliente`, `Vendedor` e
  `Município`. 16 relacionamentos 1:N com filtro em direção única.
- **Power Query:** cada tabela lê um CSV da camada gold pelo parâmetro `PastaDados` e converte tipos com a
  cultura `en-US` (ponto decimal), independente do idioma do Windows.
- **Medidas:** todas numa tabela `Medidas`, em pastas (Vendas, Margem, Devoluções, Comparativos de Tempo,
  Clientes, Metas, Produtos e Curva ABC, Recebimentos e uma pasta oculta de formatação). Colunas numéricas dos fatos ficam ocultas e
  `discourageImplicitMeasures` está ligado: os visuais usam só medidas explícitas.
- **Relatório:** 5 páginas em PBIR, tema próprio, rótulos em português e nenhum visual de mapa (nada depende de
  serviço online). O ano vem pré-selecionado em 2026 nos filtros.
- **Gerado por código:** `powerbi/build_model.py` escreve o TMDL e `powerbi/build_report.py` escreve o PBIR a
  partir de `powerbi/model_spec.py`. Os ids são UUID v5 derivados dos nomes, então gerar de novo produz
  exatamente os mesmos arquivos. O teste de CI confere isso e valida cada JSON contra os
  [JSON Schemas oficiais](https://github.com/microsoft/json-schemas) do PBIR, versionados em `powerbi/schemas`.

### Medidas principais

Catálogo completo, com o DAX de todas as 51 medidas: [docs/medidas.md](docs/medidas.md).

| Medida | DAX |
|---|---|
| Receita Bruta | `SUM ( Vendas[Receita Bruta] )` |
| Devoluções | `SUM ( 'Devoluções'[Valor Devolvido] )` |
| Receita Líquida | `[Receita Bruta] - [Devoluções]` |
| CMV | `SUM ( Vendas[Custo Total] ) - SUM ( 'Devoluções'[Custo Devolvido] )` |
| Margem % | `DIVIDE ( [Receita Líquida] - [CMV], [Receita Líquida] )` |
| Pedidos | `DISTINCTCOUNT ( Vendas[id_pedido] )` |
| Ticket Médio | `DIVIDE ( [Receita Bruta], [Pedidos] )` |
| Receita Líquida Ano Anterior | `CALCULATE ( [Receita Líquida], SAMEPERIODLASTYEAR ( 'Calendário'[Data] ) )` |
| Receita Líquida YoY % | `DIVIDE ( [Receita Líquida] - [Receita Líquida Ano Anterior], [Receita Líquida Ano Anterior] )` (em branco sem ano anterior) |
| Receita Líquida YTD | `TOTALYTD ( [Receita Líquida], 'Calendário'[Data] )` |
| Clientes Ativos | `DISTINCTCOUNT ( Vendas[id_cliente] )` |
| Clientes Novos / Perdidos | `COUNTROWS ( Cliente )` com a data da primeira compra (ou do churn) dentro do período e `TREATAS` para levar os filtros de Município e Vendedor até `Cliente` |
| Meta | `SUM ( Metas[Valor da Meta] )` |
| % Atingimento | `DIVIDE ( [Receita Líquida], [Meta] )` |
| % Metas Batidas | metas mensais (vendedor × mês) com realizado ≥ meta, via `SUMMARIZE ( Metas, Vendedor[id_vendedor], 'Calendário'[Ano Mês Nº] )` |
| % Acumulado ABC / Classe ABC | receita acumulada do maior para o menor produto na seleção (`ALLSELECTED ( Produto )`); A ≤ 80%, B ≤ 95%, C o resto |
| Atraso Médio (dias) | média de `Recebimentos[Dias de Atraso]` dos títulos pagos |

### DAX conferido contra o SQL

`scripts/validate_dax.py` consulta as medidas no modelo aberto no Power BI Desktop (instância local do
Analysis Services, via ADOMD.NET) e compara com as views do PostgreSQL. Resultado da última execução:
**25 de 25 comparações iguais** (receita líquida por ano, mês, região e vendedor; margem %; YoY %; pedidos;
ticket; clientes ativos, novos e perdidos por mês; meta e % de atingimento por vendedor e ano; metas mensais
batidas; % acumulado e classe ABC dos 104 produtos; taxa de devolução; atraso médio). Diferença máxima em reais:
R$ 0,00 (o ticket difere em R$ 0,003 porque a view arredonda em centavos); nos percentuais, até 0,00005 pelo
arredondamento a 4 casas das views. Detalhes: [docs/validacao_dax.md](docs/validacao_dax.md).

## Dados

O gerador (`bi_pipeline/generate.py`) simula 2023 como ano de aquecimento (para que 2024 já tenha carteira,
histórico e metas baseadas no ano anterior) e exporta jan/2024 a dez/2026:

- **Sazonalidade:** pico de dezembro; bebidas em alta no verão e no Carnaval; feriados nacionais, estaduais (RJ)
  e municipais sem entrega.
- **Crescimento e preços:** aquisição de clientes que acelera com o tempo, reajuste anual de tabela e de custo
  por categoria (custo de alimentos sobe mais em 2025), promoções mensais com desconto e aumento de demanda.
- **Clientes:** entram e saem (churn mensal por segmento, porte e perfil de pagamento); cada um tem vendedor,
  município, prazo e um perfil de pagador que define atrasos e inadimplência (piora gradual de 2024 a 2026).
- **Produtos:** 104 SKUs (28 produtos base × marcas inventadas) com demanda em cauda longa (curva de Pareto).
- **Metas:** meta mensal de cada vendedor = receita líquida do mesmo mês do ano anterior + 10% a 12%; o vendedor
  da Região Serrana, contratado em 2025, tem meta em rampa.

Volume da camada gold: 112.806 itens de pedido (36.116 pedidos), 2.176 devoluções, 36.116 títulos, 345 metas,
773 clientes, 104 produtos, 10 vendedores, 20 municípios e 1.096 dias.

### Dicionário de dados (camada gold, `data/gold/*.csv`)

| Tabela | Grão | Colunas principais |
|---|---|---|
| `dim_calendario` | dia | `data` (PK), `ano`, `trimestre`, `mes_num`, `mes_nome`, `mes_ano` ("jan/26"), `ano_mes_num` (ordenação), `inicio_mes`, `dia_semana`, `feriado`, `dia_util` |
| `dim_municipio` | município | `id_municipio` (código IBGE, PK), `municipio`, `uf`, `regiao` (Capital, Baixada Fluminense, Leste Fluminense, Região Serrana) |
| `dim_vendedor` | vendedor | `id_vendedor` (PK), `vendedor`, `equipe`, `data_admissao` |
| `dim_produto` | SKU | `id_produto` (PK), `sku`, `produto`, `marca`, `categoria`, `subcategoria`, `embalagem`, `preco_tabela_atual`, `custo_unitario_atual`, `receita_liquida_total`, `pct_acumulado`, `ranking_receita`, `classe_abc` (período inteiro) |
| `dim_cliente` | cliente | `id_cliente` (PK), `cliente`, `segmento`, `porte`, `id_municipio`, `id_vendedor`, `prazo_pagamento_dias`, `data_primeira_compra`, `data_ultima_compra`, `dias_sem_comprar`, `data_churn` (última compra + 90 dias, se já passou), `status_cliente` (Ativo, Em risco, Perdido em 31/12/2026), `safra` |
| `fato_vendas` | item do pedido | `id_item` (PK), `id_pedido`, `data`, chaves de cliente, produto, vendedor e município, `quantidade`, `preco_tabela`, `desconto_pct`, `preco_unitario`, `valor_tabela`, `receita_bruta`, `valor_desconto`, `custo_unitario`, `custo_total`, `em_promocao` |
| `fato_devolucoes` | item devolvido | `id_devolucao` (PK), `id_item` (FK para a venda), `data_devolucao`, `data_venda`, chaves, `quantidade`, `valor_devolvido`, `custo_devolvido`, `motivo` |
| `fato_metas` | vendedor × mês | `id_vendedor`, `data_mes` (1º dia do mês), `valor_meta` |
| `fato_recebimentos` | título (1 por pedido) | `id_titulo` (PK), `id_pedido`, chaves, `data_emissao`, `data_vencimento`, `data_pagamento`, `prazo_dias`, `valor`, `dias_atraso`, `situacao` (Pago em dia, Pago com atraso, A vencer, Vencido) |

A camada raw (`data/raw`, não versionada) imita a extração de um ERP: pedidos, itens, clientes, produtos,
tabela de preços por ano, promoções, devoluções, títulos e metas.

## Como rodar

### 1. Gerar os dados (Python)

```bash
git clone https://github.com/FelipeBarboza1990/bi-intelligence.git
cd bi-intelligence
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m bi_pipeline build        # gera data/raw e data/gold (cerca de 5 s)
```

A camada gold já vem no repositório; rodar o `build` gera exatamente os mesmos arquivos.

### 2. Abrir no Power BI Desktop

Duas opções:

- **`powerbi/BI Comercial.pbix`**: abre direto, com os dados já carregados (4,2 MB).
- **`powerbi/BI Comercial.pbip`** (projeto em texto): abre sem dados. Aponte o parâmetro para a pasta
  `data\gold` do seu clone e atualize:
  1. *Página Inicial > Transformar dados > Editar parâmetros*;
  2. em `PastaDados`, informe o caminho terminando com barra invertida, por exemplo
     `C:\Users\voce\bi-intelligence\data\gold\`;
  3. *Aplicar alterações* (ou *Atualizar*).

  O valor padrão é `C:\bi-intelligence\data\gold\`: se clonar nessa pasta, basta clicar em *Atualizar agora*.
  Também dá para gravar outro padrão no projeto: `python powerbi/build_model.py --pasta-dados "C:\caminho\data\gold"`.

No `.pbix`, o parâmetro guarda o caminho da máquina onde o arquivo foi salvo; para atualizar os dados
nele, ajuste `PastaDados` da mesma forma.

### 3. PostgreSQL (opcional)

```bash
cp .env.example .env               # Windows: copy .env.example .env  (edite DATABASE_URL)
python -m bi_pipeline load-postgres   # recria o schema bi, carrega os CSV (COPY) e cria as views
psql "$DATABASE_URL" -f sql/03_perguntas.sql
```

- `sql/01_schema.sql`: tabelas com chaves primárias, estrangeiras, `CHECK` e índices.
- `sql/02_views.sql`: 11 views analíticas (CTEs, `LAG`, `SUM() OVER`, `RANK()`, `ROW_NUMBER()`, `FILTER`).
- `sql/03_perguntas.sql`: as perguntas de negócio em SQL (ano contra ano, margem por categoria, curva ABC e
  produtos que mudaram de classe, clientes novos × perdidos, clientes em risco, ranking de metas, regiões,
  devoluções e atrasos).

### 4. Testes

```bash
pytest                                                    # sem banco: os testes de SQL são pulados
TEST_DATABASE_URL=postgresql://usuario:senha@localhost:5432/bi_test pytest   # com PostgreSQL
ruff check .
```

180 testes (172 sem PostgreSQL):

- **Gerador:** mesma semente gera os mesmos dados; o gold versionado é idêntico ao gerado; pico de dezembro;
  bebidas no verão; reajuste anual; promoções aplicadas; compressão de margem de alimentos em 2025; curva de
  Pareto; clientes novos e perdidos em todos os trimestres; metas para todo vendedor em todo mês; atrasos piorando.
- **Qualidade de dados:** chaves únicas, integridade referencial (20 relações), nenhuma quantidade ou valor
  negativo, colunas obrigatórias sem nulos, calendário completo sem buracos, totais raw ↔ gold batendo, título =
  soma dos itens do pedido, curva ABC coerente com a receita, regras de status de clientes e títulos.
- **SQL:** carga completa, restrições recusando linhas inválidas, views conferidas contra pandas (anual, mensal,
  ABC, metas, clientes) e o script de perguntas rodando sem erro.
- **Power BI:** cada arquivo JSON do PBIP validado contra o schema oficial; sem BOM; TMDL com relacionamentos,
  colunas de origem e referências DAX existentes; todos os campos usados nos visuais existem no modelo; os
  scripts geram exatamente o projeto versionado.

O CI (GitHub Actions) roda o Ruff e todos os testes com um PostgreSQL 16 de serviço e confere que o pipeline
reproduz a camada gold.

## Notas honestas e limitações

- **Dados fictícios.** Padrões como sazonalidade, reajustes, churn e piora dos atrasos foram programados no
  gerador; os "achados" mostram que o BI detecta esses padrões, não dizem nada sobre o mercado real.
- **Verificação no Desktop feita localmente.** Abri o `.pbip` no Power BI Desktop 2.161 (dez/2026), atualizei
  os dados sem erros, conferi as medidas contra o SQL, salvei o `.pbix`, exportei o PDF e capturei as telas
  (automação de interface com PowerShell). O CI roda em Linux e não abre o Power BI: lá a garantia é a validação
  de schema e de referências, não a renderização.
- **Churn por 90 dias sem compra.** O cliente conta como perdido na data em que completa 90 dias desde a última
  compra; quem volta a comprar depois de um intervalo longo só é contado como perdido no último afastamento.
- **Atrasos recentes estão subestimados.** Títulos de novembro e dezembro de 2026 em boa parte ainda não venceram
  ou não foram pagos na data de corte (31/12/2026), por isso o atraso médio desses meses cai.
- **Curva ABC com 104 produtos** rola na horizontal no gráfico; a tabela ao lado traz o ranking completo.
- **Sem Power BI Service.** O relatório não foi publicado em um workspace; a demonstração pública é o GitHub
  Pages com as telas e o PDF.
- O tema base `CY24SU10` (padrão da Microsoft) foi copiado de um exemplo público de PBIR; o tema do relatório é
  próprio (`TemaSolFluminense.json`).

## Estrutura

```
bi_pipeline/        gerador (generate.py), transformação (transform.py), carga no PostgreSQL, CLI
data/gold/          modelo estrela em CSV (versionado) · data/raw/ é gerado localmente
sql/                01_schema.sql · 02_views.sql · 03_perguntas.sql
powerbi/
  BI Comercial.pbip                 projeto Power BI (abre no Desktop)
  BI Comercial.SemanticModel/       modelo em TMDL (tabelas, relacionamentos, medidas, parâmetro)
  BI Comercial.Report/              relatório em PBIR (páginas, visuais, tema)
  BI Comercial.pbix / .pdf          arquivo salvo pelo Desktop e PDF exportado
  model_spec.py, build_model.py, build_report.py   geração do TMDL e do PBIR
  schemas/                          JSON Schemas oficiais usados nos testes
scripts/            fetch_schemas.py · validate_tmdl.ps1 · dax_query.ps1 · validate_dax.py
site/               página do GitHub Pages
docs/               ARCHITECTURE.md · medidas.md · validacao_dax.md · img/
tests/              pytest
```

---

## English summary

**BI Intelligence** is an end-to-end commercial BI project for a fictitious food, beverage and cleaning-products
distributor selling to small retailers across Rio de Janeiro state (real municipality names and IBGE codes;
everything else is **demo data**). A deterministic **Python** generator (fixed seed) produces realistic ERP-like
raw data with seasonality, growth, yearly price and cost increases, promotions, returns, customer acquisition and
churn, a Pareto-shaped product mix, payment delays and monthly sales targets. **pandas** turns it into a **star
schema** (calendar, product, customer, sales rep and municipality dimensions; sales, returns, targets and
receivables facts), which is also loaded into **PostgreSQL** with constraints and 11 analytical views using CTEs
and window functions. The **Power BI** project is stored as **PBIP**: a **TMDL** semantic model (Power Query
parameter for the data folder, date table, single-direction star relationships, **51 DAX measures** in display
folders: net revenue, margin %, YoY, YTD, targets and attainment, new/lost customers, dynamic ABC class, payment
delay) and a 5-page **PBIR** report generated by Python and validated against Microsoft's official JSON schemas.
I opened it in Power BI Desktop, refreshed it, saved the `.pbix`, exported the PDF, captured every page and
cross-checked the DAX measures against SQL (**25 of 25 comparisons matched**). **180 pytest tests** cover generator
invariants, data quality (keys, referential integrity, raw↔gold reconciliation, calendar coverage), SQL views and
PBIP validity; GitHub Actions runs them with a PostgreSQL 16 service. A **GitHub Pages** site shows the screenshots,
key insights and the PDF for people without Power BI.

## Autor

**Felipe Barboza** · [LinkedIn](https://www.linkedin.com/in/felipe-barboza) · [GitHub](https://github.com/FelipeBarboza1990)

Licença [MIT](LICENSE).
