"""Uma interface única para qualquer modelo de IA.

Groq, OpenAI, OpenRouter, Ollama e outros aceitam o mesmo formato de chamada.
Trocar de provedor é mudar três variáveis de ambiente, sem mexer no código.
"""

import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Protocol

TENTAR_DE_NOVO = {408, 429, 500, 502, 503, 504}
FALHAS_DO_MODELO = (b"json_validate_failed", b"model called a tool")  # JSON inválido ou formato de ferramenta
TEMPERATURA_AO_REPETIR = 0.4
ESPERA_MAXIMA = 90  # segundos; acima disso o limite é diário e não adianta insistir


class ErroDoModelo(RuntimeError):
    """O modelo não respondeu ou respondeu fora do formato."""


class LimiteAtingido(ErroDoModelo):
    """A cota do provedor acabou por um bom tempo. Insistir só gasta mais cota."""


@dataclass
class Uso:
    chamadas: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0


class Modelo(Protocol):
    nome: str

    def responder_json(self, instrucoes: str, conteudo: str) -> dict: ...


@dataclass
class ModeloHTTP:
    """Provedor que segue o formato de chat da OpenAI."""

    url: str
    nome: str
    chave: str = field(repr=False)  # nunca aparece em log
    tempo_limite: float = 60
    tentativas: int = 6
    esperar: Callable[[float], None] = time.sleep
    uso: Uso = field(default_factory=Uso)

    def responder_json(self, instrucoes: str, conteudo: str) -> dict:
        corpo = {
            "model": self.nome,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": instrucoes}, {"role": "user", "content": conteudo}],
        }
        resposta = self._enviar(corpo)
        gasto = resposta.get("usage") or {}
        self.uso.chamadas += 1
        self.uso.tokens_entrada += gasto.get("prompt_tokens", 0)
        self.uso.tokens_saida += gasto.get("completion_tokens", 0)
        try:
            objeto = json.loads(resposta["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError, ValueError) as erro:
            raise ErroDoModelo("O modelo não respondeu em JSON") from erro
        if not isinstance(objeto, dict):
            raise ErroDoModelo("O modelo não respondeu com um objeto JSON")
        return objeto

    def _enviar(self, corpo: dict) -> dict:
        motivo = ""
        for tentativa in range(self.tentativas):
            pedido = urllib.request.Request(
                self.url.rstrip("/") + "/chat/completions",
                json.dumps(corpo).encode(),
                {"Authorization": f"Bearer {self.chave}", "Content-Type": "application/json", "User-Agent": "govigia/0.1"},
            )
            espera = 2.0**tentativa
            try:
                with urllib.request.urlopen(pedido, timeout=self.tempo_limite) as resposta:
                    return json.load(resposta)
            except urllib.error.HTTPError as erro:
                corpo_do_erro = erro.read()
                motivo = f"erro {erro.code}"
                # O Groq também responde 400 quando a falha é do modelo, não do pedido.
                falha_do_modelo = erro.code == 400 and any(f in corpo_do_erro for f in FALHAS_DO_MODELO)
                if erro.code == 400:
                    motivo += self._explicacao(corpo_do_erro)
                if falha_do_modelo:
                    # Repetir igual tende a falhar igual. Um pouco de variação muda a resposta.
                    corpo = corpo | {"temperature": TEMPERATURA_AO_REPETIR}
                if erro.code not in TENTAR_DE_NOVO and not falha_do_modelo:
                    raise ErroDoModelo(f"O provedor recusou a chamada ({motivo})") from None
                espera = _segundos(erro.headers.get("retry-after") or _espera_no_corpo(corpo_do_erro), espera)
                if erro.code == 429 and b"PerDay" in corpo_do_erro:  # o Gemini sugere segundos até quando a cota é do dia
                    raise LimiteAtingido(f"Limite de uso de {self.nome} (por dia): volta à meia-noite do Pacífico") from None
                if erro.code == 429 and espera > ESPERA_MAXIMA:
                    raise LimiteAtingido(
                        f"Limite de uso de {self.nome}{_qual_limite(corpo_do_erro)}: libera em {espera / 60:.0f} min"
                    ) from None
            except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as erro:
                motivo = type(erro).__name__
            if tentativa + 1 < self.tentativas:
                self.esperar(min(espera, ESPERA_MAXIMA))
        raise ErroDoModelo(f"O modelo não respondeu após {self.tentativas} tentativas ({motivo})")

    def _explicacao(self, corpo: bytes) -> str:
        """O motivo dado pelo provedor, sem a chave. Sem ele, um pedido malfeito é difícil de corrigir."""
        try:
            lido = json.loads(corpo)
            mensagem = str((lido[0] if isinstance(lido, list) else lido)["error"]["message"])  # o Gemini manda uma lista
        except (KeyError, IndexError, TypeError, ValueError):
            return ""
        return f": {mensagem.replace(self.chave, '[CHAVE]')[:300]}"


def _qual_limite(corpo: bytes) -> str:
    """Se acabaram as chamadas ou os tokens, do minuto ou do dia. O resto da mensagem cita a conta e fica de fora."""
    achado = re.search(rb"on (tokens|requests) per (minute|day)[^:]*: Limit (\d+), Used (\d+)", corpo)
    if not achado:
        return ""
    o_que, periodo, limite, usado = (parte.decode() for parte in achado.groups())
    nomes = {"tokens": "tokens", "requests": "chamadas", "minute": "minuto", "day": "dia"}
    return f" ({nomes[o_que]} por {nomes[periodo]}, {usado} de {limite})"


def _espera_no_corpo(corpo: bytes) -> str | None:
    """O Gemini não usa o cabeçalho ``retry-after``: diz a espera no corpo do erro."""
    achado = re.search(rb'"retryDelay":\s*"([\d.]+)s"', corpo)
    return achado.group(1).decode() if achado else None


def _segundos(valor: str | None, padrao: float) -> float:
    try:
        return float(valor) + 0.5
    except (TypeError, ValueError):
        return padrao


def modelo_do_assistente(ambiente: Mapping[str, str] = os.environ) -> list[ModeloHTTP]:
    """O assistente de perguntas tem provedor e chave próprios, para não gastar a cota do comprador."""
    valores = [ambiente.get(f"GOVIGIA_ASSISTENTE_{v}") for v in ("URL", "MODELO", "CHAVE")]
    return [ModeloHTTP(*valores)] if all(valores) else []


def modelos_do_ambiente(ambiente: Mapping[str, str] = os.environ, *, do_agente: bool = False) -> list[ModeloHTTP]:
    """O modelo principal e, se configurado, o reserva no mesmo provedor.

    O agente pode ter um modelo próprio, que passa na frente dos outros.
    """
    faltam = [v for v in ("GOVIGIA_IA_URL", "GOVIGIA_IA_MODELO", "GOVIGIA_IA_CHAVE") if not ambiente.get(v)]
    if faltam:
        raise ErroDoModelo(f"Defina as variáveis de ambiente: {', '.join(faltam)}")
    nomes = [ambiente["GOVIGIA_IA_MODELO"], ambiente.get("GOVIGIA_IA_MODELO_RESERVA")]
    if do_agente:
        nomes = list(dict.fromkeys([ambiente.get("GOVIGIA_IA_MODELO_AGENTE"), *nomes]))
    return [ModeloHTTP(ambiente["GOVIGIA_IA_URL"], nome, ambiente["GOVIGIA_IA_CHAVE"]) for nome in nomes if nome]
