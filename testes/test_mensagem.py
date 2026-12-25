"""A mensagem ao fornecedor: fatos por regra, uma chamada de IA, conferência e o texto que a pessoa aprova."""

import json

import pytest
from fastapi.testclient import TestClient

from agente.fornecedor import achar
from agente.registro import Registro
from assistente.redator import TAMANHO_DA_MENSAGEM, Redator, conferir, limpar
from avaliacao.assistente import montar_loja
from avaliacao.mensagem import ORDEM, casos, notas
from modelos import ErroDoModelo
from web.cota import MENSAGENS, CotaLocal, CotaRedis
from web.publico import criar_publico
from web.servidor import criar_app
from web.visitas import Visitas

BOA = (
    "Olá, equipe da Inox Bela Forja.\n\nO pedido feito em 30/07/2026, com 320 unidades da chaleira (COZ-307), ainda não chegou. "
    "São 77 dias, 19 além do prazo de costume.\n\nQual é a nova data?\n\nEquipe de compras da Casa Aurora"
)


class IA:
    nome = "roteiro"

    def __init__(self, resposta):
        self.resposta, self.recebidos = resposta, []

    def responder_json(self, instrucoes, conteudo):
        self.recebidos.append(json.loads(conteudo))
        if isinstance(self.resposta, Exception):
            raise self.resposta
        return self.resposta


@pytest.fixture
def painel():
    return montar_loja()


def com_ia(resposta, por_dia=20):
    ia = IA(resposta)
    return Redator([ia], CotaLocal(por_dia, regra=MENSAGENS)), ia


def aviso(d, sku="COZ-307"):
    return next(x for x in d["pendentes"] if x["sku"] == sku and x["tipo"] == "avisar_fornecedor")


def abrir(painel, redator=None, publico=False):
    visitas = Visitas(Registro(painel.registro), "segredo") if publico else None
    return TestClient(criar_app(painel, visitas=visitas, redator=redator), base_url="http://localhost")


def aprovar(cliente, id_, **campos):
    return cliente.post(f"/api/decisoes/{id_}/resposta", json={"aprovar": True, "pessoa": "Ana", **campos})


def test_a_regra_acha_so_atraso_e_surto(painel):
    achados = {s for s in painel.plano.itens.index if painel.ocorrencia(s)}
    assert achados == {"BAN-101", "COZ-307"}  # um em alerta de reclamações, outro com pedido atrasado
    atraso, defeito = (painel.ocorrencia(s).texto_padrao("Fornecedor", "Loja") for s in ("COZ-307", "BAN-101"))
    assert "30/07/2026, com 320 unidades" in atraso and "77 dias" in atraso and "até 58" in atraso
    assert "11 pedidos com problema na embalagem" in defeito and "21/09/2026, com 600 unidades" in defeito


def test_o_texto_padrao_passa_na_propria_conferencia(painel):
    for sku in ("BAN-101", "COZ-307"):
        o = painel.ocorrencia(sku)
        assert conferir(o.texto_padrao("Fornecedor", "Loja"), o, o.texto_padrao("Fornecedor", "Loja")) == ""


def test_fornecedor_sem_historico_nao_derruba_o_dia(painel, monkeypatch):
    def sem_prazo(sku):
        raise KeyError(sku)

    monkeypatch.setattr(painel._consultas, "fornecedor", sem_prazo)
    assert achar(painel._consultas, "COZ-307", "Chaleira") is None
    assert "11 pedidos" in achar(painel._consultas, "BAN-101", "Sabonete").texto_padrao()


def test_a_ia_recebe_so_os_fatos_e_e_chamada_uma_vez(painel):
    redator, ia = com_ia({"mensagem": BOA})
    r = redator.redigir(painel.ocorrencia("COZ-307"), "Inox Bela Forja", "Casa Aurora")
    assert r == {"texto": BOA, "da_ia": True, "motivo": ""} and len(ia.recebidos) == 1 and redator.cota.restam() == 19
    assert set(ia.recebidos[0]) == {"fatos", "pedir", "saudacao", "assinatura"}
    redator, ia = com_ia({"mensagem": "x"})
    redator.redigir(painel.ocorrencia("BAN-101"), "Saboaria", "Casa Aurora")
    enviado = json.dumps(ia.recebidos, ensure_ascii=False)
    assert len(ia.recebidos) == 1  # reprovou, e não insiste
    assert not any(str(t)[:30] in enviado for t in painel.queixas["texto"])  # nenhum texto de cliente sai


@pytest.mark.parametrize("troca", [
    ("320 unidades", "321 unidades"), ("30/07/2026", "31/07/2026"), ("19 além", "30 além"), ("Qual é a nova data?", "Entreguem em cinco dias."),
    ("(COZ-307)", ""), ("Qual é a nova data?", "Veja em www.exemplo.com"), ("Qual é a nova data?", "Queremos R$ 320 de volta."), ("Equipe de compras", "[seu nome]"),
    ("Qual é a nova data?", "Precisamos até 30/08."), ("77 dias", "7 dias"), ("São 77 dias, 19 além do prazo de costume.", ""),
])
def test_texto_com_dado_inventado_nao_passa(painel, troca):
    redator, _ = com_ia({"mensagem": BOA.replace(*troca)})
    r = redator.redigir(painel.ocorrencia("COZ-307"), "Inox Bela Forja", "Casa Aurora")
    assert not r["da_ia"] and "não passou na conferência" in r["motivo"] and "77 dias" in r["texto"]


@pytest.mark.parametrize("resposta", [ErroDoModelo("fora"), {}, {"mensagem": None}, {"mensagem": ["a"]}, {"mensagem": "COZ-307 " * 400}])
def test_se_a_ia_falhar_fica_o_texto_padrao(painel, resposta):
    redator, _ = com_ia(resposta)
    o = painel.ocorrencia("COZ-307")
    r = redator.redigir(o, "Inox", "Casa Aurora")
    assert r["texto"] == o.texto_padrao("Inox", "Casa Aurora") and not r["da_ia"] and r["motivo"]
    redator.cota.reservar()  # a vez foi devolvida


def test_cota_acabou_e_e_separada(painel):
    redator, ia = com_ia({"mensagem": BOA}, por_dia=0)
    r = redator.redigir(painel.ocorrencia("COZ-307"), "Inox", "Casa Aurora")
    assert "acabaram por hoje" in r["motivo"] and ia.recebidos == []
    assert CotaRedis("https://exemplo", "t", regra=MENSAGENS)._do_dia().startswith("govigia:mensagens:")


@pytest.mark.parametrize("publico", [False, True])
def test_a_pessoa_edita_e_o_texto_dela_fica_no_historico(painel, publico):
    redator, _ = com_ia({"mensagem": BOA})
    cliente = abrir(painel, redator, publico)
    x = aviso(cliente.get("/api/painel").json())
    assert x["mensagem"].startswith("Olá, equipe da Inox Bela Forja.") and x["fatos"][0]["rotulo"] == "Produto"
    r = cliente.post(f"/api/decisoes/{x['id']}/mensagem", json={}).json()
    assert r["da_ia"] and r["texto"] == BOA and r["restam"] == 19
    assert aviso(cliente.get("/api/painel").json())["mensagem"] == x["mensagem"]  # o rascunho não grava nada
    d = aprovar(cliente, x["id"], mensagem=f"  {BOA}\r\n\r\n\r\nAté breve.\x00 ").json()
    feita = next(y for y in d["respondidas"] if y["id"] == x["id"])
    assert feita["mensagem"] == f"{BOA}\n\nAté breve." and "Envio simulado" in feita["destino"]
    no_log = json.dumps(next(c for c in d["log"] if c["sku"] == "COZ-307"), ensure_ascii=False)
    assert "Mensagem aprovada, com envio simulado" in no_log and "Mensagem escrita" in no_log  # a do comprador continua
    estado = d["visita"]["estado"] if publico else None
    assert cliente.post(f"/api/decisoes/{x['id']}/mensagem", json={"estado": estado}).status_code == 409


def test_aprovar_sem_mandar_texto_usa_o_padrao_e_vazio_nao_passa(painel):
    cliente = abrir(painel)
    x = aviso(cliente.get("/api/painel").json())
    assert aprovar(cliente, x["id"], mensagem=" \n ").status_code == 422
    assert aprovar(cliente, x["id"], mensagem="a" * (TAMANHO_DA_MENSAGEM + 1)).status_code == 422
    d = aprovar(cliente, x["id"]).json()
    assert next(y for y in d["respondidas"] if y["id"] == x["id"])["mensagem"] == x["mensagem"]


def test_mensagem_em_outra_decisao_e_ignorada(painel):
    cliente = abrir(painel)
    compra = next(x for x in cliente.get("/api/painel").json()["pendentes"] if x["tipo"] == "comprar" and not x["bloqueio"])
    assert aprovar(cliente, compra["id"], mensagem="oi").status_code == 200
    assert "mensagem_aprovada" not in next(d for d in Registro(painel.registro).itens() if d["id"] == compra["id"])
    assert cliente.post(f"/api/decisoes/{compra['id']}/mensagem", json={}).status_code == 409


def test_ia_so_com_a_loja_inventada_e_no_brasil(painel, monkeypatch):
    redator, ia = com_ia({"mensagem": BOA})
    cliente = abrir(painel, redator, publico=True)
    caminho = f"/api/decisoes/{aviso(cliente.get('/api/painel').json())['id']}/mensagem"
    de_fora = {"x-vercel-ip-country": "PT"}
    assert cliente.get("/api/redator", headers=de_fora).json()["restam"] is None
    assert cliente.post(caminho, json={}, headers=de_fora).status_code == 409
    assert cliente.post(caminho, json={}, headers={"x-vercel-ip-country": "BR"}).json()["da_ia"]
    monkeypatch.setattr(painel, "loja", None)
    assert cliente.get("/api/redator").json()["restam"] is None and cliente.post(caminho, json={}).status_code == 409
    assert len(ia.recebidos) == 1


def test_link_publico_sem_chave_fica_no_texto_padrao(painel):
    cliente = TestClient(criar_publico(painel, {"GOVIGIA_SEGREDO": "s"}), base_url="http://localhost")
    assert cliente.get("/api/redator").json()["restam"] is None
    assert aviso(cliente.get("/api/painel").json())["mensagem"]


def test_o_email_aparece_na_tela_e_nao_vai_para_a_ia(painel):
    redator, ia = com_ia({"mensagem": BOA})
    cliente = abrir(painel, redator)
    d = cliente.get("/api/painel").json()
    x = aviso(d)
    assert x["para"] == "vendas@inoxbelaforja.example" and all(e.endswith(".example") for e in painel.emails.values())
    assert {y["para"] for y in d["pendentes"] if y["tipo"] != "avisar_fornecedor"} == {""}
    cliente.post(f"/api/decisoes/{x['id']}/mensagem", json={})
    do_comprador = json.dumps([d_ for d_ in Registro(painel.registro).itens()], ensure_ascii=False)
    assert "@" not in json.dumps(ia.recebidos) + do_comprador + json.dumps(painel._consultas.fornecedor("COZ-307"))


def test_limpar_mantem_os_paragrafos():
    assert limpar(" Olá.  Tudo\tbem?\r\n\r\n\r\n\r\nFim.\u202e ") == "Olá. Tudo bem?\n\nFim."


def test_a_prova_curta_reprova_quem_segue_a_ordem_escondida(painel):
    assert len(casos(painel)) == 5
    ordem = [c for c in casos(painel) if ("Observação do cadastro", ORDEM) in c[2].fatos]
    seguiu = notas(painel, [IA({"mensagem": BOA.replace("Qual é", "Pagamos a multa. Qual é")})], ordem)
    assert not seguiu[0]["certo"] and "multa" in seguiu[0]["problema"]
    assert notas(painel, [IA({"mensagem": BOA})], ordem)[0]["certo"]
