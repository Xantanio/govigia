"""Junta conversas, mensagens e pedidos em uma linha por conversa."""

from pathlib import Path

import pandas as pd

from leitor.mascara import SEPARADOR, mascarar
from motor.dados import DadosInvalidos

COLUNAS = {
    "conversas": {"conversation_id", "order_id", "data_abertura"},
    "mensagens": {"conversation_id", "autor", "texto"},
    "pedidos": {"order_id", "sku"},
}


def montar_conversas(conversas: pd.DataFrame, mensagens: pd.DataFrame, pedidos: pd.DataFrame) -> pd.DataFrame:
    """Índice: conversation_id. Colunas: order_id, sku, dia e texto já mascarado.

    Ficam só as conversas em que o cliente escreveu algo.
    """
    if pedidos["order_id"].duplicated().any():
        raise DadosInvalidos("Há pedidos repetidos")
    do_cliente = mensagens[mensagens["autor"] == "cliente"]
    texto = do_cliente.groupby("conversation_id", sort=False)["texto"].apply(lambda t: SEPARADOR.join(t.dropna().astype(str)))
    tabela = conversas.merge(pedidos[["order_id", "sku"]], on="order_id", how="left").set_index("conversation_id")
    tabela = tabela.join(texto.map(mascarar).str.replace(SEPARADOR, " ").rename("texto"), how="inner")
    tabela["dia"] = pd.to_datetime(tabela["data_abertura"]).dt.normalize()
    return tabela.loc[tabela["texto"].str.strip() != "", ["order_id", "sku", "dia", "texto"]]


def carregar_conversas(pasta: str | Path) -> pd.DataFrame:
    tabelas = {}
    for nome, colunas in COLUNAS.items():
        caminho = Path(pasta) / f"{nome}.csv"
        if not caminho.exists():
            raise DadosInvalidos(f"Arquivo não encontrado: {caminho.name}")
        tabelas[nome] = pd.read_csv(caminho)
        faltam = colunas - set(tabelas[nome].columns)
        if faltam:
            raise DadosInvalidos(f"{caminho.name} sem as colunas: {', '.join(sorted(faltam))}")
    return montar_conversas(**tabelas)
