"""O simulador de cenários: refaz o plano com outro orçamento ou outra Black Friday e compara com o atual.

É a mesma conta do plano, sem IA. Nada aqui muda o plano, as decisões ou o registro.
"""

import math
from dataclasses import replace
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from motor.calendario import BLACK_FRIDAY_2026
from motor.demanda import fator_por_dia, forca_do_pico
from motor.plano import Plano

if TYPE_CHECKING:
    from web.painel import Painel

FORCA_MAXIMA = 10.0
DURACAO_MAXIMA = 365  # dias; acima disto, a conta exata não ajuda ninguém


def passo_do_orcamento(painel: "Painel") -> float:
    """Cerca de um quarentavo do orçamento, em um número redondo."""
    alvo = max(painel.parametros.orcamento / 40, 1)
    base = 10 ** math.floor(math.log10(alvo))
    return float(next(n * base for n in (10, 5, 2, 1) if n * base <= alvo))


def orcamento_maximo(painel: "Painel") -> float:
    """O dobro do atual, em passos inteiros."""
    passo = passo_do_orcamento(painel)
    return max(math.ceil(2 * painel.parametros.orcamento / passo) * passo, passo)


def simular(painel: "Painel", orcamento: float | None = None, forca: float | None = None, sku: str | None = None) -> dict:
    """Sem ``orcamento`` ou ``forca``, vale o do plano atual. ``sku``: o produto do gráfico de vendas."""
    atual, p = painel.plano, painel.parametros
    if sku is not None and sku not in atual.itens.index:
        raise ValueError("Produto fora do plano")
    dias = pd.date_range(painel.hoje, painel.fim)
    referencia = painel.referencias.get(BLACK_FRIDAY_2026)
    tem_pico = referencia is not None and len(dias.intersection(BLACK_FRIDAY_2026.dias)) > 0
    aprendida = forca_do_pico(painel.base, referencia) if tem_pico else None
    orcamento = p.orcamento if orcamento is None else orcamento
    # A tela mostra a força com uma casa. A mesma força na tela é a mesma força na conta.
    outra_forca = tem_pico and forca is not None and round(forca, 1) != round(aprendida, 1)
    forcas = {BLACK_FRIDAY_2026: forca} if outra_forca else None

    if orcamento == p.orcamento and not forcas:
        novo = atual
    else:
        novo = painel.montar(painel.compras_do_plano, replace(p, orcamento=max(orcamento - painel.comprometido, 0.0)), forcas)

    fator_atual = fator_por_dia(painel.base, dias, painel.referencias)
    fator_novo = fator_por_dia(painel.base, dias, painel.referencias, forcas=forcas)
    return {
        "orcamento": {"atual": p.orcamento, "simulado": orcamento, "maximo": orcamento_maximo(painel), "passo": passo_do_orcamento(painel)},
        "black_friday": {
            "atual": round(aprendida, 1), "simulada": round(forca if outra_forca else aprendida, 1),
            "maxima": min(float(math.ceil(2 * aprendida)), FORCA_MAXIMA), "ano": referencia.inicio.year,
        } if tem_pico else None,
        "mudou": novo is not atual,
        "atual": _resultado(novo, atual.itens["lotes"].to_numpy()),
        "simulado": _resultado(novo, novo.itens["lotes"].to_numpy()),
        "cabe": bool(atual.gasto <= novo.parametros.orcamento),
        "inevitavel": float(novo.itens["falta_antes_de_chegar"].sum()),
        "mudancas": _mudancas(atual, novo),
        "semanas": _semanas(painel, fator_atual, fator_novo, sku),
        "duracao": _duracao(atual, novo, fator_novo.to_numpy()),
        "dias_do_periodo": len(dias),
        "produtos": {s: painel.produto(s) for s in atual.itens.index},
    }


def _resultado(cenario: Plano, lotes: np.ndarray) -> dict:
    """O que aconteceria no cenário com estes lotes. Serve para o plano novo e para manter o atual."""
    i, ganhos = cenario.itens, cenario.ganhos
    salvas = sum(ganhos.unidades_salvas(n, q) for n, q in enumerate(lotes))
    return {
        "compras": float((lotes * i["unidades_por_lote"] * ganhos.custo_unitario).sum()),
        "produtos": int((lotes > 0).sum()),
        "falta": max(float(i["falta_sem_comprar"].sum() - salvas), 0.0),
        "ganho": float(ganhos.total(lotes)),
    }


def _mudancas(atual: Plano, novo: Plano) -> list[dict]:
    """Só os produtos com quantidade diferente, da maior diferença em dinheiro à menor."""
    a, n = atual.itens, novo.itens
    linhas = []
    for (sku, antes), depois, custo in zip(a.iterrows(), n["unidades"], atual.ganhos.custo_unitario, strict=True):
        if depois == antes["unidades"]:
            continue
        tipo = "entra" if not antes["unidades"] else "sai" if not depois else "aumenta" if depois > antes["unidades"] else "diminui"
        linhas.append({
            "sku": sku, "tipo": tipo, "antes": int(antes["unidades"]), "depois": int(depois),
            "valor": float((depois - antes["unidades"]) * custo), "falta_antes": _falta(novo, sku, antes["lotes"]), "falta_depois": float(n.at[sku, "falta_com_plano"]),
        })
    return sorted(linhas, key=lambda x: -abs(x["valor"]))


def _falta(cenario: Plano, sku: str, lotes: int) -> float:
    i = cenario.itens
    return max(float(i.at[sku, "falta_sem_comprar"] - cenario.ganhos.unidades_salvas(i.index.get_loc(sku), lotes)), 0.0)


def _semanas(painel: "Painel", fator_atual: pd.Series, fator_novo: pd.Series, sku: str | None) -> list[dict]:
    """Unidades por dia, na média de cada 7 dias contados a partir de hoje, para trás e para a frente."""
    itens = painel.plano.itens
    quais = [sku] if sku else list(itens.index)
    vendas = painel.base.vendas.loc[painel.base.vendas.index < painel.hoje, quais].sum(axis=1, min_count=1).dropna()
    por_dia = itens.loc[quais, "por_dia"].sum()

    def media(serie):
        semana = (serie.index - painel.hoje).days // 7
        grupos = serie.groupby(semana)
        return grupos.mean(), grupos.count()

    passado, quantos = media(vendas)
    atual, _ = media(fator_atual * por_dia)
    novo, _ = media(fator_novo * por_dia)

    def dia(n):
        return f"{painel.hoje + pd.Timedelta(days=7 * int(n)):%Y-%m-%d}"

    # A primeira semana do histórico pode estar incompleta e pareceria uma queda.
    antes = [{"dia": dia(n), "vendas": float(v)} for n, v in passado.items() if quantos[n] == 7 or n == -1]
    return antes + [{"dia": dia(n), "atual": float(v), "cenario": float(novo[n])} for n, v in atual.items()]


def _duracao(atual: Plano, novo: Plano, fator: np.ndarray) -> list[dict]:
    """Quantos dias o estoque dura, na demanda do cenário. Conta o que já vem a caminho. Do menor ao maior."""
    acumulado = fator.cumsum()

    def dias(unidades: float, por_dia: float) -> int:
        normais = unidades / por_dia  # quantos dias normais de venda isto cobre
        if normais < acumulado[-1]:
            return int(np.searchsorted(acumulado, normais, side="right"))
        return int(min(len(fator) + normais - acumulado[-1], DURACAO_MAXIMA))

    linhas = []
    for (sku, i), antes, depois in zip(novo.itens.iterrows(), atual.itens["unidades"], novo.itens["unidades"], strict=True):
        if i["por_dia"] <= 0:
            continue
        tem = i["estoque"] + i["a_caminho"]
        linhas.append({"sku": sku, "hoje": dias(tem, i["por_dia"]), "atual": dias(tem + antes, i["por_dia"]), "cenario": dias(tem + depois, i["por_dia"])})
    return sorted(linhas, key=lambda x: (x["hoje"], x["cenario"]))
