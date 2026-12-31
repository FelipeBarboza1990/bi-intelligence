"""Configuração do pipeline: período, semente e pastas."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
GOLD_DIR = DATA_DIR / "gold"


@dataclass(frozen=True)
class Config:
    """Parâmetros da geração. Mesma configuração = mesmos arquivos, byte a byte."""

    seed: int = 20240101
    start: date = date(2024, 1, 1)
    end: date = date(2026, 12, 31)
    # Ano de aquecimento: simulado para dar histórico (metas de 2024, carteira e churn), mas não exportado.
    warmup_start: date = date(2023, 1, 1)
    initial_customers: int = 400
    raw_dir: Path = field(default=RAW_DIR)
    gold_dir: Path = field(default=GOLD_DIR)

    def __post_init__(self) -> None:
        if not (self.warmup_start < self.start <= self.end):
            raise ValueError("Período inválido: esperado warmup_start < start <= end")
        if self.warmup_start.year < 2023 or self.end.year > 2026:
            raise ValueError("Tabelas de reajuste e feriados cobrem apenas 2023 a 2026")
        if self.initial_customers < 10:
            raise ValueError("initial_customers deve ser >= 10")

    @property
    def reference_date(self) -> date:
        """Data de corte da extração: situação de títulos e clientes é calculada nesta data."""
        return self.end
