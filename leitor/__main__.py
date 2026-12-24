"""Lê as conversas com a IA e mostra os produtos em alerta.

Uso: python -m leitor <pasta case_atendimento> <pasta case_estoque> [arquivo de leituras]
As leituras ficam guardadas (padrão: leituras.jsonl). Se o processo parar, rode
de novo: ele continua de onde estava.
"""

import sys

import pandas as pd

from leitor.alerta import alertas
from leitor.conversas import carregar_conversas
from leitor.leitura import Memoria, ler
from modelos import modelos_do_ambiente
from motor.dados import carregar


def main(argumentos: list[str]) -> None:
    if len(argumentos) not in (2, 3):
        sys.exit(__doc__)
    conversas, base = carregar_conversas(argumentos[0]), carregar(argumentos[1])
    # Produtos fora da base de estoque não mudam nenhuma compra: não gastamos leitura com eles.
    conversas = conversas[conversas["sku"].isin(base.skus.index)]
    modelos = modelos_do_ambiente()
    memoria = Memoria(argumentos[2] if len(argumentos) == 3 else "leituras.jsonl")
    leitura = ler(conversas["texto"], modelos, memoria, lambda feito, total: print(f"{feito}/{total}", file=sys.stderr))
    queixas = conversas.join(leitura.set_index(conversas.index))
    hoje = base.ultimo_dia + pd.Timedelta(days=1)

    print(f"Conversas: {len(queixas)}. Não lidas: {(~queixas['lida']).sum()}.")
    print(f"Lidas por modelo: {queixas['modelo'].value_counts().to_dict()}")
    print(f"Embalagem: {queixas['embalagem'].sum()}. Reação: {queixas['reacao'].sum()}.")
    print(f"Tentam dar ordens à IA, para uma pessoa ler: {queixas['ordem'].sum()}.")
    print(f"Produtos em alerta em {hoje:%d/%m/%Y}:")
    print(alertas(queixas, base.vendas, hoje).to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:])
