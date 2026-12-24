"""A investigação ao vivo no link público: a IA real, com limite de uso e a chave só no servidor.

Se a IA não responder, a decisão gravada continua valendo, e a tela diz o que houve.
"""

import time
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from threading import Lock, Thread

from agente.rotina import trabalhar
from modelos import LimiteAtingido, Modelo
from web.decisoes import CONSULTAS
from web.painel import Painel
from web.visitas import Visita

POR_DIA = 10  # cada caso usa até 8 chamadas, e o plano gratuito do Groq dá 100 por dia
POR_VISITA = 2
TEMPO_MAXIMO = 300  # segundos
GRAVADA = "A decisão anterior continua valendo."


class NaoPode(RuntimeError):
    """O pedido não pode ser atendido agora. O texto vai para a tela."""


class _Narrado:
    """Repassa as perguntas ao modelo e anota cada passo para a tela."""

    def __init__(self, modelo: Modelo, passos: list[str], prazo: float):
        self.nome, self._modelo, self._passos, self._prazo = modelo.nome, modelo, passos, prazo

    def responder_json(self, instrucoes: str, conteudo: str) -> dict:
        if time.monotonic() > self._prazo:
            raise LimiteAtingido("A investigação passou do tempo")
        r = self._modelo.responder_json(instrucoes, conteudo)
        consulta = r.get("consulta")
        if r.get("decisao") is not None:
            self._passos.append("Propôs uma decisão")
        elif isinstance(consulta, str) and consulta in CONSULTAS:
            self._passos.append(f"Consultou: {CONSULTAS[consulta]}")
        return r


class AoVivo:
    def __init__(self, modelos: Sequence[Modelo], por_dia: int = POR_DIA, por_visita: int = POR_VISITA, hoje: Callable[[], date] = lambda: datetime.now(UTC).date()):
        self._modelos, self._por_dia, self._por_visita, self._hoje = list(modelos), por_dia, por_visita, hoje
        self._dia, self._usadas = hoje(), 0
        self._ocupado = False
        self._tranca = Lock()

    def restam(self, visita: Visita | None) -> int:
        if self._hoje() != self._dia:
            self._dia, self._usadas = self._hoje(), 0
        return max(min(self._por_dia - self._usadas, self._por_visita - (visita.investigacoes if visita else 0)), 0)

    def iniciar(self, painel: Painel, visita: Visita, sku: str) -> Thread:
        do_caso = [d for d in visita.registro.itens(sku) if d.get("origem") == "agente"]
        if not do_caso:
            raise NaoPode("Este produto não é um caso do agente")
        if any(d.get("respondido_por") for d in do_caso):
            raise NaoPode("Você já respondeu este caso. Recomece a demonstração para investigar de novo.")
        with self._tranca:
            if not self.restam(visita):
                raise NaoPode("O limite de uso da IA acabou por hoje. As decisões gravadas continuam aqui.")
            if self._ocupado:
                raise NaoPode("A IA está com outro caso agora. Tente de novo em dois minutos.")
            self._ocupado = True
            self._usadas += 1
            visita.investigacoes += 1
            visita.andamento = {"sku": sku, "estado": "rodando", "passos": []}
        tarefa = Thread(target=self._investigar, args=(painel, visita, sku, visita.andamento), daemon=True)
        tarefa.start()
        return tarefa

    def _investigar(self, painel: Painel, visita: Visita, sku: str, andamento: dict) -> None:
        prazo = time.monotonic() + TEMPO_MAXIMO
        modelos = [_Narrado(m, andamento["passos"], prazo) for m in self._modelos]
        original = visita.registro
        try:
            r = trabalhar(
                painel.base, painel.compras, painel.hoje, painel.fim, modelos, original.copiar(menos=sku), painel.queixas,
                painel.parametros, referencias=painel.referencias, refazer=sku,
            )
            if r.na_fila:
                fim = "falhou", f"A cota gratuita da IA acabou ou ela não respondeu. {GRAVADA}"
            elif not r.decisoes or r.decisoes[0]["status"] == "sem_decisao":
                fim = "falhou", f"A IA não chegou a uma decisão que passasse nas regras. {GRAVADA}"
            elif not original.trocar(sku, r.decisoes):
                fim = "falhou", "Você respondeu este caso enquanto a IA investigava. Sua resposta continua valendo."
            else:
                fim = "pronto", "A IA terminou. O cartão mostra a decisão nova."
        except Exception as erro:  # sem isto, a tela ficaria esperando para sempre
            print(f"Investigação ao vivo falhou: {type(erro).__name__}")
            fim = "falhou", f"A investigação falhou. {GRAVADA}"
        finally:
            self._ocupado = False
        andamento["estado"], andamento["mensagem"] = fim
