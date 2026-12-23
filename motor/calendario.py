"""Períodos em que a venda foge do normal."""

from collections.abc import Iterable
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Pico:
    nome: str
    inicio: pd.Timestamp
    fim: pd.Timestamp

    def __post_init__(self) -> None:
        if self.fim < self.inicio:
            raise ValueError(f"{self.nome}: o fim vem antes do início")

    @classmethod
    def de(cls, nome: str, inicio: str, fim: str) -> "Pico":
        return cls(nome, pd.Timestamp(inicio), pd.Timestamp(fim))

    @property
    def dias(self) -> pd.DatetimeIndex:
        return pd.date_range(self.inicio, self.fim)


MAIO_2025 = Pico.de("Maio 2025", "2025-05-01", "2025-05-11")
BLACK_FRIDAY_2025 = Pico.de("Black Friday 2025", "2025-11-20", "2025-11-30")
NATAL_2025 = Pico.de("Natal 2025", "2025-12-01", "2025-12-22")
MAIO_2026 = Pico.de("Maio 2026", "2026-05-01", "2026-05-11")
BLACK_FRIDAY_2026 = Pico.de("Black Friday 2026", "2026-11-20", "2026-11-30")
NATAL_2026 = Pico.de("Natal 2026", "2026-12-01", "2026-12-22")

PICOS_PASSADOS = (MAIO_2025, BLACK_FRIDAY_2025, NATAL_2025, MAIO_2026)

# Cada pico futuro aprende a força com o pico equivalente do ano anterior.
REFERENCIAS_2026 = {BLACK_FRIDAY_2026: BLACK_FRIDAY_2025, NATAL_2026: NATAL_2025}


def dias_normais(dias: pd.DatetimeIndex, picos: Iterable[Pico]) -> pd.Series:
    normal = pd.Series(True, index=dias)
    for pico in picos:
        normal[(dias >= pico.inicio) & (dias <= pico.fim)] = False
    return normal
