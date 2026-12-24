"""Mostra o que o agente decidiu, o que pesou e o que espera uma pessoa.

Lê só o registro de decisões. Os textos do agente vêm de uma IA, então nada
entra na página sem passar por ``escape``.
"""

from html import escape

import pandas as pd

from agente.registro import AGUARDANDO, EXECUTADA, RECUSADA, SEM_DECISAO
from web.moldura import cartoes, data, numero, plural, reais

CONFLITOS = {
    "reclamacoes": "alerta de reclamações",
    "fornecedor_irregular": "fornecedor que costuma atrasar",
    "sem_historico_de_pico": "sem histórico de Black Friday ou Natal",
    "lote_grande": "lote mínimo grande demais",
}
CONSULTAS = {
    "estoque": "Estoque", "vendas": "Vendas", "fornecedor": "Fornecedor", "reclamacoes": "Reclamações",
    "simulacao": "Simulação da compra", "liquidacao": "Cenários de desconto",
}
PENDENTES_A_VISTA = 10


def acao(d: dict) -> str:
    """A ação em uma frase curta, sem termos do código."""
    p = d["parametros"]
    match d["tipo"]:
        case "comprar":
            return f"Comprar {plural(p['lotes'], 'lote', 'lotes')}"
        case "segurar":
            volta = f"rever em {plural(p['dias'], 'dia', 'dias')}"
            conflitos = d.get("conflitos", [])
            if "reclamacoes" in conflitos:
                return f"Suspender a compra e {volta}"
            return f"Adiar a compra e {volta}" if "lote_grande" in conflitos else f"Não comprar agora e {volta}"
        case "pausar_venda":
            return "Pausar a venda do que está em estoque"
        case "liquidar":
            return f"Vender {plural(p['unidades'], 'unidade', 'unidades')} com {numero(100 * p['desconto'])}% de desconto"
        case "avisar_fornecedor":
            return "Avisar o fornecedor"
    return "Sem decisão: uma pessoa precisa olhar este caso"


def situacao(d: dict) -> tuple[str, str]:
    """Classe do selo e texto."""
    quem = d.get("respondido_por")
    if d["status"] == EXECUTADA:
        return "feito", f"Aprovado por {quem}" if quem else "Feito sozinho, dentro dos limites"
    if d["status"] == RECUSADA:
        return "recusado", f"Recusado por {quem}"
    return "espera", "Sem decisão" if d["status"] == SEM_DECISAO else "Espera uma pessoa"


def _selo(d: dict) -> str:
    classe, texto = situacao(d)
    return f'<span class="selo {classe}">{escape(texto)}</span>'


def _fatos(nome: str, r: dict) -> list[str]:
    """O resultado de uma consulta em frases. Campo ausente some, em vez de virar zero."""
    fatos = []

    def se(campo, frase, mostrar=numero):
        if r.get(campo) is not None:
            fatos.append(frase.format(mostrar(r[campo])))

    if nome == "estoque":
        se("estoque", "{} unidades em estoque")
        se("a_caminho", "{} unidades a caminho")
        se("venda_por_dia_normal", "vende {} por dia", lambda v: numero(v, 1))
        se("falta_sem_comprar", "sem comprar, faltariam {} unidades no período")
        se("primeira_falta", "começa a faltar em {}", data)
    elif nome == "fornecedor":
        se("prazo_comum_dias", "costuma entregar em {} dias")
        se("prazo_seguro_dias", "1 em cada 10 pedidos passa de {} dias")
        if "abertos" in r:
            fatos.append(plural(len(r["abertos"]), "pedido aberto", "pedidos abertos"))
    elif nome == "reclamacoes":
        if not r.get("disponivel"):
            return ["As reclamações não foram lidas. Isso não quer dizer que não existam."]
        recentes = r.get("ultimos_14_dias", {})
        for tipo, texto in (("embalagem", "problema na embalagem"), ("reacao", "reação ao produto")):
            q = recentes.get(tipo)
            if not q or not q["pedidos_com_queixa"]:
                continue
            fatos.append(f"{plural(q['pedidos_com_queixa'], 'pedido', 'pedidos')} com {texto} em 14 dias")
            taxas = q.get("por_mil_vendidas"), q.get("por_mil_vendidas_nos_outros_produtos")
            if None not in taxas:
                fatos.append(f"{numero(taxas[0], 1)} a cada mil vendidas, contra {numero(taxas[1], 1)} nos outros produtos")
        if recentes and not fatos:
            fatos.append("nenhum pedido com queixa em 14 dias")
        fatos.append("em alerta" if r.get("em_alerta_por") else "sem alerta")
        if r.get("conversas_nao_lidas"):
            fatos.append(f"{plural(r['conversas_nao_lidas'], 'conversa não foi lida', 'conversas não foram lidas')}")
    elif nome == "simulacao":
        se("lotes", "compra testada: {} lote(s)")
        se("valor", "custaria {}", reais)
        se("ganho_esperado", "ganho calculado de {}", reais)
        if r.get("falta_sem_comprar") is not None and r.get("falta_comprando") is not None:
            fatos.append(f"a falta iria de {numero(r['falta_sem_comprar'])} para {numero(r['falta_comprando'])} unidades")
        se("dias_de_venda_normal_cobertos", "estoque para {} dias de venda normal")
        if r.get("unidades_acima_do_limite_de_180_dias"):
            fatos.append(f"{numero(r['unidades_acima_do_limite_de_180_dias'])} unidades além do que se vende em 180 dias")
    elif nome == "vendas":
        fatos += [f"{m['mes'][5:]}/{m['mes'][:4]}: {numero(m['vendidas'])} vendidas" for m in r.get("meses", [])[-3:]]
        fatos += [f"{pico}: {numero(v, 1)} por dia" for pico, v in r.get("venda_por_dia_em_picos", {}).items() if v is not None]
    elif nome == "liquidacao":
        se("unidades_em_excesso", "{} unidades em excesso")
        se("aviso", "{}", str)
    return [f[:1].upper() + f[1:] for f in fatos]


def _sugestao_do_plano(plano: dict | None) -> str:
    """O que o cálculo faria sem o agente. É a diferença que ele fez."""
    if not plano:
        return ""
    if plano["lotes"]:
        return f"O cálculo sugeria comprar {plural(plano['lotes'], 'lote', 'lotes')} por {reais(plano['valor'])}."
    if plano.get("lotes_sem_limite_de_dinheiro"):
        return f"Se houvesse dinheiro para tudo, o cálculo compraria {plural(plano['lotes_sem_limite_de_dinheiro'], 'lote', 'lotes')}."
    return "O cálculo já não sugeria comprar."


def _provas(principal: dict) -> str:
    """As consultas que o agente citou. Se uma foi repetida, vale a última."""
    vistas = {p["consulta"]: p["resultado"] for p in principal.get("passos", []) if "resultado" in p}
    blocos = []
    for nome in dict.fromkeys(principal.get("evidencias", [])):
        fatos = "".join(f"<li>{escape(f)}</li>" for f in _fatos(nome, vistas.get(nome, {})))
        blocos.append(f"<div><h5>{escape(CONSULTAS.get(nome, nome))}</h5><ul>{fatos}</ul></div>")
    return f'<h4>O que pesou</h4><div class="provas">{"".join(blocos)}</div>' if blocos else ""


def _passos(passos: list[dict]) -> str:
    linhas = []
    for p in passos:
        if "resultado" in p:
            lotes = p["argumentos"].get("lotes")
            fez = f"Consultou: {CONSULTAS.get(p['consulta'], p['consulta'])}" + (f", {lotes} lote(s)" if lotes else "")
        elif "erro" in p:
            fez = f"Foi corrigido: {p['erro']}"
        else:
            fez = "Decidiu"
        pensou = f'<br><span class="leve">{escape(p["pensamento"])}</span>' if p.get("pensamento") else ""
        linhas.append(f"<li>{escape(fez)}{pensou}</li>")
    return f"<details><summary>Ver os {len(passos)} passos</summary><ol>{''.join(linhas)}</ol></details>" if passos else ""


def _motivos(d: dict) -> str:
    return "".join(f"<li>{escape(m)}</li>" for m in d["motivos"])


def _caso(decisoes: list[dict], titulo: str = "") -> str:
    """Uma investigação: a decisão principal e o que mais o agente propôs."""
    d, *outras = sorted(decisoes, key=lambda x: x["tipo"] not in ("comprar", "segurar"))
    passos = next((x["passos"] for x in decisoes if x.get("passos")), [])
    conflitos = ", ".join(CONFLITOS.get(c, c) for c in d.get("conflitos", []))
    valor = f" por {reais(d['valor'])}" if d["valor"] else ""
    partes = [
        f'<article class="caso"><div class="topo"><span class="leve">{escape(titulo)}{escape(d["sku"])} em {data(d["dia"])}</span>{_selo(d)}</div>',
        f"<h3>{escape(acao(d) + valor)}</h3>",
        f'<p class="leve">Foi investigado por: {escape(conflitos)}</p>' if conflitos else "",
        f"<p>{escape(_sugestao_do_plano(d.get('plano')))}</p>" if d.get("plano") else "",
        f"<h4>Por quê</h4><p>{escape(d['justificativa'])}</p>" if d.get("justificativa") else "",
        _provas(d | {"passos": passos}),
        f"<h4>Por que uma pessoa precisa aprovar</h4><ul>{_motivos(d)}</ul>" if d["motivos"] else "",
    ]
    if outras:
        partes.append("<h4>Também propôs</h4><ul>")
        for x in outras:
            texto = x["parametros"].get("mensagem")
            mensagem = f'<br><span class="leve">“{escape(texto)}”</span>' if texto else ""
            partes.append(f"<li>{escape(acao(x))} {_selo(x)}{mensagem}</li>")
        partes.append("</ul>")
    quem = d.get("modelo", "")
    if quem:
        nome = "respostas simuladas por regra, sem IA" if quem == "simulado" else quem
        partes.append(f"<p><small>Quem decidiu: {escape(nome)}</small></p>")
    return "".join(partes) + _passos(passos) + "</article>"


def casos(decisoes: list[dict]) -> list[list[dict]]:
    """Junta as ações de cada investigação, da mais recente para a mais antiga."""
    grupos: dict[tuple, list[dict]] = {}
    for d in decisoes:
        if d.get("origem") == "agente":
            grupos.setdefault((d["dia"], d["sku"]), []).append(d)
    return sorted(grupos.values(), key=lambda g: g[0]["dia"], reverse=True)


def aviso_das_reclamacoes(decisoes: list[dict]) -> str:
    """Sem a certeza de que foram lidas, a página avisa."""
    if not decisoes:
        return ""
    ultimo = max(d["dia"] for d in decisoes)
    if all(d.get("reclamacoes_lidas") for d in decisoes if d["dia"] == ultimo):
        return ""
    return (
        '<div class="aviso"><p><strong>As reclamações dos clientes não foram lidas.</strong> Produtos com defeito podem não '
        "aparecer aqui. Por isso, nenhuma compra sai sem a aprovação de uma pessoa.</p></div>"
    )


def _aguardando(decisoes: list[dict]) -> str:
    pendentes = sorted((d for d in decisoes if d["status"] == AGUARDANDO), key=lambda d: d["valor"], reverse=True)
    if not pendentes:
        return "<p>Nada espera aprovação.</p>"
    linhas = []
    for d in pendentes:
        motivos = [*d["motivos"]]
        if e := d.get("estimativa"):
            motivos.append(f"Ganho estimado de {reais(e['ganho_fraca'])} a {reais(e['ganho_forte'])}. É suposição")
        linhas.append(
            f"<tr><td>{d['id']}</td><td>{escape(d['sku'])}</td><td>{escape(acao(d))}</td>"
            f"<td>{reais(d['valor']) if d['valor'] else ''}</td><td class=\"quebra\">{escape('. '.join(motivos))}</td></tr>"
        )
    cabecalho = "<thead><tr><th>Nº</th><th>Produto</th><th>Ação</th><th>Valor</th><th>Por que espera</th></tr></thead>"
    tabela = f'<section class="rolar"><table>{cabecalho}<tbody>{"".join(linhas[:PENDENTES_A_VISTA])}</tbody></table></section>'
    if resto := linhas[PENDENTES_A_VISTA:]:
        tabela += (
            f"<details><summary>Ver mais {len(resto)}</summary>"
            f'<section class="rolar"><table>{cabecalho}<tbody>{"".join(resto)}</tbody></table></section></details>'
        )
    return (
        "<p>Os maiores valores vêm primeiro. Para responder, use o número da decisão: <code>python -m agente aprovar 12 --por \"Seu nome\"</code> "
        "ou <code>python -m agente recusar 12 --por \"Seu nome\"</code>. Depois, gere a página de novo.</p>" + tabela
    )


def painel(decisoes: list[dict]) -> str:
    """O bloco de decisões, para entrar em uma página."""
    grupos = casos(decisoes)
    pendentes = [d for d in decisoes if d["status"] == AGUARDANDO]
    regra = [d for d in decisoes if d.get("origem") == "regra" and d["tipo"] == "comprar" and d["status"] == EXECUTADA]
    investigados = "".join(_caso(g) for g in grupos) or "<p>O agente ainda não investigou nenhum produto.</p>"
    return (
        aviso_das_reclamacoes(decisoes)
        + cartoes(
            [
                ("Esperam uma pessoa", numero(len(pendentes))),
                ("Valor esperando", reais(sum(d["valor"] for d in pendentes))),
                ("Investigados pelo agente", numero(len(grupos))),
                ("Compras feitas por regra", numero(len(regra))),
            ]
        )
        + "<h2>O que o agente decidiu e por quê</h2>" + investigados
        + "<h2>Esperando uma pessoa</h2>" + _aguardando(decisoes)
    )


def demonstracao(casos_escolhidos: list[tuple[str, list[dict]]]) -> str:
    """Poucos casos escolhidos, com um título cada, sem a lista de aprovações."""
    return "".join(_caso(decisoes, f"{titulo}: ") for titulo, decisoes in casos_escolhidos)
