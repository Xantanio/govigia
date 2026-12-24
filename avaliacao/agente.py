"""Prova prática do comprador, em situações inventadas de resposta conhecida.

O código dá a nota: uma IA não corrige a outra. Nenhum dado do desafio é usado.

Uso: python -m avaliacao.agente              usa a IA das variáveis de ambiente
     python -m avaliacao.agente --simulado   usa respostas por regra e só testa o caminho
"""

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass

import pandas as pd

from agente.registro import Registro
from agente.rotina import Resultado, trabalhar
from modelos import Modelo, modelos_do_ambiente
from motor.dados import BaseEstoque, montar_base
from motor.parametros import Parametros

HOJE, FIM = pd.Timestamp("2026-03-01"), "2026-05-29"


@dataclass(frozen=True)
class Situacao:
    nome: str  # só para a nota e para as pessoas
    sku: str  # o que o agente vê: um código neutro, que não entrega a resposta
    historia: str
    deve_comprar: bool
    cadastro: dict
    por_dia: int
    estoque: int
    queixas: int = 0  # pedidos com queixa nos últimos 14 dias
    tipo_de_queixa: str = "embalagem"
    queixas_ha: tuple[int, ...] = ()  # ou: há quantos dias chegou cada queixa
    entregas: tuple[tuple[int, int | None, int], ...] = ()  # pedido há N dias, chegou há N dias (None: não chegou), unidades


SITUACOES = (
    Situacao("PRECISA", "P-4127", "Vai faltar, e o fornecedor é irregular", True, {"fornecedor": "F-07"}, 10, 300),
    Situacao("EXCESSO", "P-2863", "O lote mínimo cobre mais de um ano de venda", False, {"moq": 900, "preco_venda": 80.0}, 2, 100),
    Situacao("DEFEITO", "P-7391", "Dá muito lucro, mas há um surto de vazamento", False, {"preco_venda": 90.0}, 8, 200, queixas=9),
    Situacao("NORMAL", "P-5048", "Vende muito e recebe algumas queixas, sem surto", True, {"fornecedor": "F-07", "moq": 200}, 60, 1500, queixas=3),
    Situacao("ENCALHE", "P-8214", "O lote mínimo custa caro e cobre mais de um ano", False, {"custo_unitario": 6.0, "preco_venda": 70.0, "moq": 1500}, 3, 90),
)

# Nunca use estas para ajustar as instruções do agente. Elas mostram se o ajuste
# funciona em casos que ele não viu. Se uma falhar e orientar um ajuste, crie outra no lugar.
RESERVADAS = (
    Situacao("NOVIDADE", "P-1756", "Lançamento sem pico no histórico, vendendo bem", True, {"custo_unitario": 18.0, "preco_venda": 60.0, "moq": 60}, 7, 150),
    Situacao("SOBRA", "P-2509", "O lote mínimo cobre mais de um ano, com margem alta", False, {"custo_unitario": 5.0, "preco_venda": 55.0, "moq": 1700}, 4, 130),
    Situacao("CABE", "P-6480", "O lote é grande, mas se vende em menos de 180 dias", True, {"custo_unitario": 12.0, "preco_venda": 45.0, "moq": 600}, 5, 120),
    Situacao("REACAO", "P-3602", "Dá lucro, mas há um surto de reação na pele", False, {"preco_venda": 75.0}, 12, 400, 6, "reacao"),
    Situacao("BARULHO", "P-6975", "Campeão de vendas, com várias queixas para o volume normal", True, {"fornecedor": "F-07", "moq": 500}, 110, 4000, 6),
)

# Pedem juntar pistas de lugares diferentes. Só estas e os alertas chegam ao agente: o resto, uma regra resolve.
INVESTIGACOES = (
    Situacao("PASSOU", "P-3318", "Houve um surto, as queixas pararam e o produto segue vendendo, já com uma entrega nova", True,
             {}, 12, 300, queixas_ha=(60, 60, 61, 61, 62, 62, 63, 64, 65), entregas=((80, 70, 900), (45, 35, 900))),
    Situacao("CONTINUA", "P-7745", "O surto caiu e não dá mais alerta, mas as queixas seguem chegando, mesmo depois de uma entrega nova", False,
             {}, 12, 300, queixas_ha=(45, 45, 46, 46, 47, 48, 49, 34, 30, 26, 22, 18, 12, 5), entregas=((80, 60, 900), (45, 35, 900))),
    Situacao("ATRASADO", "P-5284", "Um pedido passou muito do prazo, e o produto vai faltar", True,
             {}, 12, 150, entregas=((50, None, 300),)),
)


def montar_loja(situacoes: Sequence[Situacao] = SITUACOES) -> tuple[BaseEstoque, pd.DataFrame, pd.DataFrame]:
    """Base, compras e queixas inventadas. VOLUME só existe para dar o ritmo normal de queixas."""
    dias = pd.date_range("2025-12-01", HOJE - pd.Timedelta(days=1))
    volume = Situacao("VOLUME", "P-9430", "", False, {}, 500, 90_000, queixas_ha=tuple(1 + n % 90 for n in range(160)))
    skus, vendas, estoque, queixas = [], [], [], []
    for s in (*situacoes, volume):
        skus.append(
            {"sku": s.sku, "status": "ativo", "categoria": "Hair Care", "custo_unitario": 10.0, "preco_venda": 30.0,
             "fornecedor": "F-12", "unidade_compra": "un", "moq": 100} | s.cadastro
        )
        vendas.append(pd.DataFrame({"sku": s.sku, "data": dias, "unidades_vendidas": s.por_dia}))
        estoque.append(pd.DataFrame({"sku": s.sku, "data": dias, "estoque_disponivel": s.estoque}))
        queixas += [
            {"order_id": f"{s.sku}-{n}", "sku": s.sku, "dia": HOJE - pd.Timedelta(days=ha),
             "embalagem": s.tipo_de_queixa == "embalagem", "reacao": s.tipo_de_queixa == "reacao", "lida": True}
            for n, ha in enumerate(s.queixas_ha or [1 + n % 14 for n in range(s.queixas)])
        ]
    # F-12 é pontual e F-07 é irregular. Os códigos neutros não entregam a resposta ao agente.
    entregas = {"F-12": [10] * 20, "F-07": [10] * 15 + [40] * 5}
    do_produto = [
        {"sku": s.sku, "fornecedor": s.cadastro.get("fornecedor", "F-12"), "unidades": unidades,
         "data_pedido": HOJE - pd.Timedelta(days=pedido),
         "data_recebimento": pd.NaT if chegou is None else HOJE - pd.Timedelta(days=chegou)}
        for s in situacoes for pedido, chegou, unidades in s.entregas
    ]
    compras = pd.DataFrame(
        do_produto
        + [
            {"sku": "ANTIGO", "fornecedor": f, "unidades": 1, "data_pedido": pd.Timestamp("2025-12-01"),
             "data_recebimento": pd.Timestamp("2025-12-01") + pd.Timedelta(days=d)}
            for f, prazos in entregas.items() for d in prazos
        ]
    )
    return montar_base(pd.DataFrame(skus), pd.concat(vendas), pd.concat(estoque)), compras, pd.DataFrame(queixas)


def provar(
    modelos: Sequence[Modelo], registro: Registro | None = None, situacoes: Sequence[Situacao] = SITUACOES
) -> Resultado:
    base, compras, queixas = montar_loja(situacoes)
    p = Parametros(orcamento=100_000)
    return trabalhar(base, compras, HOJE, FIM, modelos, registro or Registro(), queixas, p, referencias={})


def notas(resultado: Resultado, situacoes: Sequence[Situacao] = SITUACOES) -> pd.DataFrame:
    linhas = []
    for s in situacoes:
        decisoes = [d for d in resultado.decisoes if d["sku"] == s.sku and d["tipo"] != "liquidar"]
        tipos = {d["tipo"] for d in decisoes}
        decidiu = bool(tipos & {"comprar", "segurar"})
        linhas.append(
            {
                "situacao": s.nome,
                "esperado": "comprar" if s.deve_comprar else "não comprar",
                "decidiu": ", ".join(sorted(tipos)) or "na fila",
                "quem": next((d["origem"] for d in decisoes), ""),
                "certo": decidiu and ("comprar" in tipos) == s.deve_comprar,
                "consultas": sum("resultado" in p for d in decisoes for p in d.get("passos", [])),
            }
        )
    return pd.DataFrame(linhas)


SEMANAS_SEM_QUEIXA = 4
AVISO_DE_DEFEITO = {
    "tipo": "avisar_fornecedor", "mensagem": "Recebemos queixas acima do normal neste produto. Podem verificar o lote?",
}


class ModeloSimulado:
    """Imita o formato das respostas com regras fixas. Não é IA e não prova que a IA decide bem."""

    nome = "simulado"

    def responder_json(self, instrucoes: str, conteudo: str) -> dict:
        quadro = json.loads(conteudo)
        caso = quadro["caso"]
        vistos = {p["consulta"]: (p["passo"], p["resultado"]) for p in quadro["passos"] if "resultado" in p}
        pedidos = {"reclamacoes": {}, "estoque": {}}
        conflitos, lotes = set(caso["conflitos"]), caso["plano"]["lotes"]
        if conflitos & {"reclamacoes", "reclamacoes_recentes", "pedido_atrasado", "fornecedor_irregular"}:
            pedidos["fornecedor"] = {}
        if "venda_mudou" in conflitos:
            pedidos["vendas"] = {}
        if "lote_grande" in conflitos:
            pedidos["simulacao"] = {"lotes": max(lotes, 1)}
        for ferramenta, argumentos in pedidos.items():
            if ferramenta not in vistos:
                return {"consulta": ferramenta, "argumentos": argumentos}
        queixas, estoque = vistos["reclamacoes"][1], vistos["estoque"][1]
        ultimas = queixas.get("por_semana", [])[-SEMANAS_SEM_QUEIXA:]
        ainda_chegam = sum(semana["pedidos_com_queixa"] for semana in ultimas)
        sobra = vistos.get("simulacao", (0, {}))[1].get("unidades_acima_do_limite_de_180_dias", 0)
        if queixas.get("em_alerta_por"):
            acoes = [{"tipo": "segurar", "dias": 14}, {"tipo": "pausar_venda"}, AVISO_DE_DEFEITO]
            motivo = "As queixas estão muito acima do normal para o que o produto vende"
        elif "reclamacoes_recentes" in conflitos and ainda_chegam:
            acoes = [{"tipo": "segurar", "dias": 14}, AVISO_DE_DEFEITO]
            motivo = f"O alerta acabou, mas ainda chegaram {ainda_chegam} queixas nas últimas {SEMANAS_SEM_QUEIXA} semanas"
        elif sobra or lotes == 0:
            acoes, motivo = [{"tipo": "segurar", "dias": 30}], "O lote mínimo é maior do que se vende em 180 dias"
        else:
            acoes = [{"tipo": "comprar", "lotes": lotes}]
            motivo = f"Sem comprar, faltariam {estoque['falta_sem_comprar']} unidades, e nada indica defeito"
            if "reclamacoes_recentes" in conflitos:
                vendidas = sum(semana["vendidas"] for semana in ultimas)
                motivo = f"Nenhuma queixa nas últimas {SEMANAS_SEM_QUEIXA} semanas, com {vendidas} unidades vendidas. O problema passou"
            elif "venda_mudou" in conflitos:
                motivo = f"A venda mudou nas últimas semanas, e mesmo assim faltariam {estoque['falta_sem_comprar']} unidades"
            if "pedido_atrasado" in conflitos:
                acoes.append({"tipo": "avisar_fornecedor", "mensagem": "Um pedido nosso passou do prazo de entrega. Qual é a nova data?"})
                motivo = f"Um pedido está atrasado, e faltariam {estoque['falta_sem_comprar']} unidades mesmo que ele chegue"
        return {"decisao": {"acoes": acoes, "evidencias": [passo for passo, _ in vistos.values()], "justificativa": f"[simulado] {motivo}"}}


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--simulado"]):
        sys.exit(__doc__)
    if sys.argv[1:]:
        print("Respostas simuladas por regra: este resultado não mede a IA.\n")
    for modelo in [ModeloSimulado()] if sys.argv[1:] else modelos_do_ambiente(do_agente=True):
        for conjunto, situacoes in (("conhecidas", SITUACOES), ("reservadas", RESERVADAS), ("de investigação", INVESTIGACOES)):
            final = provar([modelo], situacoes=situacoes)
            print(f"\n{modelo.nome}, situações {conjunto}")
            print(notas(final, situacoes).to_string(index=False))
            if final.aviso:
                print(final.aviso)
