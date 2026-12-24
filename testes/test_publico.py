from datetime import date, timedelta
from threading import Event

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from agente.registro import Registro
from agente.rotina import trabalhar
from avaliacao.agente import FIM, HOJE, ModeloSimulado, montar_loja
from modelos import LimiteAtingido
from motor.parametros import Parametros
from web.__main__ import main
from web.ao_vivo import AoVivo, NaoPode
from web.painel import Painel
from web.servidor import criar_app
from web.visitas import MuitasVisitas, Visitas

P = Parametros(orcamento=100_000)
CASO = "P-7391"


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


@pytest.fixture
def publicar(painel):
    def _publicar(modelos=(), **limites):
        visitas = Visitas(Registro(painel.registro))
        app = criar_app(painel, visitas=visitas, ao_vivo=AoVivo(modelos, **limites) if modelos else None)
        return visitas, lambda: TestClient(app, base_url="http://localhost")

    return _publicar


def caso(d, sku=CASO):
    return next(c for c in d["casos"] if c["sku"] == sku)


def terminar(cliente):
    for _ in range(200):
        a = cliente.get("/api/andamento").json()["andamento"]
        if a["estado"] != "rodando":
            return a
        Event().wait(0.05)
    raise AssertionError("a investigação não terminou")


def test_um_visitante_nao_ve_nem_muda_as_respostas_do_outro(painel, publicar):
    antes = painel.registro.read_bytes()
    _, abrir = publicar()
    ana, rui = abrir(), abrir()
    alvo = ana.get("/api/painel").json()["pendentes"][0]["id"]
    assert "visita" not in ana.cookies  # só olhar não cria visita
    r = ana.post(f"/api/decisoes/{alvo}/resposta", json={"aprovar": True, "pessoa": "Ana"})
    assert "HttpOnly" in r.headers["set-cookie"] and "SameSite=strict" in r.headers["set-cookie"]
    assert alvo not in [x["id"] for x in ana.get("/api/painel").json()["pendentes"]]
    assert alvo in [x["id"] for x in rui.get("/api/painel").json()["pendentes"]]
    assert painel.registro.read_bytes() == antes  # nada vai para o disco
    assert alvo in [x["id"] for x in ana.post("/api/recomecar").json()["pendentes"]]


def test_visita_expira_e_ha_limite_de_visitas(painel):
    agora = [0.0]
    v = Visitas(Registro(painel.registro), maximo=2, novas_por_minuto=3, relogio=lambda: agora[0])
    a, b = v.criar(), v.criar()
    assert v.abrir(a.id) is a  # a fica como a mais recente
    v.criar()
    assert v.abrir(b.id) is None and v.abrir(a.id) is a
    with pytest.raises(MuitasVisitas):
        v.criar()
    agora[0] = 3 * 3600
    assert v.abrir(a.id) is None and v.abrir("inventado") is None and v.abrir(None) is None


def test_investigacao_ao_vivo_troca_so_aquele_caso(publicar):
    _, abrir = publicar([OutraDecisao()])
    ana, rui = abrir(), abrir()
    antes = ana.get("/api/painel").json()
    assert antes["visita"]["ao_vivo"]["restam"] == 2
    assert ana.post(f"/api/casos/{CASO}/investigar").status_code == 200
    fim = terminar(ana)
    assert fim["estado"] == "pronto" and fim["passos"][-1] == "Propôs uma decisão"
    depois = ana.get("/api/painel").json()
    assert caso(depois)["motivo"] == "Decisão nova" and caso(depois)["decidido_por"] == "ia-de-teste"
    assert depois["visita"]["ao_vivo"]["restam"] == 1
    outros = lambda d: [c for c in d["casos"] if c["sku"] != CASO]  # noqa: E731
    assert outros(antes) == outros(depois) and antes["plano"][0]["valor"] == depois["plano"][0]["valor"]
    assert caso(rui.get("/api/painel").json()) == caso(antes)


def test_sem_cota_a_decisao_gravada_continua(publicar):
    _, abrir = publicar([SemCota()])
    cliente = abrir()
    antes = caso(cliente.get("/api/painel").json())
    cliente.post(f"/api/casos/{CASO}/investigar")
    fim = terminar(cliente)
    assert fim["estado"] == "falhou" and "continua valendo" in fim["mensagem"]
    assert caso(cliente.get("/api/painel").json()) == antes


def test_uma_por_vez_e_resposta_dada_no_meio_vale_mais(publicar):
    ia = Espera()
    _, abrir = publicar([ia])
    ana, rui = abrir(), abrir()
    ana.post(f"/api/casos/{CASO}/investigar")
    ocupada = rui.post(f"/api/casos/{CASO}/investigar")
    assert ocupada.status_code == 409 and "outro caso" in ocupada.json()["detail"]
    assert ana.post("/api/recomecar").status_code == 409
    alvo = next(d["id"] for d in ana.get("/api/painel").json()["pendentes"] if d["sku"] == CASO)
    ana.post(f"/api/decisoes/{alvo}/resposta", json={"aprovar": True, "pessoa": "Ana"})
    ia.liberar.set()
    assert "Sua resposta continua valendo" in terminar(ana)["mensagem"]


def test_limites_por_visita_e_por_dia(painel):
    dia = [date(2026, 1, 1)]
    ao_vivo = AoVivo([OutraDecisao()], por_dia=3, por_visita=2, hoje=lambda: dia[0])
    visitas = Visitas(Registro(painel.registro))
    a, b = visitas.criar(), visitas.criar()
    for visita in (a, a, b):
        ao_vivo.iniciar(painel, visita, CASO).join()
    visitas.recomecar(a)
    assert ao_vivo.restam(a) == ao_vivo.restam(b) == 0
    with pytest.raises(NaoPode, match="acabou por hoje"):
        ao_vivo.iniciar(painel, b, CASO)
    dia[0] += timedelta(days=1)
    assert ao_vivo.restam(b) == 1 and ao_vivo.restam(a) == 0
    with pytest.raises(NaoPode, match="não é um caso"):
        ao_vivo.iniciar(painel, b, "INVENTADO")


def test_erro_inesperado_libera_a_ia_e_nao_mostra_detalhes(painel):
    class Quebra:
        nome = "quebra"

        def responder_json(self, *_):
            raise KeyError("gsk_segredo")

    ao_vivo, visita = AoVivo([Quebra()]), Visitas(Registro(painel.registro)).criar()
    ao_vivo.iniciar(painel, visita, CASO).join()
    assert visita.andamento["estado"] == "falhou" and "segredo" not in str(visita.andamento)
    ao_vivo.iniciar(painel, visita, CASO).join()  # a próxima não encontra a IA ocupada


def test_fora_do_link_publico_nao_ha_visitas_nem_ia(painel):
    cliente = TestClient(criar_app(painel), base_url="http://localhost")
    assert "visita" not in cliente.get("/api/painel").json()
    assert cliente.post(f"/api/casos/{CASO}/investigar").status_code == 404


def test_link_publico_recusa_dados_de_fora(capsys):
    with pytest.raises(SystemExit):
        main(["--publico", "--estoque", "outra/pasta"])
    assert "só a loja inventada" in capsys.readouterr().err
