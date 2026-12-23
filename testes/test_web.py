from types import SimpleNamespace

import pandas as pd

from web.pagina import reais, renderizar


def test_valor_em_reais():
    assert reais(12345.6) == "R$ 12.345,60"


def test_pagina_mostra_compras_e_orcamento():
    itens = pd.DataFrame(
        [{"fornecedor": "F01", "lotes": 1, "unidades": 12, "valor": 120, "ganho_esperado": 50,
          "conflito_orcamento": False}], index=["SKU-01"]
    )
    plano = SimpleNamespace(itens=itens, gasto=120, parametros=SimpleNamespace(orcamento=1000))
    pagina = renderizar(plano, "2026-01-01", "2026-01-31")
    assert "SKU-01" in pagina
    assert "R$ 120,00" in pagina
    assert "12.0% comprometido" in pagina
