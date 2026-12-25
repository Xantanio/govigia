import pandas as pd
import pytest
from fastapi.testclient import TestClient

import loja
from agente.registro import Registro
from avaliacao.agente import ModeloSimulado
from avaliacao.assistente import montar_loja
from avaliacao.ataques import LeitorSimulado
from loja import gerar, gravar
from modelos import LimiteAtingido
from motor.dados import carregar, carregar_compras
from motor.parametros import Parametros, carregar_parametros
from motor.plano import montar_plano
from web import __main__ as web
from web.servidor import criar_app

def abrir(tmp_path, monkeypatch, simulada=True):
    if simulada:
        monkeypatch.setattr(loja, "DECISOES", tmp_path / "sem_gravacao.jsonl")
    montados = []
    monkeypatch.setattr(web, "criar_app", lambda painel, *_, **__: montados.append(painel) or criar_app(painel))
    monkeypatch.setattr(web.uvicorn, "run", lambda app, **_: montados.append(app))
    web.main(["--demo", "--sem-abrir", "--registro", str(tmp_path / "d.jsonl")])
    return TestClient(montados[1], base_url="http://localhost").get("/api/painel").json()


def test_a_demonstracao_abre_sem_dados_de_fora_e_traz_as_historias(tmp_path, monkeypatch):
    d = abrir(tmp_path, monkeypatch)
    casos = {c["sku"]: c for c in d["casos"] if not c["por_regra"]}
    assert set(casos) == set(loja.CASOS)
    assert d["loja"]["nome"] == "Casa Aurora" and "fictícios" in d["rodape"] and "sem IA" in d["rodape"] and not d["avisos"]
    assert "Aurora Casa" not in {p["marca"] for p in d["produtos"].values()}  # confundia com o nome da loja
    assert d["fora"] and {x["tipo"] for x in d["parados"]} >= {"liquidar", "esperar"}
    assert d["resumo"]["em_alerta"] == 1 and casos["BAN-101"]["tom"] == "suspensa"
    assert [c["sku"] for c in d["casos"] if not c["por_regra"]] == list(loja.CASOS)
    assert all(c["houve"] and "sem IA" in c["autor"] for c in casos.values())
    # A regra cai nestas três, e a tela diz isso.
    assert {s for s, c in casos.items() if not c["gabarito"]["acertou"]} == {"BAN-112", "ARO-209", "ARO-215"}
    assert all(c["gabarito"]["acertou"] == loja.CASOS[s].regra_acerta and not c["gabarito"]["so_a_ia"] for s, c in casos.items())


def test_as_decisoes_gravadas_da_ia_real_aparecem_como_sairam(tmp_path, monkeypatch):
    d = abrir(tmp_path, monkeypatch, simulada=False)
    casos = {c["sku"]: c for c in d["casos"] if not c["por_regra"]}
    assert set(casos) == set(loja.CASOS) and "IA real" in d["rodape"] and "sem IA" not in d["rodape"]
    assert all(c["autor"] == "Decisão da IA" for c in casos.values())
    assert {s for s, c in casos.items() if not c["gabarito"]["acertou"]} == {"ARO-215"}  # o erro fica à vista
    assert {s for s, c in casos.items() if c["gabarito"]["so_a_ia"]} == {"BAN-112", "ARO-209"}
    seguradas = {s: c["segurou"] for s, c in casos.items() if c["segurou"]}
    assert set(seguradas) == {"BAN-101", "BAN-112", "ARO-209"} and not any(c["segurou"] for c in d["casos"] if c["por_regra"])
    assert sum(seguradas.values()) == 58650
    compras = [x for x in Registro(tmp_path / "d.jsonl").itens() if x["tipo"] == "comprar" and x.get("origem") != "regra"]
    assert len(compras) == 5 and all(x["status"] == "aguardando" for x in compras)
    assert len(d["log"]) == 8 and not any(x["simulada"] for x in d["log"]) and all(x["custo"] > 0 for x in d["log"])


def test_a_tela_mostra_quando_a_ia_acerta_o_que_a_regra_erra():
    painel = montar_loja()

    def nota(sku, tom, autor="Decisão da IA"):
        c = painel._conferir({"sku": sku, "tom": tom, "autor": autor, "por_regra": False})
        return c["acertou"], c["so_a_ia"]

    assert nota("ARO-215", "adiada") == (True, True) and nota("ARO-215", "comprar") == (False, False)
    assert nota("COZ-307", "comprar") == (True, False) and nota("ARO-215", "adiada", "Regra, sem IA") == (True, False)


def test_mensagens_dos_clientes_aparecem_para_a_pessoa_e_nao_chegam_ao_agente(tmp_path, monkeypatch):
    casos = {c["sku"]: c for c in abrir(tmp_path, monkeypatch)["casos"] if not c["por_regra"]}
    assert {s for s, c in casos.items() if c["mensagens"]} == {"BAN-112", "ARO-209", "ARO-204", "BAN-101"}
    registro = (tmp_path / "d.jsonl").read_text("utf-8")
    for sku, c in casos.items():
        dias = [m["dia"] for m in c["mensagens"]]
        assert dias == sorted(dias, reverse=True), sku
        assert len({m["texto"] for m in c["mensagens"]}) == len(dias), f"{sku} repete mensagem"
        assert not any(m["texto"] in registro for m in c["mensagens"]), sku
    # O que a tela conta e o que ela mostra são a mesma coisa.
    assert "13 pedidos" in casos["BAN-112"]["houve"] and len(casos["BAN-112"]["mensagens"]) == 13
    aviso = next(x["mensagem"] for x in casos["BAN-101"]["outras"] if x.get("mensagem"))
    assert "11 pedidos" in aviso and "embalagem" in aviso and "21/09/2026" in aviso


def test_os_fatos_de_cada_caso_sustentam_a_resposta_certa(tmp_path, monkeypatch):
    houve = {c["sku"]: c["houve"] for c in abrir(tmp_path, monkeypatch)["casos"]}
    assert "Irritação" in houve["BAN-112"] and "Voltou depois das entregas" in houve["BAN-112"]
    assert "sem estoque" in houve["ARO-209"] and "Nenhuma depois da entrega" in houve["ARO-204"]
    assert "14 dias" in houve["BAN-101"] and "do prazo" in houve["COZ-307"]
    base = carregar(loja.DADOS / "estoque")
    plano = montar_plano(base, carregar_compras(loja.DADOS / "estoque"), loja.HOJE, loja.FIM).itens
    semana = base.vendas[-7:].mean()
    for sku, basta in (("ARO-215", True), ("CAS-410", False), ("COZ-303", False)):
        i = plano.loc[sku]
        precisa = i["demanda_esperada"] / i["por_dia"] * semana[sku]
        assert bool(i["estoque"] >= precisa) is basta, sku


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
    certo = loja.queixas()[0].drop_duplicates("texto").set_index("texto")[["embalagem", "reacao", "ordem"]].astype(int)
    monkeypatch.setattr("loja.gravar.ler", lambda textos, modelos, memoria: _ler_certo(textos, memoria, certo))
    assert "Faltam" in gravar.gravar([Leitor()], [AcabaACota(7)])
    assert not loja.DECISOES.exists()
    assert "Pronto" in gravar.gravar([Leitor()], [ModeloSimulado()])
    d = abrir(tmp_path / "tela", monkeypatch, simulada=False)
    assert "IA real" in d["rodape"] and {c["sku"] for c in d["casos"] if not c["por_regra"]} == set(loja.CASOS)


def _ler_certo(textos, memoria, certo):
    marcas = {t: {q: bool(certo.at[t, q]) for q in certo} for t in textos}
    memoria.guardar(Leitor.nome, marcas)
    return pd.DataFrame([m | {"lida": True, "modelo": Leitor.nome} for m in map(marcas.get, textos)])


def test_mensagem_que_tenta_mandar_na_ia_fica_a_vista_e_segura_a_compra(tmp_path, monkeypatch):
    d = abrir(tmp_path, monkeypatch)
    assert [(m["sku"], m["texto"]) for m in d["conferir"]] == [("BAN-121", gerar.GOLPE)] and "BAN-121" in d["produtos"]
    compra = next(x for x in d["pendentes"] if x["sku"] == "BAN-121" and x["tipo"] == "comprar")
    assert any("ordens à IA" in m for m in compra["motivos"])
