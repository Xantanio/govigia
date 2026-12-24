import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from agente.prompt import INSTRUCOES as INSTRUCOES_DO_AGENTE
from leitor.leitura import INSTRUCOES as INSTRUCOES_DO_LEITOR
from modelos import ErroDoModelo, LimiteAtingido, ModeloHTTP, modelos_do_ambiente


@pytest.fixture
def provedor():
    """Servidor local que devolve as respostas combinadas, na ordem."""
    servidores = []

    def _criar(*respostas):
        fila, recebidos = list(respostas), []

        class Atendente(BaseHTTPRequestHandler):
            def do_POST(self):
                recebidos.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                codigo, corpo, cabecalhos = fila.pop(0)
                self.send_response(codigo)
                for nome, valor in cabecalhos.items():
                    self.send_header(nome, valor)
                self.end_headers()
                self.wfile.write(corpo.encode())

            def log_message(self, *_):
                pass

        servidor = HTTPServer(("127.0.0.1", 0), Atendente)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        servidores.append(servidor)
        esperas = []
        modelo = ModeloHTTP(f"http://127.0.0.1:{servidor.server_port}/v1", "m", "segredo", esperar=esperas.append)
        return modelo, recebidos, esperas

    yield _criar
    for s in servidores:
        s.shutdown()
        s.server_close()


def certo(conteudo='{"ok": 1}'):
    corpo = {"choices": [{"message": {"content": conteudo}}], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}
    return 200, json.dumps(corpo), {}


def test_responde_e_conta_o_uso(provedor):
    modelo, recebidos, _ = provedor(certo())
    assert modelo.responder_json("regras", "texto") == {"ok": 1}
    assert (modelo.uso.chamadas, modelo.uso.tokens_entrada, modelo.uso.tokens_saida) == (1, 7, 3)
    caminho, corpo = recebidos[0]
    assert caminho == "/v1/chat/completions"
    assert [m["content"] for m in corpo["messages"]] == ["regras", "texto"]


def test_espera_o_tempo_pedido_quando_passa_do_limite(provedor):
    modelo, _, esperas = provedor((429, "{}", {"retry-after": "4"}), certo())
    assert modelo.responder_json("r", "t") == {"ok": 1}
    assert esperas == [4.5]


def test_limite_diario_para_na_hora(provedor):
    modelo, recebidos, esperas = provedor((429, "{}", {"retry-after": "864"}))
    with pytest.raises(LimiteAtingido):
        modelo.responder_json("r", "t")
    assert (len(recebidos), esperas) == (1, [])


def test_limite_diz_o_que_acabou_sem_citar_a_conta(provedor):
    mensagem = "Rate limit reached for model `m` in organization `org_x` on tokens per day (TPD): Limit 200000, Used 199500, Requested 2600."
    modelo, _, _ = provedor((429, json.dumps({"error": {"message": mensagem}}), {"retry-after": "864"}))
    with pytest.raises(LimiteAtingido) as erro:
        modelo.responder_json("r", "t")
    assert str(erro.value) == "Limite de uso de m (tokens por dia, 199500 de 200000): libera em 14 min"


def do_gemini(cota):
    detalhes = [{"violations": [{"quotaId": f"GenerateRequests{cota}PerProjectPerModel-FreeTier"}]}, {"retryDelay": "34s"}]
    return 429, json.dumps([{"error": {"code": 429, "message": "Quota exceeded", "details": detalhes}}]), {}


def test_gemini_espera_no_limite_por_minuto_e_para_no_limite_do_dia(provedor):
    modelo, _, esperas = provedor(do_gemini("PerMinute"), certo())
    assert modelo.responder_json("r", "t") == {"ok": 1} and esperas == [34.5]
    modelo, recebidos, _ = provedor(do_gemini("PerDay"))
    with pytest.raises(LimiteAtingido, match="por dia"):
        modelo.responder_json("r", "t")
    assert len(recebidos) == 1


def test_chave_recusada_para_na_hora_e_nao_aparece_no_erro(provedor):
    modelo, recebidos, _ = provedor((401, "chave segredo inválida", {}))
    with pytest.raises(ErroDoModelo) as erro:
        modelo.responder_json("r", "t")
    assert len(recebidos) == 1
    assert "segredo" not in str(erro.value) + repr(modelo)


def test_pedido_recusado_mostra_o_motivo_sem_a_chave(provedor):
    corpo = json.dumps({"error": {"message": "'messages' must contain the word 'json' (segredo)"}})
    modelo, recebidos, _ = provedor((400, corpo, {}))
    with pytest.raises(ErroDoModelo, match="must contain the word 'json'") as erro:
        modelo.responder_json("r", "t")
    assert len(recebidos) == 1
    assert "segredo" not in str(erro.value)


@pytest.mark.parametrize(
    "erro", [{"code": "json_validate_failed"}, {"message": "Tool choice is none, but model called a tool"}]
)
def test_falha_do_proprio_modelo_ganha_nova_tentativa_com_variacao(provedor, erro):
    modelo, recebidos, _ = provedor((400, json.dumps({"error": erro}), {}), certo())
    assert modelo.responder_json("r", "t") == {"ok": 1}
    assert [corpo["temperature"] for _, corpo in recebidos] == [0, 0.4]


@pytest.mark.parametrize("instrucoes", [INSTRUCOES_DO_AGENTE, INSTRUCOES_DO_LEITOR])
def test_instrucoes_pedem_json(instrucoes):
    """O modo JSON do provedor recusa a chamada quando as instruções não falam em JSON."""
    assert "JSON" in instrucoes


def test_desiste_depois_do_limite_de_tentativas(provedor):
    modelo, recebidos, esperas = provedor(*[(503, "{}", {})] * 6)
    with pytest.raises(ErroDoModelo):
        modelo.responder_json("r", "t")
    assert (len(recebidos), len(esperas)) == (6, 5)


@pytest.mark.parametrize("conteudo", ["não é json", "[1]"])
def test_resposta_fora_do_formato_vira_erro(provedor, conteudo):
    with pytest.raises(ErroDoModelo):
        provedor(certo(conteudo))[0].responder_json("r", "t")


def test_trocar_de_provedor_e_so_configuracao():
    ambiente = {"GOVIGIA_IA_URL": "http://localhost:11434/v1", "GOVIGIA_IA_MODELO": "outro", "GOVIGIA_IA_CHAVE": "x"}
    (modelo,) = modelos_do_ambiente(ambiente)
    assert (modelo.url, modelo.nome) == ("http://localhost:11434/v1", "outro")
    with pytest.raises(ErroDoModelo, match="GOVIGIA_IA_CHAVE"):
        modelos_do_ambiente(ambiente | {"GOVIGIA_IA_CHAVE": ""})
    principal, reserva = modelos_do_ambiente(ambiente | {"GOVIGIA_IA_MODELO_RESERVA": "b"})
    assert (principal.nome, reserva.nome) == ("outro", "b")


def test_agente_pode_ter_modelo_proprio():
    ambiente = {
        "GOVIGIA_IA_URL": "http://x/v1", "GOVIGIA_IA_CHAVE": "x", "GOVIGIA_IA_MODELO": "a", "GOVIGIA_IA_MODELO_RESERVA": "b",
    }
    assert [m.nome for m in modelos_do_ambiente(ambiente, do_agente=True)] == ["a", "b"]
    ambiente["GOVIGIA_IA_MODELO_AGENTE"] = "b"
    assert [m.nome for m in modelos_do_ambiente(ambiente, do_agente=True)] == ["b", "a"]
    assert [m.nome for m in modelos_do_ambiente(ambiente)] == ["a", "b"]
