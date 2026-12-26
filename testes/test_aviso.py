import json

import pytest

from modelos import ErroDoModelo, LimiteAtingido
from web.aviso import SILENCIO, SILENCIO_DA_COTA, Aviso, aviso_do_ambiente, motivo, sem_aviso
from web.cota import CotaRedis

SLACK = "https://hooks.slack.com/services/T/B/token-secreto"


@pytest.fixture
def enviados(monkeypatch):
    lista = []

    class Resposta:
        __enter__ = __exit__ = lambda *_: None

    monkeypatch.setattr("urllib.request.urlopen", lambda pedido, timeout: lista.append(json.loads(pedido.data)) or Resposta())
    return lista


def test_a_mesma_falha_avisa_uma_vez_por_periodo(enviados):
    agora = [0.0]
    avisar = Aviso(SLACK, relogio=lambda: agora[0])
    for _ in range(50):
        avisar("Ajuda", ErroDoModelo("O provedor recusou a chamada (erro 401)"))
    assert len(enviados) == 1 and "erro 401" in enviados[0]["text"]
    avisar("Investigação ao vivo", ErroDoModelo("O provedor recusou a chamada (erro 401)"))
    agora[0] = SILENCIO + 1
    avisar("Ajuda", ErroDoModelo("O provedor recusou a chamada (erro 401)"))
    assert len(enviados) == 3


def test_a_cota_que_acabou_avisa_uma_vez_por_dia_e_diz_que_nao_e_defeito(enviados):
    agora = [0.0]
    avisar = Aviso(SLACK, relogio=lambda: agora[0])
    for agora[0] in (0, SILENCIO + 1, SILENCIO_DA_COTA + 1):
        avisar("Ajuda", LimiteAtingido("Limite de uso de m"))
    assert len(enviados) == 2 and "Sem defeito" in enviados[0]["text"]


def test_o_aviso_nao_leva_a_resposta_do_provedor():
    assert motivo(ErroDoModelo("O provedor recusou a chamada (erro 400: conta org_123, texto do visitante)")) == "o provedor respondeu com erro 400"
    assert motivo(KeyError("texto do visitante")) == "erro do tipo KeyError"


def test_aviso_que_falha_nao_derruba_a_tela_nem_mostra_o_endereco(monkeypatch, capsys):
    def cai(*_, **__):
        raise OSError(SLACK)

    monkeypatch.setattr("urllib.request.urlopen", cai)
    Aviso(SLACK)("Ajuda", "falhou")
    saida = capsys.readouterr().out
    assert "OSError" in saida and "token-secreto" not in saida


def test_outro_servidor_nao_repete_o_aviso(enviados, monkeypatch):
    anotados = set()
    monkeypatch.setattr(CotaRedis, "_pedir", lambda self, *c: None if c[1] in anotados else anotados.add(c[1]) or "OK")
    for _ in range(2):  # cada servidor começa com a memória vazia
        Aviso(SLACK, CotaRedis("https://redis.exemplo", "t").primeira_vez)("Ajuda", "falhou")
    assert len(enviados) == 1


def test_redis_fora_do_ar_avisa_mesmo_sem_poder_anotar(enviados, monkeypatch):
    def cai(self, *_):
        raise OSError

    monkeypatch.setattr(CotaRedis, "_pedir", cai)
    cota = CotaRedis("https://redis.exemplo", "t")
    cota.avisar = Aviso(SLACK, cota.primeira_vez)
    assert cota.restam() is None and cota.restam() is None
    assert len(enviados) == 1 and "Redis" in enviados[0]["text"]


@pytest.mark.parametrize("url", ["", "http://hooks.slack.com/services/x", "https://hooks.slack.com.exemplo/x", "qualquer coisa"])
def test_so_aceita_o_slack(url, capsys):
    assert aviso_do_ambiente({"GOVIGIA_AVISO_URL": url}) is sem_aviso
    assert "exemplo" not in capsys.readouterr().out


def test_os_logs_dizem_se_o_aviso_esta_ligado_sem_mostrar_o_endereco(capsys):
    assert isinstance(aviso_do_ambiente({"GOVIGIA_AVISO_URL": SLACK}), Aviso)
    saida = capsys.readouterr().out
    assert "Aviso de falha ligado" in saida and "token-secreto" not in saida
