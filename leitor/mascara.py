"""Tira dados pessoais do texto antes de ele sair para a IA."""

import re

# A ordem importa: do formato mais específico para o mais geral.
REGRAS = [
    (re.compile(r"\S+@\S+\.\w+"), "[EMAIL]"),
    (re.compile(r"\bG[BC]\d{7}\b"), "[PEDIDO]"),
    (re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-\d{2}(?!\d)"), "[CPF]"),
    (re.compile(r"(?<!\d)\d{4}[ .-]?\d{4}[ .-]?\d{4}[ .-]?\d{4}(?!\d)"), "[CARTAO]"),
    (re.compile(r"(?:\+?55\s*)?(?:\(\d{2}\)|(?<!\d)\d{2})\s*9?\d{4}[ .-]?\d{4}(?!\d)"), "[TELEFONE]"),
    (re.compile(r"(?<!\d)\d{5}-\d{3}(?!\d)"), "[CEP]"),
    (re.compile(r"(?<!\d)\d{2}/\d{2}(?:/\d{2,4})?(?!\d)"), "[DATA]"),
    (re.compile(r"\d{8,}"), "[NUMERO]"),
]


def mascarar(texto: str) -> str:
    for formato, marca in REGRAS:
        texto = formato.sub(marca, texto)
    return texto
