"""Invariantes do gerador: os padrões de negócio prometidos no README existem de fato nos dados."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import date

import pandas as pd
import pytest

from bi_pipeline import reference as ref
from bi_pipeline.config import GOLD_DIR, Config
from bi_pipeline.generate import generate
from bi_pipeline.transform import GoldData


def _digest(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_same_seed_same_data(raw, cfg):
    again = generate(cfg)
    first = raw.itens_pedido
    pd.testing.assert_frame_equal(again.itens_pedido.reset_index(drop=True), first, check_dtype=False)
    assert again.clientes["cliente"].tolist() == raw.clientes["cliente"].tolist()


def test_other_seed_changes_data(raw, cfg):
    other = generate(replace(cfg, seed=cfg.seed + 7))
    assert len(other.pedidos) != len(raw.pedidos) or not other.pedidos.equals(raw.pedidos)


@pytest.mark.parametrize("table", list(GoldData.__dataclass_fields__))
def test_committed_gold_is_reproducible(gold, cfg, table):
    """O gold versionado é exatamente o que o pipeline gera: ninguém editou CSV à mão."""
    assert _digest(cfg.gold_dir / f"{table}.csv") == _digest(GOLD_DIR / f"{table}.csv")


def test_invalid_config_is_rejected():
    with pytest.raises(ValueError):
        Config(start=date(2024, 1, 1), end=date(2023, 12, 31))
    with pytest.raises(ValueError):
        Config(initial_customers=3)


def test_december_is_the_peak_month_every_year(sales):
    monthly = sales.groupby(["ano", "mes"])["valor"].sum().unstack()
    assert (monthly.idxmax(axis=1) == 12).all()


def test_beverages_sell_more_in_summer(sales):
    bev = sales[sales["categoria"] == "Bebidas"].groupby(["ano", "mes"])["valor"].sum().unstack()
    summer = bev[[1, 2]].sum(axis=1)
    winter = bev[[6, 7]].sum(axis=1)
    assert (summer > winter * 1.3).all()


def test_revenue_grows_every_year(sales):
    yearly = sales.groupby("ano")["valor"].sum()
    assert yearly.is_monotonic_increasing
    assert yearly.pct_change().dropna().between(0.03, 0.30).all()


def test_list_prices_rise_every_january(raw):
    prices = raw.precos.pivot(index="id_produto", columns="ano", values="preco_tabela")
    assert (prices.diff(axis=1).dropna(axis=1) > 0).all().all()


def test_items_use_the_price_list_of_their_year(raw, sales):
    merged = sales.merge(raw.precos, on=["id_produto", "ano"], suffixes=("", "_lista"))
    assert len(merged) == len(sales)
    assert (merged["preco_tabela"] == merged["preco_tabela_lista"]).all()
    assert (merged["custo_unitario"] == merged["custo_unitario_lista"]).all()


def test_promotions_apply_their_discount(raw, sales):
    promo = sales[sales["em_promocao"] == "S"].merge(raw.promocoes, on=["id_produto", "ano", "mes"], how="left")
    assert promo["desconto_promocional"].notna().all()
    assert (promo["desconto_pct"] >= promo["desconto_promocional"] - 1e-9).all()
    regular = sales[sales["em_promocao"] == "N"]
    assert regular["desconto_pct"].max() <= max(s[3] for s in ref.SIZES.values()) + 1e-9


def test_food_margin_squeezed_in_2025(sales):
    """Custo de alimentos sobe mais que o preço em 2025: a margem da categoria cai."""
    food = sales[sales["categoria"] == "Alimentos"].copy()
    food["custo"] = food["quantidade"] * food["custo_unitario"]
    by_year = food.groupby("ano")[["valor", "custo"]].sum()
    margin = 1 - by_year["custo"] / by_year["valor"]
    assert margin[2025] < margin[2024] - 0.01


def test_revenue_is_concentrated_pareto_like(sales):
    by_product = sales.groupby("id_produto")["valor"].sum().sort_values(ascending=False)
    top20 = by_product.head(int(len(by_product) * 0.2)).sum() / by_product.sum()
    assert 0.5 <= top20 <= 0.85


def test_new_customers_place_first_order_on_signup(raw):
    orders = raw.pedidos.groupby("id_cliente")["data_pedido"].min()
    new = raw.clientes[raw.clientes["data_cadastro"] >= "2024-01-01"].set_index("id_cliente")
    assert len(new) > 100
    assert (orders.loc[new.index] == new["data_cadastro"]).all()


def test_customers_are_acquired_and_lost_every_quarter(gold):
    cli = gold["dim_cliente"]
    signup = pd.to_datetime(cli["data_cadastro"])
    churn = pd.to_datetime(cli["data_churn"])
    quarters = pd.period_range("2024Q1", "2026Q4", freq="Q")
    assert set(quarters) <= set(signup.dt.to_period("Q"))
    assert set(quarters) <= set(churn.dropna().dt.to_period("Q"))


def test_last_purchase_matches_orders(raw):
    last = raw.pedidos.groupby("id_cliente")["data_pedido"].max()
    master = raw.clientes.set_index("id_cliente")["data_ultima_compra"]
    assert (master.loc[last.index] == last).all()


def test_serrana_only_after_expansion(gold):
    vendas = gold["fato_vendas"].merge(gold["dim_municipio"], on="id_municipio")
    serrana = vendas[vendas["regiao"] == "Região Serrana"]
    assert len(serrana) > 0
    assert serrana["data"].min() >= ref.SERRANA_START.isoformat()


def test_every_rep_has_a_monthly_target(gold):
    metas = gold["fato_metas"]
    months = pd.date_range("2024-01-01", "2026-12-01", freq="MS").strftime("%Y-%m-%d")
    for rep in ref.SALES_REPS:
        expected = [m for m in months if rep.team != "Região Serrana" or m >= ref.SERRANA_START.isoformat()]
        got = metas.loc[metas["id_vendedor"] == rep.rep_id, "data_mes"].tolist()
        assert got == expected, rep.name


def test_returns_are_consistent_with_the_sale(gold):
    dev = gold["fato_devolucoes"].merge(gold["fato_vendas"][["id_item", "quantidade", "data"]], on="id_item",
                                        suffixes=("", "_vendida"))
    assert (dev["quantidade"] <= dev["quantidade_vendida"]).all()
    assert (dev["data_devolucao"] >= dev["data"]).all()
    assert dev["data_devolucao"].max() <= "2026-12-31"


def test_payment_delays_get_worse(gold):
    rec = gold["fato_recebimentos"]
    paid = rec[rec["data_pagamento"].notna()].copy()
    paid["ano"] = paid["data_emissao"].str[:4]
    late_share = (paid["dias_atraso"] > 0).groupby(paid["ano"]).mean()
    assert late_share["2024"] < late_share["2025"] < late_share["2026"]
