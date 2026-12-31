-- Views analíticas: cada uma responde a uma pergunta de negócio do BI comercial.
-- Definições (iguais às medidas DAX do Power BI):
--   receita bruta   = soma de quantidade x preço praticado (já com descontos), pela data do pedido
--   devoluções      = valor devolvido, pela data da devolução
--   receita líquida = receita bruta - devoluções
--   CMV             = custo das vendas - custo das devoluções
--   margem bruta    = receita líquida - CMV

-- 1. Como receita, margem e volume de pedidos evoluem mês a mês, contra o ano anterior?
CREATE VIEW bi.vw_resultado_mensal AS
WITH meses AS (
    SELECT DISTINCT inicio_mes AS mes, ano, mes_num
    FROM bi.dim_calendario
),
vendas AS (
    SELECT date_trunc('month', data)::date AS mes,
           sum(receita_bruta)          AS receita_bruta,
           sum(valor_desconto)         AS descontos,
           sum(custo_total)            AS custo,
           count(DISTINCT id_pedido)   AS pedidos,
           count(DISTINCT id_cliente)  AS clientes_ativos
    FROM bi.fato_vendas
    GROUP BY 1
),
devolucoes AS (
    SELECT date_trunc('month', data_devolucao)::date AS mes,
           sum(valor_devolvido) AS devolucoes,
           sum(custo_devolvido) AS custo_devolvido
    FROM bi.fato_devolucoes
    GROUP BY 1
),
base AS (
    SELECT m.mes, m.ano, m.mes_num,
           coalesce(v.receita_bruta, 0)                                AS receita_bruta,
           coalesce(v.descontos, 0)                                    AS descontos,
           coalesce(d.devolucoes, 0)                                   AS devolucoes,
           coalesce(v.receita_bruta, 0) - coalesce(d.devolucoes, 0)    AS receita_liquida,
           coalesce(v.custo, 0) - coalesce(d.custo_devolvido, 0)       AS cmv,
           coalesce(v.pedidos, 0)                                      AS pedidos,
           coalesce(v.clientes_ativos, 0)                              AS clientes_ativos
    FROM meses m
    LEFT JOIN vendas v USING (mes)
    LEFT JOIN devolucoes d USING (mes)
)
SELECT mes, ano, mes_num, receita_bruta, descontos, devolucoes, receita_liquida, cmv,
       receita_liquida - cmv                                                 AS margem_bruta,
       round((receita_liquida - cmv) / nullif(receita_liquida, 0), 4)        AS margem_pct,
       pedidos,
       round(receita_bruta / nullif(pedidos, 0), 2)                          AS ticket_medio,
       clientes_ativos,
       lag(receita_liquida, 12) OVER (ORDER BY mes)                          AS receita_liquida_ano_anterior,
       round(receita_liquida / nullif(lag(receita_liquida, 12) OVER (ORDER BY mes), 0) - 1, 4) AS yoy_pct,
       sum(receita_liquida) OVER (PARTITION BY ano ORDER BY mes)             AS receita_liquida_ytd
FROM base;

-- 1b. Fechamento anual com variação sobre o ano anterior.
CREATE VIEW bi.vw_resultado_anual AS
WITH anual AS (
    SELECT ano,
           sum(receita_bruta)   AS receita_bruta,
           sum(descontos)       AS descontos,
           sum(devolucoes)      AS devolucoes,
           sum(receita_liquida) AS receita_liquida,
           sum(cmv)             AS cmv,
           sum(pedidos)         AS pedidos
    FROM bi.vw_resultado_mensal
    GROUP BY ano
),
clientes AS (
    SELECT extract(year FROM data)::int AS ano, count(DISTINCT id_cliente) AS clientes_ativos
    FROM bi.fato_vendas
    GROUP BY 1
)
SELECT a.ano, a.receita_bruta, a.descontos, a.devolucoes, a.receita_liquida, a.cmv,
       a.receita_liquida - a.cmv                                              AS margem_bruta,
       round((a.receita_liquida - a.cmv) / nullif(a.receita_liquida, 0), 4)   AS margem_pct,
       a.pedidos,
       round(a.receita_bruta / nullif(a.pedidos, 0), 2)                       AS ticket_medio,
       c.clientes_ativos,
       lag(a.receita_liquida) OVER (ORDER BY a.ano)                           AS receita_liquida_ano_anterior,
       round(a.receita_liquida / nullif(lag(a.receita_liquida) OVER (ORDER BY a.ano), 0) - 1, 4) AS yoy_pct
FROM anual a
JOIN clientes c USING (ano);

-- 2. Quais produtos concentram a receita? Curva ABC (Pareto) do período inteiro.
CREATE VIEW bi.vw_curva_abc AS
WITH receita AS (
    SELECT p.id_produto, p.produto, p.categoria, p.subcategoria, p.marca,
           coalesce(v.receita, 0) - coalesce(d.devolvido, 0) AS receita_liquida
    FROM bi.dim_produto p
    LEFT JOIN (SELECT id_produto, sum(receita_bruta) AS receita FROM bi.fato_vendas GROUP BY 1) v USING (id_produto)
    LEFT JOIN (SELECT id_produto, sum(valor_devolvido) AS devolvido FROM bi.fato_devolucoes GROUP BY 1) d USING (id_produto)
),
acumulado AS (
    SELECT r.*,
           row_number() OVER (ORDER BY receita_liquida DESC, id_produto)                       AS ranking,
           receita_liquida / sum(receita_liquida) OVER ()                                       AS participacao,
           sum(receita_liquida) OVER (ORDER BY receita_liquida DESC, id_produto
                                      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
               / sum(receita_liquida) OVER ()                                                   AS pct_acumulado
    FROM receita r
)
SELECT id_produto, produto, categoria, subcategoria, marca, receita_liquida, ranking,
       round(participacao, 6) AS participacao, round(pct_acumulado, 6) AS pct_acumulado,
       CASE WHEN pct_acumulado <= 0.80 THEN 'A' WHEN pct_acumulado <= 0.95 THEN 'B' ELSE 'C' END AS classe_abc
FROM acumulado;

-- 2b. Curva ABC recalculada ano a ano (um produto pode mudar de classe).
CREATE VIEW bi.vw_curva_abc_anual AS
WITH receita AS (
    SELECT id_produto, ano, sum(valor) AS receita_liquida
    FROM (
        SELECT id_produto, extract(year FROM data)::int AS ano, receita_bruta AS valor FROM bi.fato_vendas
        UNION ALL
        SELECT id_produto, extract(year FROM data_devolucao)::int, -valor_devolvido FROM bi.fato_devolucoes
    ) movimentos
    GROUP BY id_produto, ano
),
acumulado AS (
    SELECT r.*,
           sum(receita_liquida) OVER (PARTITION BY ano ORDER BY receita_liquida DESC, id_produto
                                      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
               / sum(receita_liquida) OVER (PARTITION BY ano) AS pct_acumulado
    FROM receita r
)
SELECT a.ano, a.id_produto, p.produto, p.categoria, a.receita_liquida, round(a.pct_acumulado, 6) AS pct_acumulado,
       CASE WHEN a.pct_acumulado <= 0.80 THEN 'A' WHEN a.pct_acumulado <= 0.95 THEN 'B' ELSE 'C' END AS classe_abc
FROM acumulado a
JOIN bi.dim_produto p USING (id_produto);

-- 3. Quantos clientes estão ativos, quantos são novos, recorrentes e perdidos em cada mês?
CREATE VIEW bi.vw_clientes_mensal AS
WITH meses AS (
    SELECT DISTINCT inicio_mes AS mes FROM bi.dim_calendario
),
ativos AS (
    SELECT date_trunc('month', data)::date AS mes,
           count(DISTINCT id_cliente) AS ativos,
           sum(receita_bruta)         AS receita_bruta
    FROM bi.fato_vendas
    GROUP BY 1
),
novos AS (
    SELECT date_trunc('month', data_primeira_compra)::date AS mes, count(*) AS novos
    FROM bi.dim_cliente
    GROUP BY 1
),
perdidos AS (
    SELECT date_trunc('month', data_churn)::date AS mes, count(*) AS perdidos
    FROM bi.dim_cliente
    WHERE data_churn IS NOT NULL
    GROUP BY 1
)
SELECT m.mes,
       coalesce(a.ativos, 0)                                   AS clientes_ativos,
       coalesce(n.novos, 0)                                    AS clientes_novos,
       coalesce(a.ativos, 0) - coalesce(n.novos, 0)            AS clientes_recorrentes,
       coalesce(p.perdidos, 0)                                 AS clientes_perdidos,
       sum(coalesce(n.novos, 0) - coalesce(p.perdidos, 0)) OVER (ORDER BY m.mes) AS saldo_acumulado,
       round(a.receita_bruta / nullif(a.ativos, 0), 2)         AS receita_por_cliente
FROM meses m
LEFT JOIN ativos a USING (mes)
LEFT JOIN novos n USING (mes)
LEFT JOIN perdidos p USING (mes);

-- 4. Quais vendedores bateram a meta em cada mês?
CREATE VIEW bi.vw_atingimento_metas AS
WITH realizado AS (
    SELECT id_vendedor, mes, sum(valor) AS receita_liquida
    FROM (
        SELECT id_vendedor, date_trunc('month', data)::date AS mes, receita_bruta AS valor FROM bi.fato_vendas
        UNION ALL
        SELECT id_vendedor, date_trunc('month', data_devolucao)::date, -valor_devolvido FROM bi.fato_devolucoes
    ) movimentos
    GROUP BY id_vendedor, mes
),
base AS (
    SELECT m.id_vendedor, v.vendedor, v.equipe, m.data_mes AS mes, m.valor_meta AS meta,
           coalesce(r.receita_liquida, 0) AS realizado
    FROM bi.fato_metas m
    JOIN bi.dim_vendedor v USING (id_vendedor)
    LEFT JOIN realizado r ON r.id_vendedor = m.id_vendedor AND r.mes = m.data_mes
)
SELECT id_vendedor, vendedor, equipe, mes, meta, realizado,
       realizado - meta                                    AS diferenca,
       round(realizado / nullif(meta, 0), 4)               AS atingimento_pct,
       realizado >= meta                                   AS bateu_meta,
       rank() OVER (PARTITION BY mes ORDER BY realizado / nullif(meta, 0) DESC) AS ranking_no_mes
FROM base;

-- 4b. Resumo anual por vendedor: atingimento acumulado e quantos meses bateu a meta.
CREATE VIEW bi.vw_metas_anual AS
SELECT id_vendedor, vendedor, equipe, extract(year FROM mes)::int AS ano,
       sum(meta)                                           AS meta,
       sum(realizado)                                      AS realizado,
       round(sum(realizado) / nullif(sum(meta), 0), 4)     AS atingimento_pct,
       count(*) FILTER (WHERE bateu_meta)                  AS meses_na_meta,
       count(*)                                            AS meses_com_meta
FROM bi.vw_atingimento_metas
GROUP BY id_vendedor, vendedor, equipe, extract(year FROM mes);

-- 5. Como o desempenho varia por região?
CREATE VIEW bi.vw_desempenho_regional AS
WITH vendas AS (
    SELECT m.regiao, extract(year FROM f.data)::int AS ano,
           sum(f.receita_bruta) AS receita_bruta, sum(f.custo_total) AS custo,
           count(DISTINCT f.id_cliente) AS clientes_ativos, count(DISTINCT f.id_pedido) AS pedidos
    FROM bi.fato_vendas f
    JOIN bi.dim_municipio m USING (id_municipio)
    GROUP BY 1, 2
),
devolucoes AS (
    SELECT m.regiao, extract(year FROM f.data_devolucao)::int AS ano,
           sum(f.valor_devolvido) AS devolucoes, sum(f.custo_devolvido) AS custo_devolvido
    FROM bi.fato_devolucoes f
    JOIN bi.dim_municipio m USING (id_municipio)
    GROUP BY 1, 2
),
base AS (
    SELECT v.regiao, v.ano,
           v.receita_bruta - coalesce(d.devolucoes, 0)   AS receita_liquida,
           v.custo - coalesce(d.custo_devolvido, 0)      AS cmv,
           coalesce(d.devolucoes, 0)                     AS devolucoes,
           v.receita_bruta, v.clientes_ativos, v.pedidos
    FROM vendas v
    LEFT JOIN devolucoes d USING (regiao, ano)
)
SELECT regiao, ano, receita_liquida,
       round((receita_liquida - cmv) / nullif(receita_liquida, 0), 4)                 AS margem_pct,
       clientes_ativos, pedidos,
       round(receita_bruta / nullif(pedidos, 0), 2)                                   AS ticket_medio,
       round(devolucoes / nullif(receita_bruta, 0), 4)                                AS taxa_devolucao,
       round(receita_liquida / sum(receita_liquida) OVER (PARTITION BY ano), 4)       AS participacao,
       round(receita_liquida / nullif(lag(receita_liquida) OVER (PARTITION BY regiao ORDER BY ano), 0) - 1, 4)
                                                                                      AS yoy_pct
FROM base;

-- 6a. Como as devoluções se comportam mês a mês?
CREATE VIEW bi.vw_devolucoes_mensal AS
SELECT r.mes, r.receita_bruta, r.devolucoes,
       coalesce(d.itens_devolvidos, 0)                         AS itens_devolvidos,
       round(r.devolucoes / nullif(r.receita_bruta, 0), 4)     AS taxa_devolucao
FROM bi.vw_resultado_mensal r
LEFT JOIN (
    SELECT date_trunc('month', data_devolucao)::date AS mes, count(*) AS itens_devolvidos
    FROM bi.fato_devolucoes
    GROUP BY 1
) d USING (mes);

-- 6b. Por que os clientes devolvem?
CREATE VIEW bi.vw_devolucoes_motivo AS
SELECT d.motivo, p.categoria,
       count(*)                                                                  AS devolucoes,
       sum(d.valor_devolvido)                                                    AS valor_devolvido,
       round(sum(d.valor_devolvido) / sum(sum(d.valor_devolvido)) OVER (), 4)     AS participacao
FROM bi.fato_devolucoes d
JOIN bi.dim_produto p USING (id_produto)
GROUP BY d.motivo, p.categoria;

-- 6c. Como estão os atrasos de pagamento? (por mês de emissão do título)
CREATE VIEW bi.vw_recebimentos_mensal AS
SELECT date_trunc('month', data_emissao)::date                                    AS mes,
       count(*)                                                                    AS titulos,
       sum(valor)                                                                  AS valor_faturado,
       count(*) FILTER (WHERE data_pagamento IS NOT NULL)                          AS titulos_pagos,
       round(avg(dias_atraso) FILTER (WHERE data_pagamento IS NOT NULL), 2)        AS atraso_medio_dias,
       round(count(*) FILTER (WHERE situacao = 'Pago com atraso')::numeric
             / nullif(count(*) FILTER (WHERE data_pagamento IS NOT NULL), 0), 4)   AS pct_pagos_com_atraso,
       coalesce(sum(valor) FILTER (WHERE situacao = 'Vencido'), 0)                 AS valor_vencido_em_aberto
FROM bi.fato_recebimentos
GROUP BY 1;
