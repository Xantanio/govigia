"""Consultas do agente, uma pergunta por ferramenta.

As ferramentas já nascem presas ao produto do caso: o agente não escolhe o
produto, então não consegue consultar nem agir sobre outro. O texto dos
clientes nunca aparece aqui, só a contagem das queixas. Assim, uma mensagem
que tente dar ordens à IA não chega a quem decide compras.
"""

from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd

from leitor.alerta import para_conferir
from motor.calendario import PICOS_PASSADOS
from motor.dados import BaseEstoque
from motor.fornecedores import a_caminho, atraso, prazos
from motor.liquidacao import LIQUIDAR, cenarios
from motor.plano import Plano

JANELA_QUEIXAS = 14  # a mesma da regra de alerta
JANELA_LONGA = 90
SEMANAS_DE_VENDA = 8
SEMANAS_DE_QUEIXA = 13  # a janela longa, semana a semana
ENTREGAS_MOSTRADAS = 5


class ErroDeFerramenta(ValueError):
    """O pedido não pôde ser atendido. O agente recebe o motivo e pode corrigir."""


@dataclass(frozen=True)
class Ferramenta:
    descricao: str
    executar: Callable[..., dict]
    argumentos: tuple[str, ...] = ()


def _dia(valor) -> str | None:
    return None if pd.isna(valor) else f"{valor:%Y-%m-%d}"


def _semanas(hoje: pd.Timestamp, quantas: int) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Blocos de 7 dias que terminam ontem, do mais antigo ao mais novo. Todos têm o mesmo tamanho."""
    return [(hoje - pd.Timedelta(days=7 * n), hoje - pd.Timedelta(days=7 * (n - 1))) for n in range(quantas, 0, -1)]


def _por_mil(casos: int, vendidas: float) -> float | None:
    return round(1000 * casos / vendidas, 2) if vendidas > 0 else None


class Consultas:
    def __init__(
        self,
        base: BaseEstoque,
        compras: pd.DataFrame,
        plano: Plano,
        hoje: pd.Timestamp,
        queixas: pd.DataFrame | None = None,
        alertas: pd.DataFrame | None = None,
        parados: pd.DataFrame | None = None,
    ):
        """``queixas``: colunas order_id, sku, dia, embalagem, reacao e lida. Vazio (None) se não houver leitura.

        ``parados``: as recomendações de ``motor.liquidacao``.
        """
        self._base, self._plano, self._hoje = base, plano, pd.Timestamp(hoje)
        self._compras = compras[compras["data_pedido"] < self._hoje]
        self._prazos = prazos(compras, self._hoje)
        self._abertos = a_caminho(compras, self._prazos, self._hoje, plano.parametros)
        self._atrasos = atraso(compras, self._prazos, self._hoje)
        self._queixas = queixas if queixas is None else queixas[queixas["dia"] < self._hoje]
        self._alertas = alertas
        self._parados = parados

    def para(self, sku: str, saldo: float) -> dict[str, Ferramenta]:
        if sku not in self._plano.itens.index:
            raise ErroDeFerramenta(f"{sku} não está no plano")
        ferramentas = {
            "estoque": Ferramenta(
                "Estoque atual, o que está a caminho, quando falta, quanto falta até o fim do período e quanto dura no ritmo da última semana.",
                lambda: self.estoque(sku),
            ),
            "vendas": Ferramenta(
                "Vendas por mês e por semana, dias sem estoque e como o produto se saiu em picos passados.", lambda: self.vendas(sku)
            ),
            "fornecedor": Ferramenta(
                "Prazos do fornecedor, últimas entregas deste produto e pedidos ainda abertos, com o atraso.",
                lambda: self.fornecedor(sku),
            ),
            "reclamacoes": Ferramenta(
                "Pedidos com queixa de embalagem ou reação, comparados aos outros produtos, por semana e depois de cada entrega, e se há alerta.",
                lambda: self.reclamacoes(sku),
            ),
            "simulacao": Ferramenta(
                "Efeito de comprar N lotes, comparado a não comprar: valor, ganho, falta e tempo de cobertura.",
                lambda lotes: self.simular(sku, lotes, saldo),
                ("lotes",),
            ),
        }
        # Só aparece quando há o que liquidar. Nunca para produto em alerta nem sem a leitura das reclamações.
        if self._queixas is not None and self._parados is not None and sku in self._parados.index:
            if self._parados.loc[sku, "acao"] == LIQUIDAR:
                ferramentas["liquidacao"] = Ferramenta(
                    "Cenários estimados de vender só o excesso com desconto. Consulte antes de propor liquidar.",
                    lambda: self.liquidacao(sku),
                )
        return ferramentas

    def estoque(self, sku: str) -> dict:
        i = self._plano.itens.loc[sku]
        parado = self._plano.parados
        return {
            "estoque": int(i["estoque"]),
            "a_caminho": int(i["a_caminho"]),
            "venda_por_dia_normal": round(float(i["por_dia"]), 1),
            "venda_por_dia_na_ultima_semana": self._ritmo_da_semana(sku),
            "dias_de_estoque_no_ritmo_da_ultima_semana": self._dura(sku, i["estoque"] + i["a_caminho"]),
            "demanda_ate_o_fim": round(float(i["demanda_esperada"])),
            "falta_sem_comprar": round(float(i["falta_sem_comprar"])),
            "falta_que_nenhuma_compra_evita": round(float(i["falta_antes_de_chegar"])),
            "primeira_falta": _dia(i["primeira_falta"]),
            "pedir_ate": _dia(i["pedir_ate"]),
            "unidades_em_excesso": int(parado.loc[sku, "excesso"]) if sku in parado.index else 0,
        }

    def _ritmo_da_semana(self, sku: str) -> float | None:
        """Venda por dia nos últimos 7 dias, sem contar dia sem estoque. A média do plano demora a perceber uma queda."""
        demanda = self._base.demanda_observada[sku]
        media = demanda[(demanda.index < self._hoje) & (demanda.index >= self._hoje - pd.Timedelta(days=7))].mean()
        return None if pd.isna(media) else round(float(media), 1)

    def _dura(self, sku: str, unidades: float) -> int | None:
        ritmo = self._ritmo_da_semana(sku)
        return round(unidades / ritmo) if ritmo else None

    def vendas(self, sku: str) -> dict:
        passado = self._base.vendas.index < self._hoje
        vendas, estoque = self._base.vendas.loc[passado, sku], self._base.estoque.loc[passado, sku]
        mes = vendas.index.strftime("%Y-%m")
        sem_estoque = (estoque == 0).groupby(mes).sum()
        meses = [
            {"mes": m, "vendidas": int(v), "dias_sem_estoque": int(sem_estoque[m])}
            for m, v in vendas.groupby(mes).sum().tail(6).items()
        ]
        picos = {}
        for pico in PICOS_PASSADOS:
            if pico.fim < self._hoje:
                media = self._base.demanda_observada[sku].reindex(pico.dias).mean()
                picos[pico.nome] = None if pd.isna(media) else round(float(media), 1)
        semanas = []
        for inicio, fim in _semanas(self._hoje, SEMANAS_DE_VENDA):
            dias = (vendas.index >= inicio) & (vendas.index < fim)
            semanas.append(
                {"inicio": _dia(inicio), "vendidas": int(vendas[dias].sum()), "dias_sem_estoque": int((estoque[dias] == 0).sum())}
            )
        return {
            "meses": meses,
            "semanas": semanas,
            "venda_por_dia_em_picos": picos,
            "a_venda_desde": _dia(estoque.first_valid_index()),
        }

    def fornecedor(self, sku: str) -> dict:
        codigo = self._plano.itens.loc[sku, "fornecedor"]
        abertos = self._abertos[self._abertos["sku"] == sku]
        dias_de_atraso = self._atrasos["dias_de_atraso"]  # mesmo índice dos abertos
        do_produto = self._entregas(sku)
        return {
            "fornecedor": codigo,
            "prazo_comum_dias": int(self._prazos.loc[codigo, "prazo_comum"]),
            "prazo_seguro_dias": int(self._prazos.loc[codigo, "prazo_seguro"]),
            "pedidos_no_historico": int((self._compras["fornecedor"] == codigo).sum()),
            "ultimas_entregas": [
                {"pedido_em": _dia(e.data_pedido), "chegou_em": _dia(e.data_recebimento), "unidades": int(e.unidades)}
                for e in do_produto.sort_values("data_recebimento").tail(ENTREGAS_MOSTRADAS).itertuples()
            ],
            "abertos": [
                {
                    "pedido_em": _dia(a.data_pedido), "unidades": int(a.unidades), "chegada_estimada": _dia(a.chegada),
                    "dias_alem_do_prazo_seguro": max(int(dias_de_atraso[a.Index]), 0),
                }
                for a in abertos.itertuples()
            ],
        }

    def reclamacoes(self, sku: str) -> dict:
        if self._queixas is None:
            return {"disponivel": False, "aviso": "As conversas não foram lidas. Isso não quer dizer que não há queixas."}
        deste = self._queixas["sku"] == sku
        resposta: dict = {"disponivel": True, "conversas_nao_lidas": int((deste & ~self._queixas["lida"]).sum())}
        if conferir := int((para_conferir(self._queixas, self._hoje)["sku"] == sku).sum()):
            resposta["mensagens_com_ordens_que_uma_pessoa_vai_ler"] = conferir
        for nome, dias in ((f"ultimos_{JANELA_QUEIXAS}_dias", JANELA_QUEIXAS), (f"ultimos_{JANELA_LONGA}_dias", JANELA_LONGA)):
            inicio = self._hoje - pd.Timedelta(days=dias)
            recentes = self._queixas[self._queixas["dia"] >= inicio]
            vendas = self._base.vendas
            vendidas = vendas[(vendas.index >= inicio) & (vendas.index < self._hoje)].sum()
            quadro = {"unidades_vendidas": int(vendidas[sku])}
            for tipo in ("embalagem", "reacao"):
                casos = recentes[recentes[tipo]].drop_duplicates("order_id")
                do_produto = int((casos["sku"] == sku).sum())
                outros = int((casos["sku"].isin(vendas.columns)).sum()) - do_produto
                quadro[tipo] = {
                    "pedidos_com_queixa": do_produto,
                    "por_mil_vendidas": _por_mil(do_produto, vendidas[sku]),
                    "por_mil_vendidas_nos_outros_produtos": _por_mil(outros, vendidas.sum() - vendidas[sku]),
                }
            resposta[nome] = quadro
        resposta["por_semana"] = self._queixas_por_semana(sku)
        resposta["depois_de_cada_entrega"] = self._queixas_por_entrega(sku)
        alerta = self._alertas[self._alertas["sku"] == sku] if self._alertas is not None else pd.DataFrame()
        resposta["em_alerta_por"] = [] if alerta.empty else alerta["tipo"].tolist()
        return resposta

    def _dias_das_queixas(self, sku: str) -> pd.Series:
        """O pedido entra uma vez só, no dia da primeira queixa."""
        queixas = self._queixas[(self._queixas["sku"] == sku) & (self._queixas["embalagem"] | self._queixas["reacao"])]
        return queixas.sort_values("dia").drop_duplicates("order_id")["dia"]

    def _queixas_por_entrega(self, sku: str) -> list[dict]:
        """Mostra se o problema veio de um lote só ou voltou com o lote seguinte.

        É pista: o estoque antigo pode continuar saindo depois que o lote novo chega.
        """
        dias, vendas = self._dias_das_queixas(sku), self._base.vendas[sku]
        desde = self._hoje - pd.Timedelta(days=JANELA_LONGA)  # antes disto, as conversas não foram lidas
        entregas = self._entregas(sku).groupby("data_recebimento")["unidades"].sum().tail(ENTREGAS_MOSTRADAS)
        fins = [*entregas.index, self._hoje][1:]  # cada entrega vale até a seguinte
        return [
            {
                "chegou_em": _dia(chegou),
                "unidades": int(unidades),
                "pedidos_com_queixa_ate_a_entrega_seguinte": int(((dias >= chegou) & (dias < fim)).sum()),
                "vendidas_ate_a_entrega_seguinte": int(vendas[(vendas.index >= chegou) & (vendas.index < fim)].sum()),
            }
            for (chegou, unidades), fim in zip(entregas.items(), fins, strict=True)
            if chegou >= desde
        ]

    def _entregas(self, sku: str) -> pd.DataFrame:
        return self._compras[(self._compras["sku"] == sku) & (self._compras["data_recebimento"] < self._hoje)]

    def _queixas_por_semana(self, sku: str) -> list[dict]:
        """Mostra se as queixas pararam, e se pararam porque o produto deixou de ser vendido."""
        dias, vendas = self._dias_das_queixas(sku), self._base.vendas[sku]
        return [
            {
                "inicio": _dia(inicio),
                "pedidos_com_queixa": int(((dias >= inicio) & (dias < fim)).sum()),
                "vendidas": int(vendas[(vendas.index >= inicio) & (vendas.index < fim)].sum()),
            }
            for inicio, fim in _semanas(self._hoje, SEMANAS_DE_QUEIXA)
        ]

    def liquidacao(self, sku: str) -> dict:
        produto = self._parados.loc[[sku]].join(self._base.skus[["preco_venda", "custo_unitario"]])
        ganhos, saidas = cenarios(produto, self._plano.parametros)
        preco, custo = (float(produto.at[sku, c]) for c in ("preco_venda", "custo_unitario"))
        return {
            "unidades_em_excesso": int(produto.at[sku, "excesso"]),
            "aviso": "São estimativas. O histórico só tem desconto de 25%, e só na Black Friday.",
            "cenarios": [
                {
                    "desconto": d,
                    "preco_acima_do_custo": preco * (1 - d) > custo,
                    "ganho_sobre_o_preco_cheio": {nome: round(float(v), 2) for nome, v in ganhos[d].loc[sku].items()},
                    "parte_do_excesso_vendida": {nome: round(float(v), 2) for nome, v in saidas[d].loc[sku].items()},
                }
                for d in ganhos
            ],
        }

    def simular(self, sku: str, lotes: int, saldo: float) -> dict:
        if type(lotes) is not int or not 1 <= lotes <= 10_000:
            raise ErroDeFerramenta("lotes precisa ser um número inteiro a partir de 1")
        i, item = self._plano.itens.index.get_loc(sku), self._plano.itens.loc[sku]
        unidades = lotes * int(item["unidades_por_lote"])
        valor = unidades * float(self._base.skus.loc[sku, "custo_unitario"])
        por_dia = float(item["por_dia"])
        total = item["estoque"] + item["a_caminho"] + unidades
        return {
            "lotes": lotes,
            "unidades": unidades,
            "valor": round(valor, 2),
            "cabe_no_saldo": valor <= saldo,
            "ganho_esperado": round(float(self._plano.ganhos.ate(i, lotes)), 2),
            "falta_sem_comprar": round(float(item["falta_sem_comprar"])),
            "falta_comprando": round(float(item["falta_sem_comprar"] - self._plano.ganhos.unidades_salvas(i, lotes))),
            "unidades_acima_do_limite_de_180_dias": max(round(float(total - item["limite_de_estoque"])), 0),
            "dias_de_venda_normal_cobertos": round(total / por_dia) if por_dia > 0 else None,
            "dias_cobertos_no_ritmo_da_ultima_semana": self._dura(sku, total),
        }
