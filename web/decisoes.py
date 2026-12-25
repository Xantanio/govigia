"""Traduz o registro de decisões para o que a tela mostra, em frases e números prontos.

Os textos do agente vêm de uma IA. Aqui eles passam como texto puro, e a tela
nunca os interpreta como código.
"""

import pandas as pd

from agente.registro import AGUARDANDO, EXECUTADA, RECUSADA, SEM_DECISAO

CONFLITOS = {
    "reclamacoes": "Reclamações",
    "reclamacoes_recentes": "Reclamações recentes",
    "pedido_atrasado": "Pedido atrasado",
    "venda_mudou": "Venda mudou",
    "fornecedor_irregular": "Prazo do fornecedor",
    "sem_historico_de_pico": "Histórico limitado",
    "lote_grande": "Lote grande",
}
CONSULTAS = {
    "estoque": "Estoque", "vendas": "Vendas", "fornecedor": "Fornecedor", "reclamacoes": "Reclamações",
    "simulacao": "Simulação da compra", "liquidacao": "Cenários de desconto",
}


QUEIXAS = {"embalagem": "Embalagem com defeito", "reacao": "Irritação ou alergia"}


def numero(valor, casas=0) -> str:
    return f"{float(valor):,.{casas}f}".translate(str.maketrans(",.", ".,"))


def reais(valor) -> str:
    return f"R$ {numero(valor, 2)}"


def data(valor) -> str:
    return f"{pd.Timestamp(valor):%d/%m/%Y}"


def plural(quantos: int, um: str, varios: str) -> str:
    return f"{numero(quantos)} {um if quantos == 1 else varios}"


def acao(d: dict) -> str:
    """A ação em uma frase curta, sem termos do código."""
    p = d["parametros"]
    match d["tipo"]:
        case "comprar":
            return f"Comprar {plural(p['lotes'], 'lote', 'lotes')}"
        case "segurar":
            volta = f"rever em {plural(p['dias'], 'dia', 'dias')}"
            return {"suspensa": f"Suspender a compra e {volta}", "adiada": f"Adiar a compra e {volta}"}[tom(d)]
        case "pausar_venda":
            return "Pausar a venda"
        case "liquidar":
            return f"Liquidar {plural(p['unidades'], 'unidade', 'unidades')} com {numero(100 * p['desconto'])}% de desconto"
        case "avisar_fornecedor":
            return "Avisar o fornecedor"
    return "Sem decisão do agente"


def tom(d: dict) -> str:
    """O tipo de decisão, para a cor e o filtro."""
    if d["tipo"] == "segurar":
        return "suspensa" if {"reclamacoes", "reclamacoes_recentes"} & set(d.get("conflitos", [])) else "adiada"
    return "sem_decisao" if d["status"] == SEM_DECISAO else "comprar"


def situacao(d: dict) -> dict:
    """Em que pé está a decisão. Não diz qual foi: isso é ``acao`` e ``tom``.

    ``fase`` é o nome interno, o ``texto`` é a etiqueta e o filtro, e ``classe`` escolhe a cor, sempre junto do texto.
    O nome de quem respondeu vai separado, porque pode ser comprido.
    """
    quem = d.get("respondido_por")
    pessoa = "" if quem in (None, "regra") else quem
    if d["status"] == RECUSADA:
        fase, classe, texto = ("recusada", "recusada", "Recusada") if pessoa else ("cancelada", "recusada", "Cancelada por regra")
    elif d["status"] == AGUARDANDO:
        fase, classe, texto = "aguardando", "espera", "Aguardando aprovação"
    elif d["status"] == SEM_DECISAO:
        fase, classe, texto = "analise", "espera", "Precisa de análise manual"
    elif pessoa:
        fase, classe, texto = "aprovada", "feita", "Aprovada"
    else:
        fase, classe, texto = "automatica", "feita", "Automática"
    return {"fase": fase, "classe": classe, "texto": texto, "pessoa": pessoa, "motivo": d.get("motivo_da_resposta", "")}


def destino(d: dict) -> str:
    """O que muda depois da resposta. Nenhuma ação sai do sistema: tudo é simulado."""
    aprovada, valor = d["status"] == EXECUTADA, reais(d["valor"])
    if d["tipo"] == "comprar":
        if aprovada:
            return f"Usa {valor} do orçamento. Nos próximos dias, o plano conta com ela como pedido a caminho."
        return f"{valor} voltam para o orçamento. O agente comprador pode propor de novo em outro dia."
    if d["tipo"] == "liquidar":
        return ("O desconto fica autorizado." if aprovada else "O preço continua o mesmo.") + " O agente comprador não propõe de novo por 30 dias."
    if d["tipo"] == "pausar_venda":
        return "A ordem de pausar a venda fica registrada." if aprovada else "O produto continua à venda."
    if d["tipo"] == "avisar_fornecedor":
        return "Envio simulado: nada saiu do sistema. Para mandar de verdade, copie o texto." if aprovada else "A mensagem foi descartada."
    return ""


def fatos(nome: str, r: dict) -> list[str]:
    """O resultado de uma consulta em frases."""
    return [d["texto"] for d in dados(nome, r) if d["texto"]]


def dados(nome: str, r: dict) -> list[dict]:
    """O resultado de uma consulta: cada dado em frase e, quando é um número com nome, também em rótulo e valor.

    Uma frase com dois números vira dois dados, e só o primeiro leva a frase. Campo ausente some, em vez de virar zero. O grupo separa os assuntos dentro da mesma consulta.
    """
    itens = []

    def junta(texto, rotulo="", valor="", grupo=""):
        itens.append({"texto": texto, "rotulo": rotulo, "valor": valor, "grupo": grupo})

    def se(campo, frase, rotulo, mostrar=numero, valor="{}"):
        if r.get(campo) is not None:
            junta(frase.format(mostrar(r[campo])), rotulo, valor.format(mostrar(r[campo])))

    if nome == "estoque":
        se("estoque", "{} unidades em estoque", "Em estoque")
        se("a_caminho", "{} unidades a caminho", "A caminho")
        se("venda_por_dia_normal", "Vende {} por dia", "Vende por dia", lambda v: numero(v, 1))
        se("falta_sem_comprar", "Sem comprar, faltariam {} unidades no período", "Faltariam no período, sem comprar")
        se("primeira_falta", "Começa a faltar em {}", "Começa a faltar em", data)
    elif nome == "fornecedor":
        se("prazo_comum_dias", "Costuma entregar em {} dias", "Costuma entregar em", valor="{} dias")
        se("prazo_seguro_dias", "1 em cada 10 pedidos passa de {} dias", "1 em cada 10 pedidos passa de", valor="{} dias")
        if r.get("ultimas_entregas"):
            e = r["ultimas_entregas"][-1]
            chegou, unidades = data(e["chegou_em"]), plural(e["unidades"], "unidade", "unidades")
            junta(f"Última entrega em {chegou}, com {unidades}", "Última entrega", chegou)
            junta("", "Nessa entrega", unidades)
        if "abertos" in r:
            junta(plural(len(r["abertos"]), "pedido aberto", "pedidos abertos"), "Pedidos abertos", numero(len(r["abertos"])))
            atraso = max((a.get("dias_alem_do_prazo_seguro", 0) for a in r["abertos"]), default=0)
            if atraso:
                dias = plural(atraso, "dia", "dias")
                junta(f"Pedido atrasado há {dias}", "Pedido atrasado há", dias)
    elif nome == "reclamacoes":
        if not r.get("disponivel"):
            junta("As reclamações não foram lidas. Isso não quer dizer que não existam.")
            return itens
        recentes = r.get("ultimos_14_dias", {})
        for tipo, texto in (("embalagem", "problema na embalagem"), ("reacao", "reação ao produto")):
            q = recentes.get(tipo)
            if not q or not q["pedidos_com_queixa"]:
                continue
            pedidos = plural(q["pedidos_com_queixa"], "pedido", "pedidos")
            junta(f"{pedidos} com {texto} em 14 dias", f"{texto[0].upper()}{texto[1:]}, em 14 dias", pedidos)
            taxas = q.get("por_mil_vendidas"), q.get("por_mil_vendidas_nos_outros_produtos")
            if None not in taxas:
                aqui, outros = (numero(t, 1) for t in taxas)
                junta(f"{aqui} a cada mil vendidas, contra {outros} nos outros produtos", "A cada mil vendidas", aqui)
                junta("", "Nos outros produtos", outros)
        if recentes and not itens:
            junta("Nenhum pedido com queixa em 14 dias", "Com queixa em 14 dias", "nenhum pedido")
        com_queixa = [s for s in r.get("por_semana", []) if s["pedidos_com_queixa"]]
        if com_queixa:
            total = plural(sum(s["pedidos_com_queixa"] for s in com_queixa), "pedido", "pedidos")
            semanas, ultima = len(r["por_semana"]), data(com_queixa[-1]["inicio"])
            junta(f"{total} com queixa em {semanas} semanas. A última foi na semana de {ultima}", f"Com queixa em {semanas} semanas", total)
            junta("", "Última queixa na semana de", ultima)
        junta("Em alerta" if r.get("em_alerta_por") else "Sem alerta", "Alerta", "em alerta" if r.get("em_alerta_por") else "sem alerta")
        if r.get("conversas_nao_lidas"):
            junta(plural(r["conversas_nao_lidas"], "conversa não foi lida", "conversas não foram lidas"), "Conversas não lidas", numero(r["conversas_nao_lidas"]))
        if conferir := r.get("mensagens_com_ordens_que_uma_pessoa_vai_ler"):
            junta(f"{plural(conferir, 'mensagem', 'mensagens')} para uma pessoa ler, porque o texto tenta dar ordens à IA")
    elif nome == "simulacao":
        se("lotes", "Compra testada: {}", "Compra testada", lambda v: plural(v, "lote", "lotes"))
        se("valor", "Custaria {}", "Custaria", reais)
        se("ganho_esperado", "Ganho calculado de {}", "Ganho calculado", reais)
        if r.get("falta_sem_comprar") is not None and r.get("falta_comprando") is not None:
            antes, depois = numero(r["falta_sem_comprar"]), numero(r["falta_comprando"])
            junta(f"A falta iria de {antes} para {depois} unidades", "A falta iria", f"de {antes} para {depois} unidades")
        se("dias_de_venda_normal_cobertos", "Estoque para {} dias de venda normal", "Estoque para", valor="{} dias de venda normal")
        if excesso := r.get("unidades_acima_do_limite_de_180_dias"):
            junta(f"{numero(excesso)} unidades além do que se vende em 180 dias", "Além do que se vende em 180 dias", f"{numero(excesso)} unidades")
    elif nome == "vendas":
        if len(semanas := r.get("semanas", [])) >= 8:
            antes, agora = (numero(sum(s["vendidas"] for s in parte)) for parte in (semanas[-8:-4], semanas[-4:]))
            junta(f"Vendeu {agora} nas últimas 4 semanas, contra {antes} nas 4 anteriores", "Últimas 4 semanas", f"{agora} vendidas", "Semanas")
            junta("", "4 semanas anteriores", f"{antes} vendidas", "Semanas")
        for m in r.get("meses", [])[-3:]:
            mes, vendidas = f"{m['mes'][5:]}/{m['mes'][:4]}", f"{numero(m['vendidas'])} vendidas"
            junta(f"{mes}: {vendidas}", mes, vendidas, "Meses")
        for pico, v in r.get("venda_por_dia_em_picos", {}).items():
            if v is not None:
                junta(f"{pico}: {numero(v, 1)} por dia", pico, f"{numero(v, 1)} por dia", "Picos passados")
    elif nome == "liquidacao":
        se("unidades_em_excesso", "{} unidades em excesso", "Em excesso", valor="{} unidades")
        se("aviso", "{}", "", str)
    return itens


def o_que_houve(conflitos: list[str], vistas: dict) -> str:
    """O fato que levou o caso ao agente, tirado dos dados. Vale mesmo que a decisão esteja errada."""
    frases = []
    if {"reclamacoes", "reclamacoes_recentes"} & set(conflitos):
        frases.append(_houve_queixa(vistas.get("reclamacoes", {}), vistas.get("estoque", {})))
    ultimas_8 = vistas.get("vendas", {}).get("semanas", [])[-8:]
    semanas = [s["vendidas"] for s in ultimas_8]
    faltou = any(s.get("dias_sem_estoque") for s in ultimas_8)  # vender pouco porque acabou não é queda de procura
    if "venda_mudou" in conflitos and len(semanas) == 8 and sum(semanas[:4]) and not faltou:
        mudanca = sum(semanas[4:]) / sum(semanas[:4]) - 1
        ultimas = ", ".join(map(numero, semanas[-4:-1])) + f" e {numero(semanas[-1])}"
        frases.append(f"A venda {'subiu' if mudanca > 0 else 'caiu'} {numero(abs(100 * mudanca))}% em 4 semanas. Vendeu {ultimas} unidades em cada uma.")
    atrasados = [a for a in vistas.get("fornecedor", {}).get("abertos", []) if a.get("dias_alem_do_prazo_seguro")]
    if "pedido_atrasado" in conflitos and atrasados:
        a = atrasados[0]
        frases.append(f"Um pedido de {plural(a['unidades'], 'unidade', 'unidades')} passou {plural(a['dias_alem_do_prazo_seguro'], 'dia', 'dias')} do prazo.")
    return " ".join(f for f in frases if f)


def _houve_queixa(r: dict, estoque: dict) -> str:
    periodo, prazo = r.get("ultimos_14_dias" if r.get("em_alerta_por") else "ultimos_90_dias"), 14 if r.get("em_alerta_por") else 90
    if not periodo:
        return ""
    tipo = max(QUEIXAS, key=lambda t: periodo[t]["pedidos_com_queixa"])
    if not (pedidos := periodo[tipo]["pedidos_com_queixa"]):
        return ""
    queixa = f"{QUEIXAS[tipo]} em {plural(pedidos, 'pedido', 'pedidos')} nos últimos {prazo} dias."
    if r.get("em_alerta_por"):
        return queixa
    entregas = r.get("depois_de_cada_entrega", [])
    com = [e for e in entregas if e["pedidos_com_queixa_ate_a_entrega_seguinte"]]
    if len(com) > 1:
        vezes = " e ".join(f"{data(e['chegou_em'])[:5]} ({e['pedidos_com_queixa_ate_a_entrega_seguinte']})" for e in com[-2:])
        return f"{queixa} Voltou depois das entregas de {vezes}."
    if estoque.get("estoque") == 0:
        return f"{queixa} As queixas pararam, mas o produto está sem estoque."
    if entregas and not entregas[-1]["pedidos_com_queixa_ate_a_entrega_seguinte"]:
        return f"{queixa} Nenhuma depois da entrega de {data(entregas[-1]['chegou_em'])[:5]}."
    return queixa


def _numeros(d: dict, vistas: dict) -> list[dict]:
    """Dois ou três números que resumem a decisão."""
    estoque, simulacao = vistas.get("estoque", {}), vistas.get("simulacao", {})
    queixas = vistas.get("reclamacoes", {}).get("ultimos_14_dias", {})
    candidatos = []
    if tom(d) == "suspensa":
        casos = sum(q.get("pedidos_com_queixa", 0) for q in (queixas.get("embalagem", {}), queixas.get("reacao", {})))
        candidatos += [("Pedidos com queixa em 14 dias", casos or None, numero), ("Em estoque", estoque.get("estoque"), numero)]
    elif tom(d) == "adiada":
        cobre = simulacao.get("dias_de_venda_normal_cobertos")
        candidatos += [("Estoque se comprar", cobre, lambda v: f"{numero(v)} dias"), ("Valor não gasto", simulacao.get("valor"), reais)]
    elif d["valor"]:
        candidatos.append(("Valor", d["valor"], reais))
    candidatos += [
        ("Falta sem comprar", estoque.get("falta_sem_comprar") or None, lambda v: f"{numero(v)} un."),
        ("Começa a faltar", estoque.get("primeira_falta"), data),
    ]
    return [{"rotulo": nome, "valor": mostrar(v)} for nome, v, mostrar in candidatos if v is not None][:3]


def sugestao_do_plano(plano: dict | None) -> str:
    """O que o cálculo faria sem o agente. É a diferença que ele fez."""
    if not plano:
        return ""
    if plano["lotes"]:
        return f"O cálculo sugeria comprar {plural(plano['lotes'], 'lote', 'lotes')} por {reais(plano['valor'])}."
    sem_limite = plano.get("lotes_sem_limite_de_dinheiro")
    if sem_limite:
        return f"Sem limite de orçamento, o cálculo compraria {plural(sem_limite, 'lote', 'lotes')}."
    return "O cálculo não sugeria comprar."


def _passo(p: dict) -> dict:
    if "resultado" in p:
        lotes = p["argumentos"].get("lotes")
        fez = f"Consultou: {CONSULTAS.get(p['consulta'], p['consulta'])}" + (f", {plural(lotes, 'lote', 'lotes')}" if lotes else "")
    else:
        fez = f"Foi corrigido: {p['erro']}" if "erro" in p else "Decidiu"
    return {"fez": fez, "pensou": p.get("pensamento", "")}


def caso(decisoes: list[dict]) -> dict:
    """Um produto em um dia: a decisão principal e o que mais foi proposto."""
    d, *outras = sorted(decisoes, key=lambda x: x["tipo"] not in ("comprar", "segurar"))
    passos = next((x["passos"] for x in decisoes if x.get("passos")), [])
    # Decisão por regra não tem passos: guarda a conta que usou. Consulta repetida: vale a última.
    vistas = d.get("calculo") or {p["consulta"]: p["resultado"] for p in passos if "resultado" in p}
    modelo, por_regra = d.get("modelo", ""), d.get("origem") == "regra"
    return {
        "chave": f"{d['dia']}-{d['sku']}",
        "sku": d["sku"],
        "dia": d["dia"],
        "tom": tom(d),
        "acao": acao(d),
        "valor": d["valor"],
        "situacao": situacao(d),
        "houve": o_que_houve(d.get("conflitos", []), vistas),
        "de_queixa": bool({"reclamacoes", "reclamacoes_recentes"} & set(d.get("conflitos") or ())),
        "autor": "" if por_regra else "Regra, sem IA" if modelo == "simulado" else "Decisão da IA",
        "motivo": d.get("justificativa", "").removeprefix("[simulado] "),
        "a_conferir": d.get("numeros_a_conferir", []),
        "sinais": [CONFLITOS.get(c, c) for c in d.get("conflitos", [])],
        "sugestao": sugestao_do_plano(d.get("plano")),
        # O valor da compra que o plano faria e o agente segurou sem esperar uma pessoa.
        "segurou": (d.get("plano") or {}).get("valor", 0) if d["tipo"] == "segurar" and d["status"] == "executada" and not por_regra else 0,
        "numeros": _numeros(d, vistas),
        "provas": [
            {"titulo": CONSULTAS.get(nome, nome), "fatos": fatos(nome, vistas.get(nome, {})), "dados": dados(nome, vistas.get(nome, {}))}
            for nome in dict.fromkeys(d.get("evidencias") or d.get("calculo", {}))
        ],
        "limites": d["motivos"],
        "outras": [
            {"acao": acao(x), "situacao": situacao(x), "mensagem": x["parametros"].get("mensagem", "")} for x in outras
        ],
        "passos": [_passo(p) for p in passos],
        "decidido_por": "Regra do sistema" if por_regra else "Regra, sem IA (simulação)" if modelo == "simulado" else modelo,
        "por_regra": por_regra,
    }


def casos(decisoes: list[dict]) -> list[dict]:
    """As investigações do agente e as compras adiadas por regra. Compra por regra aparece no plano."""
    grupos: dict[tuple, list[dict]] = {}
    for d in decisoes:
        if d.get("origem") == "agente" or d["tipo"] == "segurar":
            grupos.setdefault((d["dia"], d["sku"]), []).append(d)
    return [caso(g) for g in sorted(grupos.values(), key=lambda g: (g[0]["dia"], g[0].get("origem") == "agente"), reverse=True)]
