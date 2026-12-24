"""Quantas investigações ao vivo ainda cabem no dia, e se a IA está livre. Uma por vez.

No computador, a conta fica na memória. No Vercel, cada pedido pode cair em um servidor diferente:
a conta precisa ficar fora, em um Redis com acesso por HTTP. Se ele não responder, a IA fica desligada.
"""

import json
import secrets
import time
import urllib.request
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from threading import Lock

POR_DIA = 10  # cada caso usa até 8 chamadas, e o plano gratuito do Groq dá 100 por dia
VALIDADE = 300  # segundos; se o servidor cair no meio, a IA volta a ficar livre sozinha
OCUPADA = "A IA está com outro caso agora. Tente de novo em alguns minutos."
ACABOU = "O limite de uso da IA acabou por hoje. As decisões gravadas continuam aqui."
FORA_DO_AR = "A IA ao vivo não está disponível agora. As decisões gravadas continuam aqui."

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

    def __init__(self, por_dia: int = POR_DIA, dia: Callable[[], date] = hoje):
        self._por_dia, self._hoje, self._dia, self._usadas, self._dona = por_dia, dia, dia(), 0, None
        self._tranca = Lock()

    def restam(self) -> int:
        if self._hoje() != self._dia:
            self._dia, self._usadas = self._hoje(), 0
        return max(self._por_dia - self._usadas, 0)

    def reservar(self) -> str:
        with self._tranca:
            if self._dona:
                raise NaoPode(OCUPADA)
            if not self.restam():
                raise NaoPode(ACABOU)
            self._usadas += 1
            self._dona = secrets.token_hex(8)
            return self._dona

    def soltar(self, ficha: str) -> None:
        with self._tranca:
            if self._dona == ficha:
                self._dona = None


class CotaRedis:
    """Para vários servidores. Usa o acesso por HTTP do Upstash, sem biblioteca a mais."""

    def __init__(self, url: str, token: str, por_dia: int = POR_DIA, dia: Callable[[], date] = hoje, relogio: Callable[[], float] = time.monotonic):
        if not url.startswith("https://"):
            raise ValueError("O endereço do Redis precisa começar com https://")
        self._url, self._token, self._por_dia, self._hoje, self._relogio = url, token, por_dia, dia, relogio
        self._lido: tuple[float, date, int] | None = None

    def _pedir(self, *comando) -> object:
        pedido = urllib.request.Request(
            self._url, json.dumps([str(c) for c in comando]).encode(),
            {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json", "User-Agent": "govigia/0.1"},
        )
        with urllib.request.urlopen(pedido, timeout=5) as resposta:
            return json.load(resposta)["result"]

    def _do_dia(self) -> str:
        return f"govigia:investigacoes:{self._hoje()}"

    def restam(self) -> int | None:
        """``None``: não deu para saber. Lê no máximo a cada 30 segundos."""
        agora, dia = self._relogio(), self._hoje()
        if self._lido and self._lido[1] == dia and agora - self._lido[0] < 30:
            return self._lido[2]
        try:
            restam = max(self._por_dia - int(self._pedir("GET", self._do_dia()) or 0), 0)
        except (OSError, ValueError, KeyError, TypeError) as erro:
            print(f"O Redis não respondeu: {type(erro).__name__}")
            return None
        self._lido = agora, dia, restam
        return restam

    def reservar(self) -> str:
        ficha = secrets.token_hex(8)
        try:
            n = int(self._pedir("EVAL", RESERVAR, 2, "govigia:ocupada", self._do_dia(), ficha, self._por_dia, VALIDADE))
        except (OSError, ValueError, KeyError, TypeError) as erro:
            print(f"O Redis não respondeu: {type(erro).__name__}")
            raise NaoPode(FORA_DO_AR) from None
        self._lido = None
        if n < 0:
            raise NaoPode(OCUPADA if n == -1 else ACABOU)
        return ficha

    def soltar(self, ficha: str) -> None:
        try:
            self._pedir("EVAL", SOLTAR, 1, "govigia:ocupada", ficha)
        except (OSError, ValueError, KeyError, TypeError) as erro:  # a validade solta sozinha
            print(f"O Redis não respondeu: {type(erro).__name__}")


def cota_do_ambiente(ambiente: Mapping[str, str]) -> CotaLocal | CotaRedis | None:
    """``None``: no Vercel sem Redis não há como contar, então a IA ao vivo fica desligada."""
    url, token = (ambiente.get(f"KV_REST_API_{v}") or ambiente.get(f"UPSTASH_REDIS_REST_{v}") for v in ("URL", "TOKEN"))
    if url and token:
        return CotaRedis(url, token)
    return None if ambiente.get("VERCEL") else CotaLocal()
