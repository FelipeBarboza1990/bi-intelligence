"""Validação do projeto Power BI (PBIP): JSON Schemas oficiais do PBIR, integridade do TMDL e
consistência entre relatório, modelo e CSV gold. Roda offline (schemas versionados em powerbi/schemas)."""

from __future__ import annotations

import csv
import filecmp
import json
import re
import sys
from functools import cache
from pathlib import Path

import pytest
from jsonschema import Draft7Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7

ROOT = Path(__file__).resolve().parent.parent
POWERBI = ROOT / "powerbi"
SCHEMAS = POWERBI / "schemas"
GOLD = ROOT / "data" / "gold"
MODEL_DIR = POWERBI / "BI Comercial.SemanticModel"
REPORT_DIR = POWERBI / "BI Comercial.Report"
DEFINITION = MODEL_DIR / "definition"
URL_PREFIX = "https://developer.microsoft.com/json-schemas/"

sys.path.insert(0, str(POWERBI))
import build_model  # noqa: E402
import build_report  # noqa: E402


def _retrieve(uri: str) -> Resource:
    path = SCHEMAS / uri.removeprefix(URL_PREFIX)
    if not uri.startswith(URL_PREFIX) or not path.exists():
        raise FileNotFoundError(f"Schema não versionado: {uri} (rode scripts/fetch_schemas.py)")
    return Resource.from_contents(json.loads(path.read_text(encoding="utf-8")), default_specification=DRAFT7)


REGISTRY = Registry(retrieve=_retrieve)


def pbip_json_files() -> list[Path]:
    files = [POWERBI / "BI Comercial.pbip"]
    for folder in (MODEL_DIR, REPORT_DIR):
        files += [p for p in folder.rglob("*") if p.is_file() and (p.suffix in {".json", ".pbir", ".pbism"}
                                                                  or p.name == ".platform")
                  and "StaticResources" not in p.parts]
    return sorted(files)


@pytest.mark.parametrize("path", pbip_json_files(), ids=lambda p: str(p.relative_to(POWERBI)))
def test_pbip_files_match_official_schema(path: Path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    schema = _retrieve(doc["$schema"]).contents
    errors = sorted(Draft7Validator(schema, registry=REGISTRY).iter_errors(doc), key=lambda e: list(e.path))
    assert not errors, "\n".join(f"{list(e.path)}: {e.message}" for e in errors[:5])


def test_report_has_five_pages_in_order():
    pages = json.loads((REPORT_DIR / "definition" / "pages" / "pages.json").read_text(encoding="utf-8"))
    order = pages["pageOrder"]
    assert len(order) == 5
    for name in order:
        page = json.loads((REPORT_DIR / "definition" / "pages" / name / "page.json").read_text(encoding="utf-8"))
        assert page["name"] == name
        visuals = list((REPORT_DIR / "definition" / "pages" / name / "visuals").iterdir())
        assert len(visuals) >= 8


def test_no_utf8_bom_in_project_files():
    for path in POWERBI.rglob("*"):
        if path.is_file() and path.suffix in {".json", ".tmdl", ".pbir", ".pbism", ".pbip"}:
            assert not path.read_bytes().startswith(b"\xef\xbb\xbf"), path


# ---------------------------------------------------------------- TMDL
NAME = r"('(?:[^']|'')+'|[^\s=']+)"


def _unquote(name: str) -> str:
    return name[1:-1].replace("''", "'") if name.startswith("'") else name


@cache
def tmdl_model() -> dict:
    """Leitura estrutural do TMDL: tabelas, colunas (com sourceColumn), medidas e expressões DAX."""
    tables: dict[str, dict] = {}
    for path in sorted((DEFINITION / "tables").glob("*.tmdl")):
        lines = path.read_text(encoding="utf-8").splitlines()
        table = None
        current_col = None
        current_measure = None
        for line in lines:
            if match := re.match(rf"^table {NAME}$", line):
                table = _unquote(match.group(1))
                tables[table] = {"columns": {}, "measures": {}, "csv": None, "file": path.name}
            elif match := re.match(rf"^\tcolumn {NAME}$", line):
                current_col, current_measure = _unquote(match.group(1)), None
                tables[table]["columns"][current_col] = None
            elif match := re.match(rf"^\tmeasure {NAME} =(.*)$", line):
                current_measure, current_col = _unquote(match.group(1)), None
                tables[table]["measures"][current_measure] = match.group(2).strip()
            elif re.match(r"^\t(partition|annotation) ", line):
                current_col = current_measure = None
            elif current_col and (match := re.match(r"^\t\tsourceColumn: (.+)$", line)):
                tables[table]["columns"][current_col] = match.group(1)
            elif current_measure and line.startswith("\t\t\t"):
                tables[table]["measures"][current_measure] += "\n" + line.strip()
            if match := re.search(r'PastaDados & "([^"]+\.csv)"', line):
                tables[table]["csv"] = match.group(1)
    return tables


def test_model_tmdl_references_every_table_file():
    model = (DEFINITION / "model.tmdl").read_text(encoding="utf-8")
    refs = {_unquote(n) for n in re.findall(rf"^ref table {NAME}$", model, flags=re.M)}
    assert refs == set(tmdl_model())


def test_tmdl_uses_tabs_and_has_no_standalone_comments():
    for path in DEFINITION.rglob("*.tmdl"):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.lstrip("\t")
            in_expression = line.startswith("\t\t\t")
            assert not stripped.startswith(" ") or in_expression, f"{path.name}:{number} indentado com espaço"
            assert not re.match(r"^\t{0,2}//[^/]", line), f"{path.name}:{number} comentário // fora de expressão"


def test_relationships_point_to_existing_columns():
    tables = tmdl_model()
    text = (DEFINITION / "relationships.tmdl").read_text(encoding="utf-8")
    ends = re.findall(rf"^\t(?:fromColumn|toColumn): {NAME}\.{NAME}$", text, flags=re.M)
    assert len(ends) == 2 * text.count("relationship ")
    for table, column in ends:
        assert _unquote(column) in tables[_unquote(table)]["columns"], f"{table}.{column}"


def test_source_columns_exist_in_gold_csv():
    for table, info in tmdl_model().items():
        if info["csv"] is None:
            continue
        with (GOLD / info["csv"]).open(encoding="utf-8") as fh:
            header = next(csv.reader(fh))
        sources = set(info["columns"].values())
        assert sources == set(header), f"{table}: {sources ^ set(header)}"


def test_dax_references_resolve():
    tables = tmdl_model()
    measures = {name for info in tables.values() for name in info["measures"]}
    for info in tables.values():
        for name, expression in info["measures"].items():
            for table, column in re.findall(r"('(?:[^']|'')+'|\b[A-Za-zÀ-ú_]+)\[([^\]]+)\]", expression):
                assert column in tables[_unquote(table)]["columns"], f"{name}: {table}[{column}]"
            bare = re.findall(r"(?<![\w'\]])\[([^\]@]+)\]", expression)
            for ref in bare:
                assert ref in measures, f"{name}: medida [{ref}] não existe"


# ---------------------------------------------------------------- relatório x modelo
def _fields(node, aliases=None):
    """Percorre um visual.json e devolve (tabela, campo, é_medida) de cada referência."""
    aliases = aliases or {}
    found = []
    if isinstance(node, dict):
        if isinstance(node.get("From"), list):
            aliases = {**aliases, **{f["Name"]: f["Entity"] for f in node["From"]}}
        for kind in ("Column", "Measure"):
            ref = node.get(kind)
            if isinstance(ref, dict) and "Property" in ref:
                source = ref["Expression"]["SourceRef"]
                entity = source.get("Entity") or aliases[source["Source"]]
                found.append((entity, ref["Property"], kind == "Measure"))
        for value in node.values():
            found += _fields(value, aliases)
    elif isinstance(node, list):
        for value in node:
            found += _fields(value, aliases)
    return found


def test_report_fields_exist_in_model():
    tables = tmdl_model()
    visuals = list((REPORT_DIR / "definition" / "pages").rglob("visual.json"))
    assert len(visuals) >= 40
    for path in visuals:
        for entity, prop, is_measure in _fields(json.loads(path.read_text(encoding="utf-8"))):
            bucket = "measures" if is_measure else "columns"
            assert prop in tables[entity][bucket], f"{path.parent.name}: {entity}.{prop}"


def test_queryrefs_match_their_fields():
    for path in (REPORT_DIR / "definition" / "pages").rglob("visual.json"):
        state = json.loads(path.read_text(encoding="utf-8"))["visual"].get("query", {}).get("queryState", {})
        for role in state.values():
            for proj in role["projections"]:
                ref = proj["field"].get("Column") or proj["field"].get("Measure")
                assert proj["queryRef"] == f'{ref["Expression"]["SourceRef"]["Entity"]}.{ref["Property"]}'


# ---------------------------------------------------------------- reprodutibilidade
def _assert_same_tree(generated: Path, committed: Path):
    gen = sorted(p.relative_to(generated) for p in generated.rglob("*") if p.is_file())
    com = sorted(p.relative_to(committed) for p in committed.rglob("*") if p.is_file() and ".pbi" not in p.parts)
    assert gen == com
    for rel in gen:
        assert filecmp.cmp(generated / rel, committed / rel, shallow=False), rel


def test_build_scripts_reproduce_committed_project(tmp_path):
    build_model.build(tmp_path / "model", catalog=tmp_path / "medidas.md")
    build_report.build(tmp_path / "report", pbip=tmp_path / "BI Comercial.pbip")
    _assert_same_tree(tmp_path / "model", MODEL_DIR)
    _assert_same_tree(tmp_path / "report", REPORT_DIR)
    assert filecmp.cmp(tmp_path / "BI Comercial.pbip", POWERBI / "BI Comercial.pbip", shallow=False)
    assert filecmp.cmp(tmp_path / "medidas.md", ROOT / "docs" / "medidas.md", shallow=False)
