from pathlib import Path

import pandas as pd
import pytest

from avaliacao.alertas import DIVISAO, dias_em_alerta, marcar, produto_com_defeito, queixas_ao_acaso, surtos_inventados
from leitor.conversas import carregar_conversas


def test_marca_defeito_e_ignora_o_resto():
    textos = ["Chegou vazando", "Paguei e veio pela metade", "Prazo estourado", "Tive uma reação alérgica"]
    m = marcar(pd.DataFrame({"texto": textos}))
    assert m["embalagem"].tolist() == [True, False, False, False]
    assert m["reacao"].tolist() == [False, False, False, True]


@pytest.fixture(scope="module")
def queixas(base_real, pasta_real):
    pasta = Path(pasta_real).parent / "case_atendimento"
    if not pasta.exists():
        pytest.skip("precisa da pasta case_atendimento ao lado da de estoque")
    conversas = carregar_conversas(pasta)
    return marcar(conversas[conversas["sku"].isin(base_real.skus.index)])


@pytest.mark.dados_reais
def test_na_segunda_metade_so_o_defeito_claro_alerta(base_real, queixas):
    dias = pd.date_range(DIVISAO, "2026-09-30")
    alerta = dias_em_alerta(queixas, base_real.vendas, dias)
    assert set(alerta.index.get_level_values("sku")) == {produto_com_defeito(queixas)}


@pytest.mark.dados_reais
def test_surto_forte_e_achado_e_acaso_quase_nao_alarma(base_real, queixas):
    dias = pd.date_range(DIVISAO, periods=28)
    fundo = queixas[queixas["sku"] != produto_com_defeito(queixas)]
    skus = base_real.vendas[DIVISAO:].sum().nlargest(5).index
    assert surtos_inventados(fundo, base_real.vendas, dias, skus, 0.5)["demora"].notna().all()
    assert queixas_ao_acaso(base_real.vendas, dias, 1.5e-4, 5) <= 1
