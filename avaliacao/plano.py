"""Compara o plano com formas mais simples de gastar o mesmo orçamento.

A comparação usa as mesmas previsões do plano. Ela mostra se a escolha das
compras é boa, não prova o retorno real. Para isso, veja avaliacao/replay.py.

Uso: python -m avaliacao.plano <pasta com os CSVs de estoque>
"""

import sys

import numpy as np
import pandas as pd

from motor.dados import BaseEstoque, carregar, carregar_compras
from motor.parametros import carregar_parametros
from motor.plano import Plano, montar_plano


def comprar_em_ordem(itens: pd.DataFrame, desejadas: pd.Series, orcamento: float) -> np.ndarray:
    """Compra tudo o que falta de cada produto, dos mais vendidos para os menos vendidos."""
    custo_lote = itens["custo_lote"]
    lotes = pd.Series(np.ceil(desejadas.clip(lower=0) / itens["unidades_por_lote"]), index=itens.index).astype(int)
    saldo = orcamento
    for sku in itens["por_dia"].sort_values(ascending=False).index:
        cabem = min(lotes[sku], int(saldo // custo_lote[sku]))
        lotes[sku] = cabem
        saldo -= cabem * custo_lote[sku]
    return lotes.to_numpy()


def comparar(base: BaseEstoque, plano: Plano, dias: int) -> pd.DataFrame:
    itens = plano.itens.assign(
        custo_lote=plano.itens["unidades_por_lote"] * base.skus["custo_unitario"].reindex(plano.itens.index)
    )
    disponivel = itens["estoque"] + itens["a_caminho"]
    orcamento = plano.parametros.orcamento
    opcoes = {
        "média de vendas, sem pico": comprar_em_ordem(itens, itens["por_dia"] * dias - disponivel, orcamento),
        "com pico, mais vendidos primeiro": comprar_em_ordem(itens, itens["demanda_esperada"] - disponivel, orcamento),
        "plano (ganho por real gasto)": itens["lotes"].to_numpy(),
    }
    return pd.DataFrame(
        [
            {"forma": nome, "gasto": float((lotes * itens["custo_lote"]).sum()), "margem_salva": plano.ganhos.total(lotes)}
            for nome, lotes in opcoes.items()
        ]
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    base = carregar(sys.argv[1])
    inicio = base.ultimo_dia + pd.Timedelta(days=1)
    plano = montar_plano(base, carregar_compras(sys.argv[1]), inicio, "2026-12-29", carregar_parametros(sys.argv[1]))
    print(comparar(base, plano, 91).to_string(index=False, float_format="{:,.0f}".format))
