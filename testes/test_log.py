import json
from hashlib import sha256

import pytest

from agente.prompt import INSTRUCOES, VERSAO
from agente.registro import Registro
from agente.rotina import trabalhar
from avaliacao.agente import FIM, HOJE, ModeloSimulado, montar_loja
from modelos import ErroDoModelo, LimiteAtingido, ModeloHTTP, Uso, custo
from motor.parametros import Parametros
from web.ao_vivo import _Narrado
from web.log import linhas, resumo

P = Parametros(orcamento=100_000)
DEFEITO = "P-7391"
FORMULA = '=HYPERLINK("http://exemplo.invalid")'


class Medido(ModeloSimulado):
    """Responde como a simulação, mas conta o uso como um modelo de verdade."""

    nome = "ia-de-teste"

    def __init__(self, *antes):
        self.uso, self.antes, self.recebidos = Uso(), list(antes), []

    def responder_json(self, instrucoes, conteudo):
        self.recebidos.append(conteudo)
        self.uso.tokens_entrada += 100
        self.uso.tokens_saida += 10
        resposta = self.antes.pop(0) if self.antes else super().responder_json(instrucoes, conteudo)
        if isinstance(resposta, Exception):
            raise resposta
        return {"pensamento": FORMULA} | resposta


def rodar(*modelos, arquivo=None):
    base, compras, queixas = montar_loja()
    registro = Registro(arquivo)
    r = trabalhar(base, compras, HOJE, FIM, list(modelos), registro, queixas, P, referencias={})
    return registro, r


def do_log(registro):
    return linhas(registro.itens(), registro.interrompidas())


def test_log_conta_a_investigacao_inteira_com_tempo_e_tokens(tmp_path):
    compra_demais = {"decisao": {"acoes": [{"tipo": "comprar", "lotes": 9999}], "evidencias": [], "justificativa": "x"}}
    ia = Medido({"consulta": "segredos"}, compra_demais, {"decisao": "?"}, ErroDoModelo("O modelo não respondeu em JSON"))
    reserva = Medido()
    rodar(ia, reserva, arquivo=tmp_path / "d.jsonl")
    registro = Registro(tmp_path / "d.jsonl")  # como a tela lê, do arquivo
    x, = do_log(registro)
    assert x["sku"] == DEFEITO and x["modelo"] == "ia-de-teste" and not x["simulada"] and x["inicio"].endswith("Z")
    assert x["recusadas"] == 3 and x["falhas"] == 1 and x["segundos"] is not None
    assert x["tokens"] == 110 * (len(ia.recebidos) + len(reserva.recebidos))
    assert x["situacao"]["texto"] == "Liberada pelo validador" and len(x["mais"]) == 2
    tipos = [e["tipo"] for e in x["etapas"]]
    assert tipos[:5] == ["comeco", "recusada", "recusada", "recusada", "falha"]
    assert tipos[5:] == ["consulta", "consulta", "consulta", "decisao", "validador", "validador", "validador"]
    pedido, proposta, sem_formato, falha = x["etapas"][1:5]
    assert "segredos" in pedido["fatos"][0] and "desconhecida" in pedido["problema"]
    assert proposta["fatos"] == ["Comprar 9.999 lotes"] and "evidencias" in proposta["problema"]
    assert "fora do formato" in sem_formato["fatos"][0] and "JSON" in falha["problema"]
    # O log não muda o que a IA recebe.
    assert not any(palavra in c for c in ia.recebidos + reserva.recebidos for palavra in ("execucao", "tokens", "segundos", "chamadas"))


def test_investigacao_interrompida_fica_no_log_e_o_caso_continua_na_fila(tmp_path):
    registro, r = rodar(Medido({"consulta": "estoque"}, LimiteAtingido("Limite de uso (tokens por dia)")), arquivo=tmp_path / "d.jsonl")
    assert r.na_fila == [DEFEITO]
    assert not registro.itens(DEFEITO) and registro.comprometido() == sum(i["valor"] for i in registro.itens() if i["tipo"] == "comprar")
    parada, = do_log(registro)
    assert parada["situacao"]["texto"] == "Interrompida" and parada["acao"] == "Nenhuma decisão" and parada["tokens"] == 220
    assert [e["tipo"] for e in parada["etapas"]] == ["comeco", "consulta", "falha", "fim"]

    # Rodar de novo decide o caso, e a tentativa que parou continua no log.
    base, compras, queixas = montar_loja()
    ia = Medido()
    trabalhar(base, compras, HOJE, FIM, [ia], registro, queixas, P, referencias={})
    assert [x["situacao"]["texto"] for x in do_log(registro)] == ["Liberada pelo validador", "Interrompida"]
    assert json.loads(ia.recebidos[0])["caso"]["decisoes_anteriores"] == []


def test_simulacao_nao_marca_hora_para_os_servidores_comecarem_iguais():
    (um, _), (outro, _) = rodar(ModeloSimulado()), rodar(ModeloSimulado())
    assert um.itens() == outro.itens()  # o selo do link público depende disto
    x, = do_log(um)
    assert x["simulada"] and x["modelo"] == "Simulada por regra, sem IA" and x["tokens"] is x["segundos"] is None and not x["inicio"]


def test_resposta_da_pessoa_entra_no_fim_e_nao_muda_o_que_o_validador_fez():
    registro, _ = rodar(Medido())
    pausa, aviso = (next(d["id"] for d in registro.itens(DEFEITO) if d["tipo"] == t) for t in ("pausar_venda", "avisar_fornecedor"))
    registro.responder(pausa, True, "Ana", 1e9)
    registro.responder(aviso, False, "Rui", 1e9, "Já liguei")
    x, = do_log(registro)
    assert [e["titulo"] for e in x["etapas"][-2:]] == ["Ana aprovou: Pausar a venda", "Rui recusou: Avisar o fornecedor"]
    assert x["etapas"][-1]["fatos"] == ["Motivo: Já liguei"] and x["etapas"][-1]["quando"]
    assert sum(e["titulo"].startswith("O validador enviou para aprovação") for e in x["etapas"]) == 2


def test_uso_ao_vivo_nao_soma_o_de_outro_visitante():
    modelo = ModeloHTTP("http://x", "m", "chave")
    um, outro = (_Narrado(modelo, print, 1e12) for _ in range(2))
    assert um.uso is um._modelo.uso and um.uso is not outro.uso and um.uso is not modelo.uso


def test_log_guarda_a_versao_das_instrucoes_e_estima_o_custo():
    ia = Medido()
    ia.nome = "openai/gpt-oss-120b"
    registro, _ = rodar(ia)
    itens = do_log(registro)
    x, = itens
    chamadas = len(ia.recebidos)
    assert x["instrucoes"] == VERSAO and sha256(INSTRUCOES.encode()).hexdigest()[:8] in VERSAO
    assert (x["entrada"], x["saida"]) == (100 * chamadas, 10 * chamadas)
    assert x["custo"] == pytest.approx(chamadas * (100 * 0.33 + 10 * 0.71) / 1_000_000)
    assert not any(VERSAO in recebido for recebido in ia.recebidos)
    r = resumo(itens)
    assert r["medidas"] == 1 and r["custo"] == x["custo"] and r["instrucoes"] == [VERSAO] and r["fontes"][0]["modelo"] == ia.nome


def test_custo_fica_em_branco_quando_nao_da_para_saber():
    assert custo("modelo-sem-preco", 100, 10) is custo("openai/gpt-oss-120b", None, None) is custo("openai/gpt-oss-120b", 0, 0) is None
    registro, _ = rodar(Medido())  # o modelo de teste não está na tabela de preços
    x, = do_log(registro)
    assert x["custo"] is None and x["tokens"] > 0 and resumo([x])["custo"] is None


def test_resumo_nao_mistura_a_simulacao_com_o_que_a_ia_fez():
    ia = Medido()
    ia.nome = "openai/gpt-oss-120b"
    medida, simulada = do_log(rodar(ia)[0]), do_log(rodar(ModeloSimulado())[0])
    junto = resumo(medida + simulada)
    assert junto["medidas"] == junto["simuladas"] == 1 and junto["custo"] == medida[0]["custo"]
    assert resumo(simulada)["medidas"] == 0 and resumo(simulada)["custo"] is None and simulada[0]["instrucoes"] == ""
