"""A memória do comprador: cada decisão, por que foi tomada e o que aconteceu.

O arquivo só cresce. Uma mudança, como uma aprovação, é uma linha nova com o
mesmo id, e a última vale. Assim o histórico nunca é reescrito.
"""

import json
from collections.abc import Collection, Iterable
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from validador import Acao, Nivel, Veredito

EXECUTADA, AGUARDANDO, RECUSADA, SEM_DECISAO = "executada", "aguardando", "recusada", "sem_decisao"
INTERROMPIDA = "interrompida"


def alerta_novo(decisao: dict, em_alerta: Collection[str]) -> bool:
    """A decisão põe o produto na rua, mas foi tomada antes de ele entrar em alerta."""
    if decisao["tipo"] not in ("comprar", "liquidar") or decisao["sku"] not in em_alerta:
        return False
    return "reclamacoes" not in decisao.get("conflitos", [])


class RegistroCorrompido(RuntimeError):
    """O arquivo tem uma linha ilegível no meio. Seguir em frente perderia a conta do dinheiro."""


class Registro:
    def __init__(self, caminho: str | Path | None = None):
        self.caminho = Path(caminho) if caminho else None
        self._itens: dict[int, dict] = {}
        if self.caminho and self.caminho.exists():
            self._ler()

    def _ler(self) -> None:
        conteudo = self.caminho.read_bytes()
        completo, _, resto = conteudo.rpartition(b"\n")
        for numero, linha in enumerate(completo.splitlines(), 1):
            try:
                item = json.loads(linha)
                self._itens[item["id"]] = item
            except (ValueError, KeyError, TypeError) as erro:
                raise RegistroCorrompido(f"{self.caminho.name}: linha {numero} ilegível") from erro
        if resto:  # a gravação foi interrompida no meio da última linha
            self.caminho.write_bytes(completo + b"\n" if completo else b"")

    def _gravar(self, item: dict) -> dict:
        if self.caminho:
            self.caminho.parent.mkdir(parents=True, exist_ok=True)
            with self.caminho.open("ab") as arquivo:
                arquivo.write(json.dumps(item, ensure_ascii=False).encode() + b"\n")
        self._itens[item["id"]] = item
        return item

    def copiar(self, menos: str | None = None) -> "Registro":
        """Uma cópia só na memória, se for preciso sem as decisões de um produto."""
        copia = Registro()
        copia._itens = {id_: item for id_, item in self._itens.items() if item["sku"] != menos}
        return copia

    def mudancas(self, inicial: "Registro") -> dict:
        """O que esta cópia tem de diferente do registro de onde ela saiu."""
        return {
            "novas": [item for id_, item in self._itens.items() if inicial._itens.get(id_) != item],
            "sairam": [id_ for id_ in inicial._itens if id_ not in self._itens],
        }

    def com_mudancas(self, mudancas: dict) -> "Registro":
        """Refaz a cópia a partir do registro inicial."""
        copia = Registro()
        copia._itens = {id_: item for id_, item in self._itens.items() if id_ not in mudancas["sairam"]}
        copia._itens |= {item["id"]: item for item in mudancas["novas"]}
        return copia

    def trocar(self, sku: str, novas: Iterable[dict]) -> bool:
        """Põe outra investigação no lugar da anterior. Só na memória: em arquivo, o histórico não é reescrito."""
        if self.caminho:
            raise ValueError("Um registro em arquivo não troca decisões")
        antigas = self.itens(sku)
        if any(d.get("respondido_por") for d in antigas):
            return False
        proximo = max(self._itens, default=0) + 1
        self._itens = {id_: item for id_, item in self._itens.items() if item["sku"] != sku} | {
            id_: item | {"id": id_} for id_, item in enumerate(novas, proximo)
        }
        return True

    def _novo(self, dia, sku: str, **campos) -> dict:
        return self._gravar({"id": max(self._itens, default=0) + 1, "dia": f"{pd.Timestamp(dia):%Y-%m-%d}", "sku": sku, **campos})

    def anotar(self, dia, acao: Acao, veredito: Veredito, **contexto) -> dict:
        """Guarda uma ação liberada. A que pede aprovação fica aguardando uma pessoa."""
        if veredito.nivel == Nivel.PROIBIDO:
            raise ValueError("Ação proibida não entra no registro como decisão")
        parametros = {c: v for c, v in vars(acao).items() if c not in ("tipo", "sku") and v}
        status = EXECUTADA if veredito.nivel == Nivel.SOZINHO else AGUARDANDO
        return self._novo(
            dia, acao.sku, tipo=acao.tipo, parametros=parametros, valor=round(veredito.valor, 2), status=status,
            motivos=list(veredito.motivos), **contexto,
        )

    def anotar_sem_decisao(self, dia, sku: str, **contexto) -> dict:
        return self._novo(dia, sku, tipo="investigar", parametros={}, valor=0.0, status=SEM_DECISAO, motivos=[], **contexto)

    def anotar_interrompida(self, dia, sku: str, **contexto) -> dict:
        """A IA parou no meio. Serve só para o log: não é decisão, e o caso continua na fila."""
        return self._novo(dia, sku, tipo="investigar", parametros={}, valor=0.0, status=INTERROMPIDA, motivos=[], **contexto)

    def interrompidas(self) -> list[dict]:
        return [i for i in self._itens.values() if i["status"] == INTERROMPIDA]

    def responder(
        self, id_: int, aprovar: bool, pessoa: str, orcamento: float, motivo: str = "", em_alerta: Collection[str] = (),
        mensagem: str = "",
    ) -> dict:
        """A resposta de uma pessoa. Na hora de aprovar, o orçamento e os alertas são conferidos de novo."""
        item = self._itens.get(id_)
        if item is None or item["status"] != AGUARDANDO:
            raise ValueError(f"A decisão {id_} não está aguardando aprovação")
        if not pessoa.strip():
            raise ValueError("Informe quem está respondendo")
        if aprovar and item["tipo"] == "comprar" and self.comprometido() > orcamento + 0.005:
            raise ValueError("O orçamento atual não cobre as compras já comprometidas")
        if aprovar and alerta_novo(item, em_alerta):
            raise ValueError("O produto entrou em alerta de reclamações depois desta proposta. Investigue antes de aprovar")
        resposta = {
            "status": EXECUTADA if aprovar else RECUSADA,
            "respondido_por": pessoa.strip(),
            "respondido_em": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}",
        }
        if motivo.strip():
            resposta["motivo_da_resposta"] = motivo.strip()
        if aprovar and item["tipo"] == "avisar_fornecedor" and mensagem:
            resposta["mensagem_aprovada"] = mensagem  # a que o comprador escreveu continua em "parametros"
        return self._gravar(item | resposta)

    def itens(self, sku: str | None = None, status: Iterable[str] | None = None) -> list[dict]:
        """As decisões. As investigações interrompidas ficam em ``interrompidas``."""
        return [
            i for i in self._itens.values()
            if i["status"] != INTERROMPIDA and sku in (None, i["sku"]) and (status is None or i["status"] in status)
        ]

    def _compras_vivas(self, antes_de=None) -> list[dict]:
        vivas = [i for i in self.itens(status=(EXECUTADA, AGUARDANDO)) if i["tipo"] == "comprar"]
        return vivas if antes_de is None else [i for i in vivas if pd.Timestamp(i["dia"]) < pd.Timestamp(antes_de)]

    def comprometido(self, antes_de=None) -> float:
        """Compras feitas e as que esperam aprovação: o dinheiro delas já tem dono."""
        return sum(i["valor"] for i in self._compras_vivas(antes_de))

    def comprado_desde(self, dia) -> dict[str, float]:
        total: dict[str, float] = {}
        for i in self._compras_vivas():
            if pd.Timestamp(i["dia"]) >= pd.Timestamp(dia):
                total[i["sku"]] = total.get(i["sku"], 0.0) + i["valor"]
        return total

    def como_compras(self, unidades_por_lote: pd.Series, fornecedor: pd.Series, antes_de=None) -> pd.DataFrame:
        """As compras no formato da base, para o plano contar com elas.

        Inclui as que esperam aprovação: o dinheiro delas já está separado, e sem
        isso o plano recomendaria o mesmo produto de novo.
        """
        linhas = [
            {
                "sku": i["sku"], "fornecedor": fornecedor[i["sku"]], "data_pedido": pd.Timestamp(i["dia"]),
                "data_recebimento": pd.NaT, "unidades": i["parametros"]["lotes"] * int(unidades_por_lote[i["sku"]]),
            }
            for i in self._compras_vivas(antes_de)
        ]
        return pd.DataFrame(linhas, columns=["sku", "fornecedor", "data_pedido", "data_recebimento", "unidades"])
