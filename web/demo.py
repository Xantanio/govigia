"""Três casos do histórico, um para cada tipo de decisão.

Nenhuma IA é chamada. As respostas do agente são simuladas por regra e as queixas
são contadas por busca de palavras. A página mostra dados do desafio: não publique.

Uso: python -m web.demo <pasta case_atendimento> <pasta case_estoque> [saida.html]
"""

import sys
from pathlib import Path

import pandas as pd

from agente.registro import Registro
from agente.rotina import trabalhar
from avaliacao.agente import ModeloSimulado
from avaliacao.alertas import marcar
from leitor.conversas import carregar_conversas
from motor.dados import carregar, carregar_compras
from web.decisoes import demonstracao
from web.moldura import moldura

DIAS_DO_PLANO = 90
CASOS = (
    ("Comprar", "KSH-1007", "2026-09-30"),
    ("Adiar por excesso", "BBS-1317", "2026-09-30"),
    ("Suspender por reclamações", "BBS-1193", "2026-07-20"),
)
AVISO = (
    '<div class="aviso"><p><strong>Demonstração sem IA.</strong> As respostas do agente são simuladas por regra. '
    "As reclamações não foram lidas pela IA: as queixas foram contadas por busca de palavras.</p></div>"
)


def montar(base, compras, queixas, escolhidos=CASOS, **opcoes) -> str:
    """Roda cada dia uma vez, com tudo o que se sabia até a véspera, e mostra só os casos escolhidos."""
    por_dia = {}
    for _, _, dia in escolhidos:
        if dia not in por_dia:
            fim = pd.Timestamp(dia) + pd.Timedelta(days=DIAS_DO_PLANO)
            por_dia[dia] = trabalhar(
                base, compras, dia, fim, [ModeloSimulado()], Registro(), queixas, maximo_de_casos=len(base.skus), **opcoes
            ).decisoes
    casos = []
    for titulo, sku, dia in escolhidos:
        decisoes = [d for d in por_dia[dia] if d["sku"] == sku and d["origem"] == "agente"]
        if not decisoes:
            raise ValueError(f"{sku} não foi investigado em {dia}")
        casos.append((titulo, decisoes))
    corpo = "<h1>Três decisões do comprador</h1><p>Um caso para comprar, um para adiar e um para suspender.</p>"
    return moldura("Demonstração", corpo + AVISO + demonstracao(casos))


def main(argumentos=None) -> None:
    argumentos = sys.argv[1:] if argumentos is None else argumentos
    if len(argumentos) not in (2, 3):
        sys.exit(__doc__)
    atendimento, estoque = argumentos[:2]
    saida = Path(argumentos[2] if len(argumentos) == 3 else "dados_limpos/demonstracao.html")
    base, conversas = carregar(estoque), carregar_conversas(atendimento)
    queixas = marcar(conversas[conversas["sku"].isin(base.skus.index)]).assign(lida=True)
    pagina = montar(base, carregar_compras(estoque), queixas)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(pagina, encoding="utf-8")
    print(f"Página criada em {saida.resolve()}")


if __name__ == "__main__":
    main()
