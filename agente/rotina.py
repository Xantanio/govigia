"""Um dia de trabalho do comprador, do plano até as ações.

Compra sem conflito segue por regra, sem gastar IA. O agente só entra onde os
sinais brigam entre si. Nos dois caminhos, quem libera a ação é o validador.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

import pandas as pd

from agente.investigador import IAIndisponivel, Investigador
from agente.registro import AGUARDANDO, EXECUTADA, Registro
from ferramentas import Consultas
from leitor.alerta import alertas as calcular_alertas
from modelos import Modelo
from motor.calendario import REFERENCIAS_2026
from motor.dados import BaseEstoque, em_unidades
from motor.parametros import Parametros
from motor.plano import Plano, montar_plano
from validador import Acao, Limites, Nivel, Produto, Situacao, validar

CONFLITOS = {
    "conflito_reclamacoes": "reclamacoes",
    "conflito_fornecedor": "fornecedor_irregular",
    "conflito_sem_historico": "sem_historico_de_pico",
    "conflito_lote_grande": "lote_grande",
}
MAXIMO_DE_CASOS = 10  # cada caso usa de 3 a 8 chamadas, e o plano gratuito do Groq dá 100 por dia


@dataclass
class Resultado:
    plano: Plano
    alertas: pd.DataFrame | None
    decisoes: list[dict] = field(default_factory=list)
    na_fila: list[str] = field(default_factory=list)  # em conflito e ainda sem investigação: nada foi comprado
    barradas: list[tuple[str, str]] = field(default_factory=list)
    aviso: str = ""


def escolher_casos(plano: Plano, base: BaseEstoque) -> list[str]:
    """Produtos que precisam de investigação, do mais urgente ao menos.

    Falta de orçamento sozinha não entra. O plano já a resolve comparando todos
    os produtos, e olhar um por vez só pioraria a escolha.
    """
    i = plano.itens
    em_alerta = i["conflito_reclamacoes"]
    compra = i["lotes"] > 0
    entra = em_alerta | i["conflito_lote_grande"] | (compra & (i["conflito_fornecedor"] | i["conflito_sem_historico"]))
    margem = (base.skus["preco_venda"] - base.skus["custo_unitario"]).reindex(i.index)
    ordem = pd.DataFrame({"alerta": em_alerta, "compra": compra, "margem": i["falta_sem_comprar"] * margem})[entra]
    return ordem.sort_values(["alerta", "compra", "margem"], ascending=False, kind="stable").index.tolist()


def _ja_resolvido(sku: str, hoje: pd.Timestamp, em_alerta: bool, registro: Registro) -> bool:
    for d in registro.itens(sku):
        if d["status"] == AGUARDANDO or pd.Timestamp(d["dia"]) == hoje:
            return True
        if d["tipo"] == "segurar" and d["status"] == EXECUTADA:
            volta = pd.Timestamp(d["dia"]) + pd.Timedelta(days=d["parametros"]["dias"])
            alerta_novo = em_alerta and "reclamacoes" not in d.get("conflitos", [])
            if hoje < volta and not alerta_novo:
                return True
    return False


def _montar_caso(sku: str, plano: Plano, base: BaseEstoque, hoje, saldo: float, registro: Registro, limites: Limites) -> dict:
    item, cadastro = plano.itens.loc[sku], base.skus.loc[sku]
    anteriores = [
        {c: d.get(c) for c in ("dia", "tipo", "parametros", "status", "justificativa")} for d in registro.itens(sku)
    ]
    return {
        "hoje": f"{hoje:%Y-%m-%d}",
        "sku": sku,
        "categoria": cadastro.get("categoria"),
        "conflitos": [nome for coluna, nome in CONFLITOS.items() if item[coluna]],
        "plano": {
            "lotes": int(item["lotes"]),
            "unidades_por_lote": int(item["unidades_por_lote"]),
            "valor": round(float(item["valor"]), 2),
            "ganho_esperado": round(float(item["ganho_esperado"]), 2),
            "lotes_sem_limite_de_dinheiro": int(item["lotes_sem_limite"]),
        },
        "margem_por_unidade": round(float(cadastro["preco_venda"] - cadastro["custo_unitario"]), 2),
        "saldo_disponivel": round(saldo, 2),
        "compra_sem_aprovacao_ate": limites.compra_sozinho,
        "decisoes_anteriores": anteriores[-5:],
    }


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
    referencias=REFERENCIAS_2026,
) -> Resultado:
    """``queixas`` None quer dizer que ninguém leu as reclamações. Nesse caso, nenhuma compra sai sem aprovação."""
    hoje = pd.Timestamp(hoje)
    alertas = None if queixas is None else calcular_alertas(queixas, base.vendas, hoje)
    em_alerta = None if alertas is None else frozenset(alertas["sku"])

    lote = base.skus["moq"] * em_unidades(base.skus["unidade_compra"])
    feitas = registro.como_compras(lote, base.skus["fornecedor"])
    if not feitas.empty:
        # O plano só enxerga pedidos de ontem para trás. Sem isto, rodar duas vezes no dia ignoraria a primeira.
        feitas["data_pedido"] = feitas["data_pedido"].clip(upper=hoje - pd.Timedelta(days=1))
        compras = pd.concat([compras, feitas], ignore_index=True)
    saldo_inicial = max(p.orcamento - registro.comprometido(), 0.0)
    plano = montar_plano(base, compras, hoje, fim, replace(p, orcamento=saldo_inicial), referencias, em_alerta or ())
    itens = plano.itens
    resultado = Resultado(plano, alertas)

    livres = [s for s in itens.index if not _ja_resolvido(s, hoje, s in (em_alerta or ()), registro)]
    casos = [s for s in escolher_casos(plano, base) if s in set(livres)]
    diretas = [s for s in livres if itens.loc[s, "lotes"] > 0 and s not in set(casos)]
    # O dinheiro que o plano separou para quem ainda não foi decidido não pode ser usado por outro produto.
    reservado = itens.loc[diretas + casos, "valor"].to_dict()

    def situacao() -> Situacao:
        return Situacao(
            orcamento=p.orcamento,
            comprometido=registro.comprometido() + sum(reservado.values()),
            em_alerta=em_alerta,
            comprado_na_janela=registro.comprado_desde(hoje - pd.Timedelta(days=limites.janela_dias - 1)),
        )

    def produto(sku: str) -> Produto:
        i = itens.loc[sku]
        return Produto(
            sku, float(base.skus.loc[sku, "custo_unitario"]), int(i["unidades_por_lote"]), float(i["estoque"]),
            int(i["lotes_sem_limite"]), float(i["a_caminho"]), float(i["limite_de_estoque"]),
        )

    for sku in diretas:
        reservado.pop(sku)
        acao = Acao("comprar", sku, lotes=int(itens.loc[sku, "lotes"]))
        veredito = validar(acao, produto(sku), situacao(), limites)
        if veredito.nivel == Nivel.PROIBIDO:
            resultado.barradas.append((sku, "; ".join(veredito.motivos)))
            continue
        resultado.decisoes.append(
            registro.anotar(hoje, acao, veredito, origem="regra", justificativa="Compra do plano, sem conflito")
        )

    investigador = Investigador(modelos)
    consultas = Consultas(base, compras, plano, hoje, queixas, alertas)
    for posicao, sku in enumerate(casos):
        if posicao >= maximo_de_casos or not modelos:
            resultado.na_fila = casos[posicao:]
            break
        separado = reservado.pop(sku)
        agora = situacao()
        saldo = max(agora.orcamento - agora.comprometido, 0.0)
        caso = _montar_caso(sku, plano, base, hoje, saldo, registro, limites)
        do_caso = produto(sku)
        try:
            fim_do_caso = investigador.investigar(
                caso, consultas.para(sku, saldo), lambda acao: validar(acao, do_caso, agora, limites)
            )
        except IAIndisponivel as erro:
            reservado[sku] = separado
            resultado.na_fila, resultado.aviso = casos[posicao:], str(erro)
            break
        contexto = {
            "origem": "agente", "conflitos": caso["conflitos"], "justificativa": fim_do_caso.justificativa,
            "evidencias": list(fim_do_caso.evidencias), "modelo": fim_do_caso.modelo,
        }
        if not fim_do_caso.decidiu:
            resultado.decisoes.append(registro.anotar_sem_decisao(hoje, sku, **contexto, passos=fim_do_caso.passos))
            continue
        for n, (acao, veredito) in enumerate(fim_do_caso.acoes):
            passos = {"passos": fim_do_caso.passos} if n == 0 else {}  # uma vez por caso basta
            resultado.decisoes.append(registro.anotar(hoje, acao, veredito, **contexto, **passos))
    return resultado
