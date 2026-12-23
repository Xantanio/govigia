import os

import pandas as pd
import pytest

from motor.dados import carregar, montar_base


@pytest.fixture
def criar_base():
    """Cria uma base pequena e inventada. ``vendas`` e ``estoque``: {sku: {data: valor}}."""

    def _criar(vendas, estoque, repetir_vendas=0):
        def linhas(tabela, coluna):
            return pd.DataFrame(
                [{"sku": s, "data": pd.Timestamp(d), coluna: v} for s, dias in tabela.items() for d, v in dias.items()]
            )

        skus = pd.DataFrame({"sku": list(estoque), "status": "ativo"})
        v = linhas(vendas, "unidades_vendidas")
        v = pd.concat([v, v.head(repetir_vendas)], ignore_index=True)
        return montar_base(skus, v, linhas(estoque, "estoque_disponivel"))

    return _criar


@pytest.fixture(scope="session")
def pasta_real():
    pasta = os.environ.get("GOVIGIA_DADOS")
    if not pasta:
        pytest.skip("defina GOVIGIA_DADOS para usar os dados reais")
    return pasta


@pytest.fixture(scope="session")
def base_real(pasta_real):
    return carregar(pasta_real)


def serie(inicio, fim, valor):
    return {d: valor for d in pd.date_range(inicio, fim)}
