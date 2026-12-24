"""O link público: cada visitante tem a própria cópia das decisões, só na memória.

Sem isto, um visitante veria e mudaria as respostas do outro. Nada é gravado em disco.
"""

import secrets
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock

from agente.registro import Registro

HORAS = 2


class MuitasVisitas(RuntimeError):
    """Visitas novas demais em pouco tempo."""


@dataclass
class Visita:
    id: str
    registro: Registro
    vista_em: float
    investigacoes: int = 0
    andamento: dict | None = None  # a investigação ao vivo: sku, estado e passos


class Visitas:
    def __init__(self, inicial: Registro, maximo: int = 500, novas_por_minuto: int = 60, relogio: Callable[[], float] = time.monotonic):
        self.inicial = inicial.copiar()
        self._maximo, self._novas_por_minuto, self._relogio = maximo, novas_por_minuto, relogio
        self._visitas: OrderedDict[str, Visita] = OrderedDict()  # da mais antiga à mais recente
        self._novas: deque[float] = deque()
        self._tranca = Lock()

    def abrir(self, id_: str | None) -> Visita | None:
        with self._tranca:
            self._limpar()
            visita = self._visitas.get(id_ or "")
            if visita:
                visita.vista_em = self._relogio()
                self._visitas.move_to_end(visita.id)
            return visita

    def criar(self) -> Visita:
        """Só quem responde ou chama a IA ganha uma cópia. Quem só olha não ocupa memória."""
        with self._tranca:
            self._limpar()
            agora = self._relogio()
            while self._novas and agora - self._novas[0] >= 60:
                self._novas.popleft()
            if len(self._novas) >= self._novas_por_minuto:
                raise MuitasVisitas("Há muita gente entrando agora. Tente de novo em um minuto.")
            self._novas.append(agora)
            visita = Visita(secrets.token_urlsafe(24), self.inicial.copiar(), agora)
            self._visitas[visita.id] = visita
            if len(self._visitas) > self._maximo:
                self._visitas.popitem(last=False)
            return visita

    def recomecar(self, visita: Visita) -> None:
        """Volta às decisões iniciais. O que já foi usado da IA continua contando."""
        visita.registro, visita.andamento = self.inicial.copiar(), None

    def _limpar(self) -> None:
        limite = self._relogio() - HORAS * 3600
        while self._visitas and next(iter(self._visitas.values())).vista_em < limite:
            self._visitas.popitem(last=False)
