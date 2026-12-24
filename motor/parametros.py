"""Valores do negócio, reunidos em um só lugar.

Orçamento e custos abaixo são inventados. Os de cada empresa ficam em ``parametros.json``, junto dos dados dela.
"""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Parametros:
    orcamento: float = 500_000
    custo_capital_ano: float = 0.15
    custo_armazenagem_mes: float = 0.01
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


def carregar_parametros(pasta: str | Path) -> Parametros:
    """Os valores de ``parametros.json``, na pasta dos CSVs de estoque. O que faltar fica com o padrão."""
    arquivo = Path(pasta) / "parametros.json"
    if not arquivo.exists():
        return Parametros()
    try:
        return Parametros(**json.loads(arquivo.read_text(encoding="utf-8")))
    except (TypeError, ValueError) as erro:
        raise ValueError(f"parametros.json inválido: {erro}") from erro
