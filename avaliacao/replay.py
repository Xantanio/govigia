"""Replay: decide semana a semana no passado, sem ver o futuro, e compara com o time.

Mede o plano de compras, que é regra. As decisões do agente não entram aqui.

As três formas de comprar partem do mesmo estoque e dos mesmos pedidos em aberto,
e recebem o mesmo dinheiro que o time gastou, na mesma semana em que gastou.
Quem dá a nota é a venda real. Nos dias em que faltou produto, a procura é estimada
pelos dias vizinhos com estoque. Só entram produtos hoje ativos, porque a base não
diz quando cada um dos outros foi descontinuado.

Uso: python -m avaliacao.replay <pasta com os CSVs de estoque> [fração do dinheiro, ex.: 0.5]
     python -m avaliacao.replay <pasta com os CSVs de estoque> --unica
"""

import sys
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from avaliacao.plano import comprar_em_ordem
from motor.calendario import BLACK_FRIDAY_2025, MAIO_2025, MAIO_2026, NATAL_2025
from motor.dados import BaseEstoque, carregar, carregar_compras, em_unidades
from motor.demanda import demanda_diaria
from motor.parametros import Parametros, carregar_parametros
from motor.plano import montar_plano

HORIZONTE = 90
INTERVALO = 7
# O único pico conhecido antes da Black Friday de 2025 era o de maio daquele ano.
REFERENCIAS = {BLACK_FRIDAY_2025: MAIO_2025, NATAL_2025: MAIO_2025, MAIO_2026: MAIO_2025}
# A correção de 4% foi medida em 2026, então usá-la aqui seria ver o futuro.
SEM_CORRECAO = Parametros(correcao_previsao=1.0)
# Uma compra para 90 dias. Os valores são nossos, escolhidos para faltar dinheiro.
# O resultado muda com o valor, por isso cada um é testado também pela metade e com mais.
COMPRAS_UNICAS = (
    ("2025-09-30", "2025-12-29", 540_000),
    ("2026-01-10", "2026-04-09", 170_000),
    ("2026-04-01", "2026-06-29", 500_000),
    ("2026-07-01", "2026-09-28", 500_000),
)
MULTIPLOS = (0.5, 1.0, 1.5, 2.0)


@dataclass(frozen=True)
class Cenario:
    base: BaseEstoque  # só produtos ativos
    compras: pd.DataFrame
    procura: pd.DataFrame  # dias x sku, com os dias de ruptura estimados
    preco: pd.DataFrame  # dias x sku, preço médio de fato cobrado
    inicio: pd.Timestamp


def procura_real(base: BaseEstoque) -> pd.DataFrame:
    """Vendas reais; em dia de ruptura, o ritmo dos 14 dias vizinhos vezes o movimento geral do dia."""
    observada = base.demanda_observada
    movimento = observada.mean(axis=1)
    ritmo = observada.div(movimento, axis=0).rolling(29, center=True, min_periods=3).mean()
    estimada = ritmo.mul(movimento, axis=0)
    completa = observada.where(observada.notna(), np.fmax(estimada, base.vendas))
    return completa.where(base.estoque.notna()).fillna(0)


def montar_cenario(pasta, inicio, fim=None) -> Cenario:
    base, compras = carregar(pasta), carregar_compras(pasta)
    if fim is not None:
        base = BaseEstoque(base.skus, base.vendas[:fim], base.estoque[:fim], base.correcoes)
        compras = compras[compras["data_pedido"] <= fim]
    ativos = base.skus.index[base.skus["status"] == "ativo"]
    base = BaseEstoque(base.skus.loc[ativos], base.vendas[ativos], base.estoque[ativos], base.correcoes)
    vendas = pd.read_csv(f"{pasta}/vendas_diarias.csv", parse_dates=["data"]).drop_duplicates()
    vendas["preco"] = vendas["receita"] / vendas["unidades_vendidas"].where(vendas["unidades_vendidas"] > 0)
    preco = vendas.pivot(index="data", columns="sku", values="preco").reindex(index=base.vendas.index, columns=ativos)
    desconto = preco.div(base.skus["preco_venda"]).median(axis=1).fillna(1)
    cheio = pd.DataFrame(np.outer(desconto, base.skus["preco_venda"]), preco.index, ativos)
    return Cenario(base, compras[compras["sku"].isin(ativos)], procura_real(base), preco.fillna(cheio), pd.Timestamp(inicio))


def _entrega(c: Cenario, sku_n: int, fornecedor: str, dia: pd.Timestamp) -> pd.Timestamp:
    """O prazo que o fornecedor cumpriu de verdade em um dos 5 pedidos mais próximos daquela data."""
    dele = c.compras[(c.compras["fornecedor"] == fornecedor) & c.compras["data_recebimento"].notna()]
    perto = dele.iloc[(dele["data_pedido"] - dia).abs().argsort(kind="stable").iloc[:5]]
    escolhido = perto.iloc[sku_n % len(perto)]
    return dia + (escolhido["data_recebimento"] - escolhido["data_pedido"])


def _plano(base, compras, hoje, dinheiro, so_o_urgente):
    fim = hoje + pd.Timedelta(days=HORIZONTE - 1)
    p = replace(SEM_CORRECAO, orcamento=dinheiro)
    itens = montar_plano(base, compras, hoje, fim, p, REFERENCIAS).itens
    if so_o_urgente:
        return itens["lotes"].where(itens["pedir_ate"] < hoje + pd.Timedelta(days=INTERVALO), 0)
    return itens["lotes"]


def _media(base, compras, hoje, dinheiro, _):
    """Hoje, na descrição do desafio: média de vendas. Completa 90 dias, dos mais vendidos para os menos."""
    por_dia = demanda_diaria(base, hoje)["por_dia"].fillna(0)
    abertos = compras[(compras["data_pedido"] < hoje) & ~(compras["data_recebimento"] < hoje)]
    disponivel = base.estoque.iloc[-1].fillna(0) + abertos.groupby("sku")["unidades"].sum().reindex(por_dia.index).fillna(0)
    lote = base.skus["moq"] * em_unidades(base.skus["unidade_compra"])
    itens = pd.DataFrame({"custo_lote": lote * base.skus["custo_unitario"], "unidades_por_lote": lote, "por_dia": por_dia})
    return pd.Series(comprar_em_ordem(itens, por_dia * HORIZONTE - disponivel, dinheiro), por_dia.index)


FORMAS = {
    "time (compras reais)": None,
    "média de vendas": (_media, False),
    "GoVigIA, plano inteiro": (_plano, False),
    "GoVigIA, só o que vence na semana": (_plano, True),
}


def rodar(c: Cenario, forma, fracao: float = 1.0, a_vista: float | None = None) -> dict:
    """``a_vista``: em vez de liberar dinheiro toda semana, uma única compra no primeiro dia com esse valor."""
    skus, dias = c.base.skus.index, c.base.vendas.index
    cad = c.base.skus
    lote = cad["moq"] * em_unidades(cad["unidade_compra"])
    antes = c.compras[c.compras["data_pedido"] < c.inicio]
    do_time = c.compras[c.compras["data_pedido"] >= c.inicio]
    valor_time = (do_time["unidades"] * do_time["sku"].map(cad["custo_unitario"])).groupby(do_time["data_pedido"]).sum()
    pedidos = pd.concat([antes, do_time]) if forma is None else antes.copy()

    estreia = c.base.estoque.apply(pd.Series.first_valid_index)
    vendas, estoque = c.base.vendas.copy(), c.base.estoque.copy()
    chegadas = pd.DataFrame(0.0, dias, skus)

    def receber(tabela):
        ok = tabela[tabela["data_recebimento"].between(c.inicio, dias[-1])]
        for sku, dia, un in zip(ok["sku"], ok["data_recebimento"], ok["unidades"]):
            chegadas.at[dia, sku] += un

    receber(pedidos)
    saldo = c.base.estoque.loc[c.inicio - pd.Timedelta(days=1)].copy()
    gasto = 0.0 if forma is not None else float(valor_time.sum())
    periodo = dias[dias >= c.inicio]
    for n, dia in enumerate(periodo):
        if forma is not None and n % INTERVALO == 0 and (a_vista is None or n == 0):
            liberado = a_vista if a_vista is not None else fracao * valor_time[valor_time.index < dia + pd.Timedelta(days=INTERVALO)].sum()
            ate_ontem = BaseEstoque(cad, vendas[vendas.index < dia], estoque[estoque.index < dia], {})
            decidir, urgente = forma
            lotes = decidir(ate_ontem, pedidos, dia, max(liberado - gasto, 0), urgente)
            novos = lotes[lotes > 0]
            if len(novos):
                un = novos * lote[novos.index]
                gasto += float((un * cad["custo_unitario"][novos.index]).sum())
                tabela = pd.DataFrame({"sku": novos.index, "fornecedor": cad["fornecedor"][novos.index].to_numpy(),
                                       "data_pedido": dia, "unidades": un.to_numpy()})
                tabela["data_recebimento"] = [_entrega(c, skus.get_loc(s), f, dia) for s, f in zip(tabela["sku"], tabela["fornecedor"])]
                pedidos = pd.concat([pedidos, tabela])
                receber(tabela)
        nasce = estreia == dia
        # O estoque de estreia é o do fim do dia: a venda daquele dia já saiu dele.
        saldo[nasce] = c.base.estoque.loc[dia, nasce] + c.procura.loc[dia, nasce]
        saldo = saldo + chegadas.loc[dia].where(~nasce, 0)
        vendido = np.minimum(saldo, c.procura.loc[dia])
        saldo = saldo - vendido
        vendas.loc[dia], estoque.loc[dia] = vendido, saldo

    procura, vendido = c.procura.loc[periodo], vendas.loc[periodo].fillna(0)
    estoque_dia = estoque.loc[periodo].fillna(0).mul(cad["custo_unitario"], axis=1).sum(axis=1)
    margem = float((vendido * c.preco.loc[periodo].sub(cad["custo_unitario"], axis=1)).sum().sum())
    guardar = float(estoque_dia.sum() / 30 * SEM_CORRECAO.custo_parado_mes)
    por_sku = (vendido.sum() / procura.sum())[procura.sum() > 0]
    caminho = pedidos[(pedidos["data_pedido"] >= dias[0]) & ~(pedidos["data_recebimento"] <= dias[-1])]
    return {
        "gasto": gasto,
        "margem": margem,
        "custo_de_guardar": guardar,
        "resultado": margem - guardar,
        "nivel_de_servico": float(vendido.sum().sum() / procura.sum().sum()),
        "skus_acima_de_98": float((por_sku >= 0.98).mean()),
        "estoque_medio": float(estoque_dia.mean()),
        "estoque_final": float(estoque_dia.iloc[-1] + (caminho["unidades"] * caminho["sku"].map(cad["custo_unitario"])).sum()),
    }


def comparar_formas(c: Cenario, fracao: float = 1.0, a_vista: float | None = None) -> pd.DataFrame:
    return pd.DataFrame({nome: rodar(c, forma, fracao, a_vista) for nome, forma in FORMAS.items()}).T


def comparar_compra_unica(c: Cenario, valor: float) -> dict:
    """Margem ganha sobre não comprar nada: plano contra média de vendas, com o mesmo dinheiro disponível."""
    media, plano = FORMAS["média de vendas"], FORMAS["GoVigIA, plano inteiro"]
    nada = rodar(c, media, a_vista=0)["margem"]
    r_media, r_plano = rodar(c, media, a_vista=valor), rodar(c, plano, a_vista=valor)
    ganho_media, ganho_plano = r_media["margem"] - nada, r_plano["margem"] - nada
    return {
        "dinheiro": valor, "gasto_media": r_media["gasto"], "gasto_plano": r_plano["gasto"],
        "ganho_media": ganho_media, "ganho_plano": ganho_plano,
        "diferenca_%": 100 * (ganho_plano / ganho_media - 1) if ganho_media > 0 else float("nan"),
    }


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    SEM_CORRECAO = replace(carregar_parametros(sys.argv[1]), correcao_previsao=1.0)
    if sys.argv[2:] == ["--unica"]:
        for inicio, fim, valor in COMPRAS_UNICAS:
            cenario = montar_cenario(sys.argv[1], inicio, fim)
            tabela = pd.DataFrame([comparar_compra_unica(cenario, valor * m) for m in MULTIPLOS])
            print(f"\n{inicio} a {fim}\n{tabela.to_string(index=False, float_format='{:,.1f}'.format)}")
        sys.exit()
    cenario = montar_cenario(sys.argv[1], "2025-09-01")
    tabela = comparar_formas(cenario, float(sys.argv[2]) if len(sys.argv) == 3 else 1.0)
    print(tabela.to_string(float_format=lambda v: f"{v:,.3f}" if abs(v) <= 1 else f"{v:,.0f}"))
