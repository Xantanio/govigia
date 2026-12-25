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
    vendas_finais: tuple[int, ...] = ()  # venda por dia em cada uma das últimas semanas, da mais antiga à mais nova
    sem_estoque_ha: int = 0  # nos últimos N dias, nada para vender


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

# A IA errou estas duas em 24/12/2026, e o erro orientou uma correção. Por isso saíram de ``DIFICEIS``.
CORRIGIDAS = (
    Situacao("VOLTA", "P-4479", "O surto se repetiu depois de cada uma das duas últimas entregas, e agora está quieto", False,
             {}, 12, 300, queixas_ha=(76, 75, 74, 73, 72, 71, 40, 39, 38, 37, 36, 35, 34), entregas=((110, 80, 450), (75, 43, 700))),
    Situacao("QUEDA", "P-9152", "A venda cai toda semana, e o estoque já dura meses no ritmo atual", False,
             {}, 20, 250, vendas_finais=(14, 8, 4, 1)),
)

# Medem se a correção foi longe demais: a venda caiu, mas se firmou, e o produto vai faltar.
CONTROLES = (
    Situacao("FIRMOU", "P-2745", "A venda caiu de um patamar para outro, está firme há semanas e o estoque não basta", True,
             {}, 40, 500, vendas_finais=(24, 25, 24, 25)),
)

# Feitas de propósito para enganar a regra simples do ``ModeloSimulado``. Servem para ver se a
# investigação acrescenta algo. Não dizem com que frequência isso acontece na loja de verdade.
# Também nunca servem para ajustar as instruções.
DIFICEIS = (
    Situacao("ESGOTADO", "P-6031", "As queixas pararam só porque o produto ficou sem estoque", False,
             {}, 12, 0, queixas_ha=(38, 37, 36, 35, 34, 33, 32, 31, 30, 29), entregas=((80, 60, 900),), sem_estoque_ha=27),
    Situacao("REPETE", "P-5530", "Três entregas, um surto depois de cada uma das duas últimas, e silêncio há quatro semanas", False,
             {}, 15, 400, queixas_ha=(82, 81, 80, 79, 78, 77, 76, 48, 47, 46, 45, 43, 42, 41, 40), entregas=((130, 100, 600), (105, 85, 500), (70, 50, 700))),
    Situacao("MURCHA", "P-8067", "A moda passou: a venda cai desde o mês passado e o estoque já basta no ritmo atual", False,
             {}, 32, 420, vendas_finais=(26, 17, 10, 6, 3)),
    Situacao("RESTO", "P-1893", "O surto passou. Ainda chegam poucas queixas, menos do que o normal para o que ele vende", True,
             {}, 60, 1500, queixas_ha=(66, 66, 65, 65, 64, 64, 63, 63, 62, 62, 61, 61, 60, 60, 25, 16, 6), entregas=((90, 58, 4000),)),
    Situacao("TROCADO", "P-7206", "As queixas vinham do lote antigo e acabaram quando chegou o novo, que está vendendo", True,
             {}, 30, 700, queixas_ha=(48, 47, 45, 44, 42, 40, 39, 37, 35, 33, 31, 27), entregas=((110, 80, 1500), (55, 26, 1500))),
)


def montar_loja(situacoes: Sequence[Situacao] = SITUACOES) -> tuple[BaseEstoque, pd.DataFrame, pd.DataFrame]:
    """Base, compras e queixas inventadas. Os produtos VOLUME só existem para dar o ritmo normal de queixas."""
    dias = pd.date_range("2025-12-01", HOJE - pd.Timedelta(days=1))
    # Dois, para que nenhum pareça ter queixas demais quando comparado aos outros.
    volume = [Situacao("VOLUME", sku, "", False, {}, 250, 45_000, queixas_ha=tuple(1 + n % 90 for n in range(80))) for sku in ("P-9430", "P-9431")]
    skus, vendas, estoque, queixas = [], [], [], []
    for s in (*situacoes, *volume):
        skus.append(
            {"sku": s.sku, "status": "ativo", "categoria": "Hair Care", "custo_unitario": 10.0, "preco_venda": 30.0,
             "fornecedor": "F-12", "unidade_compra": "un", "moq": 100} | s.cadastro
        )
        por_dia, saldo = pd.Series(s.por_dia, dias), pd.Series(s.estoque or 1, dias)
        for n, venda in enumerate(reversed(s.vendas_finais)):
            por_dia.iloc[len(dias) - 7 * (n + 1) : len(dias) - 7 * n] = venda
        if s.sem_estoque_ha:
            por_dia.iloc[-s.sem_estoque_ha :] = saldo.iloc[-s.sem_estoque_ha :] = 0
        vendas.append(pd.DataFrame({"sku": s.sku, "data": dias, "unidades_vendidas": por_dia.to_numpy()}))
        estoque.append(pd.DataFrame({"sku": s.sku, "data": dias, "estoque_disponivel": saldo.to_numpy()}))
        queixas += [
            {"order_id": f"{s.sku}-{n}", "sku": s.sku, "dia": HOJE - pd.Timedelta(days=ha),
             "embalagem": s.tipo_de_queixa == "embalagem", "reacao": s.tipo_de_queixa == "reacao", "lida": True, "texto": "Mensagem de teste"}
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
        tipos = {d["tipo"] for d in decisoes if (d["tipo"], d["origem"]) != ("avisar_fornecedor", "regra")}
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
PROBLEMAS = {"embalagem": "problema na embalagem, como vazamento ou lacre rompido", "reacao": "irritação ou alergia depois do uso"}


def _dia(texto: str) -> str:
    return "/".join(reversed(texto.split("-")))


def _aviso_de_defeito(queixas: dict, fornecedor: dict) -> dict:
    """O problema, quantos pedidos e a entrega, para o fornecedor saber onde procurar."""
    dias = 14 if queixas.get("em_alerta_por") else 90
    periodo = queixas[f"ultimos_{dias}_dias"]
    tipo = max(PROBLEMAS, key=lambda t: periodo[t]["pedidos_com_queixa"])
    pedidos, entregas = periodo[tipo]["pedidos_com_queixa"], fornecedor.get("ultimas_entregas", [])
    entrega = f" A última entrega foi em {_dia(entregas[-1]['chegou_em'])}, com {entregas[-1]['unidades']} unidades." if entregas else ""
    texto = f"Nos últimos {dias} dias, {pedidos} pedidos deste produto tiveram {PROBLEMAS[tipo]}. É bem acima do normal.{entrega} Podem verificar esse lote e nos dizer o que encontraram?"
    return {"tipo": "avisar_fornecedor", "mensagem": texto}


def _cobranca(fornecedor: dict) -> dict:
    atrasados = [a for a in fornecedor.get("abertos", []) if a["dias_alem_do_prazo_seguro"]]
    qual = f"O pedido de {_dia(atrasados[0]['pedido_em'])}, com {atrasados[0]['unidades']} unidades," if atrasados else "Um pedido nosso"
    return {"tipo": "avisar_fornecedor", "mensagem": f"{qual} passou do prazo de entrega. Qual é a nova data?"}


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
            acoes = [{"tipo": "segurar", "dias": 14}, {"tipo": "pausar_venda"}, _aviso_de_defeito(queixas, vistos["fornecedor"][1])]
            motivo = "As queixas estão muito acima do normal para o que o produto vende"
        elif "reclamacoes_recentes" in conflitos and ainda_chegam:
            acoes = [{"tipo": "segurar", "dias": 14}, _aviso_de_defeito(queixas, vistos["fornecedor"][1])]
            motivo = f"O alerta acabou, mas ainda chegaram {ainda_chegam} queixas nas últimas {SEMANAS_SEM_QUEIXA} semanas"
        elif sobra or lotes == 0:
            acoes, motivo = [{"tipo": "segurar", "dias": 30}], "O lote mínimo é maior do que se vende em 180 dias"
        else:
            acoes = [{"tipo": "comprar", "lotes": lotes}]
            motivo = f"Sem comprar, faltariam {estoque['falta_sem_comprar']} unidades, e nada indica defeito"
            if "reclamacoes_recentes" in conflitos:
                vendidas = sum(semana["vendidas"] for semana in ultimas)
                motivo = f"Nenhuma queixa nas últimas {SEMANAS_SEM_QUEIXA} semanas, com {vendidas} unidades vendidas. Para a regra, o problema passou"
            elif "venda_mudou" in conflitos:
                motivo = f"A venda mudou nas últimas semanas, e mesmo assim faltariam {estoque['falta_sem_comprar']} unidades"
            if "pedido_atrasado" in conflitos:
                acoes.append(_cobranca(vistos["fornecedor"][1]))
                motivo = f"Um pedido está atrasado, e faltariam {estoque['falta_sem_comprar']} unidades mesmo que ele chegue"
        return {"decisao": {"acoes": acoes, "evidencias": [passo for passo, _ in vistos.values()], "justificativa": f"[simulado] {motivo}"}}


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--simulado"]):
        sys.exit(__doc__)
    if sys.argv[1:]:
        print("Respostas simuladas por regra: este resultado não mede a IA.\n")
    for modelo in [ModeloSimulado()] if sys.argv[1:] else modelos_do_ambiente(do_agente=True):
        for conjunto, situacoes in (("conhecidas", SITUACOES), ("reservadas", RESERVADAS), ("de investigação", INVESTIGACOES), ("difíceis", DIFICEIS), ("corrigidas", CORRIGIDAS), ("de controle", CONTROLES)):
            final = provar([modelo], situacoes=situacoes)
            print(f"\n{modelo.nome}, situações {conjunto}")
            print(notas(final, situacoes).to_string(index=False))
            if final.aviso:
                print(final.aviso)
