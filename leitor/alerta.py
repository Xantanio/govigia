"""Decide quando as queixas de um produto deixam de ser acaso. É contagem, não IA.

Contar "3 queixas" não basta: um produto que vende muito recebe mais queixas
sem ter defeito. Por isso a regra compara cada produto com o que seria normal
para o volume que ele vende.
"""

from dataclasses import dataclass
from math import exp

import pandas as pd


@dataclass(frozen=True)
class RegraDeAlerta:
    janela_dias: int = 14
    minimo_embalagem: int = 3  # pedidos diferentes, não conversas
    minimo_reacao: int = 2  # saúde: preferimos um alarme falso a um caso perdido
    acaso_maximo: float = 0.001  # chance de tantas queixas surgirem sem defeito


def chance_de_acaso(vistos: int, esperados: float) -> float:
    """Probabilidade de ver ``vistos`` ou mais queixas quando se esperam ``esperados`` (Poisson)."""
    termo = acumulado = exp(-esperados)
    for k in range(1, vistos):
        termo *= esperados / k
        acumulado += termo
    return max(1 - acumulado, 0.0) if vistos > 0 else 1.0


def alertas(queixas: pd.DataFrame, vendas: pd.DataFrame, hoje, regra: RegraDeAlerta = RegraDeAlerta()) -> pd.DataFrame:
    """Produtos em alerta na manhã de ``hoje``, só com o que se sabia até a véspera.

    ``queixas``: colunas order_id, sku, dia, embalagem, reacao. ``vendas``: dias x sku.
    """
    hoje = pd.Timestamp(hoje)
    inicio = hoje - pd.Timedelta(days=regra.janela_dias)
    recentes = queixas[(queixas["dia"] >= inicio) & (queixas["dia"] < hoje) & queixas["sku"].isin(vendas.columns)]
    vendidas = vendas[(vendas.index >= inicio) & (vendas.index < hoje)].sum()
    linhas = []
    for tipo, minimo in (("embalagem", regra.minimo_embalagem), ("reacao", regra.minimo_reacao)):
        casos = recentes[recentes[tipo]].drop_duplicates("order_id").groupby("sku").size()
        for sku, vistos in casos[casos >= minimo].items():
            # O ritmo normal vem dos outros produtos, para o defeito não esconder a si mesmo.
            outras_vendas = vendidas.sum() - vendidas[sku]
            ritmo = (casos.sum() - vistos + 1) / max(outras_vendas, 1)
            esperados = ritmo * vendidas[sku]
            chance = chance_de_acaso(int(vistos), esperados)
            if chance <= regra.acaso_maximo:
                linhas.append((sku, tipo, int(vistos), esperados, chance))
    return pd.DataFrame(linhas, columns=["sku", "tipo", "pedidos", "esperados", "chance_de_acaso"]).sort_values(
        "chance_de_acaso", ignore_index=True
    )


def para_conferir(queixas: pd.DataFrame, hoje, dias: int = RegraDeAlerta.janela_dias) -> pd.DataFrame:
    """Mensagens dos últimos ``dias`` que tentam dar ordens à IA. Podem esconder uma queixa verdadeira: uma pessoa lê."""
    if "ordem" not in queixas:
        return queixas.iloc[:0]
    hoje = pd.Timestamp(hoje)
    return queixas[queixas["ordem"] & (queixas["dia"] < hoje) & (queixas["dia"] >= hoje - pd.Timedelta(days=dias))]
