"""Avisa quem cuida do site quando a IA falha, em um canal do Slack.

O visitante não percebe a falha: vê a decisão gravada, o manual ou o texto padrão. Sem o aviso, ninguém saberia.
O texto diz só onde e por quê: nunca a chave, o que o visitante escreveu ou a resposta do provedor.

Uso: python -m web.aviso   pede o endereço do canal, sem mostrar nem guardar, e manda um aviso de teste
"""

import json
import re
import sys
import time
import urllib.request
from collections.abc import Callable, Mapping
from getpass import getpass
from threading import Lock
from urllib.parse import urlsplit

from modelos import LimiteAtingido

SILENCIO = 6 * 3600  # segundos: a mesma falha no mesmo lugar avisa uma vez neste período
SILENCIO_DA_COTA = 24 * 3600  # a cota gratuita acabar é esperado, e ela volta no dia seguinte
ESPERA = 3
SERVIDOR = "hooks.slack.com"

Avisar = Callable[[str, Exception | str], None]


def sem_aviso(onde: str, falha: Exception | str) -> None:
    """Para quando não há canal configurado."""


def motivo(falha: Exception | str) -> str:
    """Só textos nossos. A mensagem do erro pode trazer a resposta do provedor, então dela sai no máximo o código."""
    if isinstance(falha, str):
        return falha
    if isinstance(falha, LimiteAtingido):
        return "passou do tempo" if "passou do tempo" in str(falha) else "a cota gratuita acabou"
    codigo = re.search(r"\berro (\d{3})\b", str(falha))
    return f"o provedor respondeu com erro {codigo.group(1)}" if codigo else f"erro do tipo {type(falha).__name__}"


class Aviso:
    """``primeira_vez``: confere em um lugar comum a todos os servidores se a falha já foi avisada."""

    def __init__(self, url: str, primeira_vez: Callable[[str, int], bool] | None = None, relogio: Callable[[], float] = time.monotonic):
        partes = urlsplit(url)
        if partes.scheme != "https" or partes.hostname != SERVIDOR:
            raise ValueError("O endereço precisa começar com https://hooks.slack.com/")
        self._url = url
        self._primeira_vez, self._relogio = primeira_vez, relogio
        self._calado_ate: dict[str, float] = {}
        self._tranca = Lock()

    def __call__(self, onde: str, falha: Exception | str) -> None:
        """Nunca levanta erro: a tela do visitante não pode cair por causa do aviso."""
        try:
            por_que = motivo(falha)
            da_cota = "cota" in por_que
            silencio = SILENCIO_DA_COTA if da_cota else SILENCIO
            if not self._pode(f"{onde}:{por_que}", silencio):
                return
            titulo = "Sem defeito, só para você saber" if da_cota else "A IA falhou no site"
            self.mandar(f"GoVigIA. {titulo}.\nOnde: {onde}.\nMotivo: {por_que}.\nO site continua no ar. Se isso se repetir, não aviso de novo por {silencio // 3600} horas.")
        except Exception as erro:
            print(f"O aviso não saiu: {type(erro).__name__}")

    def _pode(self, assunto: str, silencio: int) -> bool:
        with self._tranca:
            agora = self._relogio()
            if agora < self._calado_ate.get(assunto, agora):
                return False
            self._calado_ate[assunto] = agora + silencio
        return self._primeira_vez is None or self._primeira_vez(assunto, silencio)

    def mandar(self, texto: str) -> None:
        pedido = urllib.request.Request(
            self._url, json.dumps({"text": texto}).encode(),
            {"Content-Type": "application/json", "User-Agent": "govigia/0.1"},
        )
        with urllib.request.urlopen(pedido, timeout=ESPERA):
            pass


def aviso_do_ambiente(ambiente: Mapping[str, str], primeira_vez: Callable[[str, int], bool] | None = None) -> Avisar:
    url = ambiente.get("GOVIGIA_AVISO_URL")
    if not url:
        print("Sem GOVIGIA_AVISO_URL: ninguém é avisado se a IA falhar.")
        return sem_aviso
    try:
        aviso = Aviso(url.strip(), primeira_vez)
        print("Aviso de falha ligado: vai para o Slack.")
        return aviso
    except ValueError as erro:  # sem mostrar o endereço, que vale como uma senha
        print(f"GOVIGIA_AVISO_URL: {erro}")
        return sem_aviso


if __name__ == "__main__":
    # Pedido com getpass, para o endereço não ficar na tela nem no histórico do terminal.
    try:
        Aviso(getpass("Cole o endereço do Slack e aperte Enter (ele não aparece): ").strip()).mandar(
            "GoVigIA. Teste: os avisos de falha da IA vão chegar aqui."
        )
    except ValueError as erro:
        sys.exit(str(erro))
    except OSError as erro:  # sem o texto do erro, que pode trazer o endereço
        sys.exit(f"O Slack não recebeu o aviso ({getattr(erro, 'code', type(erro).__name__)}). Confira se copiou o endereço inteiro.")
    print("Aviso de teste enviado. Veja no canal do Slack.")
