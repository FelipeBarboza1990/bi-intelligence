"""Transformação raw -> gold: modelo estrela (dimensões + fatos) consumido pelo Power BI e pelo PostgreSQL."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from . import reference as ref
from .config import Config
from .generate import RawData, write_csv

RAW_TABLES = ("municipios", "vendedores", "produtos", "precos", "promocoes", "clientes", "pedidos", "itens_pedido",
              "devolucoes", "titulos", "metas")
CHURN_DAYS = 90  # sem comprar há mais de 90 dias = cliente perdido
RISK_DAYS = 60  # entre 61 e 90 dias = cliente em risco
ABC_LIMITS = (0.80, 0.95)  # A até 80% da receita acumulada, B até 95%, C o restante

MONTH_NAMES = ("Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro",
               "Outubro", "Novembro", "Dezembro")
MONTH_ABBR = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
WEEKDAYS = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")


@dataclass
class GoldData:
    dim_calendario: pd.DataFrame
    dim_municipio: pd.DataFrame
    dim_vendedor: pd.DataFrame
    dim_produto: pd.DataFrame
    dim_cliente: pd.DataFrame
    fato_vendas: pd.DataFrame
    fato_devolucoes: pd.DataFrame
    fato_metas: pd.DataFrame
    fato_recebimentos: pd.DataFrame

    def tables(self) -> dict[str, pd.DataFrame]:
        return dict(vars(self))


def read_raw(raw_dir: Path) -> RawData:
    """Lê a camada raw do disco (tudo como texto onde precisa; tipos convertidos na transformação)."""
    frames = {}
    for name in RAW_TABLES:
        path = raw_dir / f"{name}.csv"
        if not path.exists():
            raise FileNotFoundError(f"Arquivo raw ausente: {path}. Rode `python -m bi_pipeline generate` antes.")
        frames[name] = pd.read_csv(path, keep_default_na=False, na_values=[""], dtype={"cliente": str})
    return RawData(**frames)


def build_calendar(start: date, end: date) -> pd.DataFrame:
    days = pd.date_range(start, end, freq="D")
    cal = pd.DataFrame({"data": days.strftime("%Y-%m-%d")})
    cal["ano"] = days.year
    cal["trimestre"] = "T" + days.quarter.astype(str)
    cal["mes_num"] = days.month
    cal["mes_nome"] = [MONTH_NAMES[m - 1] for m in days.month]
    cal["mes_abrev"] = [MONTH_ABBR[m - 1] for m in days.month]
    cal["ano_mes"] = days.strftime("%Y-%m")
    cal["mes_ano"] = [f"{MONTH_ABBR[m - 1]}/{y % 100:02d}" for y, m in zip(days.year, days.month, strict=True)]
    cal["ano_mes_num"] = days.year * 100 + days.month
    cal["inicio_mes"] = days.to_period("M").start_time.strftime("%Y-%m-%d")
    cal["dia"] = days.day
    cal["dia_semana_num"] = days.day_of_week + 1
    cal["dia_semana"] = [WEEKDAYS[w] for w in days.day_of_week]
    holidays = [ref.HOLIDAYS.get(d.date(), "") for d in days]
    cal["feriado"] = holidays
    cal["dia_util"] = np.where((days.day_of_week < 5) & (np.array(holidays) == ""), "Sim", "Não")
    return cal


def _abc(revenue: pd.Series) -> pd.DataFrame:
    """Curva ABC: ordena por receita (desc), acumula a participação e classifica."""
    ordered = revenue.sort_values(ascending=False, kind="mergesort")
    total = ordered.sum()
    cum = ordered.cumsum() / total if total else ordered * 0
    out = pd.DataFrame({"receita_liquida_total": ordered.round(2), "pct_acumulado": cum.round(6)})
    out["ranking_receita"] = np.arange(1, len(out) + 1)
    out["classe_abc"] = np.select([cum <= ABC_LIMITS[0], cum <= ABC_LIMITS[1]], ["A", "B"], default="C")
    return out


def transform(raw: RawData, cfg: Config | None = None) -> GoldData:
    cfg = cfg or Config()
    ref_date = pd.Timestamp(cfg.reference_date)

    # -------------------------------------------------------------- fato_vendas (grão: item do pedido)
    pedidos = raw.pedidos
    clientes = raw.clientes
    itens = raw.itens_pedido.merge(pedidos, on="id_pedido", how="left", validate="many_to_one")
    if itens["data_pedido"].isna().any():
        raise ValueError("Itens sem pedido correspondente na camada raw")
    itens = itens.merge(clientes[["id_cliente", "id_municipio"]], on="id_cliente", how="left", validate="many_to_one")
    vendas = pd.DataFrame({
        "id_item": itens["id_item"],
        "id_pedido": itens["id_pedido"],
        "data": itens["data_pedido"],
        "id_cliente": itens["id_cliente"],
        "id_produto": itens["id_produto"],
        "id_vendedor": itens["id_vendedor"],
        "id_municipio": itens["id_municipio"],
        "quantidade": itens["quantidade"],
        "preco_tabela": itens["preco_tabela"],
        "desconto_pct": itens["desconto_pct"],
        "preco_unitario": itens["preco_unitario"],
        "valor_tabela": (itens["quantidade"] * itens["preco_tabela"]).round(2),
        "receita_bruta": (itens["quantidade"] * itens["preco_unitario"]).round(2),
        "custo_unitario": itens["custo_unitario"],
        "custo_total": (itens["quantidade"] * itens["custo_unitario"]).round(2),
        "em_promocao": np.where(itens["em_promocao"] == "S", "Sim", "Não"),
    })
    vendas["valor_desconto"] = (vendas["valor_tabela"] - vendas["receita_bruta"]).round(2)
    vendas = vendas.sort_values("id_item", kind="mergesort").reset_index(drop=True)

    # -------------------------------------------------------------- fato_devolucoes
    dev = raw.devolucoes.merge(
        vendas[["id_item", "id_pedido", "id_cliente", "id_produto", "id_vendedor", "id_municipio", "quantidade",
                "preco_unitario", "custo_unitario", "data"]],
        on="id_item", how="left", suffixes=("", "_vendida"), validate="many_to_one",
    )
    if dev["id_pedido"].isna().any():
        raise ValueError("Devolução sem item de venda correspondente")
    devolucoes = pd.DataFrame({
        "id_devolucao": dev["id_devolucao"],
        "id_item": dev["id_item"],
        "id_pedido": dev["id_pedido"],
        "data_devolucao": dev["data_devolucao"],
        "data_venda": dev["data"],
        "id_cliente": dev["id_cliente"],
        "id_produto": dev["id_produto"],
        "id_vendedor": dev["id_vendedor"],
        "id_municipio": dev["id_municipio"],
        "quantidade": dev["quantidade"],
        "valor_devolvido": (dev["quantidade"] * dev["preco_unitario"]).round(2),
        "custo_devolvido": (dev["quantidade"] * dev["custo_unitario"]).round(2),
        "motivo": dev["motivo"],
    })

    # -------------------------------------------------------------- fato_recebimentos (grão: título)
    tit = raw.titulos.merge(pedidos, on="id_pedido", how="left", validate="one_to_one")
    tit = tit.merge(clientes[["id_cliente", "id_municipio"]], on="id_cliente", how="left", validate="many_to_one")
    emissao = pd.to_datetime(tit["data_emissao"])
    venc = pd.to_datetime(tit["data_vencimento"])
    pago = pd.to_datetime(tit["data_pagamento"])
    paid = pago.notna()
    atraso_pago = (pago - venc).dt.days.clip(lower=0)
    atraso_aberto = (ref_date - venc).dt.days.clip(lower=0)
    dias_atraso = np.where(paid, atraso_pago.fillna(0), atraso_aberto).astype(int)
    situacao = np.select(
        [paid & (dias_atraso == 0), paid, venc >= ref_date],
        ["Pago em dia", "Pago com atraso", "A vencer"],
        default="Vencido",
    )
    recebimentos = pd.DataFrame({
        "id_titulo": tit["id_titulo"],
        "id_pedido": tit["id_pedido"],
        "id_cliente": tit["id_cliente"],
        "id_vendedor": tit["id_vendedor"],
        "id_municipio": tit["id_municipio"],
        "data_emissao": tit["data_emissao"],
        "data_vencimento": tit["data_vencimento"],
        "data_pagamento": tit["data_pagamento"],
        "prazo_dias": (venc - emissao).dt.days,
        "valor": tit["valor"],
        "dias_atraso": dias_atraso,
        "situacao": situacao,
    })

    # -------------------------------------------------------------- fato_metas (grão: vendedor x mês)
    metas = pd.DataFrame({
        "id_vendedor": raw.metas["id_vendedor"],
        "data_mes": [f"{a:04d}-{m:02d}-01" for a, m in zip(raw.metas["ano"], raw.metas["mes"], strict=True)],
        "valor_meta": raw.metas["valor_meta"],
    })

    # -------------------------------------------------------------- dimensões
    calendario = build_calendar(cfg.start, cfg.end)
    municipio = raw.municipios.copy()
    vendedor = raw.vendedores.copy()

    rev = vendas.groupby("id_produto")["receita_bruta"].sum().sub(
        devolucoes.groupby("id_produto")["valor_devolvido"].sum(), fill_value=0)
    rev = rev.reindex(raw.produtos["id_produto"], fill_value=0.0)
    abc = _abc(rev)
    last_year = raw.precos[raw.precos["ano"] == raw.precos["ano"].max()]
    produto = (raw.produtos
               .merge(last_year[["id_produto", "preco_tabela", "custo_unitario"]], on="id_produto", how="left")
               .rename(columns={"preco_tabela": "preco_tabela_atual", "custo_unitario": "custo_unitario_atual"})
               .merge(abc, left_on="id_produto", right_index=True, how="left"))

    cli = clientes.copy()
    ultima = pd.to_datetime(cli["data_ultima_compra"])
    dias_sem = (ref_date - ultima).dt.days
    churn = ultima + timedelta(days=CHURN_DAYS)
    cli["data_primeira_compra"] = cli["data_cadastro"]  # o cadastro é feito no primeiro pedido
    cli["dias_sem_comprar"] = dias_sem
    cli["data_churn"] = np.where(churn <= ref_date, churn.dt.strftime("%Y-%m-%d"), "")
    cli["status_cliente"] = np.select([dias_sem <= RISK_DAYS, dias_sem <= CHURN_DAYS], ["Ativo", "Em risco"],
                                      default="Perdido")
    cad_year = pd.to_datetime(cli["data_cadastro"]).dt.year
    cli["safra"] = np.where(cad_year < cfg.start.year, f"Antes de {cfg.start.year}", cad_year.astype(str))
    cliente = cli[["id_cliente", "cliente", "segmento", "porte", "id_municipio", "id_vendedor", "prazo_pagamento_dias",
                   "data_cadastro", "data_primeira_compra", "data_ultima_compra", "dias_sem_comprar", "data_churn",
                   "status_cliente", "safra"]]

    return GoldData(calendario, municipio, vendedor, produto, cliente, vendas, devolucoes, metas, recebimentos)


def save_gold(gold: GoldData, gold_dir: Path) -> None:
    for name, df in gold.tables().items():
        write_csv(df, gold_dir / f"{name}.csv")


def read_gold(gold_dir: Path) -> dict[str, pd.DataFrame]:
    out = {}
    for name in GoldData.__dataclass_fields__:
        path = gold_dir / f"{name}.csv"
        if not path.exists():
            raise FileNotFoundError(f"Arquivo gold ausente: {path}. Rode `python -m bi_pipeline build` antes.")
        out[name] = pd.read_csv(path, keep_default_na=False, na_values=[""], dtype={"cliente": str, "feriado": str})
    return out
