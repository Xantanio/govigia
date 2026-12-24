"""Prepara a demonstração: um dia da loja, com as decisões do agente já gravadas ou simuladas por regra.

Nenhuma IA é chamada aqui. Se ``python -m loja.gravar`` já gravou as decisões da IA real, são elas que
aparecem. Sem elas, as respostas são simuladas por regra, e a tela avisa.
"""

import shutil
from pathlib import Path

import pandas as pd

from agente.registro import Registro
from agente.rotina import trabalhar
from avaliacao.agente import ModeloSimulado
from leitor.alerta import alertas
from web.decisoes import casos

AVISO = "Demonstração sem IA: as respostas do agente são simuladas por regra."
AVISO_LOJA = "A Casa Aurora não existe: produtos, vendas e clientes são inventados."
AVISO_GRAVADAS = "As decisões do agente vieram de uma IA real e foram gravadas."
DIAS_DE_BUSCA = 90


def alerta_encerrado(base, queixas, hoje) -> tuple[str, pd.Timestamp] | None:
    """Um produto que já esteve em alerta e hoje não está, com o primeiro dia do alerta."""
    ainda = set(alertas(queixas, base.vendas, hoje)["sku"])
    for dia in pd.date_range(end=hoje, periods=DIAS_DE_BUSCA + 1)[:-1]:
        for sku in alertas(queixas, base.vendas, dia)["sku"]:
            if sku not in ainda:
                return sku, dia
    return None


def preparar(base, compras, queixas, hoje, fim, arquivo: Path, gravadas: Path | None = None, outra_data: bool = True, **opcoes) -> tuple[list[dict], dict[str, str]]:
    """Roda o dia, se ele ainda não foi rodado. Devolve o caso suspenso de outra data e os títulos dos exemplos.

    ``gravadas``: decisões da IA real, usadas no lugar da simulação. ``outra_data``: se busca no passado um exemplo de compra suspensa.
    """
    tudo = dict(maximo_de_casos=len(base.skus), **opcoes)
    if gravadas and not arquivo.exists():
        shutil.copyfile(gravadas, arquivo)
    elif not arquivo.exists():
        trabalhar(base, compras, hoje, fim, [ModeloSimulado()], Registro(arquivo), queixas, **tudo)
    de_hoje = casos(Registro(arquivo).itens())
    exemplos = {}
    if adiado := next((c for c in de_hoje if c["tom"] == "adiada"), None):
        exemplos[adiado["chave"]] = "Adiar por excesso"
    if not outra_data:
        suspenso = next((c for c in de_hoje if c["tom"] == "suspensa"), None)
        return [], exemplos | ({suspenso["chave"]: "Suspender por reclamações"} if suspenso else {})
    if not (encerrado := alerta_encerrado(base, queixas, hoje)):
        return [], exemplos
    sku, dia = encerrado
    if voltou := next((c for c in de_hoje if c["sku"] == sku and c["tom"] == "comprar"), None):
        exemplos[voltou["chave"]] = "Voltar a comprar, porque o alerta acabou"
    antes = trabalhar(
        base, compras, dia, dia + pd.Timedelta(days=90), [ModeloSimulado()], Registro(), queixas, **tudo
    ).decisoes
    historico = casos([d for d in antes if d["sku"] == sku])
    exemplos |= {c["chave"]: "Suspender por reclamações" for c in historico if c["tom"] == "suspensa"}
    return historico, exemplos
