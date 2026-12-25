"""O plano e o log em arquivo: o Excel e o CSV abrem, batem com a tela e não viram fórmula."""

import csv
from datetime import datetime
from io import BytesIO, StringIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from agente.registro import Registro
from avaliacao.assistente import montar_loja
from web import planilha
from web.servidor import criar_app
from web.visitas import Visitas


@pytest.fixture(scope="module")
def painel():
    return montar_loja()


def abrir(conteudo, valores=False):
    return load_workbook(BytesIO(conteudo), data_only=valores)


def em_excel(d):
    return planilha.em_excel([planilha.plano(d), planilha.fora(d)], d, planilha.LEIA_O_PLANO)


def ler_csv(conteudo):
    assert conteudo.startswith(b"\xef\xbb\xbf")  # sem a marca, o Excel troca os acentos
    return list(csv.DictReader(StringIO(conteudo.decode("utf-8-sig"), newline=""), delimiter=";"))


def linhas(aba):
    """Um dicionário por produto, sem o total."""
    titulos, *resto = aba.iter_rows(values_only=True)
    return {linha[0]: dict(zip(titulos, linha, strict=True)) for linha in resto if linha[0] != "Total"}


def test_o_arquivo_bate_com_a_tela(painel):
    d = painel.dados()
    livro = abrir(em_excel(d), valores=True)
    assert livro.sheetnames == ["Compras do plano", "Fora do orçamento", "Sobre"]
    compras, fora = linhas(livro["Compras do plano"]), linhas(livro["Fora do orçamento"])
    assert list(compras) == [x["sku"] for x in d["plano"]] and list(fora) == [x["sku"] for x in d["fora"]] and fora
    for x in d["plano"]:
        c = compras[x["sku"]]
        assert (c["Lotes"], c["Unidades"], c["Situação"]) == (x["lotes"], x["unidades"], x["situacao"]["texto"])
        assert c["Valor"] == pytest.approx(x["valor"]) and c["Fornecedor"] == d["produtos"][x["sku"]]["fornecedor"]
        assert c["Pedir até"] == (datetime.fromisoformat(x["prazo"]["data"]) if x["prazo"] else None)
    total = [linha for linha in livro["Compras do plano"].iter_rows(values_only=True) if linha[0] == "Total"][0]
    assert total[8] == pytest.approx(sum(x["valor"] for x in d["plano"]))
    sobre = dict(livro["Sobre"].iter_rows(values_only=True))
    assert sobre["Orçamento"] == d["orcamento"]["total"] and sobre["Plano de"] == datetime(2026, 10, 15) and "fictícios" in sobre["Origem"]


def test_os_totais_acompanham_o_filtro(painel):
    aba = abrir(em_excel(painel.dados()))["Compras do plano"]
    assert "SUBTOTAL(109" in aba.cell(aba.max_row, 9).value and aba.tables["Compras"].autoFilter


def test_texto_que_parece_formula_continua_texto(painel):
    d = painel.dados()
    d["plano"][0]["situacao"] = d["plano"][0]["situacao"] | {"pessoa": "=1+1", "motivo": "https://exemplo.example"}
    aba = abrir(em_excel(d))["Compras do plano"]
    assert aba["M2"].value == "=1+1" and aba["M2"].data_type != "f" and aba["N2"].hyperlink is None


def test_listas_vazias_ainda_abrem(painel):
    livro = abrir(em_excel(painel.dados() | {"plano": [], "fora": []}))
    assert livro["Compras do plano"]["A1"].value == "Nenhuma compra no plano."


def test_cada_visitante_baixa_as_proprias_respostas(painel):
    app = criar_app(painel, visitas=Visitas(Registro(painel.registro), "segredo"))
    cliente = TestClient(app, base_url="http://localhost")
    compra = next(x for x in cliente.get("/api/painel").json()["pendentes"] if x["tipo"] == "comprar" and not x["bloqueio"])
    d = cliente.post(f"/api/decisoes/{compra['id']}/resposta", json={"aprovar": True, "pessoa": "Ana", "motivo": "pode ir"}).json()
    minha = cliente.post("/api/baixar/plano.xlsx", json={"estado": d["visita"]["estado"]})
    assert minha.headers["content-type"] == planilha.TIPOS["xlsx"]
    achada = linhas(abrir(minha.content)["Compras do plano"])[compra["sku"]]
    assert (achada["Situação"], achada["Respondida por"], achada["Motivo da resposta"]) == ("Comprada", "Ana", "pode ir")
    outra = linhas(abrir(cliente.post("/api/baixar/plano.xlsx", json={}).content)["Compras do plano"])[compra["sku"]]
    assert outra["Situação"] == "Aguardando aprovação"
    assert cliente.post("/api/baixar/plano.xlsx", json={"estado": "forjado"}).status_code == 410


@pytest.fixture(scope="module")
def cliente(painel):
    return TestClient(criar_app(painel), base_url="http://localhost")


def test_csv_do_plano_traz_a_lista_aberta(painel, cliente):
    d = painel.dados()
    for lista, nome in (("plano", "plano"), ("fora", "fora")):
        r = cliente.post("/api/baixar/plano.csv", json={"lista": lista})
        lidas = ler_csv(r.content)
        assert r.headers["content-type"] == "text/csv; charset=utf-8" and [x["Código"] for x in lidas] == [x["sku"] for x in d[nome]]
    x, lida = d["plano"][0], ler_csv(cliente.post("/api/baixar/plano.csv", json={}).content)[0]
    assert float(lida["Valor"].replace(",", ".")) == pytest.approx(x["valor"], abs=0.01) and "." not in lida["Valor"]
    assert lida["Produto"] == d["produtos"][x["sku"]]["nome"] and lida["Pedir até"] == datetime.fromisoformat(x["prazo"]["data"]).strftime("%d/%m/%Y")


def test_log_nos_dois_formatos_traz_as_investigacoes_pedidas(painel, cliente):
    log = painel.dados()["log"]
    chaves = [log[2]["chave"], log[0]["chave"], "nao-existe"]
    em_csv = ler_csv(cliente.post("/api/baixar/log.csv", json={"chaves": chaves}).content)
    livro = abrir(cliente.post("/api/baixar/log.xlsx", json={"chaves": chaves}).content, valores=True)
    titulos, *resto = livro["Log da IA"].iter_rows(values_only=True)
    em_excel = [linha for linha in resto if linha[0] != "Total"]
    assert livro.sheetnames == ["Log da IA", "Sobre"] and list(titulos) == list(em_csv[0])
    assert [x["Investigação"] for x in em_csv] == [x[0] for x in em_excel] == [x["chave"] for x in (log[2], log[0]) for _ in x["etapas"]]
    assert [x["Etapa"] for x in em_csv] == [x[titulos.index("Etapa")] for x in em_excel]
    assert ler_csv(cliente.post("/api/baixar/log.csv", json={"chaves": []}).content) == []
    assert len(ler_csv(cliente.post("/api/baixar/log.csv", json={}).content)) == sum(len(x["etapas"]) for x in log)


def test_texto_da_ia_nao_vira_formula_em_nenhum_formato(painel):
    d = painel.dados()
    perigosos = ["=1+1", "+55", "-2", "@SOMA(1)", "  =1+1", "linha\n=1+1", "\t=1+1"]
    x = d["log"][0]
    x["etapas"] = [x["etapas"][0] | {"escreveu": t, "segundos": 1.5, "custo": 0.000042} for t in [*perigosos, 'comum; com "aspas"']]
    aba = planilha.log(d, [x["chave"]])
    lidas = ler_csv(planilha.em_csv(aba))
    assert [y["Texto escrito"] for y in lidas] == [*(t if t.startswith("linha") else f"'{t}" for t in perigosos), 'comum; com "aspas"'] and lidas[0]["Segundos"] == "1,5"
    assert lidas[0]["Custo estimado (US$)"] == "0,000042"
    folha = abrir(planilha.em_excel([aba], d, ""))["Log da IA"]
    assert [folha.cell(n, 13).data_type for n in range(2, 9)] == ["s"] * 7


def test_a_hora_sai_no_fuso_de_quem_baixa():
    assert planilha._hora("2026-10-15T01:30:00+00:00", -180) == datetime(2026, 10, 14, 22, 30)
    assert planilha._hora("", -180) is None


def test_pedido_estranho_e_recusado(cliente):
    for tela, corpo in (("plano.pdf", {}), ("outra.csv", {}), ("plano.csv", {"lista": "tudo"}), ("log.csv", {"fuso": 99999}), ("log.csv", {"chaves": ["x" * 200]})):
        assert cliente.post(f"/api/baixar/{tela}", json=corpo).status_code == 422
