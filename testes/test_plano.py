from itertools import product

import numpy as np
import pandas as pd
import pytest

from avaliacao.plano import comparar
from motor.dados import DadosInvalidos, carregar_compras, em_unidades, montar_base
from motor.fornecedores import a_caminho, prazos
from motor.parametros import Parametros, carregar_parametros
from motor.plano import escolher_lotes, montar_plano, simular_faltas

HOJE = pd.Timestamp("2026-03-01")
FIM = "2026-05-29"  # 90 dias
SIMPLES = Parametros(orcamento=1e9, correcao_previsao=1.0)


def pedido(fornecedor, feito, recebido, sku="Z", unidades=1):
    return {
        "sku": sku, "fornecedor": fornecedor, "unidades": unidades,
        "data_pedido": pd.Timestamp(feito), "data_recebimento": pd.Timestamp(recebido) if recebido else pd.NaT,
    }


ENTREGA_EM_10_DIAS = pd.DataFrame([pedido("F1", "2026-01-01", "2026-01-11")] * 10)


def loja(**produtos):
    """Cada produto: venda por dia, estoque atual e, se quiser, dados do cadastro."""
    dias = pd.date_range("2026-01-01", "2026-02-28")
    skus, vendas, estoque = [], [], []
    for sku, d in produtos.items():
        skus.append(
            {"sku": sku, "status": "ativo", "categoria": "x", "custo_unitario": 10.0, "preco_venda": 30.0, "fornecedor": "F1",
             "unidade_compra": "un", "moq": 100} | {k: v for k, v in d.items() if k not in ("por_dia", "estoque")}
        )
        vendas.append(pd.DataFrame({"sku": sku, "data": dias, "unidades_vendidas": d["por_dia"]}))
        estoque.append(pd.DataFrame({"sku": sku, "data": dias, "estoque_disponivel": d["estoque"]}))
    return montar_base(pd.DataFrame(skus), pd.concat(vendas), pd.concat(estoque))


def planejar(base, p=SIMPLES, compras=ENTREGA_EM_10_DIAS):
    return montar_plano(base, compras, HOJE, FIM, p, referencias={})


def test_compra_o_que_falta_ate_o_fim():
    plano = planejar(loja(A={"por_dia": 10, "estoque": 400}))
    a = plano.itens.loc["A"]
    assert a["unidades"] == 500  # 900 de demanda menos 400 em estoque
    assert a["falta_com_plano"] == pytest.approx(0)
    assert a["primeira_falta"] == HOJE + pd.Timedelta(days=40)
    assert a["pedir_ate"] == HOJE + pd.Timedelta(days=30)


def test_nao_compra_quando_o_estoque_basta():
    assert planejar(loja(A={"por_dia": 10, "estoque": 900})).gasto == 0


def test_nao_paga_pela_venda_perdida_antes_da_entrega():
    a = planejar(loja(A={"por_dia": 10, "estoque": 1, "moq": 1})).itens.loc["A"]
    assert a["falta_antes_de_chegar"] == pytest.approx(99)
    assert a["unidades"] == 800
    assert a["pedir_ate"] == HOJE


def test_desconta_o_que_esta_a_caminho():
    chegando = pd.DataFrame([pedido("F1", "2026-02-25", None, "A", 500)])
    a = planejar(loja(A={"por_dia": 10, "estoque": 400}), compras=pd.concat([ENTREGA_EM_10_DIAS, chegando])).itens.loc["A"]
    assert a["a_caminho"] == 500
    assert a["unidades"] == 0


def test_respeita_orcamento_e_lote_minimo():
    base = loja(**{f"P{i}": {"por_dia": 5 + i, "estoque": 10, "custo_unitario": 5.0 + i, "moq": 70} for i in range(12)})
    plano = planejar(base, Parametros(orcamento=20_000, correcao_previsao=1.0))
    assert 0 < plano.gasto <= 20_000
    assert (plano.itens["unidades"] % 70 == 0).all()
    assert plano.itens["conflito_orcamento"].any()


def test_com_pouco_dinheiro_escolhe_o_maior_ganho_por_real():
    base = loja(LUCRO={"por_dia": 10, "estoque": 10, "preco_venda": 60.0}, FRACO={"por_dia": 10, "estoque": 10, "preco_venda": 12.0})
    itens = planejar(base, Parametros(orcamento=1_000, correcao_previsao=1.0)).itens
    assert itens["lotes"].to_dict() == {"LUCRO": 1, "FRACO": 0}


def test_nao_compra_lote_que_custa_mais_do_que_rende():
    itens = planejar(loja(A={"por_dia": 0.1, "estoque": 1, "moq": 3000})).itens
    assert itens.loc["A", "lotes"] == 0
    assert itens.loc["A", "conflito_lote_grande"]


def test_caixa_e_convertida_para_unidades():
    a = planejar(loja(A={"por_dia": 10, "estoque": 400, "unidade_compra": "cx 12 un", "moq": 5})).itens.loc["A"]
    assert a["unidades_por_lote"] == 60
    assert a["unidades"] == 540


def test_fornecedor_irregular_vira_conflito():
    compras = pd.DataFrame([pedido("F1", "2026-01-01", "2026-01-11")] * 8 + [pedido("F1", "2026-01-01", "2026-02-20")] * 3)
    assert planejar(loja(A={"por_dia": 10, "estoque": 400}), compras=compras).itens.loc["A", "conflito_fornecedor"]


def test_aponta_estoque_parado():
    parados = planejar(loja(A={"por_dia": 1, "estoque": 500}, B={"por_dia": 10, "estoque": 500})).parados
    assert parados.index.tolist() == ["A"]
    assert parados.loc["A", "excesso"] == 320
    assert parados.loc["A", "valor_parado"] == 3200


def test_prazo_ignora_entregas_do_futuro():
    compras = pd.DataFrame([pedido("F1", "2026-01-01", "2026-01-11"), pedido("F1", "2026-02-20", "2026-04-20", "A", 50)])
    prazo = prazos(compras, HOJE)
    assert prazo.loc["F1"].to_dict() == {"prazo_comum": 10, "prazo_seguro": 10}
    aberto = a_caminho(compras, prazo, HOJE, SIMPLES)
    assert aberto["chegada"].tolist() == [pd.Timestamp("2026-03-02")]


def test_pedido_vencido_recebe_chegada_suposta():
    compras = pd.concat([ENTREGA_EM_10_DIAS, pd.DataFrame([pedido("F1", "2026-01-20", None, "A", 50)])])
    chegada = a_caminho(compras, prazos(compras, HOJE), HOJE, SIMPLES)["chegada"]
    assert chegada.tolist() == [HOJE + pd.Timedelta(days=7)]


def test_simulacao_de_faltas():
    faltas = simular_faltas(np.array([5]), np.array([[0], [0], [4]]), np.array([[3], [3], [3]]))
    assert faltas.ravel().tolist() == [0, 1, 0]


def test_escolha_fica_perto_da_melhor_combinacao():
    sorteio = np.random.default_rng(1)
    for _ in range(20):
        custo = sorteio.integers(5, 15, 4).astype(float)
        ganhos = np.sort(sorteio.uniform(0, 40, (4, 3)))[:, ::-1]
        acumulado = np.hstack([np.zeros((4, 1)), ganhos.cumsum(1), ganhos.sum(1, keepdims=True)])
        valor = lambda lotes: sum(acumulado[i, n] for i, n in enumerate(lotes))
        escolha = escolher_lotes(lambda i, n: acumulado[i, min(n, 4)], custo, 60)
        melhor = max(valor(c) for c in product(range(4), repeat=4) if np.dot(c, custo) <= 60)
        assert np.dot(escolha, custo) <= 60
        assert valor(escolha) >= 0.85 * melhor


def test_embalagem_desconhecida():
    with pytest.raises(DadosInvalidos, match="palete"):
        em_unidades(pd.Series(["un", "palete"]))


def test_pesos_dos_cenarios_precisam_somar_um():
    with pytest.raises(ValueError):
        Parametros(peso_cenarios=(("normal", 0.5),))


@pytest.mark.dados_reais
def test_plano_com_dados_reais(base_real, pasta_real):
    plano = montar_plano(base_real, carregar_compras(pasta_real), "2026-09-30", "2026-12-29", carregar_parametros(pasta_real))
    itens = plano.itens
    assert 0.99 * plano.parametros.orcamento < plano.gasto <= plano.parametros.orcamento
    assert (itens["ganho_esperado"] >= 0).all()
    assert (itens["falta_com_plano"] <= itens["falta_sem_comprar"] + 1e-6).all()
    margem = comparar(base_real, plano, 91).set_index("forma")["margem_salva"]
    assert margem.idxmax() == "plano (ganho por real gasto)"


def test_alerta_de_reclamacao_marca_o_conflito_sem_mudar_a_compra():
    base = loja(A={"por_dia": 10, "estoque": 400}, B={"por_dia": 10, "estoque": 400}, C={"por_dia": 10, "estoque": 900})
    antes = planejar(base).itens
    depois = montar_plano(base, ENTREGA_EM_10_DIAS, HOJE, FIM, SIMPLES, referencias={}, em_alerta=["A", "C"]).itens
    assert depois["conflito_reclamacoes"].to_dict() == {"A": True, "B": False, "C": True}
    assert (antes["lotes"] == depois["lotes"]).all()
