import pandas as pd
import pytest

from avaliacao.previsao import avaliar
from motor.calendario import BLACK_FRIDAY_2025, BLACK_FRIDAY_2026, NATAL_2025, NATAL_2026, Pico
from motor.demanda import demanda_diaria, forca_do_pico, prever
from testes.conftest import serie

REFERENCIAS = {BLACK_FRIDAY_2026: BLACK_FRIDAY_2025, NATAL_2026: NATAL_2025}


@pytest.fixture
def base(criar_base):
    """A vende 10 por dia, 30 na Black Friday e 20 no Natal. B só surge em 2026."""
    a = serie("2025-10-01", "2026-09-30", 10) | serie("2025-11-20", "2025-11-30", 30) | serie("2025-12-01", "2025-12-22", 20)
    b = serie("2026-08-01", "2026-09-30", 5)
    return criar_base({"A": a, "B": b}, {"A": serie("2025-10-01", "2026-09-30", 999), "B": serie("2026-08-01", "2026-09-30", 999)})


def test_forca_do_pico(base):
    assert forca_do_pico(base, BLACK_FRIDAY_2025) == pytest.approx(3)
    assert forca_do_pico(base, NATAL_2025) == pytest.approx(2)


def test_previsao_soma_dias_normais_e_picos(base):
    p = prever(base, "2026-10-01", "2026-12-29", REFERENCIAS).loc["A"]
    assert p["dias_normais"] == pytest.approx(57 * 10)
    assert p["Black Friday 2026"] == pytest.approx(11 * 30)
    assert p["Natal 2026"] == pytest.approx(22 * 20)
    assert p["total"] == pytest.approx(570 + 330 + 440)


def test_pico_parcial_conta_so_os_dias_do_periodo(base):
    p = prever(base, "2026-11-19", "2026-11-21", REFERENCIAS).loc["A"]
    assert p["total"] == pytest.approx(10 + 2 * 30)


def test_cenarios_mudam_so_o_que_passa_do_normal(base):
    total = {c: prever(base, "2026-11-20", "2026-11-30", REFERENCIAS, c).loc["A", "total"] for c in ("fraco", "normal", "forte")}
    assert total["fraco"] == pytest.approx(11 * 26)
    assert total["normal"] == pytest.approx(11 * 30)
    assert total["forte"] == pytest.approx(11 * 34)


def test_produto_novo_usa_a_forca_geral_e_recebe_sinal(base):
    p = prever(base, "2026-11-20", "2026-11-30", REFERENCIAS)
    assert p.loc["B", "total"] == pytest.approx(11 * 15)
    assert p["sem_pico_no_historico"].to_dict() == {"A": False, "B": True}


def test_ruptura_nao_reduz_a_demanda(criar_base):
    vendas = serie("2026-01-01", "2026-01-20", 10) | serie("2026-01-11", "2026-01-20", 0)
    estoque = serie("2026-01-01", "2026-01-20", 50) | serie("2026-01-11", "2026-01-20", 0)
    d = demanda_diaria(criar_base({"A": vendas}, {"A": estoque}), "2026-01-21").loc["A"]
    assert d["por_dia"] == 10
    assert d["dias_usados"] == 10


def test_nao_usa_dados_do_futuro(criar_base):
    passado = serie("2026-01-01", "2026-01-31", 10)
    estoque = {"A": serie("2026-01-01", "2026-02-28", 999)}
    calmo = criar_base({"A": passado | serie("2026-02-01", "2026-02-28", 10)}, estoque)
    agitado = criar_base({"A": passado | serie("2026-02-01", "2026-02-28", 500)}, estoque)
    previsoes = [prever(b, "2026-02-01", "2026-02-28", {})["total"] for b in (calmo, agitado)]
    pd.testing.assert_series_equal(*previsoes)


def test_recusa_aprender_com_pico_que_nao_terminou(base):
    with pytest.raises(ValueError, match="ainda não terminou"):
        prever(base, "2025-11-25", "2025-12-10", {NATAL_2026: BLACK_FRIDAY_2025})


def test_historico_curto_recebe_sinal(criar_base):
    base = criar_base({"A": serie("2026-01-28", "2026-01-31", 3)}, {"A": serie("2026-01-28", "2026-01-31", 50)})
    assert prever(base, "2026-02-01", "2026-02-10", {}).loc["A", "historico_curto"]


@pytest.mark.parametrize("cenario, inicio, fim", [("otimista", "2026-10-01", "2026-10-02"), ("normal", "2026-10-02", "2026-10-01")])
def test_recusa_entrada_invalida(base, cenario, inicio, fim):
    with pytest.raises(ValueError):
        prever(base, inicio, fim, REFERENCIAS, cenario)


def test_pico_com_datas_trocadas():
    with pytest.raises(ValueError):
        Pico.de("x", "2026-01-02", "2026-01-01")


@pytest.mark.dados_reais
def test_erro_nos_dados_reais_nao_piora(base_real):
    r = avaliar(base_real)
    assert r[r.tipo == "normal"].wape.mean() < 0.11
    assert r[r.tipo == "pico"].wape.iloc[0] < 0.12
    assert r[r.tipo == "controle"].wape.iloc[0] > 0.40
