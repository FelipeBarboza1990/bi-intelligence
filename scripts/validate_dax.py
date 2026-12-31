"""Confere as medidas DAX do modelo aberto no Power BI Desktop contra as views SQL do PostgreSQL.

Pré-requisitos: o .pbip aberto e atualizado no Power BI Desktop (Windows) e a camada gold carregada
no PostgreSQL (``python -m bi_pipeline load-postgres``).

    python scripts/validate_dax.py --dsn postgresql://usuario@localhost:5432/banco

Escreve o resultado em docs/validacao_dax.md e sai com código 1 se alguma comparação falhar.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "docs" / "validacao_dax.md"
MONEY_TOL = 0.01
RATIO_TOL = 0.00006  # as views arredondam percentuais em 4 casas

DAX = {
    "anual": """EVALUATE SUMMARIZECOLUMNS ( 'Calendário'[Ano],
        "receita", [Receita Líquida], "margem", [Margem %], "yoy", [Receita Líquida YoY %],
        "pedidos", [Pedidos], "ticket", [Ticket Médio], "clientes", [Clientes Ativos],
        "meta", [Meta], "atingimento", [% Atingimento], "devolucao", [Taxa de Devolução],
        "atraso", [Atraso Médio (dias)] )""",
    "mensal": """EVALUATE SUMMARIZECOLUMNS ( 'Calendário'[Ano Mês Nº],
        "receita", [Receita Líquida], "margem", [Margem %], "yoy", [Receita Líquida YoY %],
        "novos", [Clientes Novos], "perdidos", [Clientes Perdidos], "ativos", [Clientes Ativos] )""",
    "vendedor_ano": """EVALUATE SUMMARIZECOLUMNS ( Vendedor[Vendedor], 'Calendário'[Ano],
        "meta", [Meta], "realizado", [Receita Líquida], "atingimento", [% Atingimento],
        "batidas", [Metas Batidas] )""",
    "regiao_ano": """EVALUATE SUMMARIZECOLUMNS ( 'Município'[Região], 'Calendário'[Ano],
        "receita", [Receita Líquida], "yoy", [Receita Líquida YoY %] )""",
    "abc": """EVALUATE SUMMARIZECOLUMNS ( Produto[Produto], Produto[Categoria],
        "acumulado", [% Acumulado ABC], "classe", [Classe ABC] )""",
    "abc_resumo": """EVALUATE ROW ( "produtos_a", [Produtos Classe A], "receita_a", [% Receita Classe A] )""",
}

SQL = {
    "anual": """
        SELECT a.ano, a.receita_liquida, a.margem_pct, a.yoy_pct, a.pedidos, a.ticket_medio, a.clientes_ativos,
               m.meta, m.realizado / m.meta AS atingimento,
               a.devolucoes / a.receita_bruta AS devolucao, r.atraso
        FROM bi.vw_resultado_anual a
        JOIN (SELECT extract(year FROM mes)::int AS ano, sum(meta) AS meta, sum(realizado) AS realizado
              FROM bi.vw_atingimento_metas GROUP BY 1) m USING (ano)
        JOIN (SELECT extract(year FROM data_emissao)::int AS ano, avg(dias_atraso) AS atraso
              FROM bi.fato_recebimentos WHERE data_pagamento IS NOT NULL GROUP BY 1) r USING (ano)
        ORDER BY ano""",
    "mensal": """
        SELECT (extract(year FROM r.mes) * 100 + extract(month FROM r.mes))::int AS ano_mes, r.receita_liquida,
               r.margem_pct, r.yoy_pct, c.clientes_novos, c.clientes_perdidos, c.clientes_ativos
        FROM bi.vw_resultado_mensal r JOIN bi.vw_clientes_mensal c USING (mes) ORDER BY 1""",
    "vendedor_ano": """
        SELECT vendedor, ano, meta, realizado, realizado / meta AS atingimento, meses_na_meta
        FROM bi.vw_metas_anual ORDER BY vendedor, ano""",
    "regiao_ano": "SELECT regiao, ano, receita_liquida, yoy_pct FROM bi.vw_desempenho_regional ORDER BY 1, 2",
    "abc": "SELECT produto, pct_acumulado, classe_abc FROM bi.vw_curva_abc ORDER BY ranking",
    "abc_resumo": """SELECT count(*) FILTER (WHERE classe_abc = 'A') AS produtos_a,
                            sum(participacao) FILTER (WHERE classe_abc = 'A') AS receita_a FROM bi.vw_curva_abc""",
}


def run_dax() -> dict[str, list[dict]]:
    with tempfile.TemporaryDirectory() as tmp:
        queries = Path(tmp) / "consultas.json"
        queries.write_text(json.dumps(DAX, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
             str(ROOT / "scripts" / "dax_query.ps1"), "-File", str(queries)],
            capture_output=True, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError("Falha ao consultar o Power BI Desktop:\n" + proc.stderr.decode("utf-8", "replace"))
    data = json.loads(proc.stdout.decode("utf-8-sig"))
    # nomes de coluna do ADOMD vêm como "Tabela[Coluna]" ou "[medida]": fica só o nome curto
    return {name: [{k.split("[")[-1].rstrip("]"): v for k, v in row.items()} for row in rows]
            for name, rows in data.items()}


def run_sql(dsn: str) -> dict[str, list[dict]]:
    out = {}
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        for name, query in SQL.items():
            cur.execute(query)
            cols = [d.name for d in cur.description]
            out[name] = [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]
    return out


def as_float(value) -> float | None:
    if value is None:
        return None
    return float(value) if isinstance(value, Decimal | int | float) else float(str(value))


class Comparison:
    def __init__(self) -> None:
        self.rows: list[tuple[str, int, float, bool]] = []

    def check(self, label: str, pairs: list[tuple], tol: float) -> None:
        worst, ok = 0.0, True
        for dax_value, sql_value in pairs:
            a, b = as_float(dax_value), as_float(sql_value)
            if a is None or b is None:
                ok &= a is None and b is None
                continue
            diff = abs(a - b)
            worst = max(worst, diff)
            ok &= diff <= tol
        self.rows.append((label, len(pairs), worst, ok))


def compare(dax: dict, sql: dict) -> tuple[Comparison, list[str]]:
    c = Comparison()
    by_year = {int(r["Ano"]): r for r in dax["anual"]}
    sql_year = {r["ano"]: r for r in sql["anual"]}
    years = sorted(sql_year)
    for field, sql_field, tol, label in [
        ("receita", "receita_liquida", MONEY_TOL, "Receita Líquida por ano"),
        ("margem", "margem_pct", RATIO_TOL, "Margem % por ano"),
        ("yoy", "yoy_pct", RATIO_TOL, "Receita Líquida YoY % por ano"),
        ("pedidos", "pedidos", 0, "Pedidos por ano"),
        ("ticket", "ticket_medio", MONEY_TOL, "Ticket Médio por ano"),
        ("clientes", "clientes_ativos", 0, "Clientes Ativos por ano"),
        ("meta", "meta", MONEY_TOL, "Meta por ano"),
        ("atingimento", "atingimento", 1e-9, "% Atingimento por ano"),
        ("devolucao", "devolucao", 1e-9, "Taxa de Devolução por ano"),
        ("atraso", "atraso", 1e-9, "Atraso Médio (dias) por ano"),
    ]:
        c.check(label, [(by_year[y].get(field), sql_year[y][sql_field]) for y in years], tol)

    month_dax = {int(r["Ano Mês Nº"]): r for r in dax["mensal"]}
    month_sql = {r["ano_mes"]: r for r in sql["mensal"]}
    months = sorted(month_sql)
    c.check("Receita Líquida por mês (36 meses)",
            [(month_dax[k]["receita"], month_sql[k]["receita_liquida"]) for k in months], MONEY_TOL)
    c.check("Margem % por mês", [(month_dax[k]["margem"], month_sql[k]["margem_pct"]) for k in months], RATIO_TOL)
    c.check("YoY % por mês", [(month_dax[k]["yoy"], month_sql[k]["yoy_pct"]) for k in months], RATIO_TOL)
    c.check("Clientes Ativos por mês", [(month_dax[k]["ativos"], month_sql[k]["clientes_ativos"]) for k in months], 0)
    c.check("Clientes Novos por mês", [(month_dax[k]["novos"], month_sql[k]["clientes_novos"]) for k in months], 0)
    c.check("Clientes Perdidos por mês",
            [(month_dax[k]["perdidos"], month_sql[k]["clientes_perdidos"]) for k in months], 0)

    rep_dax = {(r["Vendedor"], int(r["Ano"])): r for r in dax["vendedor_ano"]}
    rep_sql = [r for r in sql["vendedor_ano"]]
    c.check("Meta por vendedor e ano", [(rep_dax[(r["vendedor"], r["ano"])]["meta"], r["meta"]) for r in rep_sql],
            MONEY_TOL)
    c.check("Realizado por vendedor e ano",
            [(rep_dax[(r["vendedor"], r["ano"])]["realizado"], r["realizado"]) for r in rep_sql], MONEY_TOL)
    c.check("% Atingimento por vendedor e ano",
            [(rep_dax[(r["vendedor"], r["ano"])]["atingimento"], r["atingimento"]) for r in rep_sql], 1e-9)
    c.check("Metas mensais batidas por vendedor e ano",
            [(rep_dax[(r["vendedor"], r["ano"])]["batidas"], r["meses_na_meta"]) for r in rep_sql], 0)

    reg_dax = {(r["Região"], int(r["Ano"])): r for r in dax["regiao_ano"]}
    c.check("Receita Líquida por região e ano",
            [(reg_dax[(r["regiao"], r["ano"])]["receita"], r["receita_liquida"]) for r in sql["regiao_ano"]],
            MONEY_TOL)
    c.check("YoY % por região e ano",
            [(reg_dax[(r["regiao"], r["ano"])]["yoy"], r["yoy_pct"]) for r in sql["regiao_ano"]], RATIO_TOL)

    abc_dax = {r["Produto"]: r for r in dax["abc"]}
    c.check("% acumulado ABC por produto, em tabela com a categoria (104)",
            [(abc_dax[r["produto"]]["acumulado"], r["pct_acumulado"]) for r in sql["abc"]], 2e-6)
    same_class = sum(abc_dax[r["produto"]]["classe"] == r["classe_abc"] for r in sql["abc"])
    c.rows.append(("Classe ABC por produto (104)", len(sql["abc"]), float(len(sql["abc"]) - same_class),
                   same_class == len(sql["abc"])))
    c.check("Produtos classe A / % da receita na classe A",
            [(dax["abc_resumo"][0]["produtos_a"], sql["abc_resumo"][0]["produtos_a"]),
             (dax["abc_resumo"][0]["receita_a"], sql["abc_resumo"][0]["receita_a"])], RATIO_TOL)

    sample = ["| Ano | Receita líquida (DAX) | Receita líquida (SQL) | Margem % (DAX / SQL) | YoY % (DAX / SQL) "
              "| % Atingimento (DAX / SQL) |", "|---|---:|---:|---|---|---|"]
    for y in years:
        d, s = by_year[y], sql_year[y]
        yoy_d = "—" if d.get("yoy") is None else f"{as_float(d['yoy']):.4%}"
        yoy_s = "—" if s["yoy_pct"] is None else f"{as_float(s['yoy_pct']):.2%}"
        sample.append(f"| {y} | {as_float(d['receita']):,.2f} | {as_float(s['receita_liquida']):,.2f} | "
                      f"{as_float(d['margem']):.4%} / {as_float(s['margem_pct']):.2%} | {yoy_d} / {yoy_s} | "
                      f"{as_float(d['atingimento']):.4%} / {as_float(s['atingimento']):.4%} |")
    return c, sample


def write_report(c: Comparison, sample: list[str]) -> None:
    passed = sum(ok for *_, ok in c.rows)
    lines = [
        "# Validação das medidas DAX contra o SQL",
        "",
        f"Gerado por `scripts/validate_dax.py` em {datetime.now():%d/%m/%Y %H:%M}: as medidas foram consultadas no",
        "modelo aberto no Power BI Desktop (instância local do Analysis Services, via ADOMD.NET) e comparadas",
        "com as views do PostgreSQL carregadas a partir dos mesmos CSV gold. Dados de demonstração.",
        "",
        f"**{passed} de {len(c.rows)} comparações iguais dentro da tolerância** "
        f"(valores em R$: {MONEY_TOL}; percentuais das views, arredondados em 4 casas: {RATIO_TOL}).",
        "",
        "| Comparação | Itens | Maior diferença | Resultado |",
        "|---|---:|---:|---|",
    ]
    lines += [f"| {label} | {n} | {worst:.6g} | {'OK' if ok else 'DIVERGENTE'} |" for label, n, worst, ok in c.rows]
    lines += ["", "## Fechamento anual", "", *sample, ""]
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dsn", default=os.environ.get("DATABASE_URL"))
    args = parser.parse_args()
    if not args.dsn:
        parser.error("informe --dsn ou DATABASE_URL")
    comparison, sample = compare(run_dax(), run_sql(args.dsn))
    write_report(comparison, sample)
    for label, n, worst, ok in comparison.rows:
        print(f"{'OK ' if ok else 'ERR'} {label}: {n} itens, maior diferença {worst:.6g}")
    return 0 if all(ok for *_, ok in comparison.rows) else 1


if __name__ == "__main__":
    sys.exit(main())
