import argparse
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from agente.registro import AGUARDANDO, Registro
from agente.rotina import trabalhar
from avaliacao.agente import FIM, HOJE, ModeloSimulado, montar_loja
from motor.parametros import Parametros
from web import decisoes
from web import demo
from web.__main__ import conferir_periodo, ler_data, main, nomes_dos_fornecedores
from web.decisoes import caso, casos, reais, situacao
from web.painel import Painel
from web.servidor import criar_app

P = Parametros(orcamento=100_000)


@pytest.fixture
def abrir(tmp_path):
    """A tela sobre a loja inventada. ``rodar`` diz se o agente simulado já trabalhou."""
    arquivo = tmp_path / "decisoes.jsonl"

    def _abrir(rodar=True, queixas="todas", **opcoes):
        base, compras, todas = montar_loja()
        queixas = todas if isinstance(queixas, str) else queixas
        if rodar:
            trabalhar(base, compras, HOJE, FIM, [ModeloSimulado()], Registro(arquivo), queixas, P, referencias={})
        painel = Painel(base, compras, HOJE, pd.Timestamp(FIM), arquivo, queixas, parametros=P, referencias={}, **opcoes)
        return TestClient(criar_app(painel), base_url="http://localhost"), painel

    return _abrir


def responder(cliente, id_, aprovar=True, pessoa="Ana", motivo="", **opcoes):
    corpo = {"aprovar": aprovar, "pessoa": pessoa, "motivo": motivo}
    return cliente.post(f"/api/decisoes/{id_}/resposta", json=corpo, **opcoes)


def test_valor_em_reais():
    assert reais(12345.6) == "R$ 12.345,60"


def test_dados_da_tela(abrir):
    cliente, _ = abrir()
    d = cliente.get("/api/painel").json()
    assert d["resumo"]["aguardando"] == len(d["pendentes"]) > 0
    assert d["resumo"]["em_alerta"] == 1 and d["avisos"] == []
    assert [c["por_regra"] for c in d["casos"]] == [False, True, True]  # o agente primeiro; compra por regra só aparece no plano
    o = d["orcamento"]
    assert o["feito"] + o["reservado"] + o["livre"] == pytest.approx(o["total"])
    assert {c["tom"] for c in d["casos"]} == {"adiada", "suspensa"}
    for grupo in ("pendentes", "casos", "plano", "fora", "parados"):
        assert all(x["sku"] in d["produtos"] for x in d[grupo])
    json.dumps(d, allow_nan=False)


def test_cada_decisao_traz_motivo_numeros_e_provas(abrir):
    cliente, _ = abrir()
    por_sku = {c["sku"]: c for c in cliente.get("/api/painel").json()["casos"]}
    defeito, lote = por_sku["P-7391"], por_sku["P-8214"]
    assert defeito["acao"] == "Suspender a compra e rever em 14 dias"
    assert defeito["numeros"][0] == {"rotulo": "Pedidos com queixa em 14 dias", "valor": "9"}
    assert defeito["sugestao"].startswith("O cálculo sugeria comprar")
    assert [x["acao"] for x in defeito["outras"]] == ["Pausar a venda", "Avisar o fornecedor"]
    assert lote["acao"] == "Adiar a compra e rever em 30 dias"
    assert any("além do que se vende em 180 dias" in f for p in lote["provas"] for f in p["fatos"])
    assert lote["decidido_por"] == "Regra do sistema" and defeito["decidido_por"] == "Regra, sem IA (simulação)"


def test_situacao_nao_se_mistura_com_o_tipo_de_decisao(abrir):
    cliente, _ = abrir()
    d = cliente.get("/api/painel").json()
    defeito = next(c for c in d["casos"] if c["sku"] == "P-7391")
    assert defeito["tom"] == "suspensa" and defeito["situacao"]["fase"] == "automatica"
    assert {x["situacao"]["fase"] for x in defeito["outras"]} == {"aguardando"}  # pausar a venda espera uma pessoa
    assert next(x for x in d["plano"] if x["sku"] == "P-7391")["situacao"]["texto"] == "Compra suspensa"


CONFERE_FILTROS = """
const { opcoesDeTipo, opcoesDeSituacao, passaNoTipo, passaNaSituacao } = await import(process.argv[1]);
let dados = "";
for await (const parte of process.stdin) dados += parte;
const d = JSON.parse(dados), saida = {};
for (const [aba, itens] of Object.entries({ decisoes: d.casos, plano: d.plano, historico: d.respondidas, log: d.log })) {
  saida[aba] = opcoesDeSituacao(aba, itens).flatMap(([situacao, rotulo]) => [[undefined], ...(opcoesDeTipo(aba, itens) ?? [])].map(([tipo]) => ({
    tipo: tipo ?? null, rotulo, itens: itens.filter((x) => passaNoTipo(aba, x, tipo) && passaNaSituacao(x, situacao)),
  })));
}
console.log(JSON.stringify(saida));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="precisa do Node para rodar o filtro da tela")
def test_filtro_e_etiqueta_sempre_concordam(abrir):
    """O caso que confundia: a compra suspensa é automática, e as propostas do mesmo produto foram respondidas."""
    cliente, painel = abrir()
    pendentes = cliente.get("/api/painel").json()["pendentes"]
    defeito = {d["tipo"]: d["id"] for d in pendentes if d["sku"] == "P-7391"}
    responder(cliente, defeito["pausar_venda"], aprovar=True)
    responder(cliente, defeito["avisar_fornecedor"], aprovar=False)
    responder(cliente, next(d["id"] for d in pendentes if d["tipo"] == "comprar"), aprovar=True)
    d = cliente.get("/api/painel").json()
    # Os estados que esta loja não produz, copiados de um item que existe.
    extra = next(i for i in Registro(painel.registro).itens() if i["sku"] != "P-7391") | {"status": "sem_decisao"}
    d["casos"] += [caso([extra])] + [caso([extra | {"status": s, "respondido_por": q}]) for s, q in (
        ("executada", "Ana"), ("recusada", "Ana"), ("recusada", "regra"), (AGUARDANDO, None),
    )]
    assert {c["situacao"]["fase"] for c in d["casos"]} == {"aguardando", "aprovada", "recusada", "automatica", "analise", "cancelada"}

    modulo = (Path(__file__).parents[1] / "web/estatico/filtros.js").as_uri()
    fim = subprocess.run(
        ["node", "--input-type=module", "-e", CONFERE_FILTROS, modulo], input=json.dumps(d), capture_output=True, text=True, encoding="utf-8"
    )
    assert fim.returncode == 0, fim.stderr
    abas = json.loads(fim.stdout)
    for aba, lista in (("decisoes", d["casos"]), ("plano", d["plano"]), ("historico", d["respondidas"]), ("log", d["log"])):
        for escolha in abas[aba]:
            assert all(x["situacao"]["texto"] == escolha["rotulo"] for x in escolha["itens"])
        # Cada item aparece em uma situação, e só em uma. O mesmo vale quando se combina com o tipo.
        assert sum(len(e["itens"]) for e in abas[aba] if e["tipo"] is None) == len(lista)
        if aba != "plano":
            assert sum(len(e["itens"]) for e in abas[aba] if e["tipo"]) == len(lista)
    achados = {e["rotulo"] for e in abas["decisoes"] if any(x["sku"] == "P-7391" for x in e["itens"])}
    assert achados == {"Automática"}
    propostas = {e["rotulo"]: e["tipo"] for e in abas["historico"] if e["tipo"] and any(x["sku"] == "P-7391" for x in e["itens"])}
    assert propostas == {"Aprovada": "pausar_venda", "Recusada": "avisar_fornecedor"}


def test_aprovar_e_recusar_ficam_gravados(abrir):
    cliente, painel = abrir()
    primeiro, segundo = (d["id"] for d in cliente.get("/api/painel").json()["pendentes"][:2])
    antes = len(cliente.get("/api/painel").json()["pendentes"])
    assert responder(cliente, primeiro).status_code == 200
    d = responder(cliente, segundo, aprovar=False, pessoa="Rui", motivo="Preço vai cair").json()
    assert len(d["pendentes"]) == antes - 2
    gravado = {i["id"]: i for i in Registro(painel.registro).itens()}
    assert gravado[primeiro]["status"] == "executada" and gravado[primeiro]["respondido_por"] == "Ana"
    assert gravado[segundo]["motivo_da_resposta"] == "Preço vai cair"
    assert situacao(gravado[segundo])["texto"] == "Recusada" and situacao(gravado[segundo])["pessoa"] == "Rui"
    historico = {x["id"]: x for x in d["respondidas"]}
    assert historico[primeiro]["pessoa"] == "Ana" and historico[primeiro]["quando"].endswith("Z")
    assert historico[segundo]["situacao"]["fase"] == "recusada" and historico[segundo]["situacao"]["motivo"] == "Preço vai cair"
    assert all(x["destino"] for x in d["respondidas"])
    assert not set(historico) & {x["id"] for x in d["pendentes"]}
    repetida = responder(cliente, primeiro)
    assert repetida.status_code == 409 and "não está aguardando" in repetida.json()["detail"]


def test_resposta_dada_no_terminal_aparece_na_tela(abrir):
    cliente, painel = abrir()
    alvo = cliente.get("/api/painel").json()["pendentes"][0]["id"]
    Registro(painel.registro).responder(alvo, True, "Ana", 1e9)
    assert alvo not in [d["id"] for d in cliente.get("/api/painel").json()["pendentes"]]


def test_compra_nao_pode_ser_aprovada_se_o_produto_entrou_em_alerta(abrir):
    """A proposta é de antes do alerta. A tela mostra o bloqueio, e o servidor também recusa."""
    cliente, painel = abrir()
    compra = next(d for d in cliente.get("/api/painel").json()["pendentes"] if d["tipo"] == "comprar")
    assert compra["bloqueio"] == ""
    painel.em_alerta = frozenset({compra["sku"]})
    depois = next(d for d in cliente.get("/api/painel").json()["pendentes"] if d["id"] == compra["id"])
    assert "alerta de reclamações" in depois["bloqueio"]
    r = responder(cliente, compra["id"])
    assert r.status_code == 409 and "entrou em alerta" in r.json()["detail"]
    assert responder(cliente, compra["id"], aprovar=False, motivo="Alerta").status_code == 200


def test_sem_leitura_das_reclamacoes_a_tela_avisa(abrir):
    cliente, _ = abrir(queixas=None)
    d = cliente.get("/api/painel").json()
    assert "não foram lidas" in d["avisos"][0] and d["resumo"]["em_alerta"] is None


def test_sem_decisoes_a_tela_mostra_o_plano(abrir):
    cliente, _ = abrir(rodar=False)
    d = cliente.get("/api/painel").json()
    assert d["plano"] and d["casos"] == [] and "ainda não rodou" in d["avisos"][-1]


def test_prazo_mostra_quando_pedir_e_quando_falta(abrir):
    cliente, _ = abrir()
    prazos = [x["prazo"] for x in cliente.get("/api/painel").json()["plano"] if x["prazo"]]
    assert prazos and all(p["texto"] in ("Atrasado: peça hoje", "Peça hoje") or p["texto"].startswith("Peça até") for p in prazos)
    assert all(p["data"] >= f"{HOJE:%Y-%m-%d}" for p in prazos)


def test_so_a_propria_tela_pode_responder(abrir):
    cliente, _ = abrir()
    alvo = cliente.get("/api/painel").json()["pendentes"][0]["id"]
    assert responder(cliente, alvo, headers={"Origin": "http://outro.site"}).status_code == 403
    assert responder(cliente, alvo, headers={"Host": "outro.site"}).status_code == 400
    assert responder(cliente, alvo, pessoa="").status_code == 422
    assert responder(cliente, alvo, headers={"Origin": "http://localhost"}).status_code == 200


def test_pagina_e_arquivos_sao_entregues_com_protecao(abrir):
    cliente, _ = abrir()
    pagina = cliente.get("/")
    assert "GoVigIA" in pagina.text and "default-src 'self'" in pagina.headers["content-security-policy"]
    for nome, tipo in (("app.js", "text/javascript"), ("estilo.css", "text/css"), ("icone.svg", "image/svg+xml")):
        assert cliente.get(f"/estatico/{nome}").headers["content-type"].startswith(tipo)
    assert "innerHTML" not in cliente.get("/estatico/app.js").text


def test_caso_sem_decisao_pede_analise():
    registro = Registro()
    registro.anotar_sem_decisao(HOJE, "A", origem="agente", conflitos=[], passos=[{"passo": 1, "erro": "Falta a justificativa"}])
    c = casos(registro.itens())[0]
    assert c["tom"] == "sem_decisao" and c["situacao"]["fase"] == "analise"
    assert c["passos"][0]["fez"] == "Foi corrigido: Falta a justificativa"


def test_demonstracao_traz_o_caso_de_outra_data_sem_pedir_resposta(tmp_path, monkeypatch):
    base, compras, queixas = montar_loja()
    monkeypatch.setattr(demo, "alerta_encerrado", lambda *_: ("P-7391", HOJE))
    arquivo = tmp_path / "demo.jsonl"
    opcoes = dict(referencias={}, p=P)
    historico, exemplos = demo.preparar(base, compras, queixas, HOJE, FIM, arquivo, **opcoes)
    gravadas = arquivo.read_bytes()
    demo.preparar(base, compras, queixas, HOJE, FIM, arquivo, **opcoes)
    assert arquivo.read_bytes() == gravadas  # não apaga as respostas já dadas
    assert set(exemplos.values()) == {"Adiar por excesso", "Suspender por reclamações"}
    painel = Painel(base, compras, HOJE, pd.Timestamp(FIM), arquivo, queixas, parametros=P, referencias={}, rodape=demo.AVISO, historico=historico)
    d = painel.dados()
    antigo = next(c for c in d["casos"] if c.get("historico"))
    assert antigo["outras"][0]["situacao"]["texto"] == "Precisaria de aprovação"
    assert "sem IA" in d["rodape"]


def test_exemplo_suspenso_vem_de_um_alerta_que_acabou():
    base, _, queixas = montar_loja()
    queixas = queixas[queixas["sku"] == "P-7391"]
    assert demo.alerta_encerrado(base, queixas, HOJE) is None  # o alerta continua
    antigas = queixas.assign(dia=queixas["dia"] - pd.Timedelta(days=40))
    sku, dia = demo.alerta_encerrado(base, antigas, HOJE)
    assert sku == "P-7391" and HOJE - pd.Timedelta(days=60) < dia < HOJE - pd.Timedelta(days=20)


def test_tela_mostra_os_numeros_a_conferir():
    d = {"dia": "2026-03-01", "sku": "A", "tipo": "segurar", "parametros": {"dias": 21}, "valor": 0.0, "status": "executada", "motivos": [], "origem": "agente"}
    assert caso([d])["a_conferir"] == []  # decisão gravada antes de existir a conferência
    assert caso([d | {"numeros_a_conferir": ["77"]}])["a_conferir"] == ["77"]


def test_texto_da_ia_passa_como_texto():
    ataque = "<script>alert(1)</script>"
    d = {"dia": "2026-03-01", "sku": "A", "tipo": "segurar", "parametros": {"dias": 3}, "valor": 0, "status": "executada",
         "motivos": [], "origem": "agente", "justificativa": ataque}
    assert caso([d])["motivo"] == ataque  # quem protege é a tela, que só usa textContent


def test_nomes_dos_fornecedores_sao_opcionais(tmp_path):
    assert nomes_dos_fornecedores(tmp_path) == {}
    (tmp_path / "fornecedores.csv").write_text("fornecedor,nome_fornecedor\nF1,Alfa\n", encoding="utf-8")
    assert nomes_dos_fornecedores(tmp_path) == {"F1": "Alfa"}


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


def test_comando_recusa_data_brasileira_e_pasta_errada(tmp_path, capsys):
    for argumentos, erro in ((["--hoje", "01/10/2026"], "AAAA-MM-DD"), (["--estoque", str(tmp_path)], "Arquivo não encontrado")):
        with pytest.raises(SystemExit):
            main(argumentos)
        assert erro in capsys.readouterr().err


def test_dado_com_nome_e_numero_sai_separado_da_frase():
    r = {
        "semanas": [{"vendidas": v} for v in (10, 10, 10, 10, 5, 5, 5, 5)],
        "meses": [{"mes": "2026-09", "vendidas": 40}], "venda_por_dia_em_picos": {"Natal 2025": 3.5, "Maio 2025": None},
    }
    itens = decisoes.dados("vendas", r)
    assert [(d["grupo"], d["rotulo"], d["valor"]) for d in itens] == [
        ("Semanas", "Últimas 4 semanas", "20 vendidas"), ("Semanas", "4 semanas anteriores", "40 vendidas"),
        ("Meses", "09/2026", "40 vendidas"), ("Picos passados", "Natal 2025", "3,5 por dia"),
    ]
    assert decisoes.fatos("vendas", r) == ["Vendeu 20 nas últimas 4 semanas, contra 40 nas 4 anteriores", "09/2026: 40 vendidas", "Natal 2025: 3,5 por dia"]
    sem_leitura, = decisoes.dados("reclamacoes", {})
    assert not sem_leitura["rotulo"] and "não foram lidas" in sem_leitura["texto"]
