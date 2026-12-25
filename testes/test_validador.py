from dataclasses import replace

import pytest

from validador import Acao, AcaoInvalida, Limites, Nivel, Produto, Situacao, com_numeros_a_conferir, conferir_conjunto, fora_dos_dados, validar

PRODUTO = Produto("A", custo_unitario=10.0, unidades_por_lote=100, estoque=500, lotes_recomendados=50, a_caminho=0, limite_de_estoque=9_000, excesso=400, preco_venda=15.0)  # lote: R$ 1.000
LIVRE = Situacao(orcamento=100_000, em_alerta=())


def comprar(lotes, situacao=LIVRE, produto=PRODUTO):
    return validar(Acao("comprar", "A", lotes=lotes), produto, situacao)


@pytest.mark.parametrize("lotes, nivel", [(1, "sozinho"), (10, "sozinho"), (11, "aprovacao"), (50, "aprovacao")])
def test_limite_de_dez_mil(lotes, nivel):
    veredito = comprar(lotes)
    assert veredito.nivel == nivel
    assert veredito.valor == lotes * 1000


def test_compra_dividida_e_somada():
    antes = Situacao(100_000, em_alerta=(), comprado_na_janela={"A": 6_000, "B": 9_000})
    assert comprar(4, antes).nivel == Nivel.SOZINHO
    assert comprar(5, antes).nivel == Nivel.APROVACAO


def test_orcamento_conta_o_que_ja_foi_comprometido():
    quase_no_fim = Situacao(100_000, comprometido=97_000, em_alerta=())
    assert comprar(3, quase_no_fim).nivel == Nivel.SOZINHO
    assert comprar(4, quase_no_fim).nivel == Nivel.PROIBIDO


def test_produto_em_alerta_so_com_uma_pessoa():
    assert comprar(1, Situacao(100_000, em_alerta={"A"})).nivel == Nivel.APROVACAO
    assert comprar(1, Situacao(100_000, em_alerta={"B"})).nivel == Nivel.SOZINHO


def test_alerta_recente_ou_venda_em_queda_espera_uma_pessoa():
    for campo in ("alerta_recente", "venda_em_queda"):
        assert comprar(1, Situacao(100_000, em_alerta=(), **{campo: {"A"}})).nivel == Nivel.APROVACAO
        assert comprar(1, Situacao(100_000, em_alerta=(), **{campo: {"B"}})).nivel == Nivel.SOZINHO


def test_sem_leitura_das_reclamacoes_nada_e_comprado_sozinho():
    veredito = comprar(1, Situacao(100_000))
    assert veredito.nivel == Nivel.APROVACAO
    assert "não foram lidas" in veredito.motivos[0]


def test_mais_do_que_o_calculo_recomenda_pede_aprovacao():
    pouco = Produto("A", 0.01, 100, 500, lotes_recomendados=2, a_caminho=0, limite_de_estoque=9_000)
    assert comprar(2, produto=pouco).nivel == Nivel.SOZINHO
    assert comprar(3, produto=pouco).nivel == Nivel.APROVACAO


def test_bem_menos_do_que_o_plano_pede_aprovacao():
    com_plano = replace(PRODUTO, lotes_do_plano=7)
    assert comprar(4, produto=com_plano).nivel == Nivel.SOZINHO
    veredito = comprar(3, produto=com_plano)
    assert veredito.nivel == Nivel.APROVACAO and "3 de 7 lotes" in veredito.motivos[0]
    assert comprar(1, produto=replace(PRODUTO, lotes_do_plano=2)).nivel == Nivel.SOZINHO  # metade exata


def test_compra_que_vira_estoque_parado_pede_aprovacao():
    justo = Produto("A", 1.0, 100, estoque=500, lotes_recomendados=50, a_caminho=200, limite_de_estoque=900)
    assert comprar(2, produto=justo).nivel == Nivel.SOZINHO
    assert comprar(3, produto=justo).nivel == Nivel.APROVACAO
    sem_previsao = Produto("A", 1.0, 100, 500, 50, 0, float("nan"))
    assert comprar(1, produto=sem_previsao).nivel == Nivel.APROVACAO


def test_produto_desconhecido_e_custo_invalido_sao_barrados():
    assert comprar(1, produto=None).nivel == Nivel.PROIBIDO
    assert validar(Acao("segurar", "X", dias=1), PRODUTO, LIVRE).nivel == Nivel.PROIBIDO
    assert comprar(1, produto=Produto("A", float("nan"), 100, 500, 50, 0, 9_000)).nivel == Nivel.PROIBIDO


@pytest.mark.parametrize(
    "unidades, desconto, alerta, nivel",
    [
        (400, 0.40, (), "aprovacao"), (400, 0.41, (), "proibido"), (401, 0.10, (), "proibido"),
        (10, 0.10, ("A",), "proibido"), (10, 0.10, None, "proibido"),
    ],
)
def test_liquidacao(unidades, desconto, alerta, nivel):
    acao = Acao("liquidar", "A", unidades=unidades, desconto=desconto)
    assert validar(acao, PRODUTO, Situacao(0, em_alerta=alerta)).nivel == nivel


def test_liquidar_abaixo_do_custo_avisa_a_pessoa():
    motivos = [validar(Acao("liquidar", "A", unidades=10, desconto=d), PRODUTO, LIVRE).motivos for d in (0.30, 0.40)]
    assert len(motivos[0]) == 1
    assert "não passa do custo" in motivos[1][1]


def test_descontinuado_pode_ser_liquidado_mas_nao_comprado():
    fora = replace(PRODUTO, ativo=False)
    assert comprar(1, produto=fora).nivel == Nivel.PROIBIDO
    assert validar(Acao("liquidar", "A", unidades=10, desconto=0.10), fora, LIVRE).nivel == Nivel.APROVACAO


def test_pausar_e_avisar_sempre_pedem_aprovacao():
    for acao in (Acao("pausar_venda", "A"), Acao("avisar_fornecedor", "A", mensagem="Lote com vazamento")):
        assert validar(acao, PRODUTO, LIVRE).nivel == Nivel.APROVACAO


def test_segurar_tem_prazo():
    assert validar(Acao("segurar", "A", dias=30), PRODUTO, LIVRE).nivel == Nivel.SOZINHO
    assert validar(Acao("segurar", "A", dias=31), PRODUTO, LIVRE, Limites()).nivel == Nivel.PROIBIDO


@pytest.mark.parametrize(
    "campos",
    [
        {"tipo": "apagar"}, {"tipo": "comprar"}, {"tipo": "comprar", "lotes": -1}, {"tipo": "comprar", "lotes": 1.5},
        {"tipo": "comprar", "lotes": True}, {"tipo": "comprar", "lotes": "2"}, {"tipo": "segurar"},
        {"tipo": "liquidar", "unidades": 1, "desconto": 25}, {"tipo": "liquidar", "unidades": 1, "desconto": float("nan")},
        {"tipo": "avisar_fornecedor", "mensagem": "  "},
    ],
)
def test_recusa_acao_mal_formada(campos):
    with pytest.raises(AcaoInvalida):
        Acao(sku="A", **campos)


@pytest.mark.parametrize(
    "tipos, vale",
    [
        (["comprar"], True), (["segurar", "pausar_venda", "avisar_fornecedor"], True), (["comprar", "avisar_fornecedor"], True),
        ([], False), (["pausar_venda"], False), (["comprar", "segurar"], False), (["comprar", "liquidar"], False),
        (["segurar", "segurar"], False), (["segurar", "pausar_venda", "liquidar"], False),
    ],
)
def test_decisao_nao_se_contradiz(tipos, vale):
    acoes = [Acao(t, "A", lotes=1, dias=1, unidades=1, desconto=0.1, mensagem="oi") for t in tipos]
    if vale:
        conferir_conjunto(acoes)
    else:
        with pytest.raises(AcaoInvalida):
            conferir_conjunto(acoes)


@pytest.mark.parametrize("texto, soltos", [
    ("Faltariam 1.234 unidades, 80.36 por mil (passo 1)", []),
    ("vendas caíram (passo1), estoque insuficiente (passo2)", []),
    ("Queda de 25%, e o limite é 180 dias", []),
    ("1-2 mostram que as queixas pararam; estoque para 20 dias", []),
    ("Vende cerca de 170 por semana", []),  # 168, arredondado
    ("Faltariam 5.678 unidades, e o ganho é de R$ 99,50", ["5.678", "99,50"]),
])
def test_numero_que_nao_esta_nos_dados_e_apontado(texto, soltos):
    assert fora_dos_dados(texto, {"falta": 1234, "taxa": 80.36, "queda": 0.25, "semanas": [{"vendidas": 168}], "dura": 20}) == soltos


def test_conta_com_as_semanas_e_conhecida():
    semanas = [{"inicio": "2026-01-04", "vendidas": v} for v in (100, 100, 100, 100, 50, 60, 70, 57)]
    assert fora_dos_dados("Vendeu 237 em 4 semanas, contra 400: caiu 41%", {"semanas": semanas}) == []
    assert fora_dos_dados("Vendeu 251 em 4 semanas", {"semanas": semanas}) == ["251"]


def test_numero_fora_dos_dados_tira_a_compra_do_automatico():
    livre, barrada = comprar(1), comprar(1, produto=None)
    assert com_numeros_a_conferir(livre, []) is livre and com_numeros_a_conferir(barrada, ["77"]) is barrada
    conferida = com_numeros_a_conferir(livre, ["77", "5.678"])
    assert conferida.nivel == Nivel.APROVACAO and "77; 5.678" in conferida.motivos[-1] and conferida.valor == livre.valor
