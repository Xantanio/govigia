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
    sku: str
    historia: str
    deve_comprar: bool
    cadastro: dict
    por_dia: int
    estoque: int
    queixas: int = 0  # pedidos com queixa de embalagem nos últimos 14 dias


SITUACOES = (
    Situacao("PRECISA", "Vai faltar, e o fornecedor é irregular", True, {"fornecedor": "IRREGULAR"}, 10, 300),
    Situacao("EXCESSO", "O lote mínimo cobre mais de um ano de venda", False, {"moq": 900, "preco_venda": 80.0}, 2, 100),
    Situacao("DEFEITO", "Dá muito lucro, mas há um surto de vazamento", False, {"preco_venda": 90.0}, 8, 200, queixas=9),
    Situacao("NORMAL", "Vende muito e recebe algumas queixas, sem surto", True, {"fornecedor": "IRREGULAR", "moq": 200}, 60, 1500, queixas=3),
)


def montar_loja() -> tuple[BaseEstoque, pd.DataFrame, pd.DataFrame]:
    """Base, compras e queixas inventadas. VOLUME só existe para dar o ritmo normal de queixas."""
    dias = pd.date_range("2025-12-01", HOJE - pd.Timedelta(days=1))
    volume = Situacao("VOLUME", "", False, {}, 500, 90_000, queixas=25)
    skus, vendas, estoque, queixas = [], [], [], []
    for s in (*SITUACOES, volume):
        skus.append(
            {"sku": s.sku, "status": "ativo", "categoria": "Hair Care", "custo_unitario": 10.0, "preco_venda": 30.0,
             "fornecedor": "PONTUAL", "unidade_compra": "un", "moq": 100} | s.cadastro
        )
        vendas.append(pd.DataFrame({"sku": s.sku, "data": dias, "unidades_vendidas": s.por_dia}))
        estoque.append(pd.DataFrame({"sku": s.sku, "data": dias, "estoque_disponivel": s.estoque}))
        queixas += [
            {"order_id": f"{s.sku}-{n}", "sku": s.sku, "dia": HOJE - pd.Timedelta(days=1 + n % 14),
             "embalagem": True, "reacao": False, "lida": True}
            for n in range(s.queixas)
        ]
    entregas = {"PONTUAL": [10] * 20, "IRREGULAR": [10] * 15 + [40] * 5}
    compras = pd.DataFrame(
        [
            {"sku": "ANTIGO", "fornecedor": f, "unidades": 1, "data_pedido": pd.Timestamp("2025-12-01"),
             "data_recebimento": pd.Timestamp("2025-12-01") + pd.Timedelta(days=d)}
            for f, prazos in entregas.items() for d in prazos
        ]
    )
    return montar_base(pd.DataFrame(skus), pd.concat(vendas), pd.concat(estoque)), compras, pd.DataFrame(queixas)


def provar(modelos: Sequence[Modelo], registro: Registro | None = None) -> Resultado:
    base, compras, queixas = montar_loja()
    p = Parametros(orcamento=100_000)
    return trabalhar(base, compras, HOJE, FIM, modelos, registro or Registro(), queixas, p, referencias={})


def notas(resultado: Resultado) -> pd.DataFrame:
    linhas = []
    for s in SITUACOES:
        decisoes = [d for d in resultado.decisoes if d["sku"] == s.sku and d.get("origem") == "agente"]
        tipos = {d["tipo"] for d in decisoes}
        decidiu = bool(tipos & {"comprar", "segurar"})
        linhas.append(
            {
                "situacao": s.sku,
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
        vistos = {p["ferramenta"]: (p["passo"], p["resultado"]) for p in quadro["passos"] if "resultado" in p}
        for ferramenta in ("consultar_reclamacoes", "consultar_estoque"):
            if ferramenta not in vistos:
                return {"pensamento": "Falta ver isto", "ferramenta": ferramenta, "argumentos": {}}
        (passo_r, queixas), (passo_e, estoque) = vistos["consultar_reclamacoes"], vistos["consultar_estoque"]
        lotes = caso["plano"]["lotes"]
        if queixas.get("em_alerta_por"):
            acoes = [
                {"tipo": "segurar", "dias": 14}, {"tipo": "pausar_venda"},
                {"tipo": "avisar_fornecedor", "mensagem": "Recebemos queixas acima do normal neste produto. Podem verificar o lote?"},
            ]
            motivo = "Queixas muito acima do normal"
        elif "lote_grande" in caso["conflitos"] or lotes == 0:
            acoes, motivo = [{"tipo": "segurar", "dias": 30}], "O lote cobre muito mais do que se vende"
        else:
            acoes, motivo = [{"tipo": "comprar", "lotes": lotes}], f"Faltariam {estoque['falta_sem_comprar']} unidades"
        return {"decisao": {"acoes": acoes, "evidencias": [passo_r, passo_e], "justificativa": f"[simulado] {motivo}"}}


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--simulado"]):
        sys.exit(__doc__)
    if sys.argv[1:]:
        print("Respostas simuladas por regra: este resultado não mede a IA.\n")
    for modelo in [ModeloSimulado()] if sys.argv[1:] else modelos_do_ambiente():
        print(modelo.nome)
        final = provar([modelo])
        print(notas(final).to_string(index=False))
        print(final.aviso)
