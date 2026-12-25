"""Previsão de demanda: média recente dos dias normais x força do pico.

Escolhida depois de comparar com machine learning (LightGBM): os erros ficaram
próximos, e esta conta pode ser conferida por qualquer pessoa. Veja o README.
"""

from collections.abc import Mapping

import pandas as pd

from motor.calendario import PICOS_PASSADOS, REFERENCIAS_2026, Pico, dias_normais
from motor.dados import BaseEstoque

JANELA = 28
MINIMO_DE_DIAS = 7

# Suposição, não medida: só existe uma Black Friday no histórico. Cada cenário
# multiplica o que o pico vende ACIMA de um dia normal.
CENARIOS = {"fraco": 0.8, "normal": 1.0, "forte": 1.2}


def _normais_antes(base: BaseEstoque, corte: pd.Timestamp) -> pd.DataFrame:
    """Dias normais anteriores ao corte. Nada do corte em diante é usado."""
    observada = base.demanda_observada
    observada = observada[observada.index < corte]
    return observada[dias_normais(observada.index, PICOS_PASSADOS)]


def demanda_diaria(base: BaseEstoque, corte: pd.Timestamp | str, janela: int = JANELA) -> pd.DataFrame:
    """Venda média por dia normal e quantos dias sustentam essa média."""
    recentes = _normais_antes(base, pd.Timestamp(corte)).tail(janela)
    return pd.DataFrame({"por_dia": recentes.mean(), "dias_usados": recentes.count()})


def forca_do_pico(base: BaseEstoque, pico: Pico) -> float:
    """Quantas vezes o pico vendeu mais que um dia normal, no conjunto dos produtos.

    Um único número para todos: no teste de maio de 2026, separar por categoria
    ou por produto aumentou o erro.
    """
    antes = demanda_diaria(base, pico.inicio)["por_dia"]
    observada = base.demanda_observada
    durante = observada[(observada.index >= pico.inicio) & (observada.index <= pico.fim)].mean()
    comparaveis = antes.notna() & durante.notna()
    normal = antes[comparaveis].sum()
    if normal <= 0:
        raise ValueError(f"Sem vendas suficientes para medir a força de {pico.nome}")
    return float(durante[comparaveis].sum() / normal)


def prever(
    base: BaseEstoque,
    inicio: pd.Timestamp | str,
    fim: pd.Timestamp | str,
    referencias: Mapping[Pico, Pico] = REFERENCIAS_2026,
    cenario: str = "normal",
) -> pd.DataFrame:
    """Unidades previstas por produto entre ``inicio`` e ``fim``, inclusive.

    ``referencias`` liga cada pico futuro ao pico passado que ensina sua força.
    """
    if cenario not in CENARIOS:
        raise ValueError(f"Cenário desconhecido: {cenario}. Use {', '.join(CENARIOS)}")
    inicio, fim = pd.Timestamp(inicio), pd.Timestamp(fim)
    if fim < inicio:
        raise ValueError("O fim da previsão vem antes do início")
    for futuro, passado in referencias.items():
        if passado.fim >= inicio:
            raise ValueError(f"{passado.nome} ainda não terminou no início da previsão de {futuro.nome}")

    dias = pd.date_range(inicio, fim)
    diaria = demanda_diaria(base, inicio)
    por_dia = diaria["por_dia"].fillna(0)

    previsao = pd.DataFrame(index=base.skus.index)
    previsao["por_dia"] = por_dia
    previsao["dias_normais"] = por_dia * int(dias_normais(dias, referencias).sum())
    for futuro, passado in referencias.items():
        quantos = len(dias.intersection(futuro.dias))
        if quantos == 0:
            continue
        acima = (forca_do_pico(base, passado) - 1) * CENARIOS[cenario]
        previsao[futuro.nome] = por_dia * quantos * (1 + acima)
    partes = previsao.columns.drop("por_dia")
    previsao["total"] = previsao[partes].sum(axis=1)

    # Sinais para o agente: onde a conta tem menos apoio nos dados.
    previsao["historico_curto"] = diaria["dias_usados"] < MINIMO_DE_DIAS
    previsao["sem_pico_no_historico"] = True
    for passado in referencias.values():
        vendeu = base.demanda_observada.reindex(passado.dias).notna().any()
        previsao["sem_pico_no_historico"] &= ~vendeu
    return previsao


def fator_por_dia(
    base: BaseEstoque,
    dias: pd.DatetimeIndex,
    referencias: Mapping[Pico, Pico] = REFERENCIAS_2026,
    cenario: str = "normal",
    forcas: Mapping[Pico, float] | None = None,
) -> pd.Series:
    """Quantas vezes a venda de um dia normal se espera em cada dia.

    ``forcas`` troca a força aprendida de um pico por uma suposta, para simular.
    """
    forcas = forcas or {}
    fator = pd.Series(1.0, index=dias)
    for futuro, passado in referencias.items():
        no_pico = (dias >= futuro.inicio) & (dias <= futuro.fim)
        if no_pico.any():
            forca = forcas[futuro] if futuro in forcas else forca_do_pico(base, passado)
            fator[no_pico] = 1 + (forca - 1) * CENARIOS[cenario]
    return fator
