"""Os totais que respondem às cinco perguntas do desafio. A página está em docs/perguntas-do-case.md.

São estimativas. Nada aqui mostra produto, só somas.

Uso: python -m avaliacao.perguntas <pasta com os CSVs de estoque>
"""

import sys
from dataclasses import replace

import pandas as pd

from avaliacao.replay import montar_cenario
from motor.dados import BaseEstoque, carregar, carregar_compras
from motor.parametros import Parametros, carregar_parametros
from motor.plano import Plano, montar_plano

FIM = "2026-12-29"
ORCAMENTOS = (1_000_000, 1_970_000, 2_500_000, 3_000_000, 4_000_000)


def ritmo_anterior(base: BaseEstoque) -> pd.DataFrame:
    """Procura pelo ritmo dos 28 dias anteriores com estoque, vezes o movimento geral do dia."""
    observada = base.demanda_observada
    movimento = observada.mean(axis=1)
    return observada.div(movimento, axis=0).rolling(28, min_periods=5).mean().ffill().mul(movimento, axis=0)


def margem_perdida(base: BaseEstoque, procura: pd.DataFrame, preco: pd.DataFrame, inicio: pd.Timestamp) -> pd.Series:
    """Por dia: o que faltou vender nos dias que terminaram sem estoque, vezes preço cobrado menos custo."""
    falta = (procura - base.vendas.fillna(0)).clip(lower=0).where(base.estoque <= 0, 0)
    return (falta * (preco - base.skus["custo_unitario"])).loc[inicio:].sum(axis=1)


def curva(base: BaseEstoque, compras: pd.DataFrame, inicio: pd.Timestamp, p: Parametros, orcamentos=ORCAMENTOS) -> pd.DataFrame:
    """O que cada orçamento compra: procura atendida e ganho estimado, já sem o custo de guardar a sobra."""
    linhas = {}
    for orcamento in orcamentos:
        itens = montar_plano(base, compras, inicio, FIM, replace(p, orcamento=orcamento)).itens
        atendida = 1 - itens["falta_com_plano"].sum() / itens["demanda_esperada"].sum()
        linhas[orcamento] = {"gasto": itens["valor"].sum(), "procura_atendida": atendida, "ganho": itens["ganho_esperado"].sum()}
    return pd.DataFrame(linhas).T


def capital_parado(plano: Plano) -> dict[str, float]:
    """Estoque além de 180 dias de venda, ao custo, separando o que existe há menos de 180 dias."""
    t = plano.parados
    return {
        "total": t["valor_parado"].sum(),
        "lançados há menos de 180 dias": t.loc[t["lancamento_recente"], "valor_parado"].sum(),
        "os outros": t.loc[~t["lancamento_recente"], "valor_parado"].sum(),
        "custo por mês": t["custo_por_mes"].sum(),
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    pasta = sys.argv[1]
    base, compras, p = carregar(pasta), carregar_compras(pasta), carregar_parametros(pasta)
    amanha = base.ultimo_dia + pd.Timedelta(days=1)
    plano = montar_plano(base, compras, amanha, FIM, p)

    print("1. Capital parado")
    custo = (base.estoque.iloc[-1].fillna(0) * base.skus["custo_unitario"]).sum()
    print(f"   Estoque inteiro, ao custo: R$ {custo:,.0f}")
    for nome, valor in capital_parado(plano).items():
        print(f"   {nome}: R$ {valor:,.0f}")

    print("2. Margem perdida por falta de produto em 12 meses, só produtos ativos")
    c = montar_cenario(pasta, amanha)
    ano = base.ultimo_dia - pd.Timedelta(days=364)
    for nome, procura in (("ritmo dos dias vizinhos", c.procura), ("ritmo dos 28 dias anteriores", ritmo_anterior(c.base))):
        perda = margem_perdida(c.base, procura, c.preco, ano)
        print(f"   {nome}: R$ {perda.sum():,.0f}, {perda['2025-11-20':'2025-12-22'].sum() / perda.sum():.0%} na Black Friday e no Natal")

    print("3. O que comprar")
    itens = plano.itens[plano.itens["lotes"] > 0]
    print(f"   {len(itens)} compras, R$ {plano.gasto:,.0f}")
    # Black Friday começa em 20/11.
    faixas = pd.cut(itens["pedir_ate"], [pd.Timestamp("2000-01-01"), amanha, *pd.to_datetime(["2026-10-15", "2026-10-31", "2026-11-15", FIM])])
    for faixa, grupo in itens.groupby(faixas, observed=True):
        print(f"   pedir até {faixa.right:%d/%m}: {len(grupo)} compras, R$ {grupo['valor'].sum():,.0f}")

    print("5. Caixa e nível de serviço")
    print(curva(base, compras, amanha, p).to_string(formatters={"gasto": "{:,.0f}".format, "ganho": "{:,.0f}".format, "procura_atendida": "{:.1%}".format}))
    print("A pergunta 4 está em python -m motor.liquidacao, e a meta de 98% em python -m avaliacao.servico.")
