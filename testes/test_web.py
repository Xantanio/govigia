import argparse
from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest

from web.__main__ import conferir_periodo, ler_data, main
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
    assert "Nenhum sinal nos dados de estoque" in pagina
    assert "Sem conflito" not in pagina
    assert "reclamações de clientes não foram consideradas" in pagina


def test_data_no_formato_certo():
    assert ler_data("2026-10-01") == date(2026, 10, 1)


@pytest.mark.parametrize("texto", ["01/10/2026", "2026/10/01", "20261001", "2026-13-01", "2026-02-30", ""])
def test_data_em_outro_formato_e_recusada(texto):
    with pytest.raises(argparse.ArgumentTypeError, match="AAAA-MM-DD"):
        ler_data(texto)


@pytest.mark.parametrize(
    "inicio, fim, problema",
    [
        (date(2026, 1, 17), date(2026, 1, 31), None),  # sete dias após o último da base
        (date(2026, 1, 2), date(2026, 1, 2), None),
        (date(2026, 1, 11), date(2026, 1, 10), "antes da inicial"),
        (date(2026, 1, 1), date(2026, 1, 31), "entre 2026-01-02 e 2026-01-17"),  # sem estoque anterior
        (date(2026, 1, 18), date(2026, 1, 31), "entre 2026-01-02 e 2026-01-17"),
    ],
)
def test_periodo_precisa_caber_na_base(inicio, fim, problema):
    resposta = conferir_periodo(inicio, fim, date(2026, 1, 1), date(2026, 1, 10))
    assert resposta is None if problema is None else problema in resposta


def test_comando_recusa_data_brasileira(tmp_path, capsys):
    saida = tmp_path / "plano.html"
    with pytest.raises(SystemExit):
        main([str(tmp_path), "--inicio", "01/10/2026", "--fim", "2026-12-29", "--saida", str(saida)])
    assert "AAAA-MM-DD" in capsys.readouterr().err
    assert not saida.exists()
