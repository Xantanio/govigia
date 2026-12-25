"""O ciclo do agente: pensa, consulta, observa e decide.

O modelo escolhe o próximo passo. O código garante o mínimo: ninguém decide sem
investigar, toda decisão cita o que a sustenta e nada passa sem o validador.
"""

import json
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from agente.prompt import INSTRUCOES, VERSAO, montar_conteudo
from agente.triagem import PEDIDO_ATRASADO, RECLAMACOES, RECLAMACOES_RECENTES, VENDA_MUDOU
from ferramentas import ErroDeFerramenta, Ferramenta
from modelos import ErroDoModelo, LimiteAtingido, Modelo
from validador import Acao, AcaoInvalida, Nivel, Veredito, conferir_conjunto

MAXIMO_DE_RESPOSTAS = 8
TAMANHO_DO_PEDIDO = 300
# O que cada sinal obriga a consultar e citar. Sem isto, o agente pode decidir sem olhar o motivo do caso.
OBRIGATORIAS = {
    RECLAMACOES: ("reclamacoes",), RECLAMACOES_RECENTES: ("reclamacoes",), VENDA_MUDOU: ("vendas", "estoque"),
    PEDIDO_ATRASADO: ("fornecedor",),
}
CAMPOS = {
    "comprar": ("lotes",), "segurar": ("dias",), "liquidar": ("unidades", "desconto"), "avisar_fornecedor": ("mensagem",),
}


class IAIndisponivel(RuntimeError):
    """Nenhum modelo respondeu. O caso continua na fila, e o que já foi feito fica para o log."""

    def __init__(self, mensagem: str, passos: Sequence[dict] = (), execucao: Mapping | None = None):
        super().__init__(mensagem)
        self.passos, self.execucao = list(passos), dict(execucao or {})


class DecisaoInvalida(ValueError):
    """A decisão não cumpre as regras. O agente recebe o motivo."""


@dataclass(frozen=True)
class Investigacao:
    acoes: tuple[tuple[Acao, Veredito], ...] = ()  # vazia: o agente não chegou a uma decisão válida
    justificativa: str = ""
    evidencias: tuple[str, ...] = ()
    passos: list[dict] = field(default_factory=list)
    modelo: str = ""
    execucao: dict = field(default_factory=dict)  # para o log. O modelo não vê: vai fora dos passos

    @property
    def decidiu(self) -> bool:
        return bool(self.acoes)


class Investigador:
    def __init__(self, modelos: Sequence[Modelo], maximo: int = MAXIMO_DE_RESPOSTAS):
        self._modelos = list(modelos)
        self._maximo = maximo

    def _perguntar(self, conteudo: str, passos: list[dict], execucao: dict) -> tuple[dict, str]:
        """Usa o primeiro modelo que responder. Quem ficou sem cota não é chamado de novo."""
        for modelo in list(self._modelos):
            try:
                with _medir(modelo, len(passos) + 1, execucao):
                    return modelo.responder_json(INSTRUCOES, conteudo), modelo.nome
            except LimiteAtingido:
                self._modelos.remove(modelo)
            except ErroDoModelo:
                continue
        raise IAIndisponivel("Nenhum modelo de IA respondeu", passos, execucao)

    def investigar(
        self, caso: Mapping, ferramentas: Mapping[str, Ferramenta], validar: Callable[[Acao], Veredito]
    ) -> Investigacao:
        passos: list[dict] = []
        execucao: dict = {"chamadas": []}
        nome = ""
        for feitos in range(self._maximo):
            resposta, nome = self._perguntar(montar_conteudo(caso, ferramentas, passos, self._maximo - feitos), passos, execucao)
            passo: dict = {"passo": len(passos) + 1, "pensamento": str(resposta.get("pensamento", ""))[:500]}
            passos.append(passo)
            try:
                if resposta.get("decisao") is not None:
                    passo["decisao"] = resposta["decisao"]
                    acoes, justificativa, evidencias = _conferir(resposta["decisao"], caso, passos, validar)
                    return Investigacao(acoes, justificativa, evidencias, passos, nome, execucao)
                _consultar(resposta, ferramentas, passos)
            except (DecisaoInvalida, AcaoInvalida, ErroDeFerramenta) as erro:
                passo["erro"] = str(erro)
                if "decisao" not in passo:
                    pedido = {c: resposta.get(c) for c in ("consulta", "argumentos")}
                    execucao["chamadas"][-1]["pedido"] = json.dumps(pedido, ensure_ascii=False)[:TAMANHO_DO_PEDIDO]
        return Investigacao(passos=passos, modelo=nome, execucao=execucao)


@contextmanager
def _medir(modelo: Modelo, passo: int, execucao: dict):
    """Anota uma chamada: o modelo, o tempo, os tokens e a falha, se houver.

    Só quem conta o uso é medido. A simulação não gasta nada, e o relógio faria cada servidor
    do link público começar com um registro diferente.
    """
    chamada: dict = {"passo": passo, "modelo": modelo.nome}
    execucao["chamadas"].append(chamada)
    uso = getattr(modelo, "uso", None)
    if uso:
        execucao.setdefault("inicio", f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}")
        execucao["instrucoes"] = VERSAO
        antes, relogio = replace(uso), time.monotonic()
    try:
        yield
    except ErroDoModelo as erro:
        chamada["falha"] = str(erro)
        raise
    finally:
        if uso:
            chamada |= {
                "segundos": round(time.monotonic() - relogio, 1),
                "tokens_entrada": uso.tokens_entrada - antes.tokens_entrada,
                "tokens_saida": uso.tokens_saida - antes.tokens_saida,
            }


def _consultar(resposta: dict, ferramentas: Mapping[str, Ferramenta], passos: list[dict]) -> None:
    passo = passos[-1]
    nome, argumentos = resposta.get("consulta"), resposta.get("argumentos") or {}
    if not isinstance(nome, str) or nome not in ferramentas:
        raise ErroDeFerramenta(f"Consulta desconhecida. Use {', '.join(ferramentas)}, ou dê a decisão")
    ferramenta = ferramentas[nome]
    if not isinstance(argumentos, dict) or set(argumentos) != set(ferramenta.argumentos):
        raise ErroDeFerramenta(f"{nome} recebe exatamente: {', '.join(ferramenta.argumentos) or 'nenhum argumento'}")
    for p in passos[:-1]:
        if "resultado" in p and (p["consulta"], p["argumentos"]) == (nome, argumentos):
            raise ErroDeFerramenta(f"Consulta repetida. O resultado está no passo {p['passo']}")
    resultado = ferramenta.executar(**argumentos)
    passo |= {"consulta": nome, "argumentos": argumentos, "resultado": resultado}


def _conferir(decisao, caso: Mapping, passos: list[dict], validar: Callable[[Acao], Veredito]):
    if not isinstance(decisao, dict) or not isinstance(decisao.get("acoes"), list):
        raise DecisaoInvalida('A decisão precisa da lista "acoes"')
    justificativa = decisao.get("justificativa")
    if not isinstance(justificativa, str) or not justificativa.strip():
        raise DecisaoInvalida("Falta a justificativa")

    consultas = {p["passo"]: p for p in passos if "resultado" in p}
    citadas = decisao.get("evidencias")
    if not isinstance(citadas, list) or not citadas or any(type(c) is not int or c not in consultas for c in citadas):
        raise DecisaoInvalida(f"Cite em evidencias passos com resultado. Disponíveis: {sorted(consultas) or 'nenhum ainda'}")
    usadas = [consultas[c] for c in dict.fromkeys(citadas)]
    faltam = {c for sinal in caso["conflitos"] for c in OBRIGATORIAS.get(sinal, ())} - {p["consulta"] for p in usadas}
    if faltam:
        raise DecisaoInvalida(f"Pelos conflitos deste caso, consulte e cite também: {', '.join(sorted(faltam))}")

    acoes = [_montar_acao(a, caso["sku"]) for a in decisao["acoes"]]
    conferir_conjunto(acoes)
    if any(a.tipo == "liquidar" for a in acoes) and "liquidacao" not in {p["consulta"] for p in usadas}:
        raise DecisaoInvalida("Para liquidar, consulte e cite liquidacao. Se ela não está na lista, este produto não pode ser liquidado")
    simulados = {p["argumentos"]["lotes"] for p in consultas.values() if p["consulta"] == "simulacao"}
    vereditos = []
    for acao in acoes:
        if acao.tipo == "comprar" and acao.lotes != caso["plano"]["lotes"] and acao.lotes not in simulados:
            raise DecisaoInvalida(f"Simule a compra de {acao.lotes} lote(s) antes de decidir por ela")
        veredito = validar(acao)
        if veredito.nivel == Nivel.PROIBIDO:
            raise DecisaoInvalida(f"O validador recusou {acao.tipo}: {'; '.join(veredito.motivos)}")
        vereditos.append((acao, veredito))
    return tuple(vereditos), justificativa.strip()[:1000], tuple(p["consulta"] for p in usadas)


def _montar_acao(bruta, sku: str) -> Acao:
    if not isinstance(bruta, dict):
        raise AcaoInvalida("Cada ação precisa ser um objeto com tipo")
    if bruta.get("sku", sku) != sku:
        raise AcaoInvalida(f"Este caso é só do produto {sku}")
    tipo = bruta.get("tipo")
    campos = CAMPOS.get(tipo, ()) if isinstance(tipo, str) else ()
    return Acao(tipo=tipo, sku=sku, **{c: bruta[c] for c in campos if c in bruta})
