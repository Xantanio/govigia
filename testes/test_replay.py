import pandas as pd
import pytest

from avaliacao.replay import FORMAS, Cenario, comparar_compra_unica, montar_cenario, procura_real, rodar
from avaliacao.servico import por_produto
from motor.dados import BaseEstoque, carregar_compras, montar_base
from motor.parametros import carregar_parametros
from motor.plano import montar_plano
from testes.conftest import serie


def test_procura_em_dia_de_ruptura_vem_dos_vizinhos(criar_base):
    vendas = serie("2026-01-01", "2026-01-20", 10) | {"2026-01-10": 0}
    outro = serie("2026-01-01", "2026-01-20", 10)
    estoque = serie("2026-01-01", "2026-01-20", 50) | {"2026-01-10": 0}
    base = criar_base({"A": {pd.Timestamp(d): v for d, v in vendas.items()}, "B": outro},
                      {"A": {pd.Timestamp(d): v for d, v in estoque.items()}, "B": serie("2026-01-01", "2026-01-20", 50)})
    assert procura_real(base)["A"].tolist() == pytest.approx([10] * 20)


@pytest.fixture
def pequeno():
    """Dois produtos inventados que vão faltar. B rende mais por real gasto."""
    dias = pd.date_range("2025-10-01", "2026-03-31")
    skus = pd.DataFrame(
        [{"sku": s, "status": "ativo", "categoria": "Hair Care", "custo_unitario": 10.0, "preco_venda": preco,
          "fornecedor": "F", "unidade_compra": "un", "moq": 10} for s, preco in (("A", 15.0), ("B", 60.0))]
    )
    vendas = pd.concat(pd.DataFrame({"sku": s, "data": dias, "unidades_vendidas": v}) for s, v in (("A", 6), ("B", 5)))
    estoque = pd.concat(pd.DataFrame({"sku": s, "data": dias, "estoque_disponivel": 100}) for s in "AB")
    pedido = pd.Timestamp("2025-11-01")
    compras = pd.DataFrame(
        [{"sku": "A", "fornecedor": "F", "unidades": 1, "data_pedido": pedido, "data_recebimento": pedido + pd.Timedelta(days=10)}]
    )
    base = montar_base(skus, vendas, estoque)
    preco = pd.DataFrame({"A": 15.0, "B": 60.0}, index=base.vendas.index)
    return Cenario(base, compras, procura_real(base), preco, pd.Timestamp("2026-01-01"))


def test_replay_respeita_o_dinheiro_e_ve_o_ganho_do_plano(pequeno, monkeypatch):
    monkeypatch.setattr("avaliacao.replay.REFERENCIAS", {})
    r = comparar_compra_unica(pequeno, 2_000)
    assert max(r["gasto_media"], r["gasto_plano"]) <= 2_000
    assert r["ganho_plano"] > r["ganho_media"] > 0


@pytest.mark.dados_reais
def test_simulador_reproduz_o_que_aconteceu_com_o_time(pasta_real):
    c = montar_cenario(pasta_real, "2025-09-01")
    r = rodar(c, None)
    vendido = c.base.vendas[c.inicio:].fillna(0).sum().sum() / c.procura[c.inicio:].sum().sum()
    assert r["nivel_de_servico"] == pytest.approx(vendido, abs=0.005)


@pytest.mark.dados_reais
def test_replay_nao_ve_o_futuro(pasta_real):
    """Mudar as vendas de dezembro não pode mudar o que se comprou em outubro."""
    c = montar_cenario(pasta_real, "2025-10-01", "2025-12-15")
    vendas = c.base.vendas.copy()
    vendas["2025-12-01":] *= 5
    outro = Cenario(BaseEstoque(c.base.skus, vendas, c.base.estoque, {}), c.compras, c.procura, c.preco, c.inicio)
    forma = FORMAS["GoVigIA, plano inteiro"]
    assert rodar(c, forma, a_vista=500_000)["gasto"] == rodar(outro, forma, a_vista=500_000)["gasto"] <= 500_000


@pytest.mark.dados_reais
def test_servico_por_produto(base_real, pasta_real):
    plano = montar_plano(base_real, carregar_compras(pasta_real), "2026-09-30", "2026-12-29", carregar_parametros(pasta_real))
    s = por_produto(plano, base_real.skus["custo_unitario"])
    assert (s["com_plano"] >= s["sem_comprar"] - 1e-9).all()
    assert (s["com_plano"] <= s["maximo_possivel"] + 1e-9).all()
    assert (s.loc[s["causa"] == "na meta", "com_plano"] >= 0.98).all()
