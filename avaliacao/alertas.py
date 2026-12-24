"""Testa a regra de alerta fora do período em que foi ajustada e em surtos inventados.

Versão sem IA: as queixas são marcadas por palavras tiradas das frases que se
repetem nesta base. Serve para testar a REGRA, não para substituir o leitor: em
frases novas a busca por palavra falha (veja o README).

Uso: python -m avaliacao.alertas <pasta case_atendimento> <pasta case_estoque>
"""

import sys
from collections.abc import Iterable

import numpy as np
import pandas as pd

from leitor.alerta import RegraDeAlerta, alertas
from leitor.conversas import carregar_conversas
from motor.dados import carregar

PALAVRAS = {
    "embalagem": r"vazou|vazando|tampa quebrada|frasco .*trincado|lacre violado",
    "reacao": r"coceira forte|ficou vermelha|manchas vermelhas|reação alérgica|rosto inchado|apareceram bolinhas|queimou meu|queimação",
}
DIVISAO = pd.Timestamp("2026-08-16")  # metade dos 90 dias de conversas
SEMENTE = 7


def marcar(conversas: pd.DataFrame) -> pd.DataFrame:
    texto = conversas["texto"].str.lower()
    return conversas.assign(**{q: texto.str.contains(p) for q, p in PALAVRAS.items()})


def produto_com_defeito(queixas: pd.DataFrame) -> str:
    """O produto com mais pedidos com falha de embalagem. Sai do fundo quando se inventa um surto."""
    return queixas[queixas["embalagem"]].drop_duplicates("order_id")["sku"].value_counts().index[0]


def dias_em_alerta(queixas, vendas, dias: Iterable[pd.Timestamp], regra=RegraDeAlerta()) -> pd.Series:
    """Quantos dias cada (produto, tipo) ficou em alerta."""
    vistos = [alertas(queixas, vendas, d, regra)[["sku", "tipo"]] for d in dias]
    return pd.concat(vistos).value_counts()


def surtos_inventados(queixas, vendas, dias, produtos, queixas_por_dia: float, regra=RegraDeAlerta()) -> pd.DataFrame:
    """Coloca um defeito em um produto por vez, sobre as queixas reais, e mede a demora do alerta.

    ``queixas_por_dia`` é na amostra: a base traz 1 em cada 3 clientes.
    """
    sorteio = np.random.default_rng(SEMENTE)
    linhas = []
    for sku in produtos:
        quantas = sorteio.poisson(queixas_por_dia, len(dias))
        novas = pd.DataFrame({"dia": np.repeat(dias, quantas)})
        novas["sku"], novas["embalagem"], novas["reacao"] = sku, True, False
        novas["order_id"] = [f"X{i}" for i in range(len(novas))]
        juntas = pd.concat([queixas[["order_id", "sku", "dia", "embalagem", "reacao"]], novas])
        demora = None
        for n, dia in enumerate(dias[1:], 1):
            a = alertas(juntas, vendas, dia, regra)
            if ((a["sku"] == sku) & (a["tipo"] == "embalagem")).any():
                demora = n
                break
        linhas.append({"sku": sku, "demora": demora})
    return pd.DataFrame(linhas)


def queixas_ao_acaso(vendas, dias, por_unidade: float, rodadas: int, regra=RegraDeAlerta()) -> float:
    """Sem defeito nenhum: queixas proporcionais à venda. Devolve alarmes falsos por rodada."""
    sorteio = np.random.default_rng(SEMENTE)
    janela = vendas.loc[dias[0] - pd.Timedelta(days=regra.janela_dias) : dias[-1]].fillna(0)
    alarmes = 0
    for _ in range(rodadas):
        contagem = sorteio.poisson(janela.to_numpy() * por_unidade)
        d, s = np.nonzero(contagem)
        vezes = contagem[d, s]
        q = pd.DataFrame({"dia": janela.index[np.repeat(d, vezes)], "sku": janela.columns[np.repeat(s, vezes)]})
        q["order_id"], q["embalagem"], q["reacao"] = range(len(q)), True, False
        alarmes += len({a for dia in dias for a in alertas(q, vendas, dia, regra)["sku"]})
    return alarmes / rodadas


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    conversas, base = carregar_conversas(sys.argv[1]), carregar(sys.argv[2])
    queixas = marcar(conversas[conversas["sku"].isin(base.skus.index)])
    print(f"Queixas marcadas: {queixas['embalagem'].sum()} de embalagem, {queixas['reacao'].sum()} de reação")
    fim = base.ultimo_dia + pd.Timedelta(days=1)
    ajuste, teste = pd.date_range("2026-07-10", DIVISAO, inclusive="left"), pd.date_range(DIVISAO, fim)
    for janela in (7, 14, 21):
        for acaso in (0.01, 0.001, 0.0001):
            regra = RegraDeAlerta(janela_dias=janela, acaso_maximo=acaso)
            for nome, dias in (("ajuste", ajuste), ("teste", teste)):
                d = dias_em_alerta(queixas, base.vendas, dias, regra)
                print(f"{janela} dias, acaso {acaso}: {nome} ({len(dias)} dias)", {f"{s} {t}": int(n) for (s, t), n in d.items()})
    com_defeito = produto_com_defeito(queixas)
    fundo = queixas[(queixas["sku"] != com_defeito)]
    venda = base.vendas.loc[DIVISAO:].sum().sort_values(ascending=False)
    venda = venda[venda > 0].drop(com_defeito, errors="ignore")
    grupos = {"mais vendidos": venda.index[:15], "intermediários": venda.index[len(venda) // 2 - 7 : len(venda) // 2 + 8]}
    for ritmo in (0.1, 0.25, 0.5):
        for nome, skus in grupos.items():
            r = surtos_inventados(fundo, base.vendas, teste[:28], skus, ritmo)
            print(f"Surto de {ritmo}/dia, {nome}: {r.demora.notna().sum()} de {len(r)} em 4 semanas, mediana {r.demora.median()} dias")
    ritmo = fundo["embalagem"].sum() / base.vendas.loc["2026-07-02":].drop(columns=com_defeito).sum().sum()
    print(f"Sem defeito nenhum: {queixas_ao_acaso(base.vendas, teste, ritmo, 20):.2f} alarmes falsos em {len(teste)} dias")
    topo = fundo[fundo["embalagem"]].drop_duplicates("order_id")["sku"].value_counts().head(8)
    alertados = set(dias_em_alerta(queixas, base.vendas, ajuste.union(teste)).index.get_level_values(0))
    print(f"Mais queixas de embalagem fora o {com_defeito}:", {s: (int(n), "alerta" if s in alertados else "segue comprando") for s, n in topo.items()})
    hoje = alertas(queixas, base.vendas, fim)
    print(f"Em alerta em {fim:%d/%m/%Y}:\n{hoje.to_string(index=False)}")
