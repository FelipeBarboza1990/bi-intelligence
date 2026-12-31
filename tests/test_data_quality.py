"""Qualidade de dados da camada gold versionada (a que o Power BI e o PostgreSQL consomem)."""

from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd
import pytest

from bi_pipeline.transform import ABC_LIMITS, CHURN_DAYS, RISK_DAYS

PRIMARY_KEYS = {
    "dim_calendario": ["data"],
    "dim_municipio": ["id_municipio"],
    "dim_vendedor": ["id_vendedor"],
    "dim_produto": ["id_produto"],
    "dim_cliente": ["id_cliente"],
    "fato_vendas": ["id_item"],
    "fato_devolucoes": ["id_devolucao"],
    "fato_metas": ["id_vendedor", "data_mes"],
    "fato_recebimentos": ["id_titulo"],
}

FOREIGN_KEYS = [
    ("dim_cliente", "id_municipio", "dim_municipio", "id_municipio"),
    ("dim_cliente", "id_vendedor", "dim_vendedor", "id_vendedor"),
    ("fato_vendas", "data", "dim_calendario", "data"),
    ("fato_vendas", "id_cliente", "dim_cliente", "id_cliente"),
    ("fato_vendas", "id_produto", "dim_produto", "id_produto"),
    ("fato_vendas", "id_vendedor", "dim_vendedor", "id_vendedor"),
    ("fato_vendas", "id_municipio", "dim_municipio", "id_municipio"),
    ("fato_devolucoes", "id_item", "fato_vendas", "id_item"),
    ("fato_devolucoes", "data_devolucao", "dim_calendario", "data"),
    ("fato_devolucoes", "id_cliente", "dim_cliente", "id_cliente"),
    ("fato_devolucoes", "id_produto", "dim_produto", "id_produto"),
    ("fato_devolucoes", "id_vendedor", "dim_vendedor", "id_vendedor"),
    ("fato_devolucoes", "id_municipio", "dim_municipio", "id_municipio"),
    ("fato_metas", "id_vendedor", "dim_vendedor", "id_vendedor"),
    ("fato_metas", "data_mes", "dim_calendario", "data"),
    ("fato_recebimentos", "data_emissao", "dim_calendario", "data"),
    ("fato_recebimentos", "id_cliente", "dim_cliente", "id_cliente"),
    ("fato_recebimentos", "id_vendedor", "dim_vendedor", "id_vendedor"),
    ("fato_recebimentos", "id_municipio", "dim_municipio", "id_municipio"),
    ("fato_recebimentos", "id_pedido", "fato_vendas", "id_pedido"),
]

NON_NEGATIVE = {
    "fato_vendas": ["quantidade", "preco_tabela", "preco_unitario", "receita_bruta", "custo_total", "valor_desconto"],
    "fato_devolucoes": ["quantidade", "valor_devolvido", "custo_devolvido"],
    "fato_metas": ["valor_meta"],
    "fato_recebimentos": ["valor", "dias_atraso", "prazo_dias"],
}

NULLABLE = {("dim_calendario", "feriado"), ("dim_cliente", "data_churn"), ("fato_recebimentos", "data_pagamento")}


@pytest.mark.parametrize("table", list(PRIMARY_KEYS))
def test_primary_keys_are_unique_and_not_null(committed_gold, table):
    df = committed_gold[table]
    key = PRIMARY_KEYS[table]
    assert len(df) > 0
    assert df[key].notna().all().all()
    assert not df.duplicated(key).any()


@pytest.mark.parametrize(("child", "col", "parent", "parent_col"), FOREIGN_KEYS,
                         ids=[f"{c}.{k}->{p}" for c, k, p, _ in FOREIGN_KEYS])
def test_foreign_keys_resolve(committed_gold, child, col, parent, parent_col):
    orphans = ~committed_gold[child][col].isin(committed_gold[parent][parent_col])
    assert not orphans.any(), committed_gold[child].loc[orphans, col].head().tolist()


@pytest.mark.parametrize("table", list(NON_NEGATIVE))
def test_no_negative_values(committed_gold, table):
    df = committed_gold[table]
    assert (df[NON_NEGATIVE[table]] >= 0).all().all()
    if "quantidade" in df:
        assert (df["quantidade"] > 0).all()


@pytest.mark.parametrize("table", list(PRIMARY_KEYS))
def test_required_columns_have_no_nulls(committed_gold, table):
    df = committed_gold[table]
    required = [c for c in df.columns if (table, c) not in NULLABLE]
    nulls = df[required].isna().sum()
    assert nulls.sum() == 0, nulls[nulls > 0].to_dict()


def test_calendar_covers_the_whole_period_without_gaps(committed_gold):
    days = pd.to_datetime(committed_gold["dim_calendario"]["data"])
    assert days.min() == pd.Timestamp("2024-01-01")
    assert days.max() == pd.Timestamp("2026-12-31")
    assert days.is_monotonic_increasing
    assert (days.diff().dropna() == pd.Timedelta(days=1)).all()
    assert len(days) == 1096


def test_every_month_has_sales(committed_gold):
    months = committed_gold["fato_vendas"]["data"].str[:7].unique()
    assert len(months) == 36


def test_line_values_are_consistent(committed_gold):
    v = committed_gold["fato_vendas"]
    assert np.allclose(v["receita_bruta"], (v["quantidade"] * v["preco_unitario"]).round(2))
    assert np.allclose(v["valor_desconto"], v["valor_tabela"] - v["receita_bruta"], atol=0.011)
    assert np.allclose(v["preco_unitario"], (v["preco_tabela"] * (1 - v["desconto_pct"])).round(2), atol=0.011)
    assert (v.loc[v["em_promocao"] == "Sim", "desconto_pct"] > 0).all()


def test_raw_and_gold_totals_reconcile(raw, gold):
    items = raw.itens_pedido
    sales = gold["fato_vendas"]
    assert len(items) == len(sales)
    assert raw.pedidos["id_pedido"].nunique() == sales["id_pedido"].nunique()
    assert round((items["quantidade"] * items["preco_unitario"]).sum(), 2) == pytest.approx(
        sales["receita_bruta"].sum(), abs=0.5)
    assert items["quantidade"].sum() == sales["quantidade"].sum()
    assert round((items["quantidade"] * items["custo_unitario"]).sum(), 2) == pytest.approx(
        sales["custo_total"].sum(), abs=0.5)
    assert raw.devolucoes["quantidade"].sum() == gold["fato_devolucoes"]["quantidade"].sum()
    assert raw.titulos["valor"].sum() == pytest.approx(gold["fato_recebimentos"]["valor"].sum(), abs=0.01)
    assert raw.metas["valor_meta"].sum() == gold["fato_metas"]["valor_meta"].sum()
    assert len(raw.clientes) == len(gold["dim_cliente"])


def test_invoice_value_equals_order_lines(committed_gold):
    by_order = committed_gold["fato_vendas"].groupby("id_pedido")["receita_bruta"].sum()
    rec = committed_gold["fato_recebimentos"].set_index("id_pedido")["valor"]
    assert set(rec.index) == set(by_order.index)
    assert np.allclose(rec.sort_index(), by_order.sort_index(), atol=0.01)


def test_abc_classes_follow_the_cumulative_share(committed_gold):
    prod = committed_gold["dim_produto"].sort_values("ranking_receita")
    assert prod["ranking_receita"].tolist() == list(range(1, len(prod) + 1))
    assert prod["receita_liquida_total"].is_monotonic_decreasing
    assert prod["pct_acumulado"].is_monotonic_increasing
    expected = np.select([prod["pct_acumulado"] <= ABC_LIMITS[0], prod["pct_acumulado"] <= ABC_LIMITS[1]],
                         ["A", "B"], default="C")
    assert (prod["classe_abc"] == expected).all()
    share_a = prod.loc[prod["classe_abc"] == "A", "receita_liquida_total"].sum() / prod["receita_liquida_total"].sum()
    assert share_a == pytest.approx(0.8, abs=0.02)


def test_abc_matches_net_revenue_by_product(committed_gold):
    g = committed_gold
    net = g["fato_vendas"].groupby("id_produto")["receita_bruta"].sum().sub(
        g["fato_devolucoes"].groupby("id_produto")["valor_devolvido"].sum(), fill_value=0)
    prod = g["dim_produto"].set_index("id_produto")["receita_liquida_total"]
    assert np.allclose(prod.loc[net.index], net, atol=0.01)


def test_customer_status_follows_days_without_purchase(committed_gold):
    cli = committed_gold["dim_cliente"]
    last = pd.to_datetime(cli["data_ultima_compra"])
    assert (cli["dias_sem_comprar"] == (pd.Timestamp("2026-12-31") - last).dt.days).all()
    expected = np.select([cli["dias_sem_comprar"] <= RISK_DAYS, cli["dias_sem_comprar"] <= CHURN_DAYS],
                         ["Ativo", "Em risco"], default="Perdido")
    assert (cli["status_cliente"] == expected).all()
    churned = cli[cli["data_churn"].notna()]
    assert (pd.to_datetime(churned["data_churn"]) == pd.to_datetime(churned["data_ultima_compra"])
            + timedelta(days=CHURN_DAYS)).all()
    assert (churned["status_cliente"] == "Perdido").all()


def test_receivable_status_rules(committed_gold):
    rec = committed_gold["fato_recebimentos"]
    paid = rec["data_pagamento"].notna()
    assert set(rec.loc[paid, "situacao"]) <= {"Pago em dia", "Pago com atraso"}
    assert set(rec.loc[~paid, "situacao"]) <= {"A vencer", "Vencido"}
    assert (rec.loc[rec["situacao"] == "Pago em dia", "dias_atraso"] == 0).all()
    assert (rec.loc[rec["situacao"] == "Pago com atraso", "dias_atraso"] > 0).all()
    assert (rec.loc[rec["situacao"] == "A vencer", "data_vencimento"] >= "2026-12-31").all()
    assert (rec["data_vencimento"] >= rec["data_emissao"]).all()


def test_sales_rep_and_municipality_come_from_the_customer(committed_gold):
    g = committed_gold
    merged = g["fato_vendas"].merge(g["dim_cliente"], on="id_cliente", suffixes=("", "_cli"))
    assert (merged["id_vendedor"] == merged["id_vendedor_cli"]).all()
    assert (merged["id_municipio"] == merged["id_municipio_cli"]).all()
