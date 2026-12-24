import argparse
from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest

from agente.registro import Registro
from avaliacao.agente import HOJE, SITUACOES, ModeloSimulado, montar_loja, provar
from web.__main__ import conferir_periodo, ler_data, main
from web.decisoes import casos, painel
from web.demo import montar
from web.moldura import reais
from web.pagina import renderizar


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
    assert "12,0% comprometido" in pagina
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


def decidir_situacoes():
    registro = Registro()
    provar([ModeloSimulado()], registro)
    return registro


def test_painel_mostra_decisao_motivo_provas_e_quem_aprova():
    decisoes = decidir_situacoes().itens()
    pagina = painel(decisoes)
    assert len(casos(decisoes)) == len(SITUACOES)
    for texto in (
        "Comprar 6 lotes por R$ 6.000,00", "Adiar a compra e rever em 30 dias", "Suspender a compra e rever em 14 dias",
        "9 pedidos com problema na embalagem em 14 dias", "Em alerta", "unidades além do que se vende em 180 dias",
        "Pausar a venda do que está em estoque", "Espera uma pessoa", "O cálculo sugeria comprar",
        "respostas simuladas por regra, sem IA",
    ):
        assert texto in pagina
    assert "não foram lidas" not in pagina


def test_resposta_da_pessoa_aparece():
    registro = decidir_situacoes()
    espera = registro.itens(status=("aguardando",))
    registro.responder(espera[0]["id"], True, "Ana", 1e9)
    registro.responder(espera[1]["id"], False, "Rui", 1e9)
    pagina = painel(registro.itens())
    assert "Aprovado por Ana" in pagina and "Recusado por Rui" in pagina


def test_texto_da_ia_nao_vira_codigo_na_pagina():
    decisoes = [dict(d) for d in decidir_situacoes().itens()]
    ataque = "<script>alert(1)</script>"
    for d in decisoes:
        d |= {"justificativa": ataque, "modelo": ataque, "sku": ataque, "motivos": [ataque]}
        d["parametros"] = d["parametros"] | ({"mensagem": ataque} if d["tipo"] == "avisar_fornecedor" else {})
        d["passos"] = [p | {"pensamento": ataque} for p in d.get("passos", [])]
    pagina = painel(decisoes)
    assert "&lt;script&gt;" in pagina and ataque not in pagina


def test_sem_leitura_ou_sem_saber_se_houve_a_pagina_avisa():
    decisoes = [dict(d) for d in decidir_situacoes().itens()]
    antigas = [{c: v for c, v in d.items() if c != "reclamacoes_lidas"} for d in decisoes]
    for lista in ([d | {"reclamacoes_lidas": False} for d in decisoes], antigas):
        assert "As reclamações dos clientes não foram lidas" in painel(lista)


def test_caso_sem_decisao_vai_para_uma_pessoa():
    registro = Registro()
    registro.anotar_sem_decisao(HOJE, "A", origem="agente", conflitos=[], passos=[{"passo": 1, "erro": "Falta a justificativa"}])
    pagina = painel(registro.itens())
    assert "uma pessoa precisa olhar este caso" in pagina and "Falta a justificativa" in pagina


def test_demonstracao_avisa_que_nao_houve_ia():
    base, compras, queixas = montar_loja()
    escolhidos = (("Comprar", "P-4127", HOJE), ("Suspender", "P-7391", HOJE))
    pagina = montar(base, compras, queixas, escolhidos, referencias={})
    assert "Demonstração sem IA" in pagina and "busca de palavras" in pagina
    assert pagina.count('<article class="caso">') == 2
    with pytest.raises(ValueError, match="não foi investigado"):
        montar(base, compras, queixas, (("Comprar", "P-9430", HOJE),), referencias={})
