"""Reúne o plano, os alertas e o registro no que a tela precisa, e grava as respostas."""

from dataclasses import dataclass, field, replace
from pathlib import Path
from threading import Lock

import pandas as pd

from agente.fornecedor import Ocorrencia, achar
from agente.registro import AGUARDANDO, EXECUTADA, SEM_DECISAO, Registro, alerta_novo
from agente.triagem import DIAS_DE_MEMORIA, MUDANCA_RELEVANTE
from ferramentas import Consultas
from leitor.alerta import alertas as calcular_alertas
from leitor.alerta import para_conferir
from motor.calendario import REFERENCIAS_2026
from motor.dados import BaseEstoque, em_unidades
from motor.liquidacao import ESPERAR, INVESTIGAR, LIQUIDAR, MANTER, OUTRA_SAIDA, recomendar
from motor.parametros import Parametros
from motor.plano import Plano, montar_plano
from validador import Limites
from loja import Caso
from web.decisoes import QUEIXAS, acao, casos, destino, numero, plural, reais, situacao, tom
from web.log import linhas as linhas_do_log
from web.log import resumo as resumo_do_log

DIAS_URGENTE = 7
TAMANHO_DA_MENSAGEM = 400
SINAIS = {
    "conflito_orcamento": "Orçamento",
    "conflito_fornecedor": "Prazo do fornecedor",
    "conflito_sem_historico": "Histórico limitado",
    "conflito_lote_grande": "Lote grande",
    "conflito_reclamacoes": "Reclamações",
}
# Recomendação para o estoque parado: nome do filtro, título curto e o que fazer.
PARADOS = {
    LIQUIDAR: ("liquidar", "Liquidar com desconto", "Vender só o excesso com desconto, depois da aprovação."),
    OUTRA_SAIDA: ("outra_saida", "Buscar outra saída", "Nem o maior desconto resolve. Tente kit, brinde, devolução ou doação."),
    ESPERAR: ("esperar", "Esperar", "Foi lançado há menos de 90 dias. Ainda é cedo para julgar."),
    MANTER: ("manter", "Manter o preço", "O desconto não compensa. Não compre mais e deixe vender."),
    INVESTIGAR: ("investigar", "Investigar antes de vender", "Está em alerta de reclamações. Não pode ter desconto."),
}


@dataclass
class Painel:
    base: BaseEstoque
    compras: pd.DataFrame
    hoje: pd.Timestamp
    fim: pd.Timestamp
    registro: Path
    queixas: pd.DataFrame | None = None  # None: ninguém leu as reclamações
    fornecedores: dict[str, str] = field(default_factory=dict)
    emails: dict[str, str] = field(default_factory=dict)  # por fornecedor, só para mostrar na mensagem
    parametros: Parametros = Parametros()
    rodape: str = ""  # na demonstração, diz o que é inventado e de onde vêm as decisões
    loja: dict[str, str] | None = None  # nome e apresentação, só na loja inventada
    exemplos: dict[str, str] = field(default_factory=dict)  # chave do caso: título
    historico: list[dict] = field(default_factory=list)  # casos de outra data, só para ver
    gabarito: dict[str, Caso] = field(default_factory=dict)  # só da loja inventada: a resposta certa de cada caso
    referencias: dict = field(default_factory=lambda: REFERENCIAS_2026)

    def __post_init__(self) -> None:
        self._tranca = Lock()
        self.alertas = None if self.queixas is None else calcular_alertas(self.queixas, self.base.vendas, self.hoje)
        self.em_alerta = frozenset() if self.alertas is None else frozenset(self.alertas["sku"])
        self.plano, self.parados = self._calcular()
        self._consultas = Consultas(self.base, self.compras_do_plano, self.plano, self.hoje, self.queixas, self.alertas)
        self._ocorrencias: dict[str, Ocorrencia | None] = {}  # os dados do dia não mudam: calcular uma vez basta

    def montar(self, compras: pd.DataFrame, p: Parametros, forcas=None) -> Plano:
        return montar_plano(self.base, compras, self.hoje, self.fim, p, self.referencias, self.em_alerta, forcas)

    def _calcular(self) -> tuple[Plano, pd.DataFrame]:
        """O plano do dia e o estoque parado, já contando as compras registradas até ontem."""
        registro = Registro(self.registro)
        lote = self.base.skus["moq"] * em_unidades(self.base.skus["unidade_compra"])
        feitas = registro.como_compras(lote, self.base.skus["fornecedor"], antes_de=self.hoje)
        compras = self.compras if feitas.empty else pd.concat([self.compras, feitas], ignore_index=True)
        self.compras_do_plano, self.comprometido = compras, registro.comprometido(antes_de=self.hoje)
        p = replace(self.parametros, orcamento=max(self.parametros.orcamento - self.comprometido, 0.0))
        plano = self.montar(compras, p)
        return plano, recomendar(self.base, plano.parados, compras, self.hoje, p, self.em_alerta)

    def responder(self, id_: int, aprovar: bool, pessoa: str, motivo: str = "", registro: Registro | None = None, mensagem: str = "") -> dict:
        """``registro``: o de um visitante do link público. Sem ele, vale o arquivo. ``mensagem``: o texto que a pessoa revisou."""
        with self._tranca:  # lê o arquivo de novo: o agente pode ter gravado algo pelo terminal
            registro = registro or Registro(self.registro)
            return registro.responder(id_, aprovar, pessoa, self.parametros.orcamento, motivo, self.em_alerta, mensagem)

    def _para(self, d: dict) -> str:
        return self.emails.get(self.base.skus.loc[d["sku"], "fornecedor"], "") if d["tipo"] == "avisar_fornecedor" else ""

    def ocorrencia(self, sku: str) -> Ocorrencia | None:
        """O pedido atrasado ou o surto de defeito deste produto, para a mensagem ao fornecedor."""
        if sku not in self._ocorrencias:
            existe = sku in self.plano.itens.index
            self._ocorrencias[sku] = achar(self._consultas, sku, self.produto(sku)["nome"]) if existe else None
        return self._ocorrencias[sku]

    def aviso_pendente(self, id_: int, registro: Registro | None = None) -> dict | None:
        """A decisão de escrever ao fornecedor que ainda espera resposta."""
        itens = (registro or Registro(self.registro)).itens(status=(AGUARDANDO,))
        return next((d for d in itens if d["id"] == id_ and d["tipo"] == "avisar_fornecedor"), None)

    def rascunho(self, d: dict) -> tuple[str, list[dict]]:
        """O texto de partida e os fatos dele. Sem ocorrência no dia, vale o que o comprador escreveu."""
        o = self.ocorrencia(d["sku"]) if d["tipo"] == "avisar_fornecedor" else None
        if o is None:
            return d["parametros"].get("mensagem", ""), []
        texto = o.texto_padrao(self.produto(d["sku"])["fornecedor"], (self.loja or {}).get("nome", ""))
        return texto, [{"rotulo": r, "valor": v} for r, v in o.fatos]

    def dados(self, registro: Registro | None = None) -> dict:
        with self._tranca:
            registro = registro or Registro(self.registro)
            decisoes, interrompidas = registro.itens(), registro.interrompidas()
        investigados = casos(decisoes)
        for c in investigados:
            c["exemplo"] = self.exemplos.get(c["chave"], "")
            c["gabarito"] = self._conferir(c)
            c["mensagens"] = self._mensagens(c)
        if self.gabarito:
            ordem = list(self.gabarito)
            investigados.sort(key=lambda c: ordem.index(c["sku"]) if c["gabarito"] else len(ordem))
        historico = [c | {"historico": True, "exemplo": self.exemplos.get(c["chave"], "")} for c in self.historico]
        for c in historico:
            c["mensagens"] = self._mensagens(c)
        pendentes = [self._pendente(d) for d in decisoes if d["status"] == AGUARDANDO]
        respondidas = self._respondidas(decisoes)
        plano = self._linhas_do_plano(decisoes)
        conferir = self._para_conferir()
        log = linhas_do_log(decisoes, interrompidas)
        fora, parados = self._fora_do_orcamento(), self._linhas_dos_parados(decisoes)
        usados = {x["sku"] for grupo in (pendentes, respondidas, investigados, historico, plano, fora, parados, conferir, log) for x in grupo} | self.em_alerta
        return {
            "hoje": f"{self.hoje:%Y-%m-%d}",
            "dados_ate": f"{self.base.ultimo_dia:%Y-%m-%d}",
            "fim": f"{pd.Timestamp(self.fim):%Y-%m-%d}",
            "loja": self.loja,
            "avisos": self._avisos(decisoes),
            "rodape": self.rodape,
            "resumo": {
                "aguardando": len(pendentes),
                "valor_aguardando": sum(d["valor"] for d in pendentes),
                "urgentes": sum(d["prazo"]["urgente"] for d in pendentes if d["prazo"]),
                "em_alerta": len(self.em_alerta) if self.queixas is not None else None,
                "sem_decisao": sum(d["status"] == SEM_DECISAO for d in decisoes),
                "fora_do_orcamento": len(fora),
                "valor_parado": sum(x["valor"] for x in parados),
            },
            "orcamento": self._orcamento(decisoes),
            "produtos": {sku: self.produto(sku) for sku in sorted(usados)},
            "pendentes": pendentes,
            "respondidas": respondidas,
            "conferir": conferir,
            "casos": historico_junto(investigados, historico),
            "log": log,
            "uso_da_ia": resumo_do_log(log),
            "plano": plano,
            "fora": fora,
            "parados": parados,
            "limite_automatico": Limites().compra_sozinho,
            "dias_de_alerta_recente": DIAS_DE_MEMORIA,
            "queda_relevante": round(100 * MUDANCA_RELEVANTE),
            "recomendacoes": [
                {"tipo": tipo, "titulo": titulo, "explicacao": explicacao} for tipo, titulo, explicacao in PARADOS.values()
            ],
        }

    def _mensagens(self, c: dict) -> list[dict]:
        """O que os clientes escreveram, já com os dados pessoais mascarados, da mais nova à mais antiga.

        É só para a pessoa ler. O agente recebe a contagem, nunca o texto.
        """
        if self.queixas is None or not c["de_queixa"]:
            return []
        dia, q = pd.Timestamp(c["dia"]), self.queixas
        q = q[(q["sku"] == c["sku"]) & (q["embalagem"] | q["reacao"]) & (q["dia"] < dia) & (q["dia"] >= dia - pd.Timedelta(days=DIAS_DE_MEMORIA))]
        q = q.sort_values("dia").drop_duplicates("order_id").iloc[::-1]
        return [
            {"dia": f"{m.dia:%Y-%m-%d}", "tipo": QUEIXAS["embalagem" if m.embalagem else "reacao"], "texto": str(m.texto)[:TAMANHO_DA_MENSAGEM]}
            for m in q.itertuples()
        ]

    def _para_conferir(self) -> list[dict]:
        """As mensagens que tentam dar ordens à IA, da mais nova à mais antiga. Nenhuma some sem uma pessoa poder ler."""
        if self.queixas is None:
            return []
        q = para_conferir(self.queixas, self.hoje, DIAS_DE_MEMORIA).sort_values("dia", ascending=False, kind="stable")
        segurando = set(para_conferir(self.queixas, self.hoje)["sku"])  # o mesmo prazo que o validador usa
        return [{"sku": m.sku, "dia": f"{m.dia:%Y-%m-%d}", "texto": str(m.texto)[:TAMANHO_DA_MENSAGEM], "segura": m.sku in segurando} for m in q.itertuples()]

    def _conferir(self, c: dict) -> dict | None:
        certo = self.gabarito.get(c["sku"])
        if certo is None or c["por_regra"] or c["tom"] == "sem_decisao":
            return None
        acertou = (c["tom"] == "comprar") == certo.comprar
        da_ia = c["autor"] == "Decisão da IA"
        return {"titulo": certo.titulo, "acertou": acertou, "porque": certo.porque, "so_a_ia": da_ia and acertou and not certo.regra_acerta}

    def _avisos(self, decisoes: list[dict]) -> list[str]:
        avisos = []
        ultimo = max((d["dia"] for d in decisoes), default=None)
        lidas = all(d.get("reclamacoes_lidas") for d in decisoes if d["dia"] == ultimo)
        if self.queixas is None or not lidas:
            avisos.append(
                "As reclamações dos clientes não foram lidas. Produtos com defeito podem não aparecer aqui, "
                "e por isso toda compra precisa de aprovação."
            )
        if not decisoes:
            avisos.append("O agente comprador ainda não rodou. Rode python -m agente rodar, ou abra a tela com --demo.")
        return avisos

    def _orcamento(self, decisoes: list[dict]) -> dict:
        def soma(status):
            return sum(d["valor"] for d in decisoes if d["tipo"] == "comprar" and d["status"] == status)

        total, feito, reservado = self.parametros.orcamento, soma(EXECUTADA), soma(AGUARDANDO)
        return {"total": total, "feito": feito, "reservado": reservado, "livre": max(total - feito - reservado, 0.0)}

    def produto(self, sku: str) -> dict:
        c = self.base.skus.loc[sku]
        return {
            "nome": _texto(c.get("descricao")) or sku,
            "marca": _texto(c.get("marca")),
            "fornecedor": self.fornecedores.get(c["fornecedor"], c["fornecedor"]),
            "em_alerta": sku in self.em_alerta,
        }

    def _prazo(self, sku: str) -> dict | None:
        """Até quando pedir. Atrasado quer dizer que parte da falta já não dá para evitar."""
        if sku not in self.plano.itens.index:
            return None
        i = self.plano.itens.loc[sku]
        if pd.isna(i["pedir_ate"]):
            return None
        hoje, atrasado = i["pedir_ate"] <= self.hoje, i["falta_antes_de_chegar"] >= 1
        texto = "Atrasado: peça hoje" if atrasado else "Peça hoje" if hoje else f"Peça até {i['pedir_ate']:%d/%m}"
        return {
            "data": f"{i['pedir_ate']:%Y-%m-%d}",
            "texto": texto,
            "falta": f"Começa a faltar em {i['primeira_falta']:%d/%m}",
            "primeira_falta": f"{i['primeira_falta']:%Y-%m-%d}",
            "urgente": bool(i["pedir_ate"] <= self.hoje + pd.Timedelta(days=DIAS_URGENTE)),
        }

    def _pendente(self, d: dict) -> dict:
        itens, p = self.plano.itens, d["parametros"]
        i = itens.loc[d["sku"]] if d["sku"] in itens.index else None
        numeros = []
        if d["tipo"] == "comprar" and i is not None:
            numeros += [("Unidades", numero(p["lotes"] * i["unidades_por_lote"])), ("Em estoque", numero(i["estoque"]))]
            if i["por_dia"] > 0:
                numeros.append(("Vende por dia", numero(i["por_dia"], 1)))
        elif d["tipo"] == "liquidar" and (e := d.get("estimativa")):
            numeros.append(("Ganho estimado, é suposição", f"{reais(e['ganho_fraca'])} a {reais(e['ganho_forte'])}"))
            if e.get("ganho_com_25") is not None:
                numeros.append(("Com 25%, o único já testado", reais(e["ganho_com_25"])))
        elif i is not None:
            numeros.append(("Em estoque", numero(i["estoque"])))
        rascunho, fatos = self.rascunho(d)
        return {
            "id": d["id"], "sku": d["sku"], "dia": d["dia"], "tipo": d["tipo"], "acao": acao(d), "valor": d["valor"],
            "motivos": d["motivos"],
            "mensagem": rascunho, "fatos": fatos, "para": self._para(d),
            "numeros": [{"rotulo": r, "valor": v} for r, v in numeros],
            "prazo": self._prazo(d["sku"]) if d["tipo"] == "comprar" else None,
            "caso": f"{d['dia']}-{d['sku']}" if d.get("origem") == "agente" else None,
            "bloqueio": "Entrou em alerta de reclamações depois desta proposta. Não dá para aprovar."
            if alerta_novo(d, self.em_alerta) else "",
        }

    def _respondidas(self, decisoes: list[dict]) -> list[dict]:
        """Tudo o que já saiu da fila: o que uma pessoa respondeu e o que as regras fizeram ou cancelaram."""
        linhas = []
        for d in decisoes:
            quem = d.get("respondido_por")
            feita_sozinha = d["tipo"] == "comprar" and d["status"] == EXECUTADA and not quem
            if not quem and not feita_sozinha:
                continue
            linhas.append(
                {
                    "sku": d["sku"], "tipo": d["tipo"], "acao": acao(d), "valor": d["valor"], "dia": d["dia"], "id": d["id"],
                    "pessoa": "" if feita_sozinha or quem == "regra" else quem,
                    "quando": d.get("respondido_em", ""),  # respostas antigas não guardavam a hora
                    "situacao": situacao(d), "destino": destino(d), "mensagem": d.get("mensagem_aprovada") or d["parametros"].get("mensagem", ""),
                    "para": self._para(d),
                    "caso": f"{d['dia']}-{d['sku']}" if d.get("origem") == "agente" else None,
                }
            )
        return sorted(linhas, key=lambda x: (x["quando"], x["id"]), reverse=True)

    def _sinais(self, item) -> list[str]:
        return [nome for coluna, nome in SINAIS.items() if item[coluna]]

    @staticmethod
    def _situacao_da_compra(d: dict) -> dict:
        """No plano, o que importa é se o produto será comprado, então a compra segurada diz isso."""
        s = situacao(d)
        if d["tipo"] == "segurar":
            return s | {"classe": tom(d), "texto": f"Compra {tom(d)}"}
        return s | {"texto": "Comprada"} if s["classe"] == "feita" else s

    def _linhas_do_plano(self, decisoes: list[dict]) -> list[dict]:
        ultima = {d["sku"]: self._situacao_da_compra(d) for d in decisoes if d["tipo"] in ("comprar", "segurar", "investigar")}
        nada = {"fase": "", "classe": "adiada", "texto": "Na fila do agente comprador" if decisoes else "Sem decisão", "pessoa": "", "motivo": ""}
        itens = self.plano.itens
        return [
            {
                "sku": sku, "lotes": int(i["lotes"]), "unidades": int(i["unidades"]), "valor": float(i["valor"]),
                "ganho": float(i["ganho_esperado"]), "prazo": self._prazo(sku), "sinais": self._sinais(i),
                "situacao": ultima.get(sku, nada),
            }
            for sku, i in itens[itens["lotes"] > 0].iterrows()
        ]

    def _fora_do_orcamento(self) -> list[dict]:
        """O que o cálculo compraria a mais se houvesse dinheiro."""
        itens = self.plano.itens
        return [
            {
                "sku": sku, "lotes": int(i["lotes_sem_limite"] - i["lotes"]),
                "valor": float(i["valor_sem_limite"] - i["valor"]),
                "ganho": float(i["ganho_sem_limite"] - i["ganho_esperado"]),
                "falta": float(i["falta_com_plano"]), "prazo": self._prazo(sku), "sinais": self._sinais(i),
                "situacao": {
                    "classe": "espera" if i["lotes"] else "recusada",
                    "texto": f"Só {plural(int(i['lotes']), 'lote coube', 'lotes couberam')}" if i["lotes"] else "Nada coube",
                    "motivo": "",
                },
            }
            for sku, i in itens[itens["lotes_sem_limite"] > itens["lotes"]].iterrows()
        ]

    def _linhas_dos_parados(self, decisoes: list[dict]) -> list[dict]:
        ultima = {d["sku"]: situacao(d) for d in decisoes if d["tipo"] == "liquidar"}
        linhas = []
        for sku, i in self.parados.iterrows():
            tipo, titulo, _ = PARADOS[i["acao"]]
            desconto = None if pd.isna(i["desconto"]) else float(i["desconto"])
            linhas.append(
                {
                    "sku": sku, "tipo": tipo, "recomendacao": titulo, "unidades": int(i["excesso"]), "estoque": int(i["estoque"]),
                    "valor": float(i["valor_parado"]), "custo_por_mes": float(i["custo_por_mes"]), "por_dia": float(i["por_dia"]),
                    "descontinuado": i["status"] != "ativo", "desconto": desconto,
                    "ganho": [float(i["ganho_fraca"]), float(i["ganho_forte"])] if desconto else None,
                    "situacao": ultima.get(sku),
                }
            )
        return linhas


def historico_junto(investigados: list[dict], historico: list[dict]) -> list[dict]:
    """Os exemplos primeiro. No que é de outra data, ninguém precisa responder."""
    for c in historico:
        for x in c["outras"]:
            x["situacao"] = {"fase": "", "classe": "adiada", "texto": "Precisaria de aprovação", "pessoa": "", "motivo": ""}
    return sorted([*investigados, *historico], key=lambda c: not c["exemplo"])


def _texto(valor) -> str:
    return "" if valor is None or pd.isna(valor) else str(valor)
