"""Gera o modelo semântico do Power BI em TMDL (pasta ``BI Comercial.SemanticModel``) e o catálogo de medidas.

    python powerbi/build_model.py

Os lineageTags e ids dos relacionamentos são UUID v5 derivados dos nomes: rodar de novo gera
exatamente os mesmos arquivos (diff limpo no Git).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import model_spec as spec  # noqa: E402

NAMESPACE = uuid.UUID("6c1f4e0a-9a43-4f6e-9a55-3c1d2b7e8f10")
SEMANTIC_MODEL_DIR = HERE / f"{spec.MODEL_NAME}.SemanticModel"
CATALOG_PATH = HERE.parent / "docs" / "medidas.md"

M_TYPES = {"int": "Int64.Type", "text": "type text", "date": "type date", "money": "Currency.Type",
           "num": "type number"}
TMDL_TYPES = {"int": "int64", "text": "string", "date": "dateTime", "money": "decimal", "num": "double"}
SIMPLE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def tag(*parts: str) -> str:
    return str(uuid.uuid5(NAMESPACE, "/".join(parts)))


def q(name: str) -> str:
    """Nome TMDL: aspas simples quando há espaço, acento ou símbolo."""
    return name if SIMPLE_NAME.match(name) else "'" + name.replace("'", "''") + "'"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")  # sem BOM: o Desktop recusa arquivos com BOM


def dax_body(expression: str, depth: int) -> list[str]:
    lines = expression.strip("\n").splitlines()
    return ["\t" * depth + line if line.strip() else "" for line in lines]


def table_tmdl(t: spec.Table) -> str:
    out = [f"/// {t.description}", f"table {q(t.name)}", f"\tlineageTag: {tag('table', t.name)}"]
    if t.date_table:
        out.append("\tdataCategory: Time")
    out.append("")
    for col in t.columns:
        if col.description:
            out.append(f"\t/// {col.description}")
        out.append(f"\tcolumn {q(col.name)}")
        out.append(f"\t\tdataType: {TMDL_TYPES[col.kind]}")
        if col.hidden:
            out.append("\t\tisHidden")
        if col.key:
            out.append("\t\tisKey")
        if col.fmt:
            out.append(f"\t\tformatString: {col.fmt}")
        out.append(f"\t\tlineageTag: {tag('column', t.name, col.name)}")
        out.append(f"\t\tsummarizeBy: {col.summarize}")
        out.append(f"\t\tsourceColumn: {col.source}")
        if col.sort_by:
            out.append(f"\t\tsortByColumn: {q(col.sort_by)}")
        out.append("")
        out.append("\t\tannotation SummarizationSetBy = Automatic")
        if col.kind == "date":
            out.append("")
            out.append("\t\tannotation UnderlyingDateTimeDataType = Date")
        out.append("")
    out.append(f"\tpartition {q(t.name)} = m")
    out.append("\t\tmode: import")
    out.append("\t\tsource =")
    out.extend(dax_body(partition_m(t), 4))
    out.append("")
    out.append("\tannotation PBI_ResultType = Table")
    out.append("")
    return "\n".join(out)


def partition_m(t: spec.Table) -> str:
    types = ", ".join(f'{{"{col.source}", {M_TYPES[col.kind]}}}' for col in t.columns)
    steps = [
        "let",
        f'    Fonte = Csv.Document(File.Contents({spec.DATA_FOLDER_PARAMETER} & "{t.csv}"), '
        '[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "    Cabecalhos = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),",
    ]
    previous = "Cabecalhos"
    if t.nullable:
        cols = ", ".join(f'"{c}"' for c in t.nullable)
        steps.append(f'    VaziosComoNulo = Table.ReplaceValue({previous}, "", null, Replacer.ReplaceValue, '
                     f'{{{cols}}}),')
        previous = "VaziosComoNulo"
    steps.append(f'    Tipos = Table.TransformColumnTypes({previous}, {{{types}}}, "en-US")')
    steps += ["in", "    Tipos"]
    return "\n".join(steps)


def measures_tmdl() -> str:
    out = ["/// Tabela só de medidas, organizadas em pastas de exibição.", f"table {spec.MEASURE_TABLE}",
           f"\tlineageTag: {tag('table', spec.MEASURE_TABLE)}", ""]
    for m in spec.MEASURES:
        out.append(f"\t/// {m.description}")
        expr = m.expression.strip("\n")
        if "\n" in expr:
            out.append(f"\tmeasure {q(m.name)} =")
            out.extend(dax_body(expr, 3))
        else:
            out.append(f"\tmeasure {q(m.name)} = {expr}")
        if m.fmt:
            out.append(f"\t\tformatString: {m.fmt}")
        if m.hidden:
            out.append("\t\tisHidden")
        out.append(f"\t\tdisplayFolder: {m.folder}")
        out.append(f"\t\tlineageTag: {tag('measure', m.name)}")
        out.append("")
    out += [
        "\tcolumn Value",
        "\t\tdataType: int64",
        "\t\tisHidden",
        "\t\tformatString: 0",
        f"\t\tlineageTag: {tag('column', spec.MEASURE_TABLE, 'Value')}",
        "\t\tsummarizeBy: none",
        "\t\tisNameInferred",
        "\t\tsourceColumn: [Value]",
        "",
        "\t\tannotation SummarizationSetBy = Automatic",
        "",
        f"\tpartition {spec.MEASURE_TABLE} = calculated",
        "\t\tmode: import",
        "\t\tsource = {1}",
        "",
    ]
    return "\n".join(out)


def relationships_tmdl() -> str:
    out = []
    for r in spec.RELATIONSHIPS:
        out.append(f"relationship {tag('rel', r.from_table, r.from_column, r.to_table, r.to_column)}")
        if not r.active:
            out.append("\tisActive: false")
        out.append(f"\tfromColumn: {q(r.from_table)}.{q(r.from_column)}")
        out.append(f"\ttoColumn: {q(r.to_table)}.{q(r.to_column)}")
        out.append("")
    return "\n".join(out)


def model_tmdl() -> str:
    tables = [t.name for t in spec.TABLES] + [spec.MEASURE_TABLE]
    query_order = json.dumps([spec.DATA_FOLDER_PARAMETER, *[t.name for t in spec.TABLES]], ensure_ascii=False)
    out = [
        "model Model",
        "\tculture: pt-BR",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tdiscourageImplicitMeasures",
        "\tsourceQueryCulture: pt-BR",
        "\tdataAccessOptions",
        "\t\tlegacyRedirects",
        "\t\treturnErrorValuesAsNull",
        "",
        f"annotation PBI_QueryOrder = {query_order}",
        "",
        "annotation __PBI_TimeIntelligenceEnabled = 0",
        "",
        'annotation PBI_ProTooling = ["DevMode"]',
        "",
    ]
    out += [f"ref table {q(name)}" for name in tables]
    out.append("")
    return "\n".join(out)


def expressions_tmdl(data_folder: str) -> str:
    if not data_folder.endswith("\\"):
        raise ValueError("A pasta de dados deve terminar com barra invertida (\\)")
    value = data_folder.replace('"', '""')
    return "\n".join([
        "/// Pasta com os CSV da camada gold, terminando com barra invertida. Altere em Transformar dados >",
        "/// Editar parâmetros (ou aqui) para o caminho do seu clone: ...\\bi-intelligence\\data\\gold\\",
        f'expression {spec.DATA_FOLDER_PARAMETER} = "{value}" meta [IsParameterQuery=true, Type="Text", '
        "IsParameterQueryRequired=true]",
        f"\tlineageTag: {tag('expression', spec.DATA_FOLDER_PARAMETER)}",
        "",
        "\tannotation PBI_NavigationStepName = Navigation",
        "",
        "\tannotation PBI_ResultType = Text",
        "",
    ])


def build(target: Path = SEMANTIC_MODEL_DIR, catalog: Path | None = CATALOG_PATH,
          data_folder: str = spec.DEFAULT_DATA_FOLDER) -> None:
    definition = target / "definition"
    if definition.exists():
        shutil.rmtree(definition)
    write(target / ".platform", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/"
                   "schema.json",
        "metadata": {"type": "SemanticModel", "displayName": spec.MODEL_NAME},
        "config": {"version": "2.0", "logicalId": tag("logical", "semanticModel")},
    }, indent=2, ensure_ascii=False) + "\n")
    write(target / "definition.pbism", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/"
                   "1.0.0/schema.json",
        "version": "4.2",
        "settings": {},
    }, indent=2) + "\n")
    write(definition / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n\n")
    write(definition / "model.tmdl", model_tmdl())
    write(definition / "expressions.tmdl", expressions_tmdl(data_folder))
    write(definition / "relationships.tmdl", relationships_tmdl())
    for t in spec.TABLES:
        write(definition / "tables" / f"{t.name}.tmdl", table_tmdl(t))
    write(definition / "tables" / f"{spec.MEASURE_TABLE}.tmdl", measures_tmdl())
    if catalog is not None:
        write(catalog, measure_catalog())


def measure_catalog() -> str:
    lines = [
        "# Catálogo de medidas DAX",
        "",
        "Gerado por `powerbi/build_model.py` a partir de `powerbi/model_spec.py` (mesma fonte do TMDL).",
        "Todas as medidas ficam na tabela `Medidas`, agrupadas em pastas de exibição.",
        "",
    ]
    folder = None
    for m in spec.MEASURES:
        if m.folder != folder:
            folder = m.folder
            lines += [f"## {folder}", ""]
        lines += [f"### {m.name}", "", m.description, ""]
        if m.fmt:
            lines += [f"Formato: `{m.fmt}`", ""]
        lines += ["```dax", f"{m.name} =", m.expression.strip("\n"), "```", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pasta-dados", default=spec.DEFAULT_DATA_FOLDER,
                        help="valor inicial do parâmetro PastaDados (padrão: %(default)s)")
    args = parser.parse_args()
    folder = args.pasta_dados if args.pasta_dados.endswith("\\") else args.pasta_dados + "\\"
    build(data_folder=folder)
    print(f"Modelo gerado em {SEMANTIC_MODEL_DIR} (PastaDados = {folder})")
