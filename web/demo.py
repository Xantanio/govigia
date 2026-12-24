"""Prepara a demonstração: um dia do histórico, com respostas simuladas por regra.

Nenhuma IA é chamada. As queixas são contadas por busca de palavras. A tela mostra
dados do desafio: não publique.
"""

from pathlib import Path

import pandas as pd

from agente.registro import Registro
from agente.rotina import trabalhar
from avaliacao.agente import ModeloSimulado
from web.decisoes import casos

AVISO = (
    "Demonstração sem IA: as respostas do agente são simuladas por regra, e as queixas foram contadas por busca de palavras."
)
VOLTAR, ADIAR, SUSPENDER = "BBS-1193", "BBS-1317", "BBS-1193"  # o mesmo produto, suspenso em julho e liberado em setembro
DIA_DO_ALERTA = pd.Timestamp("2026-07-20")  # em 30/09 o alerta deste produto já tinha acabado


def preparar(base, compras, queixas, hoje, fim, arquivo: Path, suspender=SUSPENDER, dia_do_alerta=DIA_DO_ALERTA, **opcoes) -> list[dict]:
    """Roda o dia, se ele ainda não foi rodado, e devolve o caso suspenso de outra data."""
    tudo = dict(maximo_de_casos=len(base.skus), **opcoes)
    if not arquivo.exists():
        trabalhar(base, compras, hoje, fim, [ModeloSimulado()], Registro(arquivo), queixas, **tudo)
    ate = dia_do_alerta + pd.Timedelta(days=90)
    antes = trabalhar(base, compras, dia_do_alerta, ate, [ModeloSimulado()], Registro(), queixas, **tudo).decisoes
    return casos([d for d in antes if d["sku"] == suspender])


def exemplos(hoje) -> dict[str, str]:
    return {
        f"{hoje:%Y-%m-%d}-{VOLTAR}": "Voltar a comprar, porque as reclamações pararam",
        f"{hoje:%Y-%m-%d}-{ADIAR}": "Adiar por excesso",
        f"{DIA_DO_ALERTA:%Y-%m-%d}-{SUSPENDER}": "Suspender por reclamações",
    }
