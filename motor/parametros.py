"""Valores do negócio, reunidos em um só lugar."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Parametros:
    orcamento: float = 1_970_000
    custo_capital_ano: float = 0.18
    custo_armazenagem_mes: float = 0.012
    dias_para_excesso: int = 180

    # Suposições nossas, não informadas pela empresa.
    correcao_previsao: float = 1.04  # a previsão ficou cerca de 4% abaixo do real nos testes
    peso_cenarios: tuple[tuple[str, float], ...] = (("fraco", 0.25), ("normal", 0.5), ("forte", 0.25))
    desconto_black_friday: float = 0.25  # igual ao de 2025
    dias_para_pedido_atrasado: int = 7  # chegada suposta de um pedido que já passou do prazo

    def __post_init__(self) -> None:
        if self.orcamento < 0:
            raise ValueError("O orçamento não pode ser negativo")
        if abs(sum(p for _, p in self.peso_cenarios) - 1) > 1e-9:
            raise ValueError("Os pesos dos cenários precisam somar 1")

    @property
    def custo_parado_mes(self) -> float:
        """Custo de manter R$ 1 em estoque por um mês."""
        return self.custo_capital_ano / 12 + self.custo_armazenagem_mes
