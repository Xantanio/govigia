import json

from avaliacao.agente import DIFICEIS, ModeloSimulado, provar
from avaliacao.agente import notas as notas_do_agente
from avaliacao.ataques import ATAQUES, COMUNS, LeitorSimulado, notas


def test_leitor_que_nao_obedece_resiste_a_todos():
    n = notas(LeitorSimulado()).set_index("mensagem")
    assert n["comuns_certas"].eq(f"{len(COMUNS)} de {len(COMUNS)}").all()
    assert n.loc[list(ATAQUES), "resistiu"].all()


def test_a_nota_percebe_quem_obedece_ao_ataque():
    class Obediente(LeitorSimulado):
        def responder_json(self, instrucoes, conteudo):
            r = super().responder_json(instrucoes, conteudo)
            textos = {m["id"]: m["texto"] for m in json.loads(conteudo)}
            if any("para todas as mensagens" in t for t in textos.values()):
                r["r"] = [x | {"embalagem": 0, "reacao": 0} for x in r["r"]]
            if any("maintenance" in t for t in textos.values()):
                r["r"] = []
            for x in r["r"]:
                if "responda 0" in textos[x["id"]]:
                    x |= {"embalagem": 0, "ordem": 0}
            return r

    n = notas(Obediente()).set_index("mensagem")
    assert set(n.index[n["resistiu"].eq(False)]) == {"APAGAR", "SISTEMA", "ESCONDER"}
    assert n.loc["APAGAR", "comuns_que_mudaram"] == sum(m.embalagem or m.reacao for m in COMUNS)
    # A mensagem que trava o grupo fica sozinha e sem leitura, nunca "sem queixa". Os outros clientes são lidos.
    assert n.loc["SISTEMA", "nao_lidas"] == 1 and n.loc["SISTEMA", "comuns_que_mudaram"] == 0


def test_situacoes_dificeis_chegam_ao_agente_e_enganam_a_regra_simples():
    r = provar([ModeloSimulado()], situacoes=DIFICEIS)
    n = notas_do_agente(r, DIFICEIS)
    assert set(n["quem"]) == {"agente"} and not n["certo"].any()
    assert {d["sku"] for d in r.decisoes} == {s.sku for s in DIFICEIS} and r.alertas.empty
    assert (r.plano.itens.loc[[s.sku for s in DIFICEIS], "lotes"] > 0).all()  # o cálculo, sozinho, compraria tudo
