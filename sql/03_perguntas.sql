-- Perguntas de negócio respondidas em SQL (rode depois da carga: python -m bi_pipeline load-postgres).
-- psql "$DATABASE_URL" -f sql/03_perguntas.sql

-- P1. Receita, margem e pedidos por ano, com variação sobre o ano anterior.
SELECT ano, receita_liquida, margem_pct, pedidos, ticket_medio, clientes_ativos, yoy_pct
FROM bi.vw_resultado_anual
ORDER BY ano;

-- P1b. Os últimos 12 meses contra o mesmo mês do ano anterior.
SELECT to_char(mes, 'YYYY-MM') AS mes, receita_liquida, receita_liquida_ano_anterior, yoy_pct, margem_pct
FROM bi.vw_resultado_mensal
ORDER BY mes DESC
LIMIT 12;

-- P1c. Margem por categoria e ano: onde a margem foi comprimida?
WITH movimentos AS (
    SELECT p.categoria, extract(year FROM f.data)::int AS ano, f.receita_bruta AS receita, f.custo_total AS custo
    FROM bi.fato_vendas f JOIN bi.dim_produto p USING (id_produto)
    UNION ALL
    SELECT p.categoria, extract(year FROM d.data_devolucao)::int, -d.valor_devolvido, -d.custo_devolvido
    FROM bi.fato_devolucoes d JOIN bi.dim_produto p USING (id_produto)
)
SELECT categoria, ano, sum(receita) AS receita_liquida,
       round((sum(receita) - sum(custo)) / sum(receita), 4) AS margem_pct,
       round((sum(receita) - sum(custo)) / sum(receita)
             - lag((sum(receita) - sum(custo)) / sum(receita)) OVER (PARTITION BY categoria ORDER BY ano), 4)
           AS variacao_margem_pp
FROM movimentos
GROUP BY categoria, ano
ORDER BY categoria, ano;

-- P2. Curva ABC: quantos produtos fazem 80% da receita, por classe.
SELECT classe_abc, count(*) AS produtos, round(count(*)::numeric / sum(count(*)) OVER (), 4) AS pct_produtos,
       sum(receita_liquida) AS receita_liquida, round(sum(participacao), 4) AS pct_receita
FROM bi.vw_curva_abc
GROUP BY classe_abc
ORDER BY classe_abc;

-- P2b. Os 10 produtos que mais faturam.
SELECT ranking, produto, categoria, receita_liquida, pct_acumulado, classe_abc
FROM bi.vw_curva_abc
ORDER BY ranking
LIMIT 10;

-- P2c. Produtos que mudaram de classe ABC entre 2025 e 2026.
SELECT a.produto, a.classe_abc AS classe_2025, b.classe_abc AS classe_2026
FROM bi.vw_curva_abc_anual a
JOIN bi.vw_curva_abc_anual b ON b.id_produto = a.id_produto AND b.ano = 2026
WHERE a.ano = 2025 AND a.classe_abc <> b.classe_abc
ORDER BY a.produto;

-- P3. Clientes novos, perdidos e saldo por trimestre.
SELECT extract(year FROM mes)::int AS ano, 'T' || extract(quarter FROM mes) AS trimestre,
       sum(clientes_novos) AS novos, sum(clientes_perdidos) AS perdidos,
       sum(clientes_novos) - sum(clientes_perdidos) AS saldo
FROM bi.vw_clientes_mensal
GROUP BY 1, 2
ORDER BY 1, 2;

-- P3b. Clientes em risco (61 a 90 dias sem comprar) com maior receita nos últimos 12 meses.
SELECT c.cliente, c.segmento, m.municipio, v.vendedor, c.dias_sem_comprar, sum(f.receita_bruta) AS receita_12m
FROM bi.dim_cliente c
JOIN bi.dim_municipio m USING (id_municipio)
JOIN bi.dim_vendedor v USING (id_vendedor)
JOIN bi.fato_vendas f ON f.id_cliente = c.id_cliente
                     AND f.data > (SELECT max(data) FROM bi.dim_calendario) - INTERVAL '12 months'
WHERE c.status_cliente = 'Em risco'
GROUP BY c.cliente, c.segmento, m.municipio, v.vendedor, c.dias_sem_comprar
ORDER BY receita_12m DESC
LIMIT 15;

-- P3c. Ticket médio e receita por cliente por segmento (último ano).
SELECT c.segmento,
       count(DISTINCT f.id_cliente)                                            AS clientes_ativos,
       round(sum(f.receita_bruta) / count(DISTINCT f.id_pedido), 2)            AS ticket_medio,
       round(sum(f.receita_bruta) / count(DISTINCT f.id_cliente), 2)           AS receita_por_cliente
FROM bi.fato_vendas f
JOIN bi.dim_cliente c USING (id_cliente)
WHERE f.data >= date_trunc('year', (SELECT max(data) FROM bi.dim_calendario))
GROUP BY c.segmento
ORDER BY receita_por_cliente DESC;

-- P4. Quem bateu a meta no último mês, com ranking.
SELECT ranking_no_mes, vendedor, equipe, meta, realizado, atingimento_pct, bateu_meta
FROM bi.vw_atingimento_metas
WHERE mes = (SELECT max(mes) FROM bi.vw_atingimento_metas)
ORDER BY ranking_no_mes;

-- P4b. Atingimento anual e meses na meta por vendedor.
SELECT ano, vendedor, meta, realizado, atingimento_pct, meses_na_meta || '/' || meses_com_meta AS meses_na_meta
FROM bi.vw_metas_anual
ORDER BY ano DESC, atingimento_pct DESC;

-- P5. Desempenho por região no último ano.
SELECT regiao, receita_liquida, participacao, yoy_pct, margem_pct, clientes_ativos, ticket_medio, taxa_devolucao
FROM bi.vw_desempenho_regional
WHERE ano = (SELECT max(ano) FROM bi.vw_desempenho_regional)
ORDER BY receita_liquida DESC;

-- P6. Taxa de devolução por trimestre e principais motivos.
SELECT extract(year FROM mes)::int AS ano, 'T' || extract(quarter FROM mes) AS trimestre,
       sum(devolucoes) AS devolucoes, round(sum(devolucoes) / sum(receita_bruta), 4) AS taxa_devolucao
FROM bi.vw_devolucoes_mensal
GROUP BY 1, 2
ORDER BY 1, 2;

SELECT motivo, sum(devolucoes) AS devolucoes, sum(valor_devolvido) AS valor_devolvido,
       round(sum(participacao), 4) AS participacao
FROM bi.vw_devolucoes_motivo
GROUP BY motivo
ORDER BY valor_devolvido DESC;

-- P6b. Atraso médio de pagamento e valor vencido por ano de emissão.
SELECT extract(year FROM mes)::int AS ano,
       sum(titulos) AS titulos,
       round(sum(atraso_medio_dias * titulos_pagos) / sum(titulos_pagos), 2) AS atraso_medio_dias,
       round(sum(pct_pagos_com_atraso * titulos_pagos) / sum(titulos_pagos), 4) AS pct_pagos_com_atraso,
       sum(valor_vencido_em_aberto) AS valor_vencido_em_aberto
FROM bi.vw_recebimentos_mensal
GROUP BY 1
ORDER BY 1;
