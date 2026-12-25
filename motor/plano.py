"""Plano de compras: onde cada real do orçamento evita mais perda.

1. Simula o estoque dia a dia, sem comprar nada, em cada cenário de pico.
2. Mede quanta venda cada lote mínimo ainda consegue salvar, considerando que
   ele só chega depois do prazo seguro do fornecedor.
3. Compra os lotes na ordem do ganho por real gasto, até o orçamento acabar.
"""

import heapq
from collections.abc import Collection, Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd

from motor.calendario import BLACK_FRIDAY_2026, REFERENCIAS_2026, Pico
from motor.dados import BaseEstoque, em_unidades
from motor.demanda import demanda_diaria, fator_por_dia, prever
from motor.fornecedores import a_caminho, prazos
from motor.parametros import Parametros

LENTIDAO_RELEVANTE = 21  # diferença, em dias, entre o prazo seguro e o comum


class Ganhos:
    """Quanto vale comprar N lotes de um produto, na média dos cenários."""

    def __init__(self, curvas, unidades_lote, por_dia, custo_unitario, custo_parado_mes):
        self._curvas = curvas  # (peso, unidades que faltam acumuladas, margem acumulada)
        self._lote = unidades_lote
        self._por_dia = por_dia
        self.custo_unitario = custo_unitario
        self._parado = custo_parado_mes

    def unidades_salvas(self, i: int, lotes: int) -> float:
        return sum(peso * min(lotes * self._lote[i], u[-1, i]) for peso, u, _ in self._curvas)

    def ate(self, i: int, lotes: int) -> float:
        """Margem das vendas salvas menos o custo de guardar o que sobrar."""
        if lotes == 0 or self._por_dia[i] == 0:
            return 0.0
        q = lotes * self._lote[i]
        margem = sum(peso * np.interp(q, u[:, i], v[:, i]) for peso, u, v in self._curvas)
        sobra = q - self.unidades_salvas(i, lotes)
        meses_parado = sobra / self._por_dia[i] / 30 / 2  # em média, metade do tempo até vender tudo
        return margem - sobra * self.custo_unitario[i] * self._parado * meses_parado

    def total(self, lotes) -> float:
        return sum(self.ate(i, n) for i, n in enumerate(lotes))


@dataclass(frozen=True)
class Plano:
    itens: pd.DataFrame  # uma linha por produto ativo
    parados: pd.DataFrame  # produtos com estoque em excesso
    ganhos: Ganhos
    parametros: Parametros

    @property
    def gasto(self) -> float:
        return float(self.itens["valor"].sum())


def simular_faltas(estoque: np.ndarray, chegadas: np.ndarray, demanda: np.ndarray) -> np.ndarray:
    """Unidades não vendidas por dia. ``chegadas`` e ``demanda``: dias x produtos."""
    saldo = estoque.astype(float).copy()
    faltas = np.zeros_like(demanda, dtype=float)
    for dia in range(len(demanda)):
        saldo += chegadas[dia]
        vendido = np.minimum(saldo, demanda[dia])
        faltas[dia] = demanda[dia] - vendido
        saldo -= vendido
    return faltas


def escolher_lotes(ganho_ate, custo_lote: np.ndarray, orcamento: float) -> np.ndarray:
    """Compra lote a lote, sempre o de maior ganho por real.

    ``ganho_ate(produto, lotes)`` devolve o ganho líquido acumulado. Um lote que
    não cabe no saldo é pulado, para que outro menor ainda possa entrar.
    """
    lotes = np.zeros(len(custo_lote), dtype=int)
    saldo = orcamento
    fila: list[tuple[float, int]] = []

    def oferecer(i: int) -> None:
        ganho = ganho_ate(i, lotes[i] + 1) - ganho_ate(i, lotes[i])
        if ganho > 0:
            heapq.heappush(fila, (-ganho / custo_lote[i], i))

    for i in range(len(custo_lote)):
        oferecer(i)
    while fila:
        _, i = heapq.heappop(fila)
        if custo_lote[i] <= saldo:
            saldo -= custo_lote[i]
            lotes[i] += 1
            oferecer(i)
    return lotes


def montar_plano(
    base: BaseEstoque,
    compras: pd.DataFrame,
    inicio: pd.Timestamp | str,
    fim: pd.Timestamp | str,
    p: Parametros = Parametros(),
    referencias=REFERENCIAS_2026,
    em_alerta: Collection[str] = (),
    forcas: Mapping[Pico, float] | None = None,
) -> Plano:
    """``forcas``: a força suposta de um pico, no lugar da aprendida. Só o simulador de cenários usa."""
    inicio = pd.Timestamp(inicio)
    dias = pd.date_range(inicio, fim)
    ativos = base.skus.index[base.skus["status"] == "ativo"]
    cadastro = base.skus.loc[ativos]
    por_dia = demanda_diaria(base, inicio)["por_dia"].reindex(ativos).fillna(0) * p.correcao_previsao
    posicao = base.estoque[base.estoque.index < inicio].iloc[-1].fillna(0)
    estoque = posicao.reindex(ativos)

    prazo = prazos(compras, inicio)
    abertos = a_caminho(compras, prazo, inicio, p)
    chegadas = (
        abertos.pivot_table(index="chegada", columns="sku", values="unidades", aggfunc="sum")
        .reindex(index=dias, columns=ativos)
        .fillna(0)
    )

    lote = cadastro["moq"] * em_unidades(cadastro["unidade_compra"])
    custo_lote = (lote * cadastro["custo_unitario"]).to_numpy(float)
    prazo_seguro = cadastro["fornecedor"].map(prazo["prazo_seguro"])
    prazo_comum = cadastro["fornecedor"].map(prazo["prazo_comum"])
    if prazo_seguro.isna().any():
        raise ValueError("Há fornecedor sem nenhum pedido recebido, então não há prazo para usar")

    # Na Black Friday a venda salva vale menos, por causa do desconto.
    margem = np.tile((cadastro["preco_venda"] - cadastro["custo_unitario"]).to_numpy(float), (len(dias), 1))
    na_bf = (dias >= BLACK_FRIDAY_2026.inicio) & (dias <= BLACK_FRIDAY_2026.fim)
    margem[na_bf] -= p.desconto_black_friday * cadastro["preco_venda"].to_numpy(float)

    ordem_do_dia = np.arange(len(dias))[:, None]
    salvavel = ordem_do_dia >= prazo_seguro.to_numpy()[None, :]
    curvas, demanda_esperada, faltas_esperadas = [], 0, 0
    for cenario, peso in p.peso_cenarios:
        demanda = np.outer(fator_por_dia(base, dias, referencias, cenario, forcas), por_dia)
        faltas = simular_faltas(estoque.to_numpy(), chegadas.to_numpy(), demanda)
        uteis = np.where(salvavel, faltas, 0)
        zero = np.zeros((1, len(ativos)))
        curvas.append((peso, np.vstack([zero, uteis.cumsum(0)]), np.vstack([zero, (uteis * margem).cumsum(0)])))
        demanda_esperada = demanda_esperada + peso * demanda
        faltas_esperadas = faltas_esperadas + peso * faltas
        if cenario == "normal":
            faltas_normais = faltas

    ganhos = Ganhos(
        curvas, lote.to_numpy(), por_dia.to_numpy(), cadastro["custo_unitario"].to_numpy(float), p.custo_parado_mes
    )
    lotes = escolher_lotes(ganhos.ate, custo_lote, p.orcamento)
    ideais = escolher_lotes(ganhos.ate, custo_lote, float("inf"))
    n = range(len(ativos))

    itens = pd.DataFrame(index=ativos)
    itens["fornecedor"] = cadastro["fornecedor"]
    itens["por_dia"] = por_dia
    itens["estoque"] = estoque
    itens["a_caminho"] = chegadas.sum()
    itens["unidades_por_lote"] = lote
    itens["lotes"] = lotes
    itens["unidades"] = lotes * lote
    itens["valor"] = lotes * custo_lote
    itens["ganho_esperado"] = [ganhos.ate(i, lotes[i]) for i in n]
    itens["lotes_sem_limite"] = ideais
    itens["valor_sem_limite"] = ideais * custo_lote
    itens["ganho_sem_limite"] = [ganhos.ate(i, ideais[i]) for i in n]

    ha_falta = faltas_normais > 1e-9
    primeira = np.where(ha_falta.any(0), ha_falta.argmax(0), -1)
    itens["primeira_falta"] = [dias[d] if d >= 0 else pd.NaT for d in primeira]
    limite = itens["primeira_falta"] - pd.to_timedelta(prazo_seguro, unit="D")
    itens["pedir_ate"] = limite.where(~(limite < inicio), inicio)
    itens["demanda_esperada"] = demanda_esperada.sum(0)
    # Acima disto, o estoque passa do que se vende em 180 dias, já contando os picos do período.
    itens["limite_de_estoque"] = itens["demanda_esperada"] + por_dia * max(p.dias_para_excesso - len(dias), 0)
    itens["falta_sem_comprar"] = faltas_esperadas.sum(0)
    itens["falta_com_plano"] = itens["falta_sem_comprar"] - [ganhos.unidades_salvas(i, lotes[i]) for i in n]
    itens["falta_antes_de_chegar"] = np.where(salvavel, 0, faltas_esperadas).sum(0)

    # Sinais de atenção. ``agente.triagem`` decide quais uma regra resolve.
    sinais = prever(base, inicio, fim, referencias).reindex(ativos)
    quer = itens["lotes_sem_limite"] > 0
    itens["conflito_orcamento"] = itens["lotes"] < itens["lotes_sem_limite"]
    itens["conflito_fornecedor"] = (prazo_seguro - prazo_comum >= LENTIDAO_RELEVANTE) & (itens["falta_sem_comprar"] > 0)
    itens["conflito_sem_historico"] = quer & (sinais["sem_pico_no_historico"] | sinais["historico_curto"])
    itens["conflito_lote_grande"] = (itens["falta_sem_comprar"] > 0) & (lote > por_dia * p.dias_para_excesso)
    # Vale mesmo sem compra prevista, porque o estoque atual pode estar com defeito.
    # O plano não muda por causa do alerta: o que fazer é decisão do agente.
    itens["conflito_reclamacoes"] = itens.index.isin(list(em_alerta))

    todos = demanda_diaria(base, inicio)["por_dia"].fillna(0) * p.correcao_previsao
    return Plano(itens, _parados(base, todos, posicao, abertos, dias, p, referencias, forcas), ganhos, p)


def _parados(base, por_dia, posicao, abertos, dias, p, referencias, forcas) -> pd.DataFrame:
    """Estoque além do que se vende em 180 dias, já contando os picos do período."""
    fator = fator_por_dia(base, dias, referencias, forcas=forcas).sum()
    resto = max(p.dias_para_excesso - len(dias), 0)
    necessario = por_dia * (fator + resto)
    total = posicao + abertos.groupby("sku")["unidades"].sum().reindex(posicao.index).fillna(0)
    # Só dá para liquidar o que já está no estoque.
    excesso = (total - necessario).clip(lower=0).clip(upper=posicao)

    t = pd.DataFrame({"status": base.skus["status"], "estoque": posicao, "por_dia": por_dia, "excesso": np.floor(excesso)})
    t["valor_parado"] = t["excesso"] * base.skus["custo_unitario"]
    t["custo_por_mes"] = t["valor_parado"] * p.custo_parado_mes
    existe_ha = base.estoque[base.estoque.index < dias[0]].notna().sum()
    t["lancamento_recente"] = existe_ha < p.dias_para_excesso
    return t[t["excesso"] > 0].sort_values("valor_parado", ascending=False)
