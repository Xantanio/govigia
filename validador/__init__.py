"""Limites do comprador. Nenhuma ação é executada sem passar por aqui."""

from validador.numeros import fora_dos_dados
from validador.regras import Acao, AcaoInvalida, Limites, Nivel, Produto, Situacao, Veredito, com_numeros_a_conferir, conferir_conjunto, validar

__all__ = [
    "Acao", "AcaoInvalida", "Limites", "Nivel", "Produto", "Situacao", "Veredito", "com_numeros_a_conferir", "conferir_conjunto",
    "fora_dos_dados", "validar",
]
