-- Modelo estrela do BI comercial (dados de demonstração).
-- Recria o schema "bi" do zero: rode antes de cada carga completa.

DROP SCHEMA IF EXISTS bi CASCADE;
CREATE SCHEMA bi;

-- ---------------------------------------------------------------- dimensões

CREATE TABLE bi.dim_calendario (
    data            date        PRIMARY KEY,
    ano             smallint    NOT NULL,
    trimestre       char(2)     NOT NULL CHECK (trimestre IN ('T1', 'T2', 'T3', 'T4')),
    mes_num         smallint    NOT NULL CHECK (mes_num BETWEEN 1 AND 12),
    mes_nome        text        NOT NULL,
    mes_abrev       char(3)     NOT NULL,
    ano_mes         char(7)     NOT NULL,
    mes_ano         char(6)     NOT NULL,
    ano_mes_num     integer     NOT NULL,
    inicio_mes      date        NOT NULL,
    dia             smallint    NOT NULL CHECK (dia BETWEEN 1 AND 31),
    dia_semana_num  smallint    NOT NULL CHECK (dia_semana_num BETWEEN 1 AND 7),
    dia_semana      text        NOT NULL,
    feriado         text,
    dia_util        text        NOT NULL CHECK (dia_util IN ('Sim', 'Não'))
);

CREATE TABLE bi.dim_municipio (
    id_municipio    integer     PRIMARY KEY CHECK (id_municipio BETWEEN 3300000 AND 3399999), -- código IBGE (RJ)
    municipio       text        NOT NULL UNIQUE,
    uf              char(2)     NOT NULL CHECK (uf = 'RJ'),
    regiao          text        NOT NULL
);

CREATE TABLE bi.dim_vendedor (
    id_vendedor     smallint    PRIMARY KEY,
    vendedor        text        NOT NULL,
    equipe          text        NOT NULL,
    data_admissao   date        NOT NULL
);

CREATE TABLE bi.dim_produto (
    id_produto              integer         PRIMARY KEY,
    sku                     text            NOT NULL UNIQUE,
    produto                 text            NOT NULL UNIQUE,
    marca                   text            NOT NULL,
    categoria               text            NOT NULL CHECK (categoria IN ('Alimentos', 'Bebidas', 'Limpeza')),
    subcategoria            text            NOT NULL,
    embalagem               text            NOT NULL,
    preco_tabela_atual      numeric(12, 2)  NOT NULL CHECK (preco_tabela_atual > 0),
    custo_unitario_atual    numeric(12, 2)  NOT NULL CHECK (custo_unitario_atual > 0),
    receita_liquida_total   numeric(14, 2)  NOT NULL,
    pct_acumulado           numeric(9, 6)   NOT NULL CHECK (pct_acumulado BETWEEN 0 AND 1.000001),
    ranking_receita         integer         NOT NULL UNIQUE,
    classe_abc              char(1)         NOT NULL CHECK (classe_abc IN ('A', 'B', 'C'))
);

CREATE TABLE bi.dim_cliente (
    id_cliente              integer     PRIMARY KEY,
    cliente                 text        NOT NULL,
    segmento                text        NOT NULL,
    porte                   text        NOT NULL CHECK (porte IN ('Pequeno', 'Médio', 'Grande')),
    id_municipio            integer     NOT NULL REFERENCES bi.dim_municipio,
    id_vendedor             smallint    NOT NULL REFERENCES bi.dim_vendedor,
    prazo_pagamento_dias    smallint    NOT NULL CHECK (prazo_pagamento_dias >= 0),
    data_cadastro           date        NOT NULL,
    data_primeira_compra    date        NOT NULL,
    data_ultima_compra      date        NOT NULL,
    dias_sem_comprar        integer     NOT NULL CHECK (dias_sem_comprar >= 0),
    data_churn              date,       -- última compra + 90 dias, quando já ocorreu
    status_cliente          text        NOT NULL CHECK (status_cliente IN ('Ativo', 'Em risco', 'Perdido')),
    safra                   text        NOT NULL,
    CHECK (data_ultima_compra >= data_primeira_compra)
);

-- ---------------------------------------------------------------- fatos

CREATE TABLE bi.fato_vendas (
    id_item         bigint          PRIMARY KEY,
    id_pedido       integer         NOT NULL,
    data            date            NOT NULL REFERENCES bi.dim_calendario,
    id_cliente      integer         NOT NULL REFERENCES bi.dim_cliente,
    id_produto      integer         NOT NULL REFERENCES bi.dim_produto,
    id_vendedor     smallint        NOT NULL REFERENCES bi.dim_vendedor,
    id_municipio    integer         NOT NULL REFERENCES bi.dim_municipio,
    quantidade      integer         NOT NULL CHECK (quantidade > 0),
    preco_tabela    numeric(12, 2)  NOT NULL CHECK (preco_tabela > 0),
    desconto_pct    numeric(6, 4)   NOT NULL CHECK (desconto_pct BETWEEN 0 AND 0.5),
    preco_unitario  numeric(12, 2)  NOT NULL CHECK (preco_unitario > 0),
    valor_tabela    numeric(14, 2)  NOT NULL,
    receita_bruta   numeric(14, 2)  NOT NULL CHECK (receita_bruta > 0),
    custo_unitario  numeric(12, 2)  NOT NULL CHECK (custo_unitario > 0),
    custo_total     numeric(14, 2)  NOT NULL,
    em_promocao     text            NOT NULL CHECK (em_promocao IN ('Sim', 'Não')),
    valor_desconto  numeric(14, 2)  NOT NULL CHECK (valor_desconto >= 0)
);
CREATE INDEX ix_vendas_data ON bi.fato_vendas (data);
CREATE INDEX ix_vendas_produto ON bi.fato_vendas (id_produto);
CREATE INDEX ix_vendas_cliente ON bi.fato_vendas (id_cliente);
CREATE INDEX ix_vendas_pedido ON bi.fato_vendas (id_pedido);

CREATE TABLE bi.fato_devolucoes (
    id_devolucao    integer         PRIMARY KEY,
    id_item         bigint          NOT NULL UNIQUE REFERENCES bi.fato_vendas,
    id_pedido       integer         NOT NULL,
    data_devolucao  date            NOT NULL REFERENCES bi.dim_calendario,
    data_venda      date            NOT NULL,
    id_cliente      integer         NOT NULL REFERENCES bi.dim_cliente,
    id_produto      integer         NOT NULL REFERENCES bi.dim_produto,
    id_vendedor     smallint        NOT NULL REFERENCES bi.dim_vendedor,
    id_municipio    integer         NOT NULL REFERENCES bi.dim_municipio,
    quantidade      integer         NOT NULL CHECK (quantidade > 0),
    valor_devolvido numeric(14, 2)  NOT NULL CHECK (valor_devolvido > 0),
    custo_devolvido numeric(14, 2)  NOT NULL CHECK (custo_devolvido > 0),
    motivo          text            NOT NULL,
    CHECK (data_devolucao >= data_venda)
);
CREATE INDEX ix_devolucoes_data ON bi.fato_devolucoes (data_devolucao);

CREATE TABLE bi.fato_metas (
    id_vendedor     smallint        NOT NULL REFERENCES bi.dim_vendedor,
    data_mes        date            NOT NULL REFERENCES bi.dim_calendario,
    valor_meta      numeric(14, 2)  NOT NULL CHECK (valor_meta >= 0),
    PRIMARY KEY (id_vendedor, data_mes),
    CHECK (extract(day FROM data_mes) = 1)
);

CREATE TABLE bi.fato_recebimentos (
    id_titulo       integer         PRIMARY KEY,
    id_pedido       integer         NOT NULL UNIQUE,
    id_cliente      integer         NOT NULL REFERENCES bi.dim_cliente,
    id_vendedor     smallint        NOT NULL REFERENCES bi.dim_vendedor,
    id_municipio    integer         NOT NULL REFERENCES bi.dim_municipio,
    data_emissao    date            NOT NULL REFERENCES bi.dim_calendario,
    data_vencimento date            NOT NULL,
    data_pagamento  date,
    prazo_dias      smallint        NOT NULL CHECK (prazo_dias >= 0),
    valor           numeric(14, 2)  NOT NULL CHECK (valor > 0),
    dias_atraso     integer         NOT NULL CHECK (dias_atraso >= 0),
    situacao        text            NOT NULL CHECK (situacao IN ('Pago em dia', 'Pago com atraso', 'A vencer', 'Vencido')),
    CHECK (data_vencimento >= data_emissao)
);
CREATE INDEX ix_recebimentos_emissao ON bi.fato_recebimentos (data_emissao);
