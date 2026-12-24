"""A Casa Aurora: uma loja inventada, para mostrar o sistema sem usar dados de ninguém."""

from pathlib import Path

import pandas as pd

from leitor.conversas import carregar_conversas
from leitor.leitura import Memoria, recuperar

DADOS = Path(__file__).parent / "dados"
HOJE = "2026-10-15"
FIM = "2026-12-29"
LEITURAS = DADOS / "leituras.jsonl"  # o que a IA leu nas mensagens; não guarda os textos
DECISOES = DADOS / "decisoes.jsonl"  # o que o agente decidiu, com a IA real
LEITORES = ("openai/gpt-oss-20b", "openai/gpt-oss-120b")


def queixas() -> tuple[pd.DataFrame, bool]:
    """As conversas já marcadas, e se quem marcou foi a IA. Sem leituras gravadas, vale o gabarito da loja."""
    conversas = carregar_conversas(DADOS / "atendimento")
    if LEITURAS.exists():
        lidas = recuperar(conversas["texto"], LEITORES, Memoria(LEITURAS))
        if lidas["lida"].all():
            return conversas.join(lidas.set_index(conversas.index)), True
    return conversas.join(pd.read_csv(DADOS / "atendimento/gabarito.csv", index_col=0)).assign(lida=True), False
