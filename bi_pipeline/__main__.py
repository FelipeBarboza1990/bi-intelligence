"""CLI do pipeline.

    python -m bi_pipeline build                 # gera raw + gold (data/raw e data/gold)
    python -m bi_pipeline generate              # só a camada raw
    python -m bi_pipeline transform             # raw -> gold
    python -m bi_pipeline load-postgres         # carrega gold no PostgreSQL (DATABASE_URL ou --dsn)
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time

from .config import Config
from .generate import generate, save_raw
from .transform import read_raw, save_gold, transform


def _load_dotenv() -> None:
    """Lê variáveis de um .env local, sem sobrescrever o ambiente (evita dependência extra)."""
    path = Config().raw_dir.parent.parent / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bi_pipeline", description="Pipeline de dados do BI comercial (demo)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("generate", help="gera a camada raw em data/raw")
    sub.add_parser("transform", help="transforma data/raw em data/gold")
    sub.add_parser("build", help="generate + transform")
    pg = sub.add_parser("load-postgres", help="carrega data/gold no PostgreSQL")
    pg.add_argument("--dsn", help="string de conexão; padrão: variável DATABASE_URL")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = Config()
    started = time.perf_counter()

    if args.command in ("generate", "build"):
        raw = generate(cfg)
        save_raw(raw, cfg)
        logging.info("raw: %s", ", ".join(f"{k}={len(v)}" for k, v in raw.tables().items()))
    if args.command in ("transform", "build"):
        gold = transform(read_raw(cfg.raw_dir), cfg)
        save_gold(gold, cfg.gold_dir)
        logging.info("gold: %s", ", ".join(f"{k}={len(v)}" for k, v in gold.tables().items()))
    if args.command == "load-postgres":
        from .load_postgres import load

        _load_dotenv()
        dsn = args.dsn or os.environ.get("DATABASE_URL")
        if not dsn:
            parser.error("informe --dsn ou defina DATABASE_URL (veja .env.example)")
        counts = load(dsn, cfg.gold_dir)
        logging.info("PostgreSQL: %s", ", ".join(f"{k}={v}" for k, v in counts.items()))

    logging.info("concluído em %.1f s", time.perf_counter() - started)
    return 0


if __name__ == "__main__":
    sys.exit(main())
