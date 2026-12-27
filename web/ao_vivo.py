"""A investigação ao vivo no link público: a IA real, com limite de uso e a chave só no servidor.

Tudo acontece dentro de um único pedido, que vai contando os passos: no Vercel, o servidor pode
desligar assim que a resposta termina. Se a IA não responder, a decisão anterior continua valendo.
"""

import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from queue import Empty, Queue
from threading import Thread

from agente.registro import Registro
from agente.rotina import trabalhar
from modelos import ErroDoModelo, LimiteAtingido, Modelo, ModeloHTTP, Uso
from web.aviso import Avisar, sem_aviso
from web.cota import CotaLocal, CotaRedis, NaoPode
from web.decisoes import CONSULTAS
from web.painel import Painel

POR_VISITA = 2  # contado no navegador: é uma cortesia entre visitantes. O limite que vale é o do dia
TEMPO_MAXIMO = 220  # segundos; o Vercel corta em 300, e a última chamada pode levar mais 60
PULSO = 10  # segundos sem novidade até mandar um sinal de vida
GRAVADA = "A decisão anterior continua valendo."
ONDE = "Investigação ao vivo"


class _Narrado:
    """Repassa as perguntas ao modelo e conta cada passo para a tela."""

    def __init__(self, modelo: Modelo, contar: Callable[[str], None], prazo: float):
        # Sem isto, a espera entre tentativas passaria do tempo do servidor.
        self._modelo = replace(modelo, esperar=self._esperar, uso=Uso()) if isinstance(modelo, ModeloHTTP) else modelo
        self.uso = getattr(self._modelo, "uso", None)  # só desta investigação, para não somar a de outro visitante
        self.nome, self._contar, self._prazo = modelo.nome, contar, prazo
        self.falha: ErroDoModelo | None = None

    def _esperar(self, segundos: float) -> None:
        if time.monotonic() + segundos > self._prazo:
            raise LimiteAtingido("A investigação passou do tempo")
        time.sleep(segundos)

    def responder_json(self, instrucoes: str, conteudo: str) -> dict:
        try:
            if time.monotonic() > self._prazo:
                raise LimiteAtingido("A investigação passou do tempo")
            r = self._modelo.responder_json(instrucoes, conteudo)
        except ErroDoModelo as erro:
            self.falha = erro
            raise
        consulta = r.get("consulta")
        if r.get("decisao") is not None:
            self._contar("Propôs uma decisão")
        elif isinstance(consulta, str) and consulta in CONSULTAS:
            self._contar(f"Consultou: {CONSULTAS[consulta]}")
        return r


class AoVivo:
    def __init__(self, modelos: Sequence[Modelo], cota: CotaLocal | CotaRedis, pulso: float = PULSO, avisar: Avisar = sem_aviso):
        self._modelos, self.cota, self._pulso, self._avisar = list(modelos), cota, pulso, avisar

    def investigar(self, painel: Painel, registro: Registro, sku: str) -> Iterator[dict]:
        """Confere na hora se pode. Depois conta: ``passo``, sinais de vida vazios e, no fim, ``fim`` com as decisões."""
        do_caso = [d for d in registro.itens(sku) if d.get("origem") == "agente"]
        if not do_caso:
            raise NaoPode("Este produto não é um caso do agente")
        if any(d.get("respondido_por") for d in do_caso):
            raise NaoPode("Você já respondeu este caso. Recomece a demonstração para investigar de novo.")
        ficha = self.cota.reservar()
        fila: Queue[dict] = Queue()

        def trabalho() -> None:
            try:
                fim = self._investigar(painel, registro, sku, lambda passo: fila.put({"passo": passo}))
            except Exception as erro:  # sem isto, a tela ficaria esperando para sempre
                print(f"Investigação ao vivo falhou: {type(erro).__name__}")
                self._avisar(ONDE, erro)
                fim = {"fim": "falhou", "mensagem": f"A investigação falhou. {GRAVADA}"}
            self.cota.soltar(ficha)
            fila.put(fim)

        Thread(target=trabalho, daemon=True).start()
        return self._contar(fila)

    def _contar(self, fila: Queue) -> Iterator[dict]:
        while True:
            try:
                novidade = fila.get(timeout=self._pulso)
            except Empty:
                novidade = {}
            yield novidade
            if "fim" in novidade:
                return

    def _investigar(self, painel: Painel, registro: Registro, sku: str, contar: Callable[[str], None]) -> dict:
        prazo = time.monotonic() + TEMPO_MAXIMO
        modelos = [_Narrado(m, contar, prazo) for m in self._modelos]
        r = trabalhar(
            painel.base, painel.compras, painel.hoje, painel.fim, modelos,
            registro.copiar(menos=sku), painel.queixas, painel.parametros, referencias=painel.referencias, refazer=sku,
        )
        if r.na_fila:
            self._avisar(ONDE, next((m.falha for m in modelos if m.falha), "a IA não respondeu"))
            return {"fim": "falhou", "mensagem": f"A cota gratuita da IA acabou ou ela não respondeu. {GRAVADA}"}
        if not r.decisoes or r.decisoes[0]["status"] == "sem_decisao":
            self._avisar(ONDE, "a IA não chegou a uma decisão que passasse nas regras")
            return {"fim": "falhou", "mensagem": f"O agente não chegou a uma decisão que passasse nas regras. {GRAVADA}"}
        return {"fim": "pronto", "decisoes": r.decisoes}
