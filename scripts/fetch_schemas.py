"""Baixa (e versiona em powerbi/schemas) os JSON Schemas oficiais usados pelos arquivos do PBIP.

    python scripts/fetch_schemas.py

Lê o ``$schema`` de cada arquivo JSON do projeto Power BI, baixa o schema do repositório
github.com/microsoft/json-schemas e segue as referências ``$ref`` para outros arquivos. Os testes
validam offline contra essas cópias.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
POWERBI = ROOT / "powerbi"
SCHEMA_DIR = POWERBI / "schemas"
URL_PREFIX = "https://developer.microsoft.com/json-schemas/"
RAW_PREFIX = "https://raw.githubusercontent.com/microsoft/json-schemas/main/"
PBIP_SUFFIXES = {".json", ".pbir", ".pbism", ".pbip", ".platform"}


def project_files() -> list[Path]:
    return sorted(p for p in POWERBI.rglob("*") if p.is_file() and (p.suffix in PBIP_SUFFIXES or p.name == ".platform")
                  and SCHEMA_DIR not in p.parents and "theme" not in p.parts and "StaticResources" not in p.parts)


def local_path(url: str) -> Path:
    if not url.startswith(URL_PREFIX):
        raise ValueError(f"URL de schema fora do repositório oficial: {url}")
    return SCHEMA_DIR / url[len(URL_PREFIX):]


def _refs(node) -> set[str]:
    found: set[str] = set()
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str) and not ref.startswith("#"):
            found.add(ref.split("#", 1)[0])
        for value in node.values():
            found |= _refs(value)
    elif isinstance(node, list):
        for value in node:
            found |= _refs(value)
    return found


def fetch(url: str, seen: set[str]) -> None:
    if url in seen:
        return
    seen.add(url)
    target = local_path(url)
    raw_url = RAW_PREFIX + url[len(URL_PREFIX):]
    with urllib.request.urlopen(raw_url, timeout=30) as resp:  # noqa: S310 - URL fixa do GitHub
        body = resp.read()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(body)
    for ref in _refs(json.loads(body)):
        fetch(urljoin(url, ref), seen)


def main() -> int:
    urls = {json.loads(p.read_text(encoding="utf-8"))["$schema"] for p in project_files()}
    seen: set[str] = set()
    for url in sorted(urls):
        fetch(url, seen)
    print(f"{len(seen)} schemas em {SCHEMA_DIR.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
