"""Prazos de entrega, medidos nos pedidos já recebidos."""

import pandas as pd

from motor.parametros import Parametros


def prazos(compras: pd.DataFrame, hoje: pd.Timestamp) -> pd.DataFrame:
    """Dias até a entrega: o comum (metade dos pedidos) e o seguro (9 em cada 10)."""
    recebidos = compras[compras["data_recebimento"] < hoje]
    dias = (recebidos["data_recebimento"] - recebidos["data_pedido"]).dt.days
    por_fornecedor = dias.groupby(recebidos["fornecedor"])
    return pd.DataFrame(
        {"prazo_comum": por_fornecedor.median(), "prazo_seguro": por_fornecedor.quantile(0.9)}
    ).apply(lambda coluna: coluna.round().astype(int))


def a_caminho(compras: pd.DataFrame, prazo: pd.DataFrame, hoje: pd.Timestamp, p: Parametros) -> pd.DataFrame:
    """Pedidos feitos e não recebidos, com a chegada estimada."""
    feitos = compras["data_pedido"] < hoje
    abertos = compras[feitos & ~(compras["data_recebimento"] < hoje)].copy()
    comum = abertos["data_pedido"] + pd.to_timedelta(abertos["fornecedor"].map(prazo["prazo_comum"]), unit="D")
    seguro = abertos["data_pedido"] + pd.to_timedelta(abertos["fornecedor"].map(prazo["prazo_seguro"]), unit="D")
    vencido = hoje + pd.Timedelta(days=p.dias_para_pedido_atrasado)
    abertos["chegada"] = comum.where(comum >= hoje, seguro.where(seguro >= hoje, vencido))
    return abertos[["sku", "fornecedor", "data_pedido", "unidades", "chegada"]]


def atraso(compras: pd.DataFrame, prazo: pd.DataFrame, hoje: pd.Timestamp) -> pd.DataFrame:
    """Pedidos abertos e quantos dias passaram do prazo seguro. Negativo: ainda está no prazo."""
    abertos = compras[(compras["data_pedido"] < hoje) & ~(compras["data_recebimento"] < hoje)].copy()
    abertos["dias_de_atraso"] = (hoje - abertos["data_pedido"]).dt.days - abertos["fornecedor"].map(prazo["prazo_seguro"])
    return abertos[["sku", "data_pedido", "dias_de_atraso"]]
