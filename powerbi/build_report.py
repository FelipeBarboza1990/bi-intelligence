"""Gera o relatório Power BI em formato PBIR (pasta ``BI Comercial.Report``) e o arquivo ``.pbip``.

    python powerbi/build_report.py

Cada página e visual é descrito em Python e serializado no JSON do PBIR. Os campos usados são
conferidos contra ``model_spec.py`` antes de escrever (um nome errado falha aqui, não no Desktop).
"""

from __future__ import annotations

import json
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import model_spec as spec  # noqa: E402
from build_model import tag, write  # noqa: E402

REPORT_DIR = HERE / f"{spec.MODEL_NAME}.Report"
PBIP_PATH = HERE / f"{spec.MODEL_NAME}.pbip"
BASE_THEME_SOURCE = HERE / "theme" / "CY24SU10.json"
THEME_FILE = "TemaSolFluminense.json"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
S_VISUAL = SCHEMA + "item/report/definition/visualContainer/2.7.0/schema.json"
S_PAGE = SCHEMA + "item/report/definition/page/2.1.0/schema.json"
S_PAGES = SCHEMA + "item/report/definition/pagesMetadata/1.0.0/schema.json"
S_REPORT = SCHEMA + "item/report/definition/report/3.2.0/schema.json"
S_VERSION = SCHEMA + "item/report/definition/versionMetadata/1.0.0/schema.json"
S_PBIR = SCHEMA + "item/report/definitionProperties/2.0.0/schema.json"
S_PLATFORM = SCHEMA + "gitIntegration/platformProperties/2.0.0/schema.json"
S_PBIP = SCHEMA + "pbip/pbipProperties/1.0.0/schema.json"

PAGE_W, PAGE_H = 1280, 720
NAVY, TEAL, AMBER, CORAL, SLATE, SKY = "#1B3A5C", "#1F8A70", "#F2A541", "#D1495B", "#5C6B7A", "#7FB3D5"
TEXT, MUTED = "#1F2933", "#5C6B7A"
CSS_FONT = "'Segoe UI', wf_segoe-ui_normal, helvetica, arial, sans-serif"
CSS_FONT_BOLD = "'Segoe UI Semibold', wf_segoe-ui_semibold, helvetica, arial, sans-serif"
FONT_BOLD = "'" + CSS_FONT_BOLD.replace("'", "''") + "'"  # mesma fonte, como literal de expressão PBIR
DEMO_NOTE = "Dados de demonstração · Distribuidora Sol Fluminense (empresa fictícia) · jan/2024 a dez/2026"
DEFAULT_YEAR = 2026

MODEL = spec.model_index()


# ---------------------------------------------------------------- expressões PBIR
def lit(value: str) -> dict:
    return {"expr": {"Literal": {"Value": value}}}


def text(value: str) -> dict:
    return lit("'" + value.replace("'", "''") + "'")


def num(value: float) -> dict:
    return lit(f"{value}D")


def boolean(value: bool) -> dict:
    return lit("true" if value else "false")


def solid(hex_color: str) -> dict:
    return {"solid": {"color": text(hex_color)}}


def props(**kwargs: Any) -> list[dict]:
    return [{"properties": kwargs}]


@dataclass(frozen=True)
class Field:
    entity: str
    prop: str
    measure: bool

    def __post_init__(self) -> None:
        if self.measure:
            if self.prop not in MODEL.measures:
                raise KeyError(f"Medida inexistente no modelo: {self.prop}")
        elif self.prop not in MODEL.columns.get(self.entity, set()):
            raise KeyError(f"Coluna inexistente no modelo: {self.entity}[{self.prop}]")

    @property
    def ref(self) -> str:
        return f"{self.entity}.{self.prop}"

    def expr(self) -> dict:
        kind = "Measure" if self.measure else "Column"
        return {kind: {"Expression": {"SourceRef": {"Entity": self.entity}}, "Property": self.prop}}


def m(name: str) -> Field:
    return Field(spec.MEASURE_TABLE, name, True)


def col(table: str, name: str) -> Field:
    return Field(table, name, False)


def projection(f: Field, label: str | None = None, active: bool | None = None) -> dict:
    p: dict[str, Any] = {"field": f.expr(), "queryRef": f.ref, "nativeQueryRef": f.prop}
    if label:
        p["displayName"] = label
    if active is not None:
        p["active"] = active
    return p


# ---------------------------------------------------------------- visuais
@dataclass
class Visual:
    name: str
    vtype: str
    box: tuple[int, int, int, int]
    query: dict | None = None
    objects: dict | None = None
    container: dict | None = None
    z: int = 0

    def to_json(self, tab_order: int) -> dict:
        x, y, w, h = self.box
        visual: dict[str, Any] = {"visualType": self.vtype}
        if self.query:
            visual["query"] = self.query
        if self.objects:
            visual["objects"] = self.objects
        if self.container:
            visual["visualContainerObjects"] = self.container
        visual["drillFilterOtherVisuals"] = True
        return {
            "$schema": S_VISUAL,
            "name": self.name,
            "position": {"x": x, "y": y, "z": self.z or tab_order * 100, "height": h, "width": w,
                         "tabOrder": tab_order * 100},
            "visual": visual,
        }


def title(label: str) -> dict:
    return {"title": props(show=boolean(True), text=text(label))}


def sort(f: Field, descending: bool) -> dict:
    return {"sort": [{"field": f.expr(), "direction": "Descending" if descending else "Ascending"}],
            "isDefaultSort": True}


def textbox(name: str, box, heading: str, subtitle: str | None = None) -> Visual:
    paragraphs = [{"textRuns": [{"value": heading, "textStyle": {"fontFamily": CSS_FONT_BOLD, "fontSize": "18pt",
                                                                  "color": NAVY}}]}]
    if subtitle:
        paragraphs.append({"textRuns": [{"value": subtitle, "textStyle": {"fontFamily": CSS_FONT, "fontSize": "9pt",
                                                                           "color": MUTED}}]})
    return Visual(name, "textbox", box, objects={"general": props(paragraphs=paragraphs)},
                  container={"title": props(show=boolean(False)), "background": props(show=boolean(False)),
                             "border": props(show=boolean(False))})


def slicer(name: str, box, f: Field, header: str, selected: int | None = None) -> Visual:
    general: dict[str, Any] = {}
    if selected is not None:
        general["filter"] = {"filter": {
            "Version": 2,
            "From": [{"Name": "s", "Entity": f.entity, "Type": 0}],
            "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "s"}}, "Property": f.prop}}],
                "Values": [[{"Literal": {"Value": f"{selected}L"}}]],
            }}}],
        }}
    objects = {
        "data": props(mode=text("Dropdown")),
        "header": props(show=boolean(True), text=text(header), fontColor=solid(MUTED), textSize=num(9)),
        "items": props(background=solid("#FFFFFF"), textSize=num(10)),
        "general": [{"properties": general}],
    }
    query = {"queryState": {"Values": {"projections": [projection(f, active=True)]}}}
    return Visual(name, "slicer", box, query=query, objects=objects, container={"title": props(show=boolean(False))})


MEASURE_FORMATS = {measure.name: measure.fmt for measure in spec.MEASURES}
THOUSANDS = {"Devoluções", "Valor Vencido em Aberto", "Gap para a Meta"}


def card_units(measure: str) -> tuple[int, int] | None:
    """(unidade de exibição, casas decimais) do cartão: milhões para receita, sem unidade para contagens."""
    fmt = MEASURE_FORMATS[measure]
    if measure in THOUSANDS:
        return 1000, 1 if measure != "Gap para a Meta" else 0
    if fmt == spec.MONEY:
        return 1000000, 2
    if fmt == spec.MONEY_2:
        return 1, 2
    if fmt in (spec.INTEGER, "+#,0;-#,0;0"):
        return 1, 0
    return None


def card(name: str, box, measure: str, label: str | None = None) -> Visual:
    f = m(measure)
    label_props: dict[str, Any] = {"color": solid(NAVY), "fontSize": num(20), "fontFamily": lit(FONT_BOLD)}
    units = card_units(measure)
    if units:
        label_props["labelDisplayUnits"] = num(units[0])
        label_props["labelPrecision"] = lit(f"{units[1]}L")
    return Visual(name, "card", box,
                  query={"queryState": {"Values": {"projections": [projection(f, label or measure)]}}},
                  objects={"labels": [{"properties": label_props}],
                           "categoryLabels": props(show=boolean(True), color=solid(MUTED), fontSize=num(10))},
                  container={"title": props(show=boolean(False))})


def chart(name: str, vtype: str, box, heading: str, category: Field, values: list[tuple[str, str | None]],
          line_values: list[tuple[str, str | None]] | None = None, sort_by: Field | None = None,
          descending: bool = False, labels: bool = False, colors: list[str] | None = None,
          extra_objects: dict | None = None) -> Visual:
    state: dict[str, Any] = {
        "Category": {"projections": [projection(category, active=True)]},
        "Y": {"projections": [projection(m(v), lbl) for v, lbl in values]},
    }
    if line_values:
        state["Y2"] = {"projections": [projection(m(v), lbl) for v, lbl in line_values]}
    query: dict[str, Any] = {"queryState": state}
    query["sortDefinition"] = sort(sort_by or category, descending)
    many_series = len(values) + len(line_values or []) > 1
    objects: dict[str, Any] = {
        "legend": props(show=boolean(many_series or vtype == "donutChart"), position=text("Top")),
        "categoryAxis": props(showAxisTitle=boolean(False)),
        "valueAxis": props(showAxisTitle=boolean(False), secShowAxisTitle=boolean(False)),
    }
    if vtype in ("clusteredBarChart", "barChart"):
        objects["categoryAxis"] = props(showAxisTitle=boolean(False), maxMarginFactor=num(40))
        if labels:
            objects["valueAxis"] = props(show=boolean(False), showAxisTitle=boolean(False))
    if labels:
        objects["labels"] = props(show=boolean(True), fontSize=num(8))
    if colors:
        # primeira série: cor padrão do visual (sem seletor); demais: seletor pela medida
        series = [v for v, _ in values] + [v for v, _ in (line_values or [])]
        fills = [{"properties": {"fill": solid(colors[0])}}]
        fills += [{"properties": {"fill": solid(color)}, "selector": {"metadata": m(s).ref}}
                  for s, color in zip(series[1:], colors[1:], strict=False)]
        objects["dataPoint"] = fills
    if extra_objects:
        objects.update(extra_objects)
    return Visual(name, vtype, box, query=query, objects=objects, container=title(heading))


def table(name: str, box, heading: str, fields: list[tuple[Field, str | None]], sort_by: Field) -> Visual:
    query = {"queryState": {"Values": {"projections": [projection(f, lbl) for f, lbl in fields]}},
             "sortDefinition": sort(sort_by, True)}
    objects = {"grid": props(textSize=num(9)), "columnHeaders": props(fontSize=num(9), bold=boolean(True))}
    return Visual(name, "tableEx", box, query=query, objects=objects, container=title(heading))


# ---------------------------------------------------------------- páginas
@dataclass
class Page:
    name: str
    display: str
    subtitle: str
    visuals: list[Visual] = field(default_factory=list)


ANO = col("Calendário", "Ano")
MES_ANO = col("Calendário", "Mês/Ano")
MARGIN_X = 24
GAP = 12


def kpi_row(prefix: str, items: list[tuple[str, str]], y: int = 100, h: int = 92) -> list[Visual]:
    n = len(items)
    width = (PAGE_W - 2 * MARGIN_X - (n - 1) * GAP) // n
    return [card(f"{prefix}_kpi_{i + 1}", (MARGIN_X + i * (width + GAP), y, width, h), measure, label)
            for i, (measure, label) in enumerate(items)]


def header(prefix: str, page: Page, slicers: list[tuple[Field, str, int | None]]) -> list[Visual]:
    visuals = [textbox(f"{prefix}_titulo", (MARGIN_X, 10, 640, 76), page.display, page.subtitle)]
    width = 170
    x = PAGE_W - MARGIN_X - len(slicers) * width - (len(slicers) - 1) * GAP
    for i, (f, label, selected) in enumerate(slicers):
        visuals.append(slicer(f"{prefix}_filtro_{i + 1}", (x + i * (width + GAP), 10, width, 76), f, label, selected))
    return visuals


def page_executive() -> Page:
    p = Page("visao_executiva", "Visão Executiva",
             "Receita, margem e pedidos contra o ano anterior. " + DEMO_NOTE)
    p.visuals += header("exec", p, [(ANO, "Ano", DEFAULT_YEAR), (col("Município", "Região"), "Região", None),
                                    (col("Produto", "Categoria"), "Categoria", None)])
    p.visuals += kpi_row("exec", [("Receita Líquida", None), ("Receita Líquida YoY %", "Receita vs ano anterior"),
                                  ("Margem %", None), ("Variação da Margem (p.p.)", "Margem vs ano anterior"),
                                  ("Pedidos", None), ("Ticket Médio", None)])
    p.visuals += [
        chart("exec_receita_mensal", "lineClusteredColumnComboChart", (24, 204, 820, 248),
              "Receita líquida mensal × ano anterior", MES_ANO, [("Receita Líquida", None)],
              [("Receita Líquida Ano Anterior", "Ano anterior")], colors=[NAVY, AMBER]),
        chart("exec_receita_categoria", "clusteredBarChart", (856, 204, 400, 248), "Receita líquida por categoria",
              col("Produto", "Categoria"), [("Receita Líquida", None)], sort_by=m("Receita Líquida"),
              descending=True, labels=True, colors=[NAVY]),
        chart("exec_margem_mensal", "lineChart", (24, 464, 404, 240), "Margem % mensal × ano anterior", MES_ANO,
              [("Margem %", None), ("Margem % Ano Anterior", "Ano anterior")], colors=[TEAL, AMBER]),
        chart("exec_pedidos_ticket", "lineClusteredColumnComboChart", (440, 464, 404, 240),
              "Pedidos e ticket médio por mês", MES_ANO, [("Pedidos", None)], [("Ticket Médio", None)],
              colors=[SKY, NAVY]),
        chart("exec_receita_regiao", "clusteredBarChart", (856, 464, 400, 240), "Receita líquida por região",
              col("Município", "Região"), [("Receita Líquida", None)], sort_by=m("Receita Líquida"),
              descending=True, labels=True, colors=[TEAL]),
    ]
    return p


def page_products() -> Page:
    p = Page("produtos_curva_abc", "Produtos & Curva ABC",
             "Quais produtos e categorias puxam a receita. " + DEMO_NOTE)
    p.visuals += header("prod", p, [(ANO, "Ano", DEFAULT_YEAR), (col("Produto", "Categoria"), "Categoria", None),
                                    (col("Produto", "Marca"), "Marca", None)])
    p.visuals += kpi_row("prod", [("Receita Líquida", None), ("Produtos Vendidos", None),
                                  ("Produtos Classe A", None), ("% Receita Classe A", None),
                                  ("Margem %", None), ("% Receita em Promoção", None)])
    produto = col("Produto", "Produto")
    p.visuals += [
        chart("prod_pareto", "lineClusteredColumnComboChart", (24, 204, 820, 260),
              "Curva ABC (Pareto): receita por produto e % acumulado", produto, [("Receita Líquida", None)],
              [("% Acumulado ABC", None)], sort_by=m("Receita Líquida"), descending=True, colors=[NAVY, CORAL]),
        chart("prod_categoria", "donutChart", (856, 204, 400, 260), "Participação por categoria",
              col("Produto", "Categoria"), [("Receita Líquida", None)], sort_by=m("Receita Líquida"),
              descending=True, extra_objects={"labels": props(show=boolean(True),
                                                              labelStyle=text("Category, percent of total"))}),
        table("prod_tabela", (24, 476, 820, 228), "Ranking de produtos", [
            (produto, None), (col("Produto", "Categoria"), None), (m("Receita Líquida"), None),
            (m("Participação na Receita"), "Participação"), (m("% Acumulado ABC"), "% acumulado"),
            (m("Classe ABC"), "Classe"), (m("Margem %"), None), (m("Taxa de Devolução"), "Devolução"),
        ], m("Receita Líquida")),
        chart("prod_margem_subcategoria", "clusteredBarChart", (856, 476, 400, 228), "Margem % por subcategoria",
              col("Produto", "Subcategoria"), [("Margem %", None)], sort_by=m("Margem %"), descending=True,
              labels=True, colors=[TEAL]),
    ]
    return p


def page_customers() -> Page:
    p = Page("clientes", "Clientes", "Base ativa, aquisição, churn e ticket. " + DEMO_NOTE)
    p.visuals += header("cli", p, [(ANO, "Ano", DEFAULT_YEAR), (col("Município", "Região"), "Região", None),
                                   (col("Cliente", "Segmento"), "Segmento", None)])
    p.visuals += kpi_row("cli", [("Clientes Ativos", None), ("Clientes Novos", None), ("Clientes Perdidos", None),
                                 ("Saldo de Clientes", None), ("Receita por Cliente", None),
                                 ("Clientes em Risco", "Em risco hoje (61-90 dias)")])
    p.visuals += [
        chart("cli_novos_perdidos", "clusteredColumnChart", (24, 204, 620, 248), "Clientes novos × perdidos por mês",
              MES_ANO, [("Clientes Novos", "Novos"), ("Clientes Perdidos", "Perdidos")], colors=[TEAL, CORAL]),
        chart("cli_ativos", "lineClusteredColumnComboChart", (656, 204, 600, 248),
              "Clientes ativos e recorrentes por mês", MES_ANO, [("Clientes Recorrentes", "Recorrentes")],
              [("Clientes Ativos", "Ativos")], colors=[SKY, NAVY]),
        chart("cli_segmento", "clusteredBarChart", (24, 464, 404, 240), "Receita por cliente por segmento",
              col("Cliente", "Segmento"), [("Receita por Cliente", None)], sort_by=m("Receita por Cliente"),
              descending=True, labels=True, colors=[NAVY]),
        table("cli_top", (440, 464, 816, 240), "Clientes por receita líquida", [
            (col("Cliente", "Cliente"), None), (col("Cliente", "Segmento"), None),
            (col("Cliente", "Status do Cliente"), "Status hoje"), (m("Receita Líquida"), None),
            (m("Pedidos"), None), (m("Ticket Médio"), None), (m("Margem %"), None),
        ], m("Receita Líquida")),
    ]
    return p


def page_sales_team() -> Page:
    p = Page("equipe_comercial", "Equipe Comercial", "Meta × realizado por vendedor e mês. " + DEMO_NOTE)
    p.visuals += header("eq", p, [(ANO, "Ano", DEFAULT_YEAR), (col("Vendedor", "Equipe"), "Equipe", None)])
    p.visuals += kpi_row("eq", [("Meta", None), ("Receita Líquida", "Realizado (receita líquida)"),
                                ("% Atingimento", None), ("Gap para a Meta", None),
                                ("% Metas Batidas", "% metas mensais batidas"), ("Vendedores na Meta", None)])
    vendedor = col("Vendedor", "Vendedor")
    matrix_query = {
        "queryState": {
            "Rows": {"projections": [projection(vendedor, active=True)]},
            "Columns": {"projections": [projection(col("Calendário", "Mês Abrev"), active=True)]},
            "Values": {"projections": [projection(m("% Atingimento"))]},
        },
        "sortDefinition": sort(vendedor, False),
    }
    matrix_objects = {
        "values": [
            {"properties": {"fontSize": num(9)}},
            {"properties": {"backColor": {"solid": {"color": {"expr": m("Cor do Atingimento").expr()}}}},
             "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}],
                          "metadata": m("% Atingimento").ref}},
        ],
        "columnHeaders": props(fontSize=num(9), bold=boolean(True)),
        "rowHeaders": props(fontSize=num(9)),
    }
    p.visuals += [
        Visual("eq_matriz_atingimento", "pivotTable", (24, 204, 1232, 280), query=matrix_query,
               objects=matrix_objects,
               container=title("% de atingimento da meta por mês (verde: meta batida; amarelo: 90% a 99%; "
                               "vermelho: abaixo de 90%)")),
        chart("eq_meta_realizado", "clusteredBarChart", (24, 496, 404, 208), "Meta × realizado por vendedor",
              vendedor, [("Receita Líquida", "Realizado"), ("Meta", None)], sort_by=m("Receita Líquida"),
              descending=True, colors=[NAVY, SLATE]),
        chart("eq_mensal", "lineClusteredColumnComboChart", (440, 496, 404, 208), "Meta × realizado da equipe por mês",
              MES_ANO, [("Receita Líquida", "Realizado")], [("Meta", None)], colors=[NAVY, AMBER]),
        chart("eq_ranking", "clusteredBarChart", (856, 496, 400, 208), "% de atingimento por vendedor", vendedor,
              [("% Atingimento", None)], sort_by=m("% Atingimento"), descending=True, labels=True, colors=[TEAL]),
    ]
    return p


def page_regional() -> Page:
    p = Page("regional_devolucoes", "Regional, Devoluções & Recebimentos",
             "Desempenho por região, devoluções e atrasos de pagamento. " + DEMO_NOTE)
    p.visuals += header("reg", p, [(ANO, "Ano", DEFAULT_YEAR), (col("Município", "Região"), "Região", None)])
    p.visuals += kpi_row("reg", [("Receita Líquida YoY %", "Receita vs ano anterior"), ("Devoluções", None),
                                 ("Taxa de Devolução", None), ("Atraso Médio (dias)", None),
                                 ("% Pagos com Atraso", None), ("Valor Vencido em Aberto", None)])
    p.visuals += [
        table("reg_municipios", (24, 204, 620, 268), "Desempenho por município", [
            (col("Município", "Região"), None), (col("Município", "Município"), None),
            (m("Receita Líquida"), None), (m("Receita Líquida YoY %"), "YoY %"), (m("Clientes Ativos"), "Clientes"),
            (m("Ticket Médio"), None), (m("Taxa de Devolução"), "Devolução"),
        ], m("Receita Líquida")),
        chart("reg_regiao_ano_anterior", "clusteredBarChart", (656, 204, 600, 268),
              "Receita líquida por região × ano anterior", col("Município", "Região"),
              [("Receita Líquida", None), ("Receita Líquida Ano Anterior", "Ano anterior")],
              sort_by=m("Receita Líquida"), descending=True, colors=[NAVY, AMBER]),
        chart("reg_devolucoes_mensal", "lineClusteredColumnComboChart", (24, 484, 404, 220),
              "Devoluções e taxa de devolução por mês", MES_ANO, [("Devoluções", None)],
              [("Taxa de Devolução", None)], colors=[CORAL, NAVY]),
        chart("reg_devolucoes_motivo", "clusteredBarChart", (440, 484, 404, 220), "Devoluções por motivo",
              col("Devoluções", "Motivo"), [("Devoluções", None)], sort_by=m("Devoluções"), descending=True,
              labels=True, colors=[CORAL]),
        chart("reg_atraso_mensal", "lineClusteredColumnComboChart", (856, 484, 400, 220),
              "Atraso médio (dias) e % pagos com atraso", MES_ANO, [("Atraso Médio (dias)", None)],
              [("% Pagos com Atraso", None)], colors=[AMBER, NAVY]),
    ]
    return p


PAGES = (page_executive, page_products, page_customers, page_sales_team, page_regional)


# ---------------------------------------------------------------- arquivos
def theme() -> dict:
    return {
        "name": "Sol Fluminense",
        "dataColors": [NAVY, TEAL, AMBER, CORAL, SKY, SLATE, "#9C6ADE", "#3E92CC"],
        "background": "#FFFFFF",
        "foreground": TEXT,
        "tableAccent": NAVY,
        "good": TEAL,
        "neutral": AMBER,
        "bad": CORAL,
        "maximum": NAVY,
        "center": SKY,
        "minimum": "#EAF2F8",
        "textClasses": {
            "callout": {"fontSize": 20, "fontFace": "Segoe UI Semibold", "color": NAVY},
            "title": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": TEXT},
            "header": {"fontSize": 10, "fontFace": "Segoe UI Semibold", "color": TEXT},
            "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": MUTED},
        },
        "visualStyles": {
            "*": {"*": {
                "background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
                "border": [{"show": True, "color": {"solid": {"color": "#DDE3EA"}}, "radius": 8}],
                "dropShadow": [{"show": False}],
                "title": [{"show": True, "fontColor": {"solid": {"color": TEXT}}, "fontSize": 11,
                           "fontFamily": "Segoe UI Semibold"}],
                "visualHeader": [{"show": True}],
            }},
            "page": {"*": {
                "background": [{"color": {"solid": {"color": "#F3F5F8"}}, "transparency": 0}],
                "outspace": [{"color": {"solid": {"color": "#F3F5F8"}}, "transparency": 0}],
            }},
            "textbox": {"*": {"background": [{"show": False}], "border": [{"show": False}],
                              "title": [{"show": False}]}},
            "tableEx": {"*": {"grid": [{"gridHorizontalColor": {"solid": {"color": "#EEF1F5"}}}]}},
        },
    }


def dump(path: Path, data: Any) -> None:
    write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def build(target: Path = REPORT_DIR, pbip: Path | None = PBIP_PATH) -> None:
    definition = target / "definition"
    if definition.exists():
        shutil.rmtree(definition)
    resources = target / "StaticResources"
    dump(target / ".platform", {
        "$schema": S_PLATFORM,
        "metadata": {"type": "Report", "displayName": spec.MODEL_NAME},
        "config": {"version": "2.0", "logicalId": tag("logical", "report")},
    })
    dump(target / "definition.pbir", {
        "$schema": S_PBIR,
        "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{spec.MODEL_NAME}.SemanticModel"}},
    })
    dump(definition / "version.json", {"$schema": S_VERSION, "version": "2.0.0"})
    base_theme = {"name": "CY24SU10", "reportVersionAtImport": {"visual": "1.8.95", "report": "2.0.95",
                                                                 "page": "1.3.95"}, "type": "SharedResources"}
    dump(definition / "report.json", {
        "$schema": S_REPORT,
        "themeCollection": {
            "baseTheme": base_theme,
            "customTheme": {"name": THEME_FILE, "reportVersionAtImport": {"visual": "2.7.0", "report": "3.2.0",
                                                                          "page": "2.1.0"},
                            "type": "RegisteredResources"},
        },
        "objects": {"outspacePane": props(expanded=boolean(False))},
        "resourcePackages": [
            {"name": "SharedResources", "type": "SharedResources",
             "items": [{"name": "CY24SU10", "path": "BaseThemes/CY24SU10.json", "type": "BaseTheme"}]},
            {"name": "RegisteredResources", "type": "RegisteredResources",
             "items": [{"name": THEME_FILE, "path": THEME_FILE, "type": "CustomTheme"}]},
        ],
        "settings": {
            "useStylableVisualContainerHeader": True,
            "defaultFilterActionIsDataFilter": True,
            "defaultDrillFilterOtherVisuals": True,
            "useEnhancedTooltips": True,
            "allowChangeFilterTypes": True,
            "exportDataMode": "AllowSummarized",
        },
    })
    pages = [factory() for factory in PAGES]
    dump(definition / "pages" / "pages.json", {"$schema": S_PAGES, "pageOrder": [p.name for p in pages],
                                                "activePageName": pages[0].name})
    for page in pages:
        page_dir = definition / "pages" / page.name
        dump(page_dir / "page.json", {"$schema": S_PAGE, "name": page.name, "displayName": page.display,
                                      "displayOption": "FitToPage", "height": PAGE_H, "width": PAGE_W})
        names = [v.name for v in page.visuals]
        if len(names) != len(set(names)):
            raise ValueError(f"Visuais com nome repetido na página {page.name}")
        for order, visual in enumerate(page.visuals, 1):
            x, y, w, h = visual.box
            if x < 0 or y < 0 or x + w > PAGE_W or y + h > PAGE_H:
                raise ValueError(f"{visual.name} sai da página ({visual.box})")
            dump(page_dir / "visuals" / visual.name / "visual.json", visual.to_json(order))
    shared = resources / "SharedResources" / "BaseThemes"
    shared.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BASE_THEME_SOURCE, shared / "CY24SU10.json")
    dump(resources / "RegisteredResources" / THEME_FILE, theme())
    if pbip is not None:
        dump(pbip, {"$schema": S_PBIP, "version": "1.0",
                    "artifacts": [{"report": {"path": f"{spec.MODEL_NAME}.Report"}}],
                    "settings": {"enableAutoRecovery": True}})


if __name__ == "__main__":
    build()
    print(f"Relatório gerado em {REPORT_DIR}")
