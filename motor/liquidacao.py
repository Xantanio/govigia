"""O que fazer com cada produto parado. São cenários estimados, nunca ordens.

O histórico só tem um desconto, de 25%, e só na Black Friday. Não dá para saber
quanto da venda extra veio do preço e quanto veio da data. Por isso cada desconto
é calculado com três reações do cliente, e toda liquidação depende de uma pessoa.

Uso: python -m motor.liquidacao <pasta com os CSVs de estoque> [saida.csv]
"""

import sys
from collections.abc import Collection

import numpy as np
import pandas as pd

from motor.dados import BaseEstoque, carregar, carregar_compras
from motor.fornecedores import a_caminho, prazos
from motor.parametros import Parametros, carregar_parametros
from motor.plano import montar_plano

DESCONTO_JA_VISTO = 0.25
DESCONTOS = (0.10, 0.20, 0.25, 0.30, 0.40)  # 40% é o limite da empresa

# Suposições nossas. A venda se multiplica por (1 - desconto) ** -reação.
# Os parados venderam 3,0x na Black Friday (com 25%), 1,8x em maio e 1,6x no Natal
# (sem desconto). Tirando o efeito da data, sobram 1,7x a 1,9x para os 25%: reação
# de 1,8 a 2,3. "fraca" cobre o caso de a data explicar mais do que isso.
REACOES = {"fraca": (1.0, 0.25), "media": (1.8, 0.5), "forte": (2.5, 0.25)}
SEMANAS = 104  # o que não sair em 2 anos conta como perdido: a base não traz a validade
DIAS_DE_LANCAMENTO = 90  # antes disso ainda é cedo para julgar um produto novo
SAIDA_MINIMA = 0.5  # se nem o desconto máximo tira metade do excesso, preço não é a solução

LIQUIDAR = "liquidar com desconto"
OUTRA_SAIDA = "buscar outra saída (kit, brinde, devolução ou doação)"
MANTER = "manter o preço e não comprar"
ESPERAR = "esperar: lançamento recente"
INVESTIGAR = "investigar reclamações antes de vender"


def simular(t: pd.DataFrame, desconto: float, reacao: float, p: Parametros) -> tuple[pd.Series, pd.Series]:
    """Dinheiro recebido (já sem o custo de guardar) e parte do excesso vendida em 2 anos.

    O desconto vale só até o excesso acabar. Depois o produto volta ao preço cheio.
    """
    saldo = t["estoque"].to_numpy(float).copy()
    manter = saldo - t["excesso"].to_numpy(float)
    por_semana, preco, custo = (t[c].to_numpy(float) for c in ("por_dia", "preco_venda", "custo_unitario"))
    por_semana = por_semana * 7
    caixa = np.zeros(len(t))
    vendido_total = np.zeros(len(t))
    for semana in range(SEMANAS):
        em_oferta = saldo > manter + 1e-9
        preco_hoje = np.where(em_oferta, preco * (1 - desconto), preco)
        ritmo = np.where(em_oferta, por_semana * (1 - desconto) ** -reacao, por_semana)
        vendido = np.minimum(saldo, ritmo)
        saldo -= vendido
        vendido_total += vendido
        valor_hoje = (1 + p.custo_capital_ano) ** (-semana / 52)
        caixa += valor_hoje * (vendido * preco_hoje - saldo * custo * p.custo_armazenagem_mes * 12 / 52)
    saiu = np.minimum(vendido_total / np.maximum(t["excesso"].to_numpy(float), 1), 1)
    return pd.Series(caixa, t.index), pd.Series(saiu, t.index)


def cenarios(t: pd.DataFrame, p: Parametros) -> tuple[dict[float, pd.DataFrame], dict[float, pd.DataFrame]]:
    """Por desconto: ganho sobre manter o preço cheio e parte do excesso vendida, em cada reação."""
    cheio, _ = simular(t, 0.0, 0.0, p)
    ganhos, saidas = {}, {}
    for d in DESCONTOS:
        por_reacao = {nome: simular(t, d, reacao, p) for nome, (reacao, _) in REACOES.items()}
        g = pd.DataFrame({nome: caixa - cheio for nome, (caixa, _) in por_reacao.items()})
        g["esperado"] = sum(g[nome] * peso for nome, (_, peso) in REACOES.items())
        ganhos[d], saidas[d] = g, pd.DataFrame({nome: s for nome, (_, s) in por_reacao.items()})
    return ganhos, saidas


def recomendar(
    base: BaseEstoque,
    parados: pd.DataFrame,
    compras: pd.DataFrame,
    hoje: pd.Timestamp | str,
    p: Parametros = Parametros(),
    em_alerta: Collection[str] = (),
) -> pd.DataFrame:
    """Uma linha por produto parado. ``ganho_*`` compara com manter o preço cheio."""
    hoje = pd.Timestamp(hoje)
    t = parados.join(base.skus[["preco_venda", "custo_unitario"]])
    ganhos, saidas = cenarios(t, p)
    for d, g in ganhos.items():
        # Abaixo do custo não é opção automática: seria outra decisão.
        g[t["preco_venda"] * (1 - d) <= t["custo_unitario"]] = -np.inf

    esperado = pd.DataFrame({d: g["esperado"] for d, g in ganhos.items()})
    melhor = esperado.idxmax(axis=1)
    r = t[["status", "estoque", "por_dia", "excesso", "valor_parado", "custo_por_mes"]].copy()
    r["dias_no_site"] = base.estoque[base.estoque.index < hoje].notna().sum().reindex(r.index)
    vale = esperado.max(axis=1) > 0
    resolve = saidas[max(DESCONTOS)]["media"] >= SAIDA_MINIMA
    alerta = pd.Series(r.index.isin(list(em_alerta)), r.index)
    r["acao"] = np.select(
        [alerta, r["dias_no_site"] < DIAS_DE_LANCAMENTO, ~resolve, vale],
        [INVESTIGAR, ESPERAR, OUTRA_SAIDA, LIQUIDAR],
        MANTER,
    )
    liquidar = r["acao"] == LIQUIDAR
    r["desconto"] = melhor.where(liquidar)
    for nome in (*REACOES, "esperado"):
        r[f"ganho_{nome}"] = [ganhos[melhor[s]].at[s, nome] if liquidar[s] else np.nan for s in r.index]
    r["excesso_vendido_media"] = [saidas[melhor[s]].at[s, "media"] if liquidar[s] else np.nan for s in r.index]
    # O único desconto já visto. Acima dele, a estimativa sai do que os dados mostram.
    r["ganho_com_25"] = ganhos[DESCONTO_JA_VISTO]["esperado"].where(liquidar)
    abertos = a_caminho(compras, prazos(compras, hoje), hoje, p)
    r["a_caminho"] = abertos.groupby("sku")["unidades"].sum().reindex(r.index).fillna(0)
    r["precisa_de_aprovacao"] = r["acao"].isin([LIQUIDAR, OUTRA_SAIDA]) | (r["a_caminho"] > 0)
    return r


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    base, compras = carregar(sys.argv[1]), carregar_compras(sys.argv[1])
    hoje = base.ultimo_dia + pd.Timedelta(days=1)
    p = carregar_parametros(sys.argv[1])
    r = recomendar(base, montar_plano(base, compras, hoje, "2026-12-29", p).parados, compras, hoje, p)
    colunas = ["valor_parado", "custo_por_mes", "ganho_fraca", "ganho_media", "ganho_forte", "ganho_esperado", "ganho_com_25"]
    print(r.groupby("acao")[colunas].sum().assign(produtos=r["acao"].value_counts()).to_string(float_format="{:,.0f}".format))
    print(r["desconto"].value_counts().to_string())
    if len(sys.argv) == 3:
        r.round(2).to_csv(sys.argv[2])
