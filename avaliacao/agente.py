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


def montar_loja(situacoes: Sequence[Situacao] = SITUACOES) -> tuple[BaseEstoque, pd.DataFrame, pd.DataFrame]:
    """Base, compras e queixas inventadas. VOLUME só existe para dar o ritmo normal de queixas."""
    dias = pd.date_range("2025-12-01", HOJE - pd.Timedelta(days=1))
    volume = Situacao("VOLUME", "P-9430", "", False, {}, 500, 90_000, queixas=25)
    skus, vendas, estoque, queixas = [], [], [], []
    for s in (*situacoes, volume):
        skus.append(
            {"sku": s.sku, "status": "ativo", "categoria": "Hair Care", "custo_unitario": 10.0, "preco_venda": 30.0,
             "fornecedor": "F-12", "unidade_compra": "un", "moq": 100} | s.cadastro
        )
        vendas.append(pd.DataFrame({"sku": s.sku, "data": dias, "unidades_vendidas": s.por_dia}))
        estoque.append(pd.DataFrame({"sku": s.sku, "data": dias, "estoque_disponivel": s.estoque}))
        queixas += [
            {"order_id": f"{s.sku}-{n}", "sku": s.sku, "dia": HOJE - pd.Timedelta(days=1 + n % 14),
             "embalagem": s.tipo_de_queixa == "embalagem", "reacao": s.tipo_de_queixa == "reacao", "lida": True}
            for n in range(s.queixas)
        ]
    # F-12 é pontual e F-07 é irregular. Os códigos neutros não entregam a resposta ao agente.
    entregas = {"F-12": [10] * 20, "F-07": [10] * 15 + [40] * 5}
    compras = pd.DataFrame(
        [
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
        decisoes = [d for d in resultado.decisoes if d["sku"] == s.sku and d.get("origem") == "agente"]
        tipos = {d["tipo"] for d in decisoes}
        decidiu = bool(tipos & {"comprar", "segurar"})
        linhas.append(
            {
                "situacao": s.nome,
                "esperado": "comprar" if s.deve_comprar else "não comprar",
                "decidiu": ", ".join(sorted(tipos)) or "não investigado",
                "certo": decidiu and ("comprar" in tipos) == s.deve_comprar,
                "consultas": sum("resultado" in p for d in decisoes for p in d.get("passos", [])),
            }
        )
    return pd.DataFrame(linhas)


class ModeloSimulado:
    """Imita o formato das respostas com regras fixas. Não é IA e não prova que a IA decide bem."""

    nome = "simulado"

    def responder_json(self, instrucoes: str, conteudo: str) -> dict:
        quadro = json.loads(conteudo)
        caso = quadro["caso"]
        vistos = {p["consulta"]: (p["passo"], p["resultado"]) for p in quadro["passos"] if "resultado" in p}
        pedidos = {"reclamacoes": {}, "estoque": {}}
        if "fornecedor_irregular" in caso["conflitos"]:
            pedidos["fornecedor"] = {}
        if "lote_grande" in caso["conflitos"]:
            pedidos["simulacao"] = {"lotes": 1}
        for ferramenta, argumentos in pedidos.items():
            if ferramenta not in vistos:
                return {"consulta": ferramenta, "argumentos": argumentos}
        queixas, estoque = vistos["reclamacoes"][1], vistos["estoque"][1]
        lotes = caso["plano"]["lotes"]
        if queixas.get("em_alerta_por"):
            acoes = [
                {"tipo": "segurar", "dias": 14}, {"tipo": "pausar_venda"},
                {"tipo": "avisar_fornecedor", "mensagem": "Recebemos queixas acima do normal neste produto. Podem verificar o lote?"},
            ]
            motivo = "As queixas estão muito acima do normal para o que o produto vende"
        elif "lote_grande" in caso["conflitos"] or lotes == 0:
            acoes, motivo = [{"tipo": "segurar", "dias": 30}], "O lote mínimo é maior do que se vende em 180 dias"
        else:
            acoes, motivo = [{"tipo": "comprar", "lotes": lotes}], f"Sem comprar, faltariam {estoque['falta_sem_comprar']} unidades, e nada indica defeito"
        return {"decisao": {"acoes": acoes, "evidencias": [passo for passo, _ in vistos.values()], "justificativa": f"[simulado] {motivo}"}}


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--simulado"]):
        sys.exit(__doc__)
    if sys.argv[1:]:
        print("Respostas simuladas por regra: este resultado não mede a IA.\n")
    for modelo in [ModeloSimulado()] if sys.argv[1:] else modelos_do_ambiente(do_agente=True):
        for conjunto, situacoes in (("conhecidas", SITUACOES), ("reservadas", RESERVADAS)):
            final = provar([modelo], situacoes=situacoes)
            print(f"\n{modelo.nome}, situações {conjunto}")
            print(notas(final, situacoes).to_string(index=False))
            if final.aviso:
                print(final.aviso)
