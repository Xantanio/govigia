"""Grava o que a IA real leu e decidiu na loja inventada, para a demonstração não depender da cota.

Usa as variáveis GOVIGIA_IA_* do .env.example. Gasta perto de 10 chamadas do leitor e 50 do agente.
Se a cota acabar, rode de novo mais tarde: o que já foi lido e decidido não é refeito.

Uso: python -m loja.gravar
"""

import sys

import pandas as pd

import loja
from agente.registro import Registro
from agente.rotina import trabalhar
from leitor.conversas import carregar_conversas
from leitor.leitura import QUEIXAS, Memoria, ler
from modelos import ErroDoModelo, modelos_do_ambiente
from motor.dados import carregar, carregar_compras
from motor.parametros import carregar_parametros


def gravar(leitores, agentes) -> str:
    conversas = carregar_conversas(loja.DADOS / "atendimento")
    lidas = ler(conversas["texto"], leitores, Memoria(loja.LEITURAS)).set_index(conversas.index)
    if not lidas["lida"].all():
        return f"Faltam {(~lidas['lida']).sum()} mensagens para ler. Rode de novo mais tarde."
    certo = pd.read_csv(loja.DADOS / "atendimento/gabarito.csv", index_col=0).reindex(lidas.index)
    for tipo in QUEIXAS:
        achadas, falsas = (lidas[tipo] & certo[tipo]).sum(), (lidas[tipo] & ~certo[tipo]).sum()
        print(f"{tipo}: {achadas} de {certo[tipo].sum()} queixas achadas, {falsas} alarmes falsos")

    pasta = loja.DADOS / "estoque"
    base = carregar(pasta)
    parcial = loja.DECISOES.with_name("decisoes_parciais.jsonl")  # só vale quando todos os casos tiverem resposta
    r = trabalhar(
        base, carregar_compras(pasta), loja.HOJE, loja.FIM, agentes, Registro(parcial), conversas.join(lidas),
        carregar_parametros(pasta), maximo_de_casos=len(base.skus),
    )
    if r.na_fila:
        return f"Faltam {len(r.na_fila)} casos do agente. Rode de novo mais tarde. {r.aviso}"
    parcial.replace(loja.DECISOES)
    return "Pronto: a demonstração agora mostra as decisões da IA real."


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit(__doc__)
    try:
        print(gravar(modelos_do_ambiente(), modelos_do_ambiente(do_agente=True)))
    except ErroDoModelo as erro:
        sys.exit(str(erro))
