import base64
import json
import os
import subprocess
import sys
import time
import zlib
from datetime import date, timedelta
from pathlib import Path
from threading import Event

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from agente.registro import Registro
from agente.rotina import trabalhar
from avaliacao.agente import FIM, HOJE, ModeloSimulado, montar_loja
from modelos import LimiteAtingido, ModeloHTTP
from motor.parametros import Parametros
from web.__main__ import main
from web.ao_vivo import AoVivo, _Narrado
from web.cota import CotaLocal, CotaRedis, NaoPode, cota_do_ambiente
from web.painel import Painel
from web.publico import criar_publico
from web.servidor import criar_app
from web.visitas import Visitas

P = Parametros(orcamento=100_000)
CASO = "P-7391"
SEGREDO = "segredo-de-teste"


class OutraDecisao(ModeloSimulado):
    nome = "ia-de-teste"

    def responder_json(self, instrucoes, conteudo):
        r = super().responder_json(instrucoes, conteudo)
        if "decisao" in r:
            r["decisao"] |= {"justificativa": "Decisão nova", "acoes": [{"tipo": "segurar", "dias": 7}]}
        return r


class SemCota:
    nome = "sem-cota"

    def responder_json(self, instrucoes, conteudo):
        raise LimiteAtingido("Limite de uso")


class Espera(OutraDecisao):
    """Fica parado até o teste liberar."""

    def __init__(self):
        self.liberar = Event()

    def responder_json(self, instrucoes, conteudo):
        self.liberar.wait(10)
        return super().responder_json(instrucoes, conteudo)


@pytest.fixture(scope="module")
def painel(tmp_path_factory):
    base, compras, queixas = montar_loja()
    arquivo = tmp_path_factory.mktemp("publico") / "decisoes.jsonl"
    trabalhar(base, compras, HOJE, FIM, [ModeloSimulado()], Registro(arquivo), queixas, P, referencias={})
    return Painel(base, compras, HOJE, pd.Timestamp(FIM), arquivo, queixas, parametros=P, referencias={})


def novo_servidor(painel, modelos=(), cota=None, segredo=SEGREDO, pulso=10):
    """Um servidor que acabou de ligar, como no Vercel. Dois deles só têm em comum o segredo e a cota."""
    ao_vivo = AoVivo(modelos, cota or CotaLocal(), pulso) if modelos else None
    return TestClient(criar_app(painel, visitas=Visitas(Registro(painel.registro), segredo), ao_vivo=ao_vivo), base_url="http://localhost")


def caso(d, sku=CASO):
    return next(c for c in d["casos"] if c["sku"] == sku)


def pendente(d, sku=None):
    return next(x["id"] for x in d["pendentes"] if sku in (None, x["sku"]))


def responder(cliente, id_, estado=None, aprovar=True):
    return cliente.post(f"/api/decisoes/{id_}/resposta", json={"aprovar": aprovar, "pessoa": "Ana", "motivo": "teste", "estado": estado})


def investigar(cliente, estado=None, sku=CASO):
    r = cliente.post(f"/api/casos/{sku}/investigar", json={"estado": estado})
    assert r.status_code == 200, r.text
    linhas = [json.loads(linha) for linha in r.text.splitlines()]
    return [n["passo"] for n in linhas if "passo" in n], linhas[-1]


def test_respostas_continuam_valendo_em_um_servidor_que_acabou_de_ligar(painel):
    antes = painel.registro.read_bytes()
    d = novo_servidor(painel).get("/api/painel").json()
    assert d["visita"]["estado"] is None
    respondidas, estado = [], None
    for _ in range(3):  # cada resposta cai em um servidor diferente
        alvo = pendente(d)
        d = responder(novo_servidor(painel), alvo, estado).json()
        estado = d["visita"]["estado"]
        respondidas.append(alvo)
    d = novo_servidor(painel).post("/api/visita", json={"estado": estado}).json()
    assert not set(respondidas) & {x["id"] for x in d["pendentes"]}
    assert set(respondidas) <= {x["id"] for x in d["respondidas"] if x["pessoa"] == "Ana"}
    assert responder(novo_servidor(painel), respondidas[0], estado).status_code == 409  # não se responde duas vezes
    # Quem não manda a cópia vê a demonstração do começo, e nada vai para o disco.
    assert respondidas[0] in [x["id"] for x in novo_servidor(painel).get("/api/painel").json()["pendentes"]]
    assert painel.registro.read_bytes() == antes


def test_copia_alterada_no_navegador_nao_e_aceita(painel):
    cliente = novo_servidor(painel)
    estado = responder(cliente, pendente(cliente.get("/api/painel").json())).json()["visita"]["estado"]
    cru = base64.urlsafe_b64decode(estado)
    mudancas = json.loads(zlib.decompress(cru[32:]))
    mudancas["novas"][0]["valor"] = 1
    forjado = base64.urlsafe_b64encode(cru[:32] + zlib.compress(json.dumps(mudancas).encode())).decode()
    for ruim in (forjado, estado[:-8], "x", "não é base64 ✓", "A" * 100):
        assert cliente.post("/api/visita", json={"estado": ruim}).status_code == 410, ruim[:20]
        assert responder(cliente, 1, ruim).status_code == 410
    assert novo_servidor(painel, segredo="outro").post("/api/visita", json={"estado": estado}).status_code == 410
    assert cliente.post("/api/visita", json={"estado": "A" * 400_001}).status_code == 422
    # O selo de uma visita não serve como o de uma investigação.
    assert cliente.post("/api/visita", json={"troca": estado}).json()["trocou"] is None


def test_sem_o_segredo_a_tela_abre_mas_nao_aceita_respostas(painel):
    cliente = novo_servidor(painel, segredo=None)
    d = cliente.get("/api/painel").json()
    r = responder(cliente, pendente(d))
    assert r.status_code == 503 and "GOVIGIA_SEGREDO" in r.json()["detail"]


def test_investigacao_ao_vivo_troca_so_aquele_caso(painel):
    cliente = novo_servidor(painel, [OutraDecisao()])
    antes = cliente.get("/api/painel").json()
    assert antes["visita"]["ao_vivo"] == {"restam": 10, "por_visita": 2}
    passos, fim = investigar(cliente)
    assert fim["fim"] == "pronto" and passos[-1] == "Propôs uma decisão"
    depois = novo_servidor(painel).post("/api/visita", json={"troca": fim["troca"]}).json()
    assert depois["trocou"] is True
    assert caso(depois)["motivo"] == "Decisão nova" and caso(depois)["decidido_por"] == "ia-de-teste"
    outros = lambda d: [c for c in d["casos"] if c["sku"] != CASO]  # noqa: E731
    assert outros(antes) == outros(depois) and antes["plano"][0]["valor"] == depois["plano"][0]["valor"]
    # A decisão nova fica na cópia e pode ser vista e respondida em outro servidor.
    estado = depois["visita"]["estado"]
    assert caso(novo_servidor(painel).post("/api/visita", json={"estado": estado}).json()) == caso(depois)
    assert cliente.get("/api/painel").json()["visita"]["ao_vivo"]["restam"] == 9


def test_sem_cota_do_groq_a_decisao_gravada_continua(painel):
    _, fim = investigar(novo_servidor(painel, [SemCota()]))
    assert fim["fim"] == "falhou" and "continua valendo" in fim["mensagem"] and "troca" not in fim


def test_resposta_dada_durante_a_investigacao_vale_mais(painel):
    cliente = novo_servidor(painel, [OutraDecisao()])
    d = cliente.get("/api/painel").json()
    _, fim = investigar(cliente)
    estado = responder(cliente, pendente(d, CASO)).json()["visita"]["estado"]
    r = cliente.post("/api/visita", json={"estado": estado, "troca": fim["troca"]}).json()
    assert r["trocou"] is False and r["visita"]["estado"] == estado
    ja = cliente.post(f"/api/casos/{CASO}/investigar", json={"estado": estado})
    assert ja.status_code == 409 and "já respondeu" in ja.json()["detail"]


def test_uma_investigacao_por_vez_com_sinal_de_vida(painel):
    ia, cota = Espera(), CotaLocal()
    ao_vivo, registro = AoVivo([ia], cota, pulso=0.05), Registro(painel.registro)
    novidades = ao_vivo.investigar(painel, registro, CASO)
    assert next(novidades) == {}  # sem sinal de vida, a conexão poderia cair
    with pytest.raises(NaoPode, match="outro caso"):
        ao_vivo.investigar(painel, registro, CASO)
    ia.liberar.set()
    assert list(novidades)[-1]["fim"] == "pronto"
    assert cota.restam() == 9
    with pytest.raises(NaoPode, match="não é um caso"):
        ao_vivo.investigar(painel, registro, "INVENTADO")
    assert cota.restam() == 9


def test_erro_inesperado_libera_a_ia_e_nao_mostra_detalhes(painel, capsys):
    class Quebra:
        nome = "quebra"

        def responder_json(self, *_):
            raise KeyError("gsk_segredo")

    cliente = novo_servidor(painel, [Quebra()])
    for _ in range(2):  # a segunda não encontra a IA ocupada
        _, fim = investigar(cliente)
        assert fim["fim"] == "falhou" and "segredo" not in str(fim)
    assert "segredo" not in capsys.readouterr().out


def test_espera_entre_tentativas_nao_passa_do_tempo_do_servidor():
    m = _Narrado(ModeloHTTP("https://ia.exemplo", "m", "chave"), print, prazo=time.monotonic() + 5)
    with pytest.raises(LimiteAtingido, match="passou do tempo"):
        m._modelo.esperar(60)
    m._prazo = 0
    with pytest.raises(LimiteAtingido):
        m.responder_json("", "")


def test_cota_do_dia_na_memoria():
    dia = [date(2026, 1, 1)]
    cota = CotaLocal(por_dia=2, dia=lambda: dia[0])
    for _ in range(2):
        ficha = cota.reservar()
        cota.soltar("de outra pessoa")
        with pytest.raises(NaoPode, match="outro caso"):
            cota.reservar()
        cota.soltar(ficha)
    with pytest.raises(NaoPode, match="acabou por hoje"):
        cota.reservar()
    dia[0] += timedelta(days=1)
    assert cota.restam() == 2


def test_cota_fora_do_servidor(monkeypatch):
    respostas, pedidos = [], []
    monkeypatch.setattr(CotaRedis, "_pedir", lambda self, *c: pedidos.append(c) or _dar(respostas.pop(0)))
    agora = [0.0]
    cota = CotaRedis("https://redis.exemplo", "t", por_dia=10, relogio=lambda: agora[0])
    respostas += ["4"]
    assert cota.restam() == cota.restam() == 6 and len(pedidos) == 1  # não pergunta a cada visita
    respostas += [5, None]
    ficha = cota.reservar()
    assert cota.restam() == 10 and pedidos[1][0] == "EVAL" and ficha in pedidos[1]
    for resposta, texto in ((-1, "outro caso"), (-2, "acabou por hoje"), (OSError(), "não está disponível")):
        respostas += [resposta]
        with pytest.raises(NaoPode, match=texto):
            cota.reservar()
    respostas += [OSError(), OSError()]
    assert cota.restam() is None  # sem saber quanto resta, a tela não oferece a IA
    cota.soltar(ficha)  # a falha aqui não derruba nada
    with pytest.raises(ValueError, match="https"):
        CotaRedis("http://redis.exemplo", "t")


def _dar(resposta):
    if isinstance(resposta, Exception):
        raise resposta
    return resposta


def test_configuracao_do_vercel(painel, capsys):
    redis = {"KV_REST_API_URL": "https://r.exemplo", "KV_REST_API_TOKEN": "t"}
    assert isinstance(cota_do_ambiente({}), CotaLocal) and cota_do_ambiente({"VERCEL": "1"}) is None
    assert isinstance(cota_do_ambiente({"VERCEL": "1"} | redis), CotaRedis)
    ia = {"GOVIGIA_IA_URL": "https://ia.exemplo", "GOVIGIA_IA_MODELO": "m", "GOVIGIA_IA_CHAVE": "gsk_segredo"}
    app = criar_publico(painel, {"VERCEL": "1", "GOVIGIA_SEGREDO": SEGREDO} | ia)
    cliente = TestClient(app, base_url="https://govigia.vercel.app")
    r = cliente.get("/api/painel")
    assert r.json()["visita"]["ao_vivo"] is None  # sem Redis não há como contar
    assert "segredo" not in r.text + capsys.readouterr().out
    assert TestClient(app, base_url="https://outro.exemplo").get("/").status_code == 400
    assert cliente.post("/api/visita", json={}, headers={"Origin": "https://outro.vercel.app"}).status_code == 403


def test_entrada_do_vercel_nao_grava_fora_da_pasta_temporaria(tmp_path):
    raiz = Path(__file__).parent.parent
    codigo = "import app; print(app.app.title)"
    r = subprocess.run(
        [sys.executable, "-c", codigo], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8",
        env=os.environ | {"PYTHONPATH": str(raiz), "VERCEL": "1", "PYTHONUTF8": "1"},
    )
    assert "GoVigIA" in r.stdout, r.stderr
    assert not list(tmp_path.iterdir())


def test_fora_do_link_publico_nao_ha_visitas_nem_ia(painel):
    cliente = TestClient(criar_app(painel), base_url="http://localhost")
    assert "visita" not in cliente.get("/api/painel").json()
    assert cliente.post(f"/api/casos/{CASO}/investigar", json={}).status_code == 404
    assert cliente.post("/api/visita", json={}).status_code == 404


def test_link_publico_recusa_dados_de_fora(capsys):
    with pytest.raises(SystemExit):
        main(["--publico", "--estoque", "outra/pasta"])
    assert "só a loja inventada" in capsys.readouterr().err


@pytest.mark.parametrize("modelo, esperado", [(SemCota(), LimiteAtingido), (OutraDecisao(), None)])
def test_investigacao_que_falha_avisa_quem_cuida_do_site(painel, modelo, esperado):
    avisos = []
    ao_vivo = AoVivo([modelo], CotaLocal(), avisar=lambda onde, falha: avisos.append((onde, type(falha))))
    cliente = TestClient(criar_app(painel, visitas=Visitas(Registro(painel.registro), SEGREDO), ao_vivo=ao_vivo), base_url="http://localhost")
    investigar(cliente)
    assert avisos == ([("Investigação ao vivo", esperado)] if esperado else [])
