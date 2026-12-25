"""Quanto a IA custaria no plano pago. É uma estimativa: nos planos gratuitos, nada é cobrado.

Os preços mudam. Ao atualizar, confira na página oficial e troque também a data. Modelo fora da tabela fica sem custo,
em vez de aparecer como zero.
"""

from dataclasses import dataclass

CONFERIDOS_EM = "2026-12-25"


@dataclass(frozen=True)
class Preco:
    """Dólares por milhão de tokens, sem o desconto para texto repetido, que o uso registrado não separa."""

    entrada: float
    saida: float
    fonte: str


PRECOS = {
    "openai/gpt-oss-120b": Preco(0.33, 0.71, "https://console.groq.com/docs/model/openai/gpt-oss-120b"),
    "openai/gpt-oss-20b": Preco(0.17, 0.36, "https://console.groq.com/docs/model/openai/gpt-oss-20b"),
    "gemini-3.5-flash-lite": Preco(0.30, 2.50, "https://aistudio.google.com/docs/pricing"),
}


def custo(modelo: str, entrada: int | None, saida: int | None) -> float | None:
    """Em dólares. ``None``: preço desconhecido ou uso não medido."""
    preco = PRECOS.get(modelo)
    if preco is None or not entrada or saida is None:
        return None
    return (entrada * preco.entrada + saida * preco.saida) / 1_000_000
