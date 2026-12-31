# Arquitetura

## Visão geral

O projeto tem três camadas de dados e dois consumidores da mesma camada gold: o Power BI (produto principal) e
o PostgreSQL (SQL analítico e conferência das medidas). Tudo é reproduzível a partir do código: a mesma
configuração gera os mesmos CSV, o mesmo TMDL e o mesmo PBIR, byte a byte.

```mermaid
flowchart TB
    subgraph Python[bi_pipeline]
        CFG[config.py<br>período, semente, pastas]
        REF[reference.py<br>municípios IBGE, equipe, catálogo,<br>sazonalidade, reajustes, perfis]
        GEN[generate.py<br>simulação diária 2023-2026]
        TRF[transform.py<br>raw para estrela]
        LOAD[load_postgres.py<br>DDL, COPY, views]
    end
    CFG --> GEN
    REF --> GEN
    GEN --> RAW[(data/raw<br>11 CSV)]
    RAW --> TRF --> GOLD[(data/gold<br>9 CSV)]
    GOLD --> LOAD --> PG[(PostgreSQL<br>schema bi + 11 views)]
    subgraph PBI[powerbi]
        SPEC[model_spec.py<br>tabelas, relacionamentos, medidas] --> BM[build_model.py] --> TMDL[BI Comercial.SemanticModel<br>TMDL]
        SPEC --> BR[build_report.py] --> PBIR[BI Comercial.Report<br>PBIR + tema]
    end
    GOLD -->|Power Query<br>parâmetro PastaDados| TMDL
    TMDL --> DESK[Power BI Desktop<br>atualizar, .pbix, PDF, telas]
    PBIR --> DESK
    DESK -->|ADOMD.NET| VAL[validate_dax.py]
    PG --> VAL
    DESK --> SITE[GitHub Pages<br>telas + PDF]
```

## Pipeline

### Geração (camada raw)

`generate.py` usa um único `numpy.random.Generator` com semente fixa (`Config.seed`), sempre consumido na mesma
ordem. Passos:

1. **Catálogo:** 28 produtos base × 3 ou 4 marcas = 104 SKUs. A popularidade de cada SKU tem um fator
   log-normal, o que produz a cauda longa da curva ABC. Preço e custo partem de 2023 e recebem o reajuste anual da
   categoria em 1º de janeiro.
2. **Promoções:** a cada mês, 5 SKUs (10 em novembro, 7 em dezembro) ganham 8% a 15% de desconto e 80% a mais de
   chance de entrar nos pedidos.
3. **Clientes:** 400 clientes iniciais e entradas mensais (Poisson, com média crescente); a Região Serrana só
   recebe clientes a partir de abril/2025. Cada cliente tem segmento, porte, município, vendedor, prazo e perfil
   de pagador. O churn é sorteado mês a mês com risco por segmento, porte, perfil e tempo de casa.
4. **Pedidos:** para cada dia útil (sábado vale meio dia, domingo e feriado não têm entrega), cada cliente ativo
   tem uma probabilidade de pedir proporcional à frequência do segmento e do porte, à sazonalidade do mês e a um
   crescimento leve da compra por cliente. O primeiro pedido acontece no dia do cadastro.
5. **Itens:** a quantidade de linhas depende do segmento; os produtos são sorteados sem reposição com peso =
   popularidade × afinidade do segmento com a categoria × sazonalidade da categoria × efeito promoção.
6. **Devoluções, títulos e metas:** devoluções por taxa do produto (vidro e laticínios devolvem mais), títulos com
   vencimento pelo prazo do cliente e atraso pelo perfil de pagador, metas pelo realizado do mesmo mês do ano
   anterior + meta de crescimento.

O ano de 2023 é simulado mas não exportado: serve para 2024 já começar com carteira, histórico de compras (a data
da última compra de quem saiu no fim de 2023) e metas baseadas no ano anterior.

### Transformação (camada gold)

`transform.py` lê a raw do disco (o mesmo caminho que um ERP real seguiria) e monta o modelo estrela:

- junta cabeçalho e itens do pedido em `fato_vendas` (grão: item), calculando valor de tabela, receita bruta,
  desconto e custo;
- leva cliente, produto, vendedor e município para `fato_devolucoes` a partir do item vendido;
- calcula a situação de cada título na data de corte (`Pago em dia`, `Pago com atraso`, `A vencer`, `Vencido`) e
  os dias de atraso;
- calcula a curva ABC do período inteiro em `dim_produto` e, em `dim_cliente`, a última compra, os dias sem
  comprar, a data do churn e o status;
- gera `dim_calendario` com feriados e colunas de ordenação.

## Modelo estrela

```mermaid
erDiagram
    DIM_CALENDARIO ||--o{ FATO_VENDAS : data
    DIM_CALENDARIO ||--o{ FATO_DEVOLUCOES : data_devolucao
    DIM_CALENDARIO ||--o{ FATO_METAS : data_mes
    DIM_CALENDARIO ||--o{ FATO_RECEBIMENTOS : data_emissao
    DIM_PRODUTO ||--o{ FATO_VENDAS : id_produto
    DIM_PRODUTO ||--o{ FATO_DEVOLUCOES : id_produto
    DIM_CLIENTE ||--o{ FATO_VENDAS : id_cliente
    DIM_CLIENTE ||--o{ FATO_DEVOLUCOES : id_cliente
    DIM_CLIENTE ||--o{ FATO_RECEBIMENTOS : id_cliente
    DIM_VENDEDOR ||--o{ FATO_VENDAS : id_vendedor
    DIM_VENDEDOR ||--o{ FATO_DEVOLUCOES : id_vendedor
    DIM_VENDEDOR ||--o{ FATO_METAS : id_vendedor
    DIM_VENDEDOR ||--o{ FATO_RECEBIMENTOS : id_vendedor
    DIM_MUNICIPIO ||--o{ FATO_VENDAS : id_municipio
    DIM_MUNICIPIO ||--o{ FATO_DEVOLUCOES : id_municipio
    DIM_MUNICIPIO ||--o{ FATO_RECEBIMENTOS : id_municipio
    FATO_VENDAS ||--o| FATO_DEVOLUCOES : id_item
    FATO_VENDAS {
        bigint id_item PK
        int id_pedido
        date data FK
        int quantidade
        numeric receita_bruta
        numeric custo_total
        numeric valor_desconto
        text em_promocao
    }
    FATO_DEVOLUCOES {
        int id_devolucao PK
        bigint id_item FK
        date data_devolucao FK
        numeric valor_devolvido
        numeric custo_devolvido
        text motivo
    }
    FATO_METAS {
        smallint id_vendedor PK
        date data_mes PK
        numeric valor_meta
    }
    FATO_RECEBIMENTOS {
        int id_titulo PK
        int id_pedido UK
        date data_emissao FK
        date data_vencimento
        date data_pagamento
        int dias_atraso
        text situacao
    }
    DIM_CLIENTE {
        int id_cliente PK
        text segmento
        text porte
        int id_municipio
        int id_vendedor
        date data_primeira_compra
        date data_churn
        text status_cliente
    }
    DIM_PRODUTO {
        int id_produto PK
        text produto UK
        text categoria
        text subcategoria
        text classe_abc
    }
```

Decisões:

- **Município também nos fatos.** `fato_vendas`, `fato_devolucoes` e `fato_recebimentos` trazem o município do
  cliente. Assim a dimensão `Município` filtra os fatos direto e o modelo continua estrela (sem o caminho
  Vendas → Cliente → Município, que seria ambíguo no Power BI).
- **Devolução na data da devolução.** A receita líquida de um mês é o que foi vendido nele menos o que foi
  devolvido nele, como na contabilidade. Uma devolução de janeiro de um pedido de dezembro reduz janeiro.
- **Meta no 1º dia do mês.** `fato_metas` se relaciona com o calendário pelo primeiro dia do mês; as medidas de
  meta funcionam em mês, trimestre e ano.
- **Novos e perdidos pela dimensão Cliente.** Como `Cliente` não tem relacionamento com `Município` e `Vendedor`,
  as medidas `Clientes Novos`, `Clientes Perdidos` e `Clientes em Risco` aplicam esses filtros com `TREATAS`.
- **Curva ABC em dois sabores.** `dim_produto[classe_abc]` é a classe do período inteiro (calculada no pipeline,
  serve para filtrar). A medida `Classe ABC` recalcula a classe na seleção atual (ano, categoria, marca) com
  `ALLSELECTED ( Produto )`, para não ser afetada por outras colunas de produto na mesma linha de uma tabela.

## Definições de negócio

| Termo | Definição |
|---|---|
| Receita bruta | Quantidade × preço praticado (tabela menos desconto promocional e negociado), na data do pedido |
| Devoluções | Quantidade devolvida × preço praticado, na data da devolução |
| Receita líquida | Receita bruta − devoluções |
| CMV | Custo das vendas − custo das devoluções |
| Margem bruta / % | Receita líquida − CMV; dividido pela receita líquida |
| Ticket médio | Receita bruta ÷ pedidos |
| Cliente ativo | Comprou ao menos uma vez no período |
| Cliente novo | Primeira compra dentro do período |
| Cliente recorrente | Ativo no período e com primeira compra antes dele |
| Cliente perdido (churn) | Completou 90 dias sem comprar dentro do período |
| Cliente em risco | Na data de corte, entre 61 e 90 dias sem comprar |
| % atingimento | Receita líquida ÷ meta do vendedor |
| Meta mensal batida | Vendedor × mês com receita líquida ≥ meta |
| Atraso médio | Média de dias de atraso dos títulos pagos (pagos em dia contam zero) |
| Valor vencido em aberto | Títulos vencidos e não pagos na data de corte (31/12/2026) |

## Projeto Power BI (PBIP)

```
powerbi/
  BI Comercial.pbip
  BI Comercial.SemanticModel/
    definition.pbism                  formato TMDL (versão 4.2)
    definition/
      database.tmdl  model.tmdl       nível de compatibilidade 1600, cultura pt-BR
      expressions.tmdl                parâmetro PastaDados (texto, obrigatório)
      relationships.tmdl              16 relacionamentos
      tables/*.tmdl                   9 tabelas importadas de CSV + tabela Medidas
  BI Comercial.Report/
    definition.pbir                   byPath -> ../BI Comercial.SemanticModel
    definition/
      report.json  version.json       tema base + tema próprio, filtro por clique (não destaque)
      pages/<pagina>/page.json        1280 × 720, ajustar à página
      pages/<pagina>/visuals/<visual>/visual.json
    StaticResources/RegisteredResources/TemaSolFluminense.json
```

- **Por que gerar por script.** O PBIR é JSON estrito (`additionalProperties: false`) e verboso: um visual de
  barras tem mais de 100 linhas. Descrever as páginas em Python (`build_report.py`) deixa o layout legível,
  confere cada campo contra `model_spec.py` antes de escrever e evita nomes errados que só apareceriam no
  Desktop. O TMDL segue a mesma ideia (`build_model.py`), com expressões DAX indentadas pelo gerador.
- **Ids estáveis.** `lineageTag`, ids de relacionamento e `logicalId` são UUID v5 dos nomes: gerar de novo não
  muda nada, e o diff no Git mostra só o que mudou de fato.
- **Schemas fixos.** visualContainer 2.7.0, page 2.1.0, report 3.2.0, pagesMetadata 1.0.0, definitionProperties
  2.0.0. Os schemas oficiais ficam em `powerbi/schemas` (baixados por `scripts/fetch_schemas.py`) e os testes
  validam offline.
- **Sem BOM.** Os arquivos são escritos em UTF-8 sem BOM; o Desktop recusa PBIR e TMDL com BOM.

## Verificações

| O quê | Como | Onde roda |
|---|---|---|
| Reprodutibilidade dos dados | gerar de novo e comparar SHA-256 com o gold versionado | CI |
| Qualidade de dados | chaves, FKs, valores, nulos, calendário, reconciliação raw ↔ gold | CI |
| SQL | carga + restrições + views comparadas com pandas | CI (PostgreSQL 16) |
| PBIR | JSON Schema oficial de cada arquivo | CI |
| TMDL | estrutura, relacionamentos, colunas de origem, referências DAX | CI |
| TMDL no motor real | `scripts/validate_tmdl.ps1` (TmdlSerializer do Power BI Desktop) | local (Windows) |
| Medidas DAX × SQL | `scripts/validate_dax.py` (ADOMD.NET contra o Desktop aberto) | local (Windows) |
| Renderização | abrir no Desktop, atualizar, exportar PDF, capturar telas | local (Windows) |

## Segurança

- Nenhuma credencial no código: a conexão com o PostgreSQL vem de `DATABASE_URL` (`.env`, ignorado pelo Git) ou
  do argumento `--dsn`.
- SQL de carga com identificadores montados por `psycopg.sql` (sem concatenação de texto) e `COPY` em vez de
  `INSERT` montado.
- O schema do banco recusa dados inválidos (`CHECK`, `NOT NULL`, chaves estrangeiras, `UNIQUE`), e os testes
  provam isso inserindo linhas inválidas.
- Os dados são fictícios e não têm dados pessoais (nem CNPJ, nem telefone, nem e-mail).
