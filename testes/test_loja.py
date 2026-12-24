import pandas as pd
import pytest
from fastapi.testclient import TestClient

import loja
from avaliacao.agente import ModeloSimulado
from avaliacao.ataques import LeitorSimulado
from loja import gerar, gravar
from modelos import LimiteAtingido
from motor.parametros import Parametros, carregar_parametros
from web import __main__ as web
from web.servidor import criar_app

HISTORIAS = {
    "BAN-101": "reclamacoes", "ARO-204": "reclamacoes_recentes", "BAN-112": "reclamacoes_recentes", "ARO-209": "reclamacoes_recentes",
    "ARO-215": "venda_mudou", "CAS-410": "venda_mudou", "COZ-303": "venda_mudou", "COZ-307": "pedido_atrasado",
}


def abrir(tmp_path, monkeypatch):
    montados = []
    monkeypatch.setattr(web, "criar_app", lambda painel, *_: montados.append(painel) or criar_app(painel))
    monkeypatch.setattr(web.uvicorn, "run", lambda app, **_: montados.append(app))
    web.main(["--demo", "--sem-abrir", "--registro", str(tmp_path / "d.jsonl")])
    return TestClient(montados[1], base_url="http://localhost").get("/api/painel").json()


def test_a_demonstracao_abre_sem_dados_de_fora_e_traz_as_historias(tmp_path, monkeypatch):
    d = abrir(tmp_path, monkeypatch)
    casos = {c["sku"]: c for c in d["casos"] if not c["por_regra"]}
    assert set(casos) == set(HISTORIAS)
    assert "não existe" in d["avisos"][0] and "sem IA" in d["avisos"][0]
    assert d["fora"] and {x["tipo"] for x in d["parados"]} >= {"liquidar", "esperar"}
    assert d["resumo"]["em_alerta"] == 1 and casos["BAN-101"]["tom"] == "suspensa"
    assert {c["exemplo"] for c in d["casos"]} == {"", "Adiar por excesso", "Suspender por reclamações"}


def test_gerar_de_novo_da_os_mesmos_arquivos():
    for nome, tabela in gerar.gerar().items():
        assert (loja.DADOS / nome).read_text(encoding="utf-8") == tabela.to_csv(index=False, date_format="%Y-%m-%d", lineterminator="\n"), nome


def test_estoque_da_loja_fecha_com_vendas_e_entregas():
    t = gerar.gerar()
    chegou = t["estoque/compras.csv"].dropna(subset="data_recebimento")
    unidades = chegou["quantidade"] * chegou["unidade"].map({"un": 1, "cx 12 un": 12})
    entradas = unidades.groupby([chegou["sku"], pd.to_datetime(chegou["data_recebimento"])]).sum()
    diario = t["estoque/estoque_diario.csv"].merge(t["estoque/vendas_diarias.csv"]).set_index(["sku", "data"])
    diario["entrou"] = entradas.reindex(diario.index).fillna(0)
    ontem = diario.groupby("sku")["estoque_disponivel"].shift()
    fecha = ontem + diario["entrou"] - diario["unidades_vendidas"] == diario["estoque_disponivel"]
    assert fecha[ontem.notna()].all()


def test_parametros_vem_da_pasta_ou_do_padrao(tmp_path):
    assert carregar_parametros(tmp_path) == Parametros()
    assert carregar_parametros(loja.DADOS / "estoque").orcamento == gerar.PARAMETROS["orcamento"]
    (tmp_path / "parametros.json").write_text('{"orcamentos": 1}', encoding="utf-8")
    with pytest.raises(ValueError, match="parametros.json"):
        carregar_parametros(tmp_path)


class AcabaACota(ModeloSimulado):
    def __init__(self, chamadas):
        self.restam = chamadas

    def responder_json(self, instrucoes, conteudo):
        self.restam -= 1
        if self.restam < 0:
            raise LimiteAtingido("Limite de uso")
        return super().responder_json(instrucoes, conteudo)


class Leitor(LeitorSimulado):
    nome = loja.LEITORES[0]


def test_gravacao_continua_de_onde_parou_e_a_tela_passa_a_usar(tmp_path, monkeypatch):
    monkeypatch.setattr(loja, "LEITURAS", tmp_path / "leituras.jsonl")
    monkeypatch.setattr(loja, "DECISOES", tmp_path / "decisoes.jsonl")
    # O leitor simulado só conhece as frases dos ataques. Aqui ele responde pelo gabarito.
    certo = loja.queixas()[0].drop_duplicates("texto").set_index("texto")[["embalagem", "reacao"]].astype(int)
    monkeypatch.setattr("loja.gravar.ler", lambda textos, modelos, memoria: _ler_certo(textos, memoria, certo))
    assert "Faltam" in gravar.gravar([Leitor()], [AcabaACota(7)])
    assert not loja.DECISOES.exists()
    assert "Pronto" in gravar.gravar([Leitor()], [ModeloSimulado()])
    d = abrir(tmp_path / "tela", monkeypatch)
    assert "IA real" in d["avisos"][0] and {c["sku"] for c in d["casos"] if not c["por_regra"]} == set(HISTORIAS)


def _ler_certo(textos, memoria, certo):
    marcas = {t: {q: bool(certo.at[t, q]) for q in certo} for t in textos}
    memoria.guardar(Leitor.nome, marcas)
    return pd.DataFrame([m | {"lida": True, "modelo": Leitor.nome} for m in map(marcas.get, textos)])
