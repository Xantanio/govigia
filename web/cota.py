"""Quantas investigações ao vivo ainda cabem no dia, e se a IA está livre. Uma por vez.

No computador, a conta fica na memória. No Vercel, cada pedido pode cair em um servidor diferente:
a conta precisa ficar fora, em um Redis com acesso por HTTP. Se ele não responder, a IA fica desligada.
"""

import json
import secrets
import time
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from threading import Lock

POR_DIA = 10  # cada caso usa até 8 chamadas, e o plano gratuito do Groq dá 100 por dia
VALIDADE = 300
OCUPADA = "A IA está com outro caso agora. Tente de novo em alguns minutos."
ACABOU = "O limite de uso da IA acabou por hoje. As decisões gravadas continuam aqui."
FORA_DO_AR = "A IA ao vivo não está disponível agora. As decisões gravadas continuam aqui."


@dataclass(frozen=True)
class Regra:
    """Um uso da IA, com a conta do dia separada das outras."""

    nome: str
    por_dia: int
    ocupada: str
    acabou: str
    fora_do_ar: str
    validade: int  # segundos; se o servidor cair no meio, a IA volta a ficar livre sozinha


INVESTIGACOES = Regra("investigacoes", POR_DIA, OCUPADA, ACABOU, FORA_DO_AR, VALIDADE)
PERGUNTAS = Regra(
    "perguntas", 20, "A IA está respondendo outra pessoa. Tente de novo em alguns segundos.",
    "As perguntas com IA acabaram por hoje.", "A IA não está disponível agora.", 90,
)
MENSAGENS = Regra(
    "mensagens", 20, "A IA está escrevendo para outra pessoa.",
    "As mensagens com IA acabaram por hoje.", "A IA não está disponível agora.", 60,
)

# Conferir e anotar de uma vez só: dois visitantes no mesmo instante não passam os dois.
RESERVAR = """
if redis.call('EXISTS', KEYS[1]) == 1 then return -1 end
if tonumber(redis.call('GET', KEYS[2]) or '0') >= tonumber(ARGV[2]) then return -2 end
redis.call('SET', KEYS[1], ARGV[1], 'EX', ARGV[3])
local n = redis.call('INCR', KEYS[2])
redis.call('EXPIRE', KEYS[2], 172800)
return n
"""
SOLTAR = "if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end return 0"


class NaoPode(RuntimeError):
    """O pedido não pode ser atendido agora. O texto vai para a tela."""


def hoje() -> date:
    return datetime.now(UTC).date()


class CotaLocal:
    """Para um servidor só, como o do computador."""

    def __init__(self, por_dia: int | None = None, dia: Callable[[], date] = hoje, regra: Regra = INVESTIGACOES):
        self._regra, self._por_dia = regra, regra.por_dia if por_dia is None else por_dia
        self._hoje, self._dia, self._usadas, self._dona = dia, dia(), 0, None
        self._tranca = Lock()

    def restam(self) -> int:
        if self._hoje() != self._dia:
            self._dia, self._usadas = self._hoje(), 0
        return max(self._por_dia - self._usadas, 0)

    def reservar(self) -> str:
        with self._tranca:
            if self._dona:
                raise NaoPode(self._regra.ocupada)
            if not self.restam():
                raise NaoPode(self._regra.acabou)
            self._usadas += 1
            self._dona = secrets.token_hex(8)
            return self._dona

    def soltar(self, ficha: str) -> None:
        with self._tranca:
            if self._dona == ficha:
                self._dona = None


class CotaRedis:
    """Para vários servidores. Usa o acesso por HTTP do Upstash, sem biblioteca a mais."""

    def __init__(self, url: str, token: str, por_dia: int | None = None, dia: Callable[[], date] = hoje, relogio: Callable[[], float] = time.monotonic, regra: Regra = INVESTIGACOES):
        if not url.startswith("https://"):
            raise ValueError("O endereço do Redis precisa começar com https://")
        self._url, self._token, self._hoje, self._relogio = url, token, dia, relogio
        self._regra, self._por_dia = regra, regra.por_dia if por_dia is None else por_dia
        self._ocupada = "govigia:ocupada" if regra is INVESTIGACOES else f"govigia:ocupada:{regra.nome}"
        self._lido: tuple[float, date, int] | None = None
        self.avisar: Callable[[str, str], None] | None = None  # sem o Redis, a IA fica desligada, e o visitante só nota que o botão sumiu

    def _sem_resposta(self, erro: Exception) -> None:
        print(f"O Redis não respondeu: {type(erro).__name__}")
        if self.avisar:
            self.avisar("Contagem de uso da IA", "o Redis não respondeu, e a IA fica desligada até ele voltar")

    def primeira_vez(self, assunto: str, segundos: int) -> bool:
        """Se ninguém anotou este assunto no período. Vale para todos os servidores. Sem resposta, conta como primeira."""
        try:
            return self._pedir("SET", f"govigia:aviso:{assunto}", 1, "NX", "EX", segundos) == "OK"
        except (OSError, ValueError, KeyError, TypeError):
            return True

    def _pedir(self, *comando) -> object:
        pedido = urllib.request.Request(
            self._url, json.dumps([str(c) for c in comando]).encode(),
            {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json", "User-Agent": "govigia/0.1"},
        )
        with urllib.request.urlopen(pedido, timeout=5) as resposta:
            return json.load(resposta)["result"]

    def _do_dia(self) -> str:
        return f"govigia:{self._regra.nome}:{self._hoje()}"

    def restam(self) -> int | None:
        """``None``: não deu para saber. Lê no máximo a cada 30 segundos."""
        agora, dia = self._relogio(), self._hoje()
        if self._lido and self._lido[1] == dia and agora - self._lido[0] < 30:
            return self._lido[2]
        try:
            restam = max(self._por_dia - int(self._pedir("GET", self._do_dia()) or 0), 0)
        except (OSError, ValueError, KeyError, TypeError) as erro:
            self._sem_resposta(erro)
            return None
        self._lido = agora, dia, restam
        return restam

    def reservar(self) -> str:
        ficha = secrets.token_hex(8)
        try:
            n = int(self._pedir("EVAL", RESERVAR, 2, self._ocupada, self._do_dia(), ficha, self._por_dia, self._regra.validade))
        except (OSError, ValueError, KeyError, TypeError) as erro:
            self._sem_resposta(erro)
            raise NaoPode(self._regra.fora_do_ar) from None
        self._lido = None
        if n < 0:
            raise NaoPode(self._regra.ocupada if n == -1 else self._regra.acabou)
        return ficha

    def soltar(self, ficha: str) -> None:
        try:
            self._pedir("EVAL", SOLTAR, 1, self._ocupada, ficha)
        except (OSError, ValueError, KeyError, TypeError) as erro:  # a validade solta sozinha
            self._sem_resposta(erro)


def cota_do_ambiente(ambiente: Mapping[str, str], regra: Regra = INVESTIGACOES) -> CotaLocal | CotaRedis | None:
    """``None``: no Vercel sem Redis não há como contar, então a IA ao vivo fica desligada."""
    url, token = (ambiente.get(f"KV_REST_API_{v}") or ambiente.get(f"UPSTASH_REDIS_REST_{v}") for v in ("URL", "TOKEN"))
    if url and token:
        return CotaRedis(url, token, regra=regra)
    return None if ambiente.get("VERCEL") else CotaLocal(regra=regra)
