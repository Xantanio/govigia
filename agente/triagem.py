"""Separa o que uma regra resolve do que alguém precisa investigar.

Prazo do fornecedor, histórico curto e lote grande já têm resposta pronta: o
plano usa o prazo seguro, o validador limita o valor e lote que dura mais de 180
dias não é comprado. Gastar IA nisso não muda a decisão. O agente recebe só as
perguntas que pedem juntar pistas de lugares diferentes.
"""

from collections.abc import Collection

import pandas as pd

from leitor.alerta import alertas
from motor.dados import BaseEstoque
from motor.fornecedores import atraso, prazos
from motor.plano import Plano
from validador import Acao

RECLAMACOES = "reclamacoes"  # em alerta hoje: o defeito continua ou foi um lote ruim?
RECLAMACOES_RECENTES = "reclamacoes_recentes"  # o alerta acabou: já dá para voltar a comprar?
PEDIDO_ATRASADO = "pedido_atrasado"  # o plano conta com ele: e se não chegar?
VENDA_MUDOU = "venda_mudou"  # a previsão é uma média: ela ainda vale?

DIAS_DE_MEMORIA = 90  # por quanto tempo um alerta encerrado ainda pede investigação
DIAS_DE_RITMO = 28
MUDANCA_RELEVANTE = 0.30
MINIMO_VENDIDO = 100  # abaixo disto, 30% de diferença pode ser acaso


def alertas_recentes(queixas: pd.DataFrame, base: BaseEstoque, hoje: pd.Timestamp) -> set[str]:
    """Produtos que estiveram em alerta em algum dos últimos dias."""
    dias = pd.date_range(hoje - pd.Timedelta(days=DIAS_DE_MEMORIA), hoje - pd.Timedelta(days=1))
    return {sku for dia in dias for sku in alertas(queixas, base.vendas, dia)["sku"]}


def vendas_em_queda(base: BaseEstoque, hoje: pd.Timestamp) -> set[str]:
    mudancas = mudancas_de_venda(base, hoje)
    return set(mudancas.index[mudancas <= -MUDANCA_RELEVANTE])


def mudancas_de_venda(base: BaseEstoque, hoje: pd.Timestamp) -> pd.Series:
    """Quanto a venda por dia mudou nas últimas 4 semanas, contra as 4 anteriores. Dia sem estoque não conta."""
    vendas = base.demanda_observada[base.demanda_observada.index < hoje]
    agora, antes = vendas.iloc[-DIAS_DE_RITMO:], vendas.iloc[-2 * DIAS_DE_RITMO : -DIAS_DE_RITMO]
    mudanca = agora.mean() / antes.mean() - 1
    return mudanca[(antes.sum() >= MINIMO_VENDIDO) & antes.mean().gt(0)].dropna()


def escolher_casos(
    plano: Plano,
    base: BaseEstoque,
    compras: pd.DataFrame,
    hoje: pd.Timestamp,
    em_alerta: Collection[str] = (),
    recentes: Collection[str] = (),
) -> dict[str, list[str]]:
    """Os produtos para investigar e por quê, do mais urgente ao menos.

    ``recentes``: o que ``alertas_recentes`` devolve. Fora do alerta, só interessa o que o plano quer comprar: sem compra, não há o que decidir.
    """
    i = plano.itens
    compra = i["lotes"] > 0
    atrasados = atraso(compras, prazos(compras, hoje), hoje)
    mudancas = mudancas_de_venda(base, hoje)
    sinais = pd.DataFrame(
        {
            RECLAMACOES: i.index.isin(list(em_alerta)),
            RECLAMACOES_RECENTES: compra & i.index.isin(list(recentes)) & ~i.index.isin(list(em_alerta)),
            PEDIDO_ATRASADO: compra & i.index.isin(atrasados.loc[atrasados["dias_de_atraso"] > 0, "sku"]),
            VENDA_MUDOU: compra & (mudancas.abs().reindex(i.index).fillna(0) >= MUDANCA_RELEVANTE),
        },
        index=i.index,
    )
    margem = (base.skus["preco_venda"] - base.skus["custo_unitario"]).reindex(i.index)
    ordem = pd.DataFrame({"alerta": sinais[RECLAMACOES], "compra": compra, "margem": i["falta_sem_comprar"] * margem})
    ordem = ordem[sinais.any(axis=1)].sort_values(["alerta", "compra", "margem"], ascending=False, kind="stable")
    return {sku: [nome for nome in sinais.columns if sinais.at[sku, nome]] for sku in ordem.index}


def decidir_por_regra(sku: str, item: pd.Series, dias: int) -> tuple[Acao, str] | None:
    """A decisão de um caso simples. None: o plano não compra, e não há conflito para registrar."""
    if item["conflito_lote_grande"]:
        depois = item["estoque"] + item["a_caminho"] + max(item["lotes"], 1) * item["unidades_por_lote"]
        if depois > item["limite_de_estoque"]:
            return Acao("segurar", sku, dias=dias), "O lote mínimo é maior do que se vende em 180 dias"
    if item["lotes"] <= 0:
        return None
    motivo = "Compra do plano, sem conflito"
    if item["conflito_sem_historico"]:
        motivo = "Compra do plano. O histórico é curto ou sem pico, então a previsão é menos certa"
    elif item["conflito_fornecedor"]:
        motivo = "Compra do plano, que já conta com o prazo seguro do fornecedor"
    return Acao("comprar", sku, lotes=int(item["lotes"])), motivo
