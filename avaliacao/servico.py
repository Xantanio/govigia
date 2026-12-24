"""Nível de serviço por produto: quanto da procura prevista o plano consegue atender.

A meta da diretoria é 98% para todos os produtos. O plano não a persegue: ele busca
margem por real. Aqui medimos a distância, a causa e quanto custaria chegar lá.

Uso: python -m avaliacao.servico <pasta com os CSVs de estoque>
"""

import sys

import numpy as np
import pandas as pd

from motor.dados import carregar, carregar_compras
from motor.parametros import carregar_parametros
from motor.plano import Plano, montar_plano

META = 0.98


def por_produto(plano: Plano, custo_unitario: pd.Series, meta: float = META) -> pd.DataFrame:
    """Uma linha por produto com procura, com o serviço esperado e a causa de estar abaixo da meta."""
    t = plano.itens[plano.itens["demanda_esperada"] > 0]
    procura = t["demanda_esperada"]
    s = pd.DataFrame({"sem_comprar": 1 - t["falta_sem_comprar"] / procura, "com_plano": 1 - t["falta_com_plano"] / procura})
    # O que falta antes de qualquer entrega chegar não se resolve comprando.
    s["maximo_possivel"] = 1 - t["falta_antes_de_chegar"] / procura
    s["causa"] = np.select(
        [s["com_plano"] >= meta, s["maximo_possivel"] < meta, t["lotes"] < t["lotes_sem_limite"]],
        ["na meta", "prazo de entrega", "orçamento"],
        "não compensa (lote ou margem)",
    )
    alvo = np.minimum(meta, s["maximo_possivel"])
    ordem, valor = [], []
    for sku in t.index:
        i = plano.itens.index.get_loc(sku)
        precisa = t.at[sku, "falta_sem_comprar"] - (1 - alvo[sku]) * procura[sku]
        teto = int(np.ceil(t.at[sku, "falta_sem_comprar"] / t.at[sku, "unidades_por_lote"])) * 2 + 1
        lotes = 0
        while lotes < teto and plano.ganhos.unidades_salvas(i, lotes) < precisa - 1e-6:
            lotes += 1
        ordem.append(lotes)
        valor.append(lotes * t.at[sku, "unidades_por_lote"] * custo_unitario[sku])
    s["lotes_para_a_meta"], s["valor_para_a_meta"] = ordem, valor
    return s


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    base = carregar(sys.argv[1])
    plano = montar_plano(base, carregar_compras(sys.argv[1]), base.ultimo_dia + pd.Timedelta(days=1), "2026-12-29", carregar_parametros(sys.argv[1]))
    s = por_produto(plano, base.skus["custo_unitario"])
    procura = plano.itens["demanda_esperada"].reindex(s.index)
    for nome, coluna in (("Sem comprar", "sem_comprar"), ("Com o plano", "com_plano"), ("Máximo possível", "maximo_possivel")):
        print(f"{nome}: {np.average(s[coluna], weights=procura):.1%} da procura, {(s[coluna] >= META).sum()} de {len(s)} produtos na meta")
    print(s["causa"].value_counts().to_string())
    print(f"Para levar cada produto a 98% (ou ao máximo possível): R$ {s['valor_para_a_meta'].sum():,.0f}")
