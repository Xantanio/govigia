import pandas as pd
import pytest

from avaliacao.perguntas import margem_perdida, ritmo_anterior
from testes.conftest import serie


def test_margem_perdida_conta_so_os_dias_sem_estoque(criar_base):
    dias = ("2026-01-01", "2026-01-20")
    falta = {pd.Timestamp("2026-01-10"): 0}
    base = criar_base(
        {"A": serie(*dias, 10) | falta, "B": serie(*dias, 10)},
        {"A": serie(*dias, 50) | falta, "B": serie(*dias, 50)},
    )
    base.skus["custo_unitario"] = 4.0
    preco = pd.DataFrame(10.0, base.vendas.index, base.vendas.columns)
    perda = margem_perdida(base, ritmo_anterior(base), preco, pd.Timestamp("2026-01-01"))
    assert perda["2026-01-10"] == pytest.approx(10 * (10 - 4))
    assert perda.sum() == pytest.approx(60)
    assert margem_perdida(base, ritmo_anterior(base), preco, pd.Timestamp("2026-01-11")).sum() == 0
