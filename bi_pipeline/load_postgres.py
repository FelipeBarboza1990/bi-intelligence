"""Carga da camada gold no PostgreSQL: DDL, COPY dos CSV e views analíticas."""

from __future__ import annotations

import csv
import logging
from pathlib import Path

import psycopg
from psycopg import sql

from .config import GOLD_DIR, PROJECT_ROOT

log = logging.getLogger(__name__)

SQL_DIR = PROJECT_ROOT / "sql"
SCHEMA_FILE = SQL_DIR / "01_schema.sql"
VIEWS_FILE = SQL_DIR / "02_views.sql"
# Ordem de carga respeita as chaves estrangeiras
LOAD_ORDER = ("dim_calendario", "dim_municipio", "dim_vendedor", "dim_produto", "dim_cliente", "fato_vendas",
              "fato_devolucoes", "fato_metas", "fato_recebimentos")
SCHEMA = "bi"


def _copy_csv(cur: psycopg.Cursor, table: str, path: Path) -> int:
    with path.open(encoding="utf-8", newline="") as fh:
        header = next(csv.reader(fh))
        fh.seek(0)
        stmt = sql.SQL("COPY {}.{} ({}) FROM STDIN WITH (FORMAT csv, HEADER true, NULL '')").format(
            sql.Identifier(SCHEMA), sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, header)))
        with cur.copy(stmt) as copy:
            while chunk := fh.read(1 << 20):
                copy.write(chunk)
    return cur.rowcount


def load(dsn: str, gold_dir: Path = GOLD_DIR) -> dict[str, int]:
    """Recria o schema ``bi``, carrega todas as tabelas e cria as views. Retorna as linhas por tabela."""
    missing = [t for t in LOAD_ORDER if not (gold_dir / f"{t}.csv").exists()]
    if missing:
        raise FileNotFoundError(f"CSV gold ausentes em {gold_dir}: {', '.join(missing)}")
    counts: dict[str, int] = {}
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        for table in LOAD_ORDER:
            counts[table] = _copy_csv(cur, table, gold_dir / f"{table}.csv")
            log.info("%s: %d linhas", table, counts[table])
        cur.execute(VIEWS_FILE.read_text(encoding="utf-8"))
        cur.execute(sql.SQL("ANALYZE"))
    return counts
