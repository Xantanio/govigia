"""Mede o erro da previsão em períodos que ela não viu.

Uso: python -m avaliacao.previsao <pasta com os CSVs de estoque>
"""

import sys

import pandas as pd

from motor.calendario import MAIO_2025, MAIO_2026
from motor.dados import BaseEstoque, carregar
from motor.demanda import prever

CORTES_NORMAIS = ("2026-02-15", "2026-03-25", "2026-05-20", "2026-06-25", "2026-08-01", "2026-08-30")


def erro(previsto: pd.Series, real: pd.Series) -> dict[str, float]:
    """WAPE (erro absoluto sobre o total vendido) e viés, ambos em fração."""
    validos = previsto.notna() & real.notna()
    p, r = previsto[validos], real[validos]
    return {"wape": float((p - r).abs().sum() / r.sum()), "vies": float(p.sum() / r.sum() - 1)}


def medir(base: BaseEstoque, inicio: str, dias: int, referencias: dict) -> dict[str, float]:
    comeco = pd.Timestamp(inicio)
    fim = comeco + pd.Timedelta(days=dias - 1)
    previsao = prever(base, comeco, fim, referencias)
    vendia = previsao["por_dia"] > 0
    real = base.demanda_observada.loc[comeco:fim].mean()
    return erro((previsao["total"] / dias)[vendia], real[vendia])


def avaliar(base: BaseEstoque) -> pd.DataFrame:
    linhas = [{"periodo": f"30 dias desde {c}", "tipo": "normal", **medir(base, c, 30, {})} for c in CORTES_NORMAIS]
    inicio = str(MAIO_2026.inicio.date())
    linhas.append({"periodo": "pico de maio, com força", "tipo": "pico", **medir(base, inicio, 11, {MAIO_2026: MAIO_2025})})
    linhas.append({"periodo": "pico de maio, sem força", "tipo": "controle", **medir(base, inicio, 11, {})})
    return pd.DataFrame(linhas)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    tabela = avaliar(carregar(sys.argv[1]))
    print(tabela.to_string(index=False, formatters={"wape": "{:.1%}".format, "vies": "{:+.1%}".format}))
    print(f"\nMédia nos períodos normais: {tabela[tabela.tipo == 'normal'].wape.mean():.1%}")
