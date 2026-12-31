from __future__ import annotations

import pandas as pd
import pytest

from bi_pipeline.config import GOLD_DIR, Config
from bi_pipeline.generate import RawData, generate, save_raw
from bi_pipeline.transform import read_gold, read_raw, save_gold, transform


@pytest.fixture(scope="session")
def cfg(tmp_path_factory: pytest.TempPathFactory) -> Config:
    base = tmp_path_factory.mktemp("dados")
    return Config(raw_dir=base / "raw", gold_dir=base / "gold")


@pytest.fixture(scope="session")
def raw(cfg: Config) -> RawData:
    """Camada raw gerada do zero e relida do disco, como no pipeline real."""
    save_raw(generate(cfg), cfg)
    return read_raw(cfg.raw_dir)


@pytest.fixture(scope="session")
def gold(cfg: Config, raw: RawData) -> dict[str, pd.DataFrame]:
    save_gold(transform(raw, cfg), cfg.gold_dir)
    return read_gold(cfg.gold_dir)


@pytest.fixture(scope="session")
def committed_gold() -> dict[str, pd.DataFrame]:
    """A camada gold versionada no repositório: é o que o Power BI e o PostgreSQL consomem."""
    return read_gold(GOLD_DIR)


@pytest.fixture(scope="session")
def sales(raw: RawData) -> pd.DataFrame:
    """Itens do raw com data, cliente e produto, para os testes de invariantes do gerador."""
    items = raw.itens_pedido.merge(raw.pedidos, on="id_pedido").merge(raw.produtos, on="id_produto")
    items["valor"] = items["quantidade"] * items["preco_unitario"]
    items["data_pedido"] = pd.to_datetime(items["data_pedido"])
    items["ano"] = items["data_pedido"].dt.year
    items["mes"] = items["data_pedido"].dt.month
    return items
