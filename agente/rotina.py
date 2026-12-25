"""Um dia de trabalho do comprador, do plano até as ações.

O que tem resposta pronta segue por regra, sem gastar IA. O agente só entra no
que precisa de investigação (veja ``agente.triagem``). A liquidação do que está parado também é por regra, e
sempre espera uma pessoa. Em todos os caminhos, quem libera a ação é o validador.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

import pandas as pd

from agente.fornecedor import DIAS_ATE_COBRAR_DE_NOVO, achar
from agente.investigador import IAIndisponivel, Investigacao, Investigador
from agente.registro import AGUARDANDO, EXECUTADA, RECUSADA, Registro, alerta_novo
from agente.triagem import RECLAMACOES, alertas_recentes, decidir_por_regra, escolher_casos, vendas_em_queda
from ferramentas import Consultas
from leitor.alerta import alertas as calcular_alertas
from leitor.alerta import para_conferir
from modelos import Modelo
from motor.calendario import REFERENCIAS_2026
from motor.dados import BaseEstoque, em_unidades
from motor.liquidacao import LIQUIDAR, recomendar
from motor.parametros import Parametros
from motor.plano import Plano, montar_plano
from validador import Acao, Limites, Nivel, Produto, Situacao, com_numeros_a_conferir, fora_dos_dados, validar

# Sinais do plano. Sozinhos, uma regra resolve. No caso do agente, servem de contexto.
CONFLITOS = {
    "conflito_fornecedor": "fornecedor_irregular",
    "conflito_sem_historico": "sem_historico_de_pico",
    "conflito_lote_grande": "lote_grande",
}
MAXIMO_DE_CASOS = 10  # cada caso usa de 3 a 8 chamadas, e o plano gratuito do Groq dá 100 por dia

MAXIMO_DE_LIQUIDACOES = 10  # propostas novas por dia, para a pessoa conseguir avaliar
DIAS_ATE_REPROPOR = 30
TAMANHO_DO_MOTIVO = 300


@dataclass
class Resultado:
    plano: Plano
    alertas: pd.DataFrame | None
    parados: pd.DataFrame  # o que fazer com cada produto em excesso
    decisoes: list[dict] = field(default_factory=list)
    na_fila: list[str] = field(default_factory=list)  # esperando investigação: nada foi comprado
    barradas: list[tuple[str, str]] = field(default_factory=list)
    aviso: str = ""


def _ja_resolvido(sku: str, hoje: pd.Timestamp, em_alerta: bool, registro: Registro) -> bool:
    for d in registro.itens(sku):
        if d["tipo"] == "liquidar":  # não responde se compra ou não, e um alerta novo precisa ser investigado
            continue
        if d["tipo"] == "avisar_fornecedor" and d["origem"] == "regra":  # também não diz se compra ou não
            continue
        if em_alerta and RECLAMACOES not in d.get("conflitos", []) and d["status"] != AGUARDANDO:
            continue  # decidido antes do alerta, que muda tudo
        if d["status"] == AGUARDANDO or pd.Timestamp(d["dia"]) == hoje:
            return True
        if d["tipo"] == "segurar" and d["status"] == EXECUTADA:
            if hoje < pd.Timestamp(d["dia"]) + pd.Timedelta(days=d["parametros"]["dias"]):
                return True
    return False


def _conflitos_do_plano(item: pd.Series) -> list[str]:
    return [nome for coluna, nome in CONFLITOS.items() if item[coluna]]


def _sugestao(item: pd.Series) -> dict:
    """O que o cálculo faria sozinho."""
    return {
        "lotes": int(item["lotes"]),
        "unidades_por_lote": int(item["unidades_por_lote"]),
        "valor": round(float(item["valor"]), 2),
        "ganho_esperado": round(float(item["ganho_esperado"]), 2),
        "lotes_sem_limite_de_dinheiro": int(item["lotes_sem_limite"]),
    }


def _motivo_da_recusa(d: dict) -> dict:
    """Só existe quando houve recusa com motivo. Sem isto, o agente poderia repetir a proposta sem saber o que estava errado."""
    motivo = d.get("motivo_da_resposta") if d["status"] == RECUSADA else None
    return {"motivo_da_recusa": motivo[:TAMANHO_DO_MOTIVO]} if motivo else {}


def _montar_caso(sku: str, sinais: list[str], plano: Plano, base: BaseEstoque, hoje, saldo: float, registro: Registro, limites: Limites) -> dict:
    item, cadastro = plano.itens.loc[sku], base.skus.loc[sku]
    anteriores = [
        {c: d.get(c) for c in ("dia", "tipo", "parametros", "status", "justificativa")} | _motivo_da_recusa(d)
        for d in registro.itens(sku)
    ]
    return {
        "hoje": f"{hoje:%Y-%m-%d}",
        "sku": sku,
        "categoria": cadastro.get("categoria"),
        "conflitos": sinais + _conflitos_do_plano(item),
        "plano": _sugestao(item),
        "margem_por_unidade": round(float(cadastro["preco_venda"] - cadastro["custo_unitario"]), 2),
        "saldo_disponivel": round(saldo, 2),
        "compra_sem_aprovacao_ate": limites.compra_sozinho,
        "decisoes_anteriores": anteriores[-5:],
    }


def _numeros_a_conferir(fim: Investigacao, caso: dict) -> list[str]:
    """Os números da justificativa que não estão no que o agente viu nem no que ele propôs."""
    consultas = [(p["argumentos"], p["resultado"]) for p in fim.passos if "resultado" in p]
    propostas = [(a.lotes, a.dias, a.unidades, a.desconto, v.valor) for a, v in fim.acoes]
    # O que a própria IA escreveu antes não serve de prova.
    visto = caso | {"decisoes_anteriores": [d | {"justificativa": None} for d in caso["decisoes_anteriores"]]}
    return fora_dos_dados(fim.justificativa, consultas, propostas, visto)


def _cancelar(registro: Registro, venceu, motivo: str) -> list[tuple[str, str]]:
    """Tira da mesa a proposta que deixou de valer antes de alguém responder."""
    canceladas = []
    for d in registro.itens(status=(AGUARDANDO,)):
        if venceu(d):
            registro.responder(d["id"], False, "regra", 0.0, motivo)
            canceladas.append((d["sku"], f"{d['tipo']} cancelada: {motivo}"))
    return canceladas


def _escolher_liquidacoes(parados: pd.DataFrame, plano: Plano, casos: Sequence[str], hoje: pd.Timestamp, registro: Registro) -> list[str]:
    """Do maior valor parado ao menor, sem repetir proposta nem contradizer outra decisão."""
    ocupados = set(casos) | set(plano.itens.index[plano.itens["lotes"] > 0])
    for d in registro.itens():
        recente = hoje - pd.Timestamp(d["dia"]) < pd.Timedelta(days=DIAS_ATE_REPROPOR)
        if d["tipo"] == "liquidar" and (recente or d["status"] == AGUARDANDO):
            ocupados.add(d["sku"])
        elif d["tipo"] in ("comprar", "pausar_venda") and d["status"] != RECUSADA:
            if recente or d["status"] == AGUARDANDO:
                ocupados.add(d["sku"])
    return [s for s in parados.index[parados["acao"] == LIQUIDAR] if s not in ocupados]


def _avisado(sku: str, hoje: pd.Timestamp, registro: Registro) -> bool:
    avisos = (d for d in registro.itens(sku) if d["tipo"] == "avisar_fornecedor")
    return any(hoje - pd.Timestamp(d["dia"]) < pd.Timedelta(days=DIAS_ATE_COBRAR_DE_NOVO) for d in avisos)


def _estimativa(linha: pd.Series) -> dict:
    """O que a pessoa vê antes de aprovar. Compara com manter o preço cheio."""
    nomes = ("ganho_fraca", "ganho_media", "ganho_forte", "ganho_esperado", "ganho_com_25", "excesso_vendido_media")
    return {n: None if pd.isna(linha[n]) or abs(linha[n]) == float("inf") else round(float(linha[n]), 2) for n in nomes}


def trabalhar(
    base: BaseEstoque,
    compras: pd.DataFrame,
    hoje: pd.Timestamp | str,
    fim: pd.Timestamp | str,
    modelos: Sequence[Modelo],
    registro: Registro,
    queixas: pd.DataFrame | None = None,
    p: Parametros = Parametros(),
    limites: Limites = Limites(),
    maximo_de_casos: int = MAXIMO_DE_CASOS,
    maximo_de_liquidacoes: int = MAXIMO_DE_LIQUIDACOES,
    referencias=REFERENCIAS_2026,
    refazer: str | None = None,
) -> Resultado:
    """``queixas`` None quer dizer que ninguém leu as reclamações. Nesse caso, nenhuma compra sai sem aprovação.

    ``refazer``: investiga só este produto, com o plano do início do dia, como na primeira vez.
    """
    hoje = pd.Timestamp(hoje)
    alertas = None if queixas is None else calcular_alertas(queixas, base.vendas, hoje)
    em_alerta = None if alertas is None else frozenset(alertas["sku"])

    # Antes de contar as compras, para o dinheiro da que foi cancelada voltar ao saldo.
    canceladas = _cancelar(registro, lambda d: alerta_novo(d, em_alerta or ()), "O produto entrou em alerta de reclamações")
    lote = base.skus["moq"] * em_unidades(base.skus["unidade_compra"])
    antes_de = hoje if refazer else None
    feitas = registro.como_compras(lote, base.skus["fornecedor"], antes_de)
    if not feitas.empty:
        # O plano só enxerga pedidos de ontem para trás. Sem isto, rodar duas vezes no dia ignoraria a primeira.
        feitas["data_pedido"] = feitas["data_pedido"].clip(upper=hoje - pd.Timedelta(days=1))
        compras = pd.concat([compras, feitas], ignore_index=True)
    saldo_inicial = max(p.orcamento - registro.comprometido(antes_de), 0.0)
    plano = montar_plano(base, compras, hoje, fim, replace(p, orcamento=saldo_inicial), referencias, em_alerta or ())
    itens = plano.itens
    parados = recomendar(base, plano.parados, compras, hoje, p, em_alerta or ())
    resultado = Resultado(plano, alertas, parados)
    canceladas += _cancelar(
        registro, lambda d: d["tipo"] == "liquidar" and d["sku"] not in plano.parados.index, "O produto não está mais em excesso"
    )
    resultado.barradas += canceladas

    lidas = {"reclamacoes_lidas": queixas is not None}

    livres = [s for s in itens.index if refazer in (None, s) and not _ja_resolvido(s, hoje, s in (em_alerta or ()), registro)]
    recentes = set() if queixas is None else alertas_recentes(queixas, base, hoje) - em_alerta
    em_queda = vendas_em_queda(base, hoje)
    conferir = set() if queixas is None else set(para_conferir(queixas, hoje)["sku"])
    sinais = escolher_casos(plano, base, compras, hoje, em_alerta or (), recentes)
    casos = [s for s in sinais if s in set(livres)]
    diretas = {
        s: decisao for s in livres
        if s not in sinais and (decisao := decidir_por_regra(s, itens.loc[s], limites.dias_segurando))
    }
    # O dinheiro que o plano separou para quem ainda não foi decidido não pode ser usado por outro produto.
    reservado = itens.loc[[*diretas, *casos], "valor"].to_dict()

    def situacao() -> Situacao:
        return Situacao(
            orcamento=p.orcamento,
            comprometido=registro.comprometido() + sum(reservado.values()),
            em_alerta=em_alerta,
            alerta_recente=recentes,
            venda_em_queda=em_queda,
            para_conferir=conferir,
            comprado_na_janela=registro.comprado_desde(hoje - pd.Timedelta(days=limites.janela_dias - 1)),
        )

    def produto(sku: str) -> Produto:
        custo, preco = (float(base.skus.loc[sku, c]) for c in ("custo_unitario", "preco_venda"))
        excesso = float(parados["excesso"].get(sku, 0.0))
        if sku not in itens.index:  # descontinuado: só serve para liquidar
            estoque = float(parados.loc[sku, "estoque"])
            return Produto(sku, custo, int(lote[sku]), estoque, 0, 0.0, 0.0, excesso, preco, ativo=False)
        i = itens.loc[sku]
        return Produto(
            sku, custo, int(i["unidades_por_lote"]), float(i["estoque"]), int(i["lotes_sem_limite"]),
            float(i["a_caminho"]), float(i["limite_de_estoque"]), excesso, preco, lotes_do_plano=int(i["lotes"]),
        )

    consultas = Consultas(base, compras, plano, hoje, queixas, alertas, parados)
    # Primeiro o que não será comprado, para o dinheiro voltar ao saldo.
    for sku, (acao, motivo) in sorted(diretas.items(), key=lambda d: d[1][0].tipo == "comprar"):
        reservado.pop(sku)
        veredito = validar(acao, produto(sku), situacao(), limites)
        if veredito.nivel == Nivel.PROIBIDO:
            resultado.barradas.append((sku, "; ".join(veredito.motivos)))
            continue
        contexto = {"origem": "regra", "conflitos": _conflitos_do_plano(itens.loc[sku]), "justificativa": motivo, **lidas}
        if acao.tipo == "segurar":  # a conta que a pessoa vê, já que não há investigação para mostrar
            lotes = max(int(itens.loc[sku, "lotes"]), 1)
            contexto["calculo"] = {"estoque": consultas.estoque(sku), "simulacao": consultas.simular(sku, lotes, p.orcamento)}
            contexto["plano"] = _sugestao(itens.loc[sku])
        resultado.decisoes.append(registro.anotar(hoje, acao, veredito, **contexto))

    investigador = Investigador(modelos)
    for posicao, sku in enumerate(casos):
        if posicao >= maximo_de_casos or not modelos:
            resultado.na_fila = casos[posicao:]
            break
        separado = reservado.pop(sku)
        agora = situacao()
        saldo = max(agora.orcamento - agora.comprometido, 0.0)
        caso = _montar_caso(sku, sinais[sku], plano, base, hoje, saldo, registro, limites)
        do_caso = produto(sku)
        try:
            fim_do_caso = investigador.investigar(
                caso, consultas.para(sku, saldo), lambda acao: validar(acao, do_caso, agora, limites)
            )
        except IAIndisponivel as erro:
            reservado[sku] = separado
            registro.anotar_interrompida(
                hoje, sku, origem="agente", conflitos=caso["conflitos"], plano=caso["plano"], justificativa=str(erro),
                passos=erro.passos, execucao=erro.execucao,
            )
            resultado.na_fila, resultado.aviso = casos[posicao:], str(erro)
            break
        contexto = {
            "origem": "agente", "conflitos": caso["conflitos"], "justificativa": fim_do_caso.justificativa,
            "evidencias": list(fim_do_caso.evidencias), "modelo": fim_do_caso.modelo, "plano": caso["plano"], **lidas,
        }
        do_log = {"passos": fim_do_caso.passos, "execucao": fim_do_caso.execucao}
        if not fim_do_caso.decidiu:
            resultado.decisoes.append(registro.anotar_sem_decisao(hoje, sku, **contexto, **do_log))
        if a_conferir := _numeros_a_conferir(fim_do_caso, caso):
            contexto["numeros_a_conferir"] = a_conferir
        for n, (acao, veredito) in enumerate(fim_do_caso.acoes):
            if acao.tipo == "comprar":
                veredito = com_numeros_a_conferir(veredito, a_conferir)
            resultado.decisoes.append(registro.anotar(hoje, acao, veredito, **contexto, **(do_log if n == 0 else {})))  # uma vez por caso basta
        # Se o comprador não escreveu ao fornecedor, a regra propõe quando há atraso ou surto de defeito.
        if not _avisado(sku, hoje, registro) and (achado := achar(consultas, sku, str(base.skus.loc[sku].get("descricao") or sku))):
            aviso = Acao("avisar_fornecedor", sku, mensagem=achado.texto_padrao())
            resultado.decisoes.append(
                registro.anotar(hoje, aviso, validar(aviso, do_caso, agora, limites), origem="regra", conflitos=sinais[sku], justificativa="Pedido atrasado ou surto de defeito", **lidas)
            )

    if refazer:
        return resultado
    if em_alerta is None:  # sem ler as reclamações, não dá para saber se o produto tem defeito
        return resultado
    for sku in _escolher_liquidacoes(parados, plano, list(sinais), hoje, registro)[:maximo_de_liquidacoes]:
        linha = parados.loc[sku]
        acao = Acao("liquidar", sku, unidades=int(linha["excesso"]), desconto=float(linha["desconto"]))
        veredito = validar(acao, produto(sku), situacao(), limites)
        if veredito.nivel == Nivel.PROIBIDO:
            resultado.barradas.append((sku, "; ".join(veredito.motivos)))
            continue
        resultado.decisoes.append(
            registro.anotar(
                hoje, acao, veredito, origem="regra", justificativa="Estoque acima de 180 dias de venda",
                estimativa=_estimativa(linha), **lidas,
            )
        )
    return resultado
