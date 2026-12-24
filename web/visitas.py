"""O link público: cada visitante tem a própria cópia das decisões, guardada no navegador dele.

O servidor não guarda nada: em cada pedido, o navegador manda o que mudou e recebe de volta o que mudou.
Como o que vem do navegador não é confiável, o texto vai com um selo que só o servidor sabe fazer.
Sem o selo certo, ele nem é lido.
"""

import base64
import hashlib
import hmac
import json
import zlib

from agente.registro import Registro

TAMANHO_MAXIMO = 400_000  # caracteres; responder tudo ocupa muito menos que isso


class SemSegredo(RuntimeError):
    """Falta a variável que faz o selo."""


class Visitas:
    def __init__(self, inicial: Registro, segredo: str | None):
        self.inicial = inicial.copiar()
        conteudo = json.dumps(self.inicial.itens(), ensure_ascii=False, sort_keys=True).encode()
        # As decisões iniciais entram no selo: uma cópia feita sobre outras decisões deixa de valer.
        self._chave = hashlib.sha256(segredo.encode() + hashlib.sha256(conteudo).digest()).digest() if segredo else None

    def abrir(self, estado: str | None) -> Registro | None:
        """A cópia do visitante. ``None``: o que o navegador mandou não vale para esta versão."""
        if not estado:
            return self.inicial.copiar()
        mudancas = self._ler("visita", estado)
        return None if mudancas is None else self.inicial.com_mudancas(mudancas)

    def fechar(self, registro: Registro) -> str | None:
        """O que o navegador precisa guardar. ``None``: nada mudou."""
        mudancas = registro.mudancas(self.inicial)
        return self._selar("visita", mudancas) if any(mudancas.values()) else None

    def selar_troca(self, sku: str, decisoes: list[dict]) -> str:
        """A investigação nova. Vai separada porque o visitante pode responder outros casos enquanto a IA trabalha."""
        return self._selar("troca", {"sku": sku, "decisoes": decisoes})

    def trocar(self, registro: Registro, troca: str) -> bool | None:
        """``False``: a pessoa já respondeu o caso, e a resposta dela vale mais. ``None``: a troca não é deste servidor."""
        lida = self._ler("troca", troca)
        return None if lida is None else registro.trocar(lida["sku"], lida["decisoes"])

    def _assinar(self, tipo: str, corpo: bytes) -> bytes:
        if self._chave is None:
            raise SemSegredo("Falta configurar GOVIGIA_SEGREDO no servidor.")
        return hmac.digest(self._chave, tipo.encode() + b":" + corpo, "sha256")

    def _selar(self, tipo: str, dados: dict) -> str:
        corpo = zlib.compress(json.dumps(dados, ensure_ascii=False).encode())
        return base64.urlsafe_b64encode(self._assinar(tipo, corpo) + corpo).decode()

    def _ler(self, tipo: str, texto: str) -> dict | None:
        try:
            tudo = base64.urlsafe_b64decode(texto.encode())
        except ValueError:
            return None
        selo, corpo = tudo[:32], tudo[32:]
        if not hmac.compare_digest(selo, self._assinar(tipo, corpo)):  # confere antes de abrir
            return None
        return json.loads(zlib.decompress(corpo))
