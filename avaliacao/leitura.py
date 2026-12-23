"""Mede o leitor em mensagens de resposta conhecida.

Uso: python -m avaliacao.leitura <teste.csv>
O CSV tem as colunas parte, texto, embalagem e reacao. Ele contém mensagens da
base do desafio, por isso não está no repositório.
"""

import sys

import pandas as pd

from leitor.leitura import QUEIXAS, ler
from leitor.mascara import mascarar
from modelos import modelos_do_ambiente


def notas(gabarito: pd.DataFrame, leitura: pd.DataFrame) -> pd.DataFrame:
    """Texto não lido conta como queixa perdida, para a falha aparecer na nota."""
    linhas = []
    for parte, grupo in gabarito.groupby("parte"):
        lido = leitura.loc[grupo.index]
        for queixa in QUEIXAS:
            certo = grupo[queixa].astype(bool)
            linhas.append(
                {
                    "parte": parte,
                    "queixa": queixa,
                    "existem": int(certo.sum()),
                    "achadas": int((certo & lido[queixa]).sum()),
                    "alarmes_falsos": int((~certo & lido[queixa]).sum()),
                    "nao_lidas": int((~lido["lida"]).sum()),
                }
            )
    return pd.DataFrame(linhas)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    teste = pd.read_csv(sys.argv[1])
    for modelo in modelos_do_ambiente():  # cada modelo é medido sozinho
        print(modelo.nome)
        print(notas(teste, ler(teste["texto"].map(mascarar), [modelo])).to_string(index=False))
        print(modelo.uso)
