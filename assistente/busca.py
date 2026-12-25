"""Acha no manual a pergunta que a pessoa quis fazer. É comparação de palavras, sem IA.

Só responde quando a semelhança é grande. Na dúvida, devolve sugestões: uma resposta certa para outra pergunta engana mais do que nenhuma.
"""

import re
import unicodedata
from collections import Counter
from collections.abc import Collection
from math import log

from assistente.manual import TOPICOS, Topico

BASTA = 0.72  # de 0 a 1; medido em testes/test_assistente.py com perguntas escritas de outro jeito
SUGERE = 0.25
VAZIAS = set(
    "a o as os um uma uns umas de do da dos das em no na nos nas e ou que qual quais para por pra pro com sem se eu me meu minha voce voces isso isto esse essa esta "
    "este tem ter ser sao foi e' ja la ao aos como quando onde porque algum alguma alguns algumas mais muito sobre posso pode preciso quero saber dizer favor".split()
)
IGUAIS = {"promocao": "desconto", "liquidacao": "desconto", "liquidar": "desconto", "encalhado": "parado", "dinheiro": "orcamento", "verba": "orcamento", "robo": "ia", "queixa": "reclamacao", "queixas": "reclamacao"}


def simples(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sem_acento if not unicodedata.combining(c))


def palavras(texto: str) -> set[str]:
    """As palavras que importam, sem o final, para "compra" e "compras" valerem o mesmo."""
    achadas = re.findall(r"[a-z0-9]+", simples(texto))
    uteis = [IGUAIS.get(p, p) for p in achadas if p not in VAZIAS] or achadas
    return {p[:6].rstrip("s") or p for p in uteis}


_FRASES = [(t, palavras(f)) for t in TOPICOS for f in (t.pergunta, *t.outras)]
_CONTAGEM = Counter(p for t in TOPICOS for p in set().union(*(q for d, q in _FRASES if d is t)))


def _peso(palavra: str) -> float:
    """Palavra que aparece em muitos tópicos diz pouco. A que não está no manual pesa bastante: a pergunta é sobre outra coisa."""
    return log(1 + len(TOPICOS) / _CONTAGEM.get(palavra, 1))


def _semelhanca(a: set[str], b: set[str]) -> float:
    total = sum(map(_peso, a)) + sum(map(_peso, b))
    return 2 * sum(map(_peso, a & b)) / total if total else 0.0


def procurar(pergunta: str) -> list[tuple[float, Topico]]:
    """Os tópicos parecidos, do mais ao menos."""
    minhas = palavras(pergunta)
    notas: dict[str, tuple[float, Topico]] = {}
    for t, frase in _FRASES:
        nota = _semelhanca(minhas, frase)
        if nota > notas.get(t.id, (0.0, t))[0]:
            notas[t.id] = (nota, t)
    return sorted((n for n in notas.values() if n[0] >= SUGERE), key=lambda n: -n[0])


def resposta_pronta(pergunta: str, nomes: Collection[str] = ()) -> Topico | None:
    """``nomes``: palavras dos produtos da loja. Quem cita um produto quer saber dele, não do sistema."""
    if (palavras(pergunta) & set(nomes)) - set(_CONTAGEM):
        return None
    achados = procurar(pergunta)
    if not achados or achados[0][0] < BASTA:
        return None
    return achados[0][1]
