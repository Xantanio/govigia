import pandas as pd
import pytest
from fastapi.testclient import TestClient

from motor.calendario import BLACK_FRIDAY_2026
from motor.demanda import fator_por_dia
from web.__main__ import leitor_de_argumentos, montar
from web.cenarios import simular
from web.servidor import criar_app


@pytest.fixture(scope="module")
def painel(tmp_path_factory):
    registro = tmp_path_factory.mktemp("cenarios") / "decisoes.jsonl"
    return montar(leitor_de_argumentos().parse_args(["--demo", "--registro", str(registro)]), pytest.fail)


def test_sem_mexer_em_nada_o_cenario_e_o_plano_atual(painel):
    r = simular(painel)
    assert not r["mudou"] and not r["mudancas"]
    assert r["atual"] == r["simulado"]
    assert r["simulado"]["compras"] == pytest.approx(painel.plano.gasto)
    assert r["simulado"]["falta"] == pytest.approx(painel.plano.itens["falta_com_plano"].sum())


def test_menos_dinheiro_compra_menos_e_falta_mais(painel):
    r = simular(painel, orcamento=painel.parametros.orcamento / 2)
    assert r["simulado"]["compras"] <= painel.parametros.orcamento / 2
    assert r["simulado"]["falta"] > r["atual"]["falta"]
    assert not r["cabe"]
    assert {m["tipo"] for m in r["mudancas"]} <= {"sai", "diminui", "entra", "aumenta"}
    diferenca = sum(m["valor"] for m in r["mudancas"])
    assert diferenca == pytest.approx(r["simulado"]["compras"] - r["atual"]["compras"])


def test_sem_orcamento_nada_e_comprado(painel):
    r = simular(painel, orcamento=0)
    assert r["simulado"]["compras"] == 0 and r["simulado"]["produtos"] == 0
    assert all(m["tipo"] == "sai" for m in r["mudancas"])


def test_plano_atual_e_avaliado_na_black_friday_do_cenario(painel):
    """Comparar com a falta de outra Black Friday atribuiria ao plano o que é da demanda."""
    normal, forte = simular(painel), simular(painel, forca=4.5)
    assert forte["atual"]["compras"] == normal["atual"]["compras"]
    assert forte["atual"]["falta"] > normal["atual"]["falta"]
    assert forte["simulado"]["ganho"] >= forte["atual"]["ganho"]


def test_a_forca_so_muda_a_black_friday(painel):
    dias = pd.date_range(painel.hoje, painel.fim)
    antes = fator_por_dia(painel.base, dias, painel.referencias)
    depois = fator_por_dia(painel.base, dias, painel.referencias, forcas={BLACK_FRIDAY_2026: 1.0})
    no_pico = dias.isin(BLACK_FRIDAY_2026.dias)
    assert (depois[no_pico] == 1).all() and (antes[no_pico] > 1).all()
    assert (depois[~no_pico] == antes[~no_pico]).all()


def test_forca_igual_a_da_tela_nao_e_outro_cenario(painel):
    assert not simular(painel, forca=simular(painel)["black_friday"]["atual"])["mudou"]


def test_semanas_ligam_o_passado_a_previsao(painel):
    semanas = simular(painel, forca=1)["semanas"]
    primeira = next(i for i, s in enumerate(semanas) if "atual" in s)
    assert semanas[primeira]["dia"] == f"{painel.hoje:%Y-%m-%d}"
    assert all("vendas" in s for s in semanas[:primeira]) and all("vendas" not in s for s in semanas[primeira:])
    itens = painel.plano.itens
    assert semanas[primeira]["atual"] == pytest.approx(itens["por_dia"].sum())
    so_um = simular(painel, sku=itens.index[0])["semanas"]
    assert so_um[-1]["atual"] == pytest.approx(itens["por_dia"].iloc[0])


def test_dias_de_estoque_crescem_com_a_compra(painel):
    linhas = simular(painel)["duracao"]
    assert [x["hoje"] for x in linhas] == sorted(x["hoje"] for x in linhas)
    assert all(x["hoje"] <= x["cenario"] == x["atual"] for x in linhas)


def test_estoque_dura_menos_com_black_friday_mais_forte(painel):
    normal = {x["sku"]: x["hoje"] for x in simular(painel, forca=1)["duracao"]}
    assert all(x["hoje"] <= normal[x["sku"]] for x in simular(painel, forca=6)["duracao"])


def test_periodo_sem_black_friday_nao_tem_o_controle(painel, monkeypatch):
    monkeypatch.setattr(painel, "fim", pd.Timestamp("2026-11-10"))
    assert simular(painel)["black_friday"] is None
    assert not simular(painel, forca=5)["mudou"]


def test_servidor_confere_os_valores_e_nada_fica_gravado(painel):
    cliente = TestClient(criar_app(painel), base_url="http://localhost")
    gravado, antes = painel.registro.read_bytes(), cliente.get("/api/painel").json()
    r = cliente.get("/api/cenario", params={"orcamento": 100000, "forca": 4})
    assert r.status_code == 200 and r.json()["mudou"]
    for errado in ({"orcamento": -1}, {"orcamento": 1e12}, {"orcamento": "nan"}, {"forca": 0.5}, {"forca": "inf"}, {"sku": "NAO-EXISTE"}):
        assert cliente.get("/api/cenario", params=errado).status_code == 422, errado
    assert painel.registro.read_bytes() == gravado
    assert cliente.get("/api/painel").json() == antes
