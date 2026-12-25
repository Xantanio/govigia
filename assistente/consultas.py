"""O que o assistente pode consultar. Só leitura: nada aqui compra, aprova ou grava.

Cada consulta devolve fatos já escritos, um rótulo e um valor. A pessoa vê os mesmos fatos que a IA recebeu.
As mensagens dos clientes ficam de fora: só a contagem de alertas entra.
"""

import math
from collections.abc import Callable, Mapping
from functools import cached_property

import pandas as pd

from assistente.busca import palavras
from ferramentas import ErroDeFerramenta
from web.cenarios import FORCA_MAXIMA, orcamento_maximo, simular
from web.decisoes import data, numero, plural, reais
from web.painel import Painel

NA_LISTA = 8
LISTAS = {
    "acabam_primeiro": "produtos com menos dias de estoque",
    "mais_vendidos": "produtos que mais vendem por dia",
    "plano": "compras do plano, da maior para a menor",
    "fora_do_orcamento": "compras que não couberam no orçamento",
    "parados": "produtos com mais dinheiro parado",
    "em_alerta": "produtos em alerta de reclamações",
    "esperando_resposta": "decisões que esperam aprovação",
    "casos_do_agente": "casos investigados pelo agente e o que foi decidido",
}
# Nem toda decisão é uma compra: cada tipo é contado com o próprio nome
TIPOS = {
    "comprar": ("compra", "compras"),
    "liquidar": ("desconto para produto parado", "descontos para produtos parados"),
    "avisar_fornecedor": ("aviso a fornecedor", "avisos a fornecedores"),
    "pausar_venda": ("pausa de venda", "pausas de venda"),
}


def _cheio(valor: float) -> str:
    return f"R$ {numero(valor)}"


class Consultas:
    """``dados``: o que a tela da pessoa mostra agora, com as respostas que ela já deu."""

    def __init__(self, painel: Painel, dados: Callable[[], dict]):
        self._painel, self._buscar = painel, dados

    @cached_property
    def _dados(self) -> dict:
        return self._buscar()

    @cached_property
    def _duracao(self) -> dict[str, dict]:
        return {x["sku"]: x for x in simular(self._painel)["duracao"]}

    @cached_property
    def nomes(self) -> dict[str, set[str]]:
        """As palavras do nome de cada produto, sem as medidas, que se repetem em vários."""
        return {s: {p for p in palavras(self._nome(s)) if not p[0].isdigit() and len(p) > 2} for s in self._painel.base.skus.index}

    def citado(self, pergunta: str) -> dict | None:
        """Os dados do produto que a pergunta cita, se der para saber qual é. Serve quando não há IA."""
        minhas = palavras(pergunta)
        if codigo := next((s for s in self.nomes if s.lower() in pergunta.lower()), None):
            return self._detalhes(codigo)
        achados = self._parecidos(minhas)
        return self._um_ou_varios(achados) if 0 < len(achados) <= NA_LISTA else None

    def _parecidos(self, procuradas: set[str]) -> list[str]:
        """Os produtos com mais palavras em comum. Pode haver empate."""
        notas = {s: len(procuradas & n) for s, n in self.nomes.items()}
        melhor = max(notas.values(), default=0)
        return [s for s, n in notas.items() if n == melhor] if melhor else []

    def _um_ou_varios(self, skus: list[str]) -> dict:
        if len(skus) == 1:
            return self._detalhes(skus[0])
        estoque = self._painel.base.estoque.iloc[-1].fillna(0)
        dura = lambda s: f", dura {_dias(self._duracao[s]['hoje'])}" if s in self._duracao else ""  # noqa: E731
        return _resposta("Produtos com esse nome", [(self._nome(s), f"{plural(int(estoque[s]), 'unidade', 'unidades')}{dura(s)} ({s})") for s in skus[:NA_LISTA]], "plano")

    def fazer(self, nome: str, argumentos: Mapping) -> dict:
        """``titulo``, ``fatos`` e, no cenário, ``ajuste`` com os valores dos controles."""
        fazer = {"resumo": self.resumo, "produto": self.produto, "lista": self.lista, "cenario": self.cenario}.get(nome)
        if fazer is None or not isinstance(argumentos, Mapping):
            raise ErroDeFerramenta(f"Consulta desconhecida. Use {', '.join(DESCRICOES)}")
        try:
            return fazer(**argumentos)
        except TypeError as erro:
            raise ErroDeFerramenta(f"Argumentos errados para {nome}") from erro

    def _nome(self, sku: str) -> str:
        return self._painel.produto(sku)["nome"]

    def resumo(self) -> dict:
        r, o = self._dados["resumo"], self._dados["orcamento"]
        compras = [d["valor"] for d in self._dados["pendentes"] if d["tipo"] == "comprar"]
        fatos = [
            ("Decisões esperando aprovação", self._por_tipo()),
            ("Só as compras que esperam aprovação", f"{plural(len(compras), 'compra', 'compras')}, {reais(sum(compras))}"),
            ("Compras para pedir em até 7 dias", numero(r["urgentes"])),
            ("Produtos em alerta de reclamações", "reclamações não lidas" if r["em_alerta"] is None else numero(r["em_alerta"])),
            ("Produtos com compra cortada pelo orçamento", numero(r["fora_do_orcamento"])), ("Dinheiro em estoque parado", reais(r["valor_parado"])),
            ("Orçamento total", reais(o["total"])), ("Já comprado", reais(o["feito"])), ("Reservado para as compras que esperam aprovação", reais(o["reservado"])), ("Livre", reais(o["livre"])),
        ]
        return _resposta("Resumo de agora", fatos, "precisa")

    def _por_tipo(self) -> str:
        """Quantas decisões esperam e de que tipo: "3 decisões: 2 compras e 1 pausa de venda"."""
        tipos = [d["tipo"] for d in self._dados["pendentes"]]
        partes = [plural(tipos.count(t), *nomes) for t, nomes in TIPOS.items() if t in tipos]
        if outras := sum(t not in TIPOS for t in tipos):
            partes.append(plural(outras, "de outro tipo", "de outros tipos"))
        return plural(len(tipos), "decisão", "decisões") + (f": {' e '.join([', '.join(partes[:-1]), partes[-1]] if partes[1:] else partes)}" if partes else "")

    def produto(self, nome: str) -> dict:
        if not isinstance(nome, str) or not nome.strip():
            raise ErroDeFerramenta("Diga o nome ou o código do produto")
        skus = self._painel.base.skus.index
        if nome.strip().upper() in skus:
            return self._detalhes(nome.strip().upper())
        if not (achados := self._parecidos(palavras(nome))):
            raise ErroDeFerramenta("Nenhum produto da loja tem esse nome")
        return self._um_ou_varios(achados)

    def _detalhes(self, sku: str) -> dict:
        p, d = self._painel, self._dados
        vendas = p.base.vendas.loc[p.base.vendas.index < p.hoje, sku].tail(28)
        fatos = [("Produto", f"{self._nome(sku)} ({sku})")]
        if sku in p.plano.itens.index:
            i = p.plano.itens.loc[sku]
            fatos += [("Em estoque", plural(int(i["estoque"]), "unidade", "unidades")), ("Já pedido, a caminho", plural(int(i["a_caminho"]), "unidade", "unidades")),
                      ("Venda prevista em um dia normal", f"{numero(i['por_dia'], 1)} por dia")]
            if dura := self._duracao.get(sku):
                fatos.append(("O estoque dura, contando o que vem", _dias(dura["hoje"])))
            if pd.notna(i["primeira_falta"]):
                fatos.append(("Começa a faltar em", data(i["primeira_falta"])))
            if pd.notna(i["pedir_ate"]) and i["lotes"] > 0:
                fatos.append(("Pedir até", data(i["pedir_ate"])))
            fatos.append(("Compra no plano", f"{plural(int(i['unidades']), 'unidade', 'unidades')}, {reais(i['valor'])}" if i["lotes"] else "nenhuma"))
        else:
            fatos += [("Situação", "fora de linha, não é comprado"), ("Em estoque", numero(p.base.estoque[sku].iloc[-1]))]
        fatos.append(("Vendas nas últimas 4 semanas", plural(int(vendas.sum()), "unidade", "unidades")))
        fatos.append(("Em alerta de reclamações", "sim" if sku in p.em_alerta else "não"))
        if caso := next((c for c in d["casos"] if c["sku"] == sku and not c.get("historico")), None):
            fatos += [("Decisão", f"{caso['acao']} ({caso['situacao']['texto'].lower()})"), ("Motivo", caso["houve"] or caso["motivo"])]
        elif pedido := next((x for x in d["pendentes"] if x["sku"] == sku), None):
            fatos.append(("Decisão", f"{pedido['acao']} (aguardando aprovação)"))
        if parado := next((x for x in d["parados"] if x["sku"] == sku), None):
            fatos += [("Em excesso", plural(parado["unidades"], "unidade", "unidades")), ("Dinheiro parado", reais(parado["valor"])), ("Recomendação", parado["recomendacao"])]
        return _resposta(self._nome(sku), [(r, v) for r, v in fatos if v], "decisoes" if caso else "plano")

    def lista(self, quais: str) -> dict:
        if quais not in LISTAS:
            raise ErroDeFerramenta(f"Lista desconhecida. Use {', '.join(LISTAS)}")
        d, itens = self._dados, self._painel.plano.itens
        por_valor = lambda linhas: sorted(linhas, key=lambda x: -x["valor"])  # noqa: E731
        secao, linhas, soma = {
            "acabam_primeiro": lambda: ("cenarios", [(x["sku"], f"{_dias(x['hoje'])}. Com a compra do plano, {_dias(x['atual'])}") for x in self._duracao.values()], None),
            "mais_vendidos": lambda: ("plano", [(s, f"{numero(v, 1)} por dia") for s, v in itens["por_dia"].sort_values(ascending=False).items()], None),
            "plano": lambda: ("plano", [(x["sku"], f"{plural(x['unidades'], 'unidade', 'unidades')}, {reais(x['valor'])}") for x in por_valor(d["plano"])], sum(x["valor"] for x in d["plano"])),
            "fora_do_orcamento": lambda: ("plano", [(x["sku"], f"custaria mais {reais(x['valor'])}") for x in por_valor(d["fora"])], sum(x["valor"] for x in d["fora"])),
            "parados": lambda: ("parados", [(x["sku"], f"{reais(x['valor'])} em {plural(x['unidades'], 'unidade', 'unidades')} a mais. {x['recomendacao']}") for x in por_valor(d["parados"])], sum(x["valor"] for x in d["parados"])),
            "em_alerta": lambda: ("decisoes", [(s, "em alerta") for s in sorted(self._painel.em_alerta)], None),
            "esperando_resposta": lambda: ("precisa", [(x["sku"], x["acao"] + (f", {reais(x['valor'])}" if x["valor"] else "")) for x in por_valor(d["pendentes"])], sum(x["valor"] for x in d["pendentes"])),
            "casos_do_agente": lambda: ("decisoes", [(c["sku"], f"{c['acao']} ({c['situacao']['texto'].lower()})") for c in d["casos"] if not c["por_regra"] and not c.get("historico")], None),
        }[quais]()
        if quais == "em_alerta" and self._painel.queixas is None:
            raise ErroDeFerramenta("As reclamações não foram lidas, então não dá para saber")
        fatos = [("Total", plural(len(linhas), "produto", "produtos") if quais != "esperando_resposta" else self._por_tipo()), *([("Soma" if quais != "esperando_resposta" else "Soma das compras", reais(soma))] if soma else []), *((self._nome(s), v) for s, v in linhas[:NA_LISTA])]
        return _resposta(LISTAS[quais][0].upper() + LISTAS[quais][1:], fatos, secao)

    def cenario(self, orcamento: float | None = None, orcamento_em_porcento: float | None = None, black_friday_em_porcento: float | None = None) -> dict:
        """Porcentagem do valor atual: 50 é a metade, 150 é metade a mais."""
        for valor in (orcamento, orcamento_em_porcento, black_friday_em_porcento):
            if valor is not None and (type(valor) not in (int, float) or not math.isfinite(valor) or valor < 0):
                raise ErroDeFerramenta("Os valores precisam ser números a partir de zero")
        if orcamento is None and orcamento_em_porcento is None and black_friday_em_porcento is None:
            raise ErroDeFerramenta("Diga o orçamento ou a força da Black Friday")
        hoje = self._painel.parametros.orcamento
        if orcamento_em_porcento is not None:
            orcamento = hoje * orcamento_em_porcento / 100
        if orcamento is not None and orcamento > orcamento_maximo(self._painel):
            raise ErroDeFerramenta(f"O simulador vai até {_cheio(orcamento_maximo(self._painel))}")
        forca = None
        if black_friday_em_porcento is not None:
            atual = simular(self._painel)["black_friday"]
            if atual is None:
                raise ErroDeFerramenta("Não há Black Friday no período do plano")
            forca = round(max(atual["atual"] * black_friday_em_porcento / 100, 1.0), 1)
            if forca > min(atual["maxima"], FORCA_MAXIMA):
                raise ErroDeFerramenta(f"O simulador vai até {numero(100 * atual['maxima'] / atual['atual'])}% da Black Friday do ano passado")
        r = simular(self._painel, orcamento, forca)
        a, s, tipos = r["atual"], r["simulado"], [m["tipo"] for m in r["mudancas"]]
        valor = r["orcamento"]["simulado"]
        fatos = [("Orçamento do cenário", _cheio(valor) + _diferenca(valor, hoje))]
        if r["black_friday"]:
            b = r["black_friday"]
            fatos.append(("Força da Black Friday", f"{numero(b['simulada'], 1)} vezes um dia normal" + _diferenca(b["simulada"], b["atual"])))
        fatos += [
            ("Compras no cenário", _cheio(s["compras"])), ("Compras no plano atual", _cheio(a["compras"])),
            ("Falta estimada no cenário", f"{numero(s['falta'])} unidades"), ("Falta mantendo o plano atual", f"{numero(a['falta'])} unidades" if r["cabe"] else f"{numero(a['falta'])} unidades, mas ele não cabe neste orçamento"),
            ("Ganho estimado no cenário", _cheio(s["ganho"])), ("Ganho mantendo o plano atual", _cheio(a["ganho"])),
            *((nome, numero(tipos.count(t))) for t, nome in (("entra", "Produtos que entram"), ("sai", "Produtos que saem"), ("aumenta", "Compras que aumentam"), ("diminui", "Compras que diminuem"))),
        ]
        return _resposta("Cenário simulado", fatos, "cenarios") | {"ajuste": {"orcamento": orcamento, "forca": forca}}


DESCRICOES = {
    "resumo": {"faz": "números do dia: o que espera aprovação, por tipo, orçamento usado e livre, alertas, dinheiro parado", "argumentos": {}},
    "produto": {"faz": "estoque, venda, prazo, compra, alerta e decisão de um produto", "argumentos": {"nome": "nome ou código do produto"}},
    "lista": {"faz": "até 8 produtos e o total", "argumentos": {"quais": LISTAS}},
    "cenario": {
        "faz": "refaz o plano com outro orçamento, outra Black Friday ou os dois. Use só os argumentos que mudam",
        "argumentos": {"orcamento": "em reais", "orcamento_em_porcento": "do atual: 80 é 20% a menos", "black_friday_em_porcento": "da do ano passado: 150 é 50% a mais"},
    },
}


def _resposta(titulo: str, fatos: list[tuple[str, str]], secao: str) -> dict:
    return {"titulo": titulo, "fatos": [{"rotulo": r, "valor": v} for r, v in fatos], "secao": secao}


def _dias(n: int) -> str:
    return "mais de 365 dias" if n >= 365 else plural(n, "dia", "dias")


def _diferenca(novo: float, atual: float) -> str:
    muda = round(100 * (novo / atual - 1)) if atual else 0
    return f", {abs(muda)}% a {'mais' if muda > 0 else 'menos'} que o atual" if muda else ", igual ao atual"
