"""O log da IA: a história de cada investigação, em ordem, para quem precisa conferir.

A tela e o arquivo CSV mostram as mesmas etapas. O log não traz mensagem de cliente nem chave: o registro
não guarda nenhuma das duas.
"""

from agente.registro import INTERROMPIDA, SEM_DECISAO
from modelos import CONFERIDOS_EM, PRECOS, custo
from web.decisoes import CONFLITOS, CONSULTAS, acao, data, dados, o_que_houve, plural, reais, situacao, sugestao_do_plano, tom

SIMULADA = "Simulada por regra, sem IA"
LIBERADA = {"classe": "feita", "texto": "Liberada pelo validador"}
ENVIADA = {"classe": "espera", "texto": "Enviada para aprovação"}
SEM_RESPOSTA_VALIDA = {"classe": "suspensa", "texto": "Sem decisão válida"}
PARADA = {"classe": "suspensa", "texto": "Interrompida"}


def linhas(decisoes: list[dict], interrompidas: list[dict]) -> list[dict]:
    """Uma linha por investigação do agente, da mais nova à mais antiga. O que a regra resolveu sozinha não entra."""
    grupos: dict[tuple, list[dict]] = {}
    for d in decisoes:
        if d.get("origem") == "agente":
            grupos.setdefault((d["dia"], d["sku"]), []).append(d)
    todas = [*grupos.values(), *([d] for d in interrompidas)]
    todas.sort(key=lambda g: (g[0]["dia"], g[0]["id"]), reverse=True)
    return [_linha(g) for g in todas]


def _linha(grupo: list[dict]) -> dict:
    d, *outras = sorted(grupo, key=lambda x: x["tipo"] not in ("comprar", "segurar"))
    passos = next((x["passos"] for x in grupo if x.get("passos")), [])
    execucao = next((x["execucao"] for x in grupo if x.get("execucao")), {})
    chamadas = execucao.get("chamadas", [])
    interrompida, simulada = d["status"] == INTERROMPIDA, "simulado" in {d.get("modelo"), *(c["modelo"] for c in chamadas)}
    return {
        "chave": f"{d['dia']}-{d['sku']}" + (f"-{d['id']}" if interrompida else ""),
        "sku": d["sku"],
        "dia": d["dia"],
        "inicio": execucao.get("inicio", ""),
        "modelo": SIMULADA if simulada else d.get("modelo") or next((c["modelo"] for c in reversed(chamadas)), ""),
        "simulada": simulada,
        "tom": "sem_decisao" if interrompida else tom(d),
        "acao": "Nenhuma decisão" if d["status"] in (INTERROMPIDA, SEM_DECISAO) else acao(d),
        "valor": d["valor"],
        "mais": [acao(x) for x in outras],
        "situacao": _resultado(d),
        "segundos": _soma(chamadas, "segundos"),
        "instrucoes": execucao.get("instrucoes", ""),
        **_uso(chamadas),
        "recusadas": sum("erro" in p for p in passos),
        "falhas": sum("falha" in c for c in chamadas),
        "etapas": [_comeco(d, passos), *_passos(d, passos, chamadas), *_fim(d, [d, *outras])],
    }


def resumo(investigacoes: list[dict]) -> dict:
    """As médias do que foi medido com a IA. O que a regra simulou não entra: não gastou nada."""
    medidas = [x for x in investigacoes if not x["simulada"] and x["segundos"] is not None]

    def media(campo: str) -> float | None:
        valores = [x[campo] for x in medidas]
        return sum(valores) / len(valores) if valores and None not in valores else None  # uma média parcial enganaria

    modelos = sorted({e["modelo"] for x in medidas for e in x["etapas"] if e["modelo"]})
    return {
        "medidas": len(medidas), "simuladas": sum(x["simulada"] for x in investigacoes),
        "custo": media("custo"), "custo_total": sum(x["custo"] for x in medidas) if media("custo") is not None else None,
        "entrada": media("entrada"), "saida": media("saida"), "segundos": media("segundos"),
        "falhas": sum(x["falhas"] for x in medidas), "recusadas": sum(x["recusadas"] for x in medidas),
        "modelos": modelos, "instrucoes": sorted({x["instrucoes"] for x in medidas if x["instrucoes"]}),
        "precos_de": CONFERIDOS_EM, "fontes": [{"modelo": m, "endereco": PRECOS[m].fonte} for m in modelos if m in PRECOS],
    }


def _uso(chamadas: list[dict]) -> dict:
    """Tokens e custo. Chamada que falhou sem gastar não impede a conta. Se o provedor não disse o uso, não há custo."""
    entrada, saida = _soma(chamadas, "tokens_entrada"), _soma(chamadas, "tokens_saida")
    custos = [custo(c["modelo"], c.get("tokens_entrada"), c.get("tokens_saida")) for c in chamadas if "falha" not in c or c.get("tokens_entrada")]
    return {
        "tokens": _soma(chamadas, "tokens_entrada", "tokens_saida"), "entrada": entrada, "saida": saida,
        "custo": sum(custos) if chamadas and None not in custos else None,
    }


def _resultado(d: dict) -> dict:
    """O que o validador fez na hora. A resposta que uma pessoa deu depois é outra etapa."""
    if d["status"] in (INTERROMPIDA, SEM_DECISAO):
        return PARADA if d["status"] == INTERROMPIDA else SEM_RESPOSTA_VALIDA
    return ENVIADA if d["motivos"] else LIBERADA


def _soma(chamadas: list[dict], *campos: str) -> float | None:
    """``None``: ninguém mediu. É diferente de zero."""
    valores = [c[campo] for c in chamadas for campo in campos if campo in c]
    return round(sum(valores), 1) if valores else None


def _etapa(tipo: str, titulo: str, **campos) -> dict:
    vazia = {"escreveu": "", "fatos": [], "dados": [], "problema": "", "modelo": "", "segundos": None, "tokens": None, "entrada": None, "saida": None, "custo": None, "quando": ""}
    return {"tipo": tipo, "titulo": titulo} | vazia | campos


def _comeco(d: dict, passos: list[dict]) -> dict:
    vistas = {p["consulta"]: p["resultado"] for p in passos if "resultado" in p}
    sinais = ", ".join(CONFLITOS.get(c, c) for c in d.get("conflitos", []))
    fatos_do_caso = [f"Sinais: {sinais}" if sinais else "", o_que_houve(d.get("conflitos", []), vistas), sugestao_do_plano(d.get("plano"))]
    return _etapa("comeco", "O caso foi para investigação", fatos=[f for f in fatos_do_caso if f])


def _passos(d: dict, passos: list[dict], chamadas: list[dict]) -> list[dict]:
    etapas = []
    # Uma falha pode vir depois do último passo: foi ela que parou a investigação.
    for numero in range(1, max([len(passos), *(c["passo"] for c in chamadas)]) + 1):
        deste = [c for c in chamadas if c["passo"] == numero]
        etapas += [_etapa("falha", "O modelo não respondeu", problema=c["falha"], **_medida(c)) for c in deste if "falha" in c]
        if numero <= len(passos):
            etapas.append(_passo(d, passos[numero - 1], next((c for c in deste if "falha" not in c), {})))
    return etapas


def _medida(chamada: dict) -> dict:
    return {
        "modelo": chamada.get("modelo", "").replace("simulado", SIMULADA), "segundos": chamada.get("segundos"),
        **(_uso([chamada]) if chamada else {}),
    }


def _passo(d: dict, p: dict, chamada: dict) -> dict:
    escreveu, medida = p.get("pensamento", ""), _medida(chamada)
    if "resultado" in p:
        lotes = p["argumentos"].get("lotes")
        titulo = f"Consultou: {CONSULTAS.get(p['consulta'], p['consulta'])}" + (f", {plural(lotes, 'lote', 'lotes')}" if lotes else "")
        recebidos = _dados(p["consulta"], p["resultado"])
        return _etapa("consulta", titulo, escreveu=escreveu, fatos=[x["texto"] for x in recebidos if x["texto"]], dados=recebidos, **medida)
    if "decisao" not in p:
        return _etapa(
            "recusada", "Pedido recusado", escreveu=escreveu, problema=p.get("erro", ""),
            fatos=[f"Pedido: {chamada['pedido']}"] if chamada.get("pedido") else [], **medida,
        )
    if "erro" in p:
        return _etapa("recusada", "Proposta recusada", escreveu=escreveu, fatos=_propostas(d, p["decisao"]), problema=p["erro"], **medida)
    ditos = [t for t in (escreveu, d.get("justificativa", "").removeprefix("[simulado] ")) if t]
    return _etapa("decisao", "Decidiu", escreveu="\n".join(ditos), fatos=_propostas(d, p["decisao"]), **medida)


def _dados(consulta: str, r: dict) -> list[dict]:
    """O que a tela já conta de cada consulta e, no log, também as queixas depois de cada entrega."""
    entregas = r.get("depois_de_cada_entrega", []) if consulta == "reclamacoes" else []
    depois = [(data(e["chegou_em"]), plural(e["pedidos_com_queixa_ate_a_entrega_seguinte"], "pedido", "pedidos") + " com queixa") for e in entregas]
    return dados(consulta, r) + [
        {"texto": f"Depois da entrega de {dia}: {queixas}", "rotulo": dia, "valor": queixas, "grupo": "Depois de cada entrega"} for dia, queixas in depois
    ]


def _propostas(d: dict, decisao) -> list[str]:
    """O que o modelo propôs, em frases. Uma proposta recusada pode vir em qualquer formato."""
    try:
        frases = [acao({"tipo": a["tipo"], "parametros": a, "status": "", "conflitos": d.get("conflitos", [])}) for a in decisao["acoes"]]
    except (KeyError, TypeError, ValueError, AttributeError):
        return ["A proposta veio fora do formato"]
    return frases


def _fim(principal: dict, grupo: list[dict]) -> list[dict]:
    if principal["status"] == INTERROMPIDA:
        return [_etapa("fim", "Parou sem decidir", problema=f"{principal.get('justificativa')}. O caso voltou para a fila.")]
    if principal["status"] == SEM_DECISAO:
        return [_etapa("fim", "Terminou sem decisão válida", problema="Nenhuma proposta passou nas regras. Uma pessoa precisa analisar o caso.")]
    etapas = []
    for d in grupo:
        nome = acao(d) + (f" por {reais(d['valor'])}" if d["valor"] else "")
        mensagem = [f"Mensagem escrita: “{m}”"] if (m := d["parametros"].get("mensagem")) else []
        etapas.append(_etapa("validador", f"O validador {'enviou para aprovação' if d['motivos'] else 'liberou'}: {nome}", fatos=[*d["motivos"], *mensagem]))
    for d in grupo:
        if not d.get("respondido_por"):
            continue
        s = situacao(d)
        quem = s["pessoa"] or "Uma regra"
        fez = "aprovou" if s["fase"] == "aprovada" else "recusou" if s["pessoa"] else "cancelou"
        ditos = [f"Motivo: {s['motivo']}"] if s["motivo"] else []
        if d.get("mensagem_aprovada"):
            ditos.append(f"Mensagem aprovada, com envio simulado: “{d['mensagem_aprovada']}”")
        etapas.append(_etapa("resposta", f"{quem} {fez}: {acao(d)}", fatos=ditos, quando=d.get("respondido_em", "")))
    return etapas
