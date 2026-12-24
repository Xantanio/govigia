import csv
import io
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from agente.registro import Registro
from agente.rotina import trabalhar
from avaliacao.agente import FIM, HOJE, ModeloSimulado, montar_loja
from modelos import ErroDoModelo, LimiteAtingido, ModeloHTTP, Uso
from motor.parametros import Parametros
from web.ao_vivo import _Narrado
from web.log import linhas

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


@pytest.mark.skipif(not shutil.which("node"), reason="precisa do Node para montar o CSV da tela")
def test_csv_abre_no_excel_sem_virar_formula():
    registro, _ = rodar(Medido())
    log = do_log(registro)
    modulo = (Path(__file__).parents[1] / "web/estatico/csv.js").as_uri()
    roteiro = """const { montarCsv } = await import(process.argv[1]); let t = ""; for await (const p of process.stdin) t += p;
      const d = JSON.parse(t); process.stdout.write(montarCsv(d.log, d.produtos));"""
    entrada = json.dumps({"log": log, "produtos": {DEFEITO: {"nome": 'Creme "A"; 50 g'}}})
    fim = subprocess.run(["node", "--input-type=module", "-e", roteiro, modulo], input=entrada.encode(), capture_output=True)
    assert fim.returncode == 0, fim.stderr.decode()
    texto = fim.stdout.decode()
    assert texto.startswith("\ufeff")
    lidas = list(csv.DictReader(io.StringIO(texto[1:], newline=""), delimiter=";"))
    assert len(lidas) == len(log[0]["etapas"]) and {x["Produto"] for x in lidas} == {'Creme "A"; 50 g'}
    da_ia = [x["Texto escrito"] for x in lidas if x["Texto escrito"]]
    assert da_ia and all(t.startswith("'=") for t in da_ia)
    assert all(x["Tokens"] in ("", "110") and "." not in x["Segundos"] for x in lidas)
