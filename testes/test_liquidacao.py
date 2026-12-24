import json

import pandas as pd
import pytest

from agente.investigador import Investigador
from agente.registro import Registro
from agente.rotina import trabalhar
from ferramentas import Consultas
from motor.dados import carregar_compras, montar_base
from motor.liquidacao import DESCONTOS, ESPERAR, INVESTIGAR, LIQUIDAR, OUTRA_SAIDA, recomendar, simular
from motor.parametros import Parametros, carregar_parametros
from motor.plano import montar_plano
from validador import Limites, Nivel, Veredito

P = Parametros()
HOJE, FIM = pd.Timestamp("2026-03-01"), "2026-05-29"


def produto(**mudar):
    linha = {"estoque": 1000, "excesso": 800, "por_dia": 1.0, "preco_venda": 50.0, "custo_unitario": 10.0} | mudar
    return pd.DataFrame([linha], index=["A"])


def test_desconto_so_vale_para_o_excesso():
    """Com excesso de 7 e venda de 7 por semana, só a primeira semana sai com desconto."""
    sem_custo = Parametros(custo_capital_ano=0, custo_armazenagem_mes=0)
    caixa, saiu = simular(produto(estoque=14, excesso=7), 0.4, 0.0, sem_custo)
    assert caixa["A"] == pytest.approx(7 * 30 + 7 * 50)
    assert saiu["A"] == 1


def test_reacao_maior_vende_mais():
    saidas = [simular(produto(estoque=9000, excesso=8000), 0.25, r, P)[1]["A"] for r in (1.0, 1.8, 2.5)]
    assert saidas == sorted(saidas) and saidas[0] < saidas[2]


@pytest.fixture(scope="module")
def real(base_real, pasta_real):
    compras = carregar_compras(pasta_real)
    parados = montar_plano(base_real, compras, "2026-09-30", "2026-12-29", carregar_parametros(pasta_real)).parados
    return base_real, compras, parados


@pytest.mark.dados_reais
def test_limites_nos_dados_reais(real, pasta_real):
    base, compras, parados = real
    r = recomendar(base, parados, compras, "2026-09-30", carregar_parametros(pasta_real))
    assert len(r) == len(parados)
    assert max(DESCONTOS) <= Limites().desconto_maximo
    liquidar = r[r["acao"] == LIQUIDAR]
    assert liquidar["precisa_de_aprovacao"].all() and (liquidar["ganho_esperado"] > 0).all()
    preco = base.skus["preco_venda"].reindex(liquidar.index) * (1 - liquidar["desconto"].astype(float))
    assert (preco > base.skus["custo_unitario"].reindex(liquidar.index)).all()
    assert (r.loc[r["por_dia"] == 0, "acao"].isin([OUTRA_SAIDA, ESPERAR])).all()


@pytest.mark.dados_reais
def test_produto_em_alerta_nao_e_liquidado(real):
    base, compras, parados = real
    r = recomendar(base, parados, compras, "2026-09-30", em_alerta=[parados.index[0]])
    assert r["acao"].iloc[0] == INVESTIGAR and pd.isna(r["desconto"].iloc[0])


DIAS = pd.date_range("2025-10-01", HOJE - pd.Timedelta(days=1))


def loja(**status):
    """GIRA vende devagar e sobra muito. FORA é igual, mas saiu de linha. POUCO não tem excesso."""
    produtos = {"GIRA": (2, 4000), "FORA": (2, 3000), "POUCO": (2, 200)}
    skus = pd.DataFrame(
        [
            {"sku": s, "status": status.get(s, "ativo"), "categoria": "Hair Care", "custo_unitario": 10.0,
             "preco_venda": 50.0, "fornecedor": "F", "unidade_compra": "un", "moq": 10}
            for s in produtos
        ]
    )
    vendas = pd.concat(pd.DataFrame({"sku": s, "data": DIAS, "unidades_vendidas": v}) for s, (v, _) in produtos.items())
    estoque = pd.concat(pd.DataFrame({"sku": s, "data": DIAS, "estoque_disponivel": e}) for s, (_, e) in produtos.items())
    pedido = pd.Timestamp("2025-12-01")
    compras = pd.DataFrame(
        [{"sku": "ANTIGO", "fornecedor": "F", "unidades": 1, "data_pedido": pedido, "data_recebimento": pedido + pd.Timedelta(days=10)}]
    )
    return montar_base(skus, vendas, estoque), compras


def queixas(sku="POUCO", casos=0):
    colunas = ["order_id", "sku", "dia", "embalagem", "reacao", "lida"]
    ontem = HOJE - pd.Timedelta(days=1)
    return pd.DataFrame([[f"{n}", sku, ontem, n < casos, False, True] for n in range(max(casos, 1))], columns=colunas)


def rodar(registro, dia=HOJE, lidas=None, modelos=(), **mudancas):
    base, compras = loja(FORA="descontinuado")
    lidas = queixas() if lidas is None else lidas
    return trabalhar(base, compras, dia, FIM, modelos, registro, lidas, referencias={}, **mudancas)


def liquidacoes(resultado):
    return [d for d in resultado.decisoes if d["tipo"] == "liquidar"]


def test_rotina_propoe_liquidar_e_espera_uma_pessoa():
    r = rodar(Registro())
    propostas = liquidacoes(r)
    assert [d["sku"] for d in propostas] == ["GIRA", "FORA"]
    for d in propostas:
        assert d["status"] == "aguardando" and d["valor"] == 0
        assert d["parametros"]["unidades"] == r.parados.loc[d["sku"], "excesso"]
        assert d["parametros"]["desconto"] <= 0.40
        assert d["estimativa"]["ganho_fraca"] <= d["estimativa"]["ganho_forte"]
    json.dumps(propostas, allow_nan=False)


def test_mesma_liquidacao_nao_e_proposta_de_novo():
    registro = Registro()
    primeira, segunda = (liquidacoes(rodar(registro, maximo_de_liquidacoes=1)) for _ in range(2))
    assert [d["sku"] for d in primeira + segunda] == ["GIRA", "FORA"]
    registro.responder(primeira[0]["id"], False, "Ana", 1000)
    assert liquidacoes(rodar(registro)) == []


def test_sem_ler_as_reclamacoes_nada_e_liquidado():
    base, compras = loja()
    r = trabalhar(base, compras, HOJE, FIM, [], Registro(), None, referencias={})
    assert len(r.parados) == 2 and liquidacoes(r) == []


def test_alerta_novo_cancela_a_liquidacao_e_vai_para_investigacao():
    registro = Registro()
    rodar(registro)
    r = rodar(registro, lidas=queixas("GIRA", 40))
    assert "GIRA" in r.na_fila and r.parados.loc["GIRA", "acao"] == INVESTIGAR
    assert [d["status"] for d in registro.itens("GIRA")] == ["recusada"]
    assert [d["status"] for d in registro.itens("FORA")] == ["aguardando"]


def test_aprovar_liquidacao_nao_depende_do_orcamento_de_compra():
    registro = Registro()
    proposta = liquidacoes(rodar(registro))[0]
    registro._itens[99] = {"id": 99, "sku": "X", "tipo": "comprar", "status": "executada", "valor": 500.0}
    assert registro.responder(proposta["id"], True, "Ana", 100)["status"] == "executada"


def consultas(lidas, em_alerta=()):
    base, compras = loja()
    plano = montar_plano(base, compras, HOJE, FIM, P, {}, em_alerta)
    parados = recomendar(base, plano.parados, compras, HOJE, P, em_alerta)
    return Consultas(base, compras, plano, HOJE, lidas, None, parados)


def test_agente_so_ve_a_consulta_de_liquidacao_quando_ela_cabe():
    assert "liquidacao" in consultas(queixas()).para("GIRA", 0)
    assert "liquidacao" not in consultas(queixas()).para("POUCO", 0)
    assert "liquidacao" not in consultas(queixas(), ["GIRA"]).para("GIRA", 0)
    assert "liquidacao" not in consultas(None).para("GIRA", 0)
    resposta = consultas(queixas()).para("GIRA", 0)["liquidacao"].executar()
    assert [c["desconto"] for c in resposta["cenarios"]] == list(DESCONTOS)
    json.dumps(resposta, allow_nan=False)


def test_agente_precisa_ver_os_cenarios_antes_de_liquidar():
    acoes = [{"tipo": "segurar", "dias": 14}, {"tipo": "liquidar", "unidades": 10, "desconto": 0.25}]
    estoque, liquidacao = ({"consulta": c, "argumentos": {}} for c in ("estoque", "liquidacao"))
    respostas = [
        estoque, {"decisao": {"acoes": acoes, "evidencias": [1], "justificativa": "Sobra estoque"}},
        liquidacao, {"decisao": {"acoes": acoes, "evidencias": [1, 3], "justificativa": "Sobra estoque"}},
    ]

    class Roteiro:
        nome = "roteiro"

        def responder_json(self, instrucoes, conteudo):
            return respostas.pop(0)

    caso = {"sku": "GIRA", "conflitos": [], "plano": {"lotes": 0}}
    ferramentas = consultas(queixas()).para("GIRA", 0)
    fim = Investigador([Roteiro()]).investigar(caso, ferramentas, lambda acao: Veredito(Nivel.APROVACAO))
    assert "consulte e cite liquidacao" in fim.passos[1]["erro"]
    assert [a.tipo for a, _ in fim.acoes] == ["segurar", "liquidar"]


@pytest.mark.dados_reais
def test_propostas_nos_dados_reais_passam_pelo_validador(real):
    base, compras, _ = real
    nenhuma = pd.DataFrame(
        {"order_id": ["1"], "sku": [base.skus.index[0]], "dia": [pd.Timestamp("2026-09-01")],
         "embalagem": [False], "reacao": [False], "lida": [True]}
    )
    r = trabalhar(base, compras, "2026-09-30", "2026-12-29", [], Registro(), nenhuma, maximo_de_liquidacoes=200)
    propostas = liquidacoes(r)
    assert propostas and all(d["status"] == "aguardando" for d in propostas)
    assert {d["sku"] for d in propostas}.isdisjoint(d["sku"] for d in r.decisoes if d["tipo"] == "comprar")
    assert not [m for s, m in r.barradas if "liquida" in m]
