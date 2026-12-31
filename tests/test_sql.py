"""Carga no PostgreSQL e views analíticas comparadas com pandas.

Roda quando TEST_DATABASE_URL aponta para um banco descartável (o schema ``bi`` é recriado).
No CI usa o serviço postgres:16 do GitHub Actions.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd
import psycopg
import pytest

from bi_pipeline.load_postgres import LOAD_ORDER, load

DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="defina TEST_DATABASE_URL para testar o PostgreSQL")


@pytest.fixture(scope="module")
def loaded() -> dict[str, int]:
    return load(DSN)


def query(sql: str) -> pd.DataFrame:
    with psycopg.connect(DSN) as conn, conn.cursor() as cur:
        cur.execute(sql)
        cols = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def net_revenue(gold: dict[str, pd.DataFrame], key: str) -> pd.Series:
    sales = gold["fato_vendas"].assign(k=lambda d: d["data"].str[:key_len(key)])
    dev = gold["fato_devolucoes"].assign(k=lambda d: d["data_devolucao"].str[:key_len(key)])
    return sales.groupby("k")["receita_bruta"].sum().sub(dev.groupby("k")["valor_devolvido"].sum(), fill_value=0)


def key_len(key: str) -> int:
    return {"ano": 4, "mes": 7}[key]


def test_every_table_is_loaded(loaded, committed_gold):
    assert list(loaded) == list(LOAD_ORDER)
    for table, rows in loaded.items():
        assert rows == len(committed_gold[table]), table


def test_constraints_reject_bad_rows(loaded):
    with psycopg.connect(DSN) as conn, conn.cursor() as cur, pytest.raises(psycopg.errors.CheckViolation):
        cur.execute("INSERT INTO bi.fato_metas VALUES (1, '2024-01-15', 1000)")
    with psycopg.connect(DSN) as conn, conn.cursor() as cur, pytest.raises(psycopg.errors.ForeignKeyViolation):
        cur.execute("UPDATE bi.fato_vendas SET id_produto = 999999 WHERE id_item = 1")


def test_annual_view_matches_pandas(loaded, committed_gold):
    view = query("SELECT ano, receita_liquida, margem_pct, yoy_pct, pedidos FROM bi.vw_resultado_anual ORDER BY ano")
    net = net_revenue(committed_gold, "ano")
    assert np.allclose(view["receita_liquida"].astype(float), net.loc[view["ano"].astype(str)].to_numpy(), atol=0.01)
    yoy = net.pct_change()
    assert view["yoy_pct"].iloc[0] is None
    assert np.allclose(view["yoy_pct"].iloc[1:].astype(float), yoy.iloc[1:].to_numpy(), atol=6e-5)
    sales = committed_gold["fato_vendas"]
    dev = committed_gold["fato_devolucoes"]
    cost = sales.groupby(sales["data"].str[:4])["custo_total"].sum() - dev.groupby(
        dev["data_devolucao"].str[:4])["custo_devolvido"].sum()
    margin = (net - cost) / net
    assert np.allclose(view["margem_pct"].astype(float), margin.to_numpy(), atol=6e-5)
    orders = sales.groupby(sales["data"].str[:4])["id_pedido"].nunique()
    assert view["pedidos"].tolist() == orders.tolist()


def test_monthly_view_has_36_months_and_year_over_year(loaded, committed_gold):
    view = query("SELECT mes, receita_liquida, receita_liquida_ano_anterior FROM bi.vw_resultado_mensal ORDER BY mes")
    assert len(view) == 36
    assert view["receita_liquida_ano_anterior"].iloc[:12].isna().all()
    assert np.allclose(view["receita_liquida_ano_anterior"].iloc[12:].astype(float),
                       view["receita_liquida"].iloc[:24].astype(float))
    net = net_revenue(committed_gold, "mes")
    assert np.allclose(view["receita_liquida"].astype(float), net.to_numpy(), atol=0.01)


def test_abc_view_matches_pipeline(loaded, committed_gold):
    view = query("SELECT id_produto, classe_abc, ranking FROM bi.vw_curva_abc ORDER BY id_produto")
    prod = committed_gold["dim_produto"].sort_values("id_produto")
    assert view["classe_abc"].tolist() == prod["classe_abc"].tolist()
    assert view["ranking"].tolist() == prod["ranking_receita"].tolist()


def test_target_attainment_matches_pandas(loaded, committed_gold):
    view = query("SELECT id_vendedor, mes, meta, realizado, bateu_meta FROM bi.vw_atingimento_metas")
    sales = committed_gold["fato_vendas"]
    dev = committed_gold["fato_devolucoes"]
    sold = sales.groupby(["id_vendedor", sales["data"].str[:7].rename("mes")])["receita_bruta"].sum()
    returned = dev.groupby(["id_vendedor", dev["data_devolucao"].str[:7].rename("mes")])["valor_devolvido"].sum()
    real = sold.sub(returned, fill_value=0)
    view["k"] = list(zip(view["id_vendedor"], view["mes"].astype(str).str[:7], strict=True))
    expected = real.reindex(pd.MultiIndex.from_tuples(view["k"])).fillna(0).to_numpy()
    assert np.allclose(view["realizado"].astype(float), expected, atol=0.01)
    assert (view["bateu_meta"] == (view["realizado"] >= view["meta"])).all()
    assert len(view) == len(committed_gold["fato_metas"])


def test_customer_view_counts(loaded, committed_gold):
    view = query("SELECT sum(clientes_novos) AS novos, sum(clientes_perdidos) AS perdidos FROM bi.vw_clientes_mensal")
    cli = committed_gold["dim_cliente"]
    assert int(view["novos"].iloc[0]) == (cli["data_primeira_compra"] >= "2024-01-01").sum()
    assert int(view["perdidos"].iloc[0]) == cli["data_churn"].notna().sum()


def test_business_question_script_runs(loaded):
    from pathlib import Path

    script = (Path(__file__).resolve().parent.parent / "sql" / "03_perguntas.sql").read_text(encoding="utf-8")
    with psycopg.connect(DSN) as conn, conn.cursor() as cur:
        cur.execute(script)
