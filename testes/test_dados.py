import pandas as pd
import pytest

from motor.dados import DadosInvalidos, carregar, montar_base
from testes.conftest import serie


def test_remove_vendas_repetidas(criar_base):
    base = criar_base({"A": serie("2026-01-01", "2026-01-05", 10)}, {"A": serie("2026-01-01", "2026-01-05", 50)}, repetir_vendas=2)
    assert base.vendas["A"].sum() == 50
    assert base.correcoes["vendas_repetidas_removidas"] == 2


def test_estoque_negativo_vira_zero_e_conta_como_ruptura(criar_base):
    base = criar_base({"A": {"2026-01-01": 5, "2026-01-02": 1}}, {"A": {"2026-01-01": 9, "2026-01-02": -3}})
    assert base.estoque["A"].tolist() == [9, 0]
    assert base.demanda_observada["A"].isna().tolist() == [False, True]
    assert base.correcoes["estoque_negativo_zerado"] == 1


def test_dia_sem_registro_repete_o_ultimo_estoque(criar_base):
    base = criar_base({"A": {"2026-01-01": 1}}, {"A": {"2026-01-01": 9, "2026-01-03": 7}})
    assert base.estoque["A"].tolist() == [9, 9, 7]
    assert base.correcoes["dias_sem_estoque_preenchidos"] == 1


def test_dia_sem_venda_e_zero_so_depois_que_o_produto_existe(criar_base):
    base = criar_base({"A": {"2026-01-01": 4}}, {"A": serie("2026-01-01", "2026-01-03", 9), "B": {"2026-01-02": 5}})
    assert base.vendas["A"].tolist() == [4, 0, 0]
    assert pd.isna(base.vendas["B"].iloc[0])
    assert base.vendas["B"].iloc[1:].tolist() == [0, 0]


def test_recusa_valores_diferentes_no_mesmo_dia():
    skus = pd.DataFrame({"sku": ["A"]})
    dia = pd.Timestamp("2026-01-01")
    vendas = pd.DataFrame({"sku": ["A", "A"], "data": dia, "unidades_vendidas": [1, 2]})
    estoque = pd.DataFrame({"sku": ["A"], "data": dia, "estoque_disponivel": [5]})
    with pytest.raises(DadosInvalidos, match="valores diferentes"):
        montar_base(skus, vendas, estoque)


def test_recusa_produto_fora_do_cadastro():
    dia = pd.Timestamp("2026-01-01")
    vendas = pd.DataFrame({"sku": ["X"], "data": dia, "unidades_vendidas": [1]})
    estoque = pd.DataFrame({"sku": ["A"], "data": dia, "estoque_disponivel": [5]})
    with pytest.raises(DadosInvalidos, match="cadastro"):
        montar_base(pd.DataFrame({"sku": ["A"]}), vendas, estoque)


def test_avisa_quando_falta_arquivo(tmp_path):
    with pytest.raises(DadosInvalidos, match="skus.csv"):
        carregar(tmp_path)


@pytest.mark.dados_reais
def test_correcoes_nos_dados_reais(base_real):
    assert base_real.correcoes["vendas_repetidas_removidas"] == 656
    assert base_real.correcoes["estoque_negativo_zerado"] == 120
    assert len(base_real.skus) == 500
