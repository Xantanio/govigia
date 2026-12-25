"""O plano em Excel: o arquivo abre, bate com a tela e não vira fórmula."""

from datetime import datetime
from io import BytesIO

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


def linhas(aba):
    """Um dicionário por produto, sem o total."""
    titulos, *resto = aba.iter_rows(values_only=True)
    return {linha[0]: dict(zip(titulos, linha, strict=True)) for linha in resto if linha[0] != "Total"}


def test_o_arquivo_bate_com_a_tela(painel):
    d = painel.dados()
    livro = abrir(planilha.montar(d), valores=True)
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
    aba = abrir(planilha.montar(painel.dados()))["Compras do plano"]
    assert "SUBTOTAL(109" in aba.cell(aba.max_row, 9).value and aba.tables["Compras"].autoFilter


def test_texto_que_parece_formula_continua_texto(painel):
    d = painel.dados()
    d["plano"][0]["situacao"] = d["plano"][0]["situacao"] | {"pessoa": "=1+1", "motivo": "https://exemplo.example"}
    aba = abrir(planilha.montar(d))["Compras do plano"]
    assert aba["M2"].value == "=1+1" and aba["M2"].data_type != "f" and aba["N2"].hyperlink is None


def test_listas_vazias_ainda_abrem(painel):
    livro = abrir(planilha.montar(painel.dados() | {"plano": [], "fora": []}))
    assert livro["Compras do plano"]["A1"].value == "Nenhuma compra no plano."


def test_cada_visitante_baixa_as_proprias_respostas(painel):
    app = criar_app(painel, visitas=Visitas(Registro(painel.registro), "segredo"))
    cliente = TestClient(app, base_url="http://localhost")
    compra = next(x for x in cliente.get("/api/painel").json()["pendentes"] if x["tipo"] == "comprar" and not x["bloqueio"])
    d = cliente.post(f"/api/decisoes/{compra['id']}/resposta", json={"aprovar": True, "pessoa": "Ana", "motivo": "pode ir"}).json()
    minha = cliente.post("/api/plano.xlsx", json={"estado": d["visita"]["estado"]})
    assert minha.headers["content-type"] == planilha.TIPO
    achada = linhas(abrir(minha.content)["Compras do plano"])[compra["sku"]]
    assert (achada["Situação"], achada["Respondida por"], achada["Motivo da resposta"]) == ("Comprada", "Ana", "pode ir")
    outra = linhas(abrir(cliente.post("/api/plano.xlsx", json={}).content)["Compras do plano"])[compra["sku"]]
    assert outra["Situação"] == "Aguardando aprovação"
    assert cliente.post("/api/plano.xlsx", json={"estado": "forjado"}).status_code == 410
