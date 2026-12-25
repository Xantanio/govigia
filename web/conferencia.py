"""Confere se os números da justificativa da IA existem nos dados que ela consultou.

É um aviso, não uma trava: a IA pode ter feito uma conta certa com os dados. Quem responde decide se confere.
"""

import re
from collections.abc import Iterable, Mapping

_NUMERO = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?(?:\s*(mil|milh(?:ão|ões))\b)?")


def ler_numeros(texto: str) -> list[tuple[str, float, float]]:
    """O número como foi escrito, o valor e a folga do arredondamento: "R$ 145 mil" vale para 144.600."""
    lidos = []
    for m in _NUMERO.finditer(texto):
        inteiro, decimais, escala = m.groups()
        vezes = 1 if not escala else 1e3 if escala == "mil" else 1e6
        valor = float(inteiro.replace(".", "") + "." + (decimais or "0")) * vezes
        lidos.append((m.group(), valor, 0.5 * vezes / 10 ** len(decimais or "")))
    return lidos


# "Passo 3", "(3)", "1-2 mostram" e "1:" apontam para os passos da investigação
_PASSOS = re.compile(r"\bpassos?\s+\d+(?:\s*(?:,|e|a|-)\s*\d+)*|\(\d\)|(?:^|(?<=[.;]\s))\d(?:\s*-\s*\d)?(?=:|\s+(?:mostra|indica))", re.I)
_DECIMAL_COM_PONTO = re.compile(r"(?<![\d.])(\d+)\.(\d{1,2})(?![\d.])")
DAS_REGRAS = (180, 30, 40, 90, 14)  # os limites e prazos que estão nas instruções do agente


def _arrumar(texto: str) -> str:
    """A IA às vezes escreve "80.36" e usa hifens especiais."""
    return _DECIMAL_COM_PONTO.sub(r"\1,\2", re.sub("[\u2010-\u2015]", "-", texto))


def _numeros_dos_dados(valor) -> Iterable[float]:
    match valor:
        case bool() | None:
            return
        case int() | float():
            yield abs(valor)
            if abs(valor) <= 1:
                yield abs(valor) * 100  # 0,25 pode ser escrito como 25%
        case str():
            yield from (n for _, n, _ in ler_numeros(_arrumar(valor)))
        case Mapping():
            for v in valor.values():
                yield from _numeros_dos_dados(v)
        case list() | tuple():
            for v in valor:
                yield from _numeros_dos_dados(v)


def fora_dos_dados(justificativa: str, *dados) -> list[str]:
    """Os números escritos que não estão em ``dados``, nem arredondados, na ordem em que aparecem."""
    conhecidos = [*DAS_REGRAS, *_numeros_dos_dados(dados)]
    texto = _PASSOS.sub(" ", _arrumar(justificativa))
    soltos = []
    for escrito, n, folga in ler_numeros(texto):
        if n >= 100 and n % 10 == 0:
            folga = max(folga, 5)  # "170 por semana" para 168
        if not any(abs(n - c) <= folga + 1e-9 for c in conhecidos):
            soltos.append(escrito)
    return list(dict.fromkeys(soltos))
