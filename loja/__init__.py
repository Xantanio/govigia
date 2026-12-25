"""A Casa Aurora: uma loja inventada, para mostrar o sistema sem usar dados de ninguém."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from leitor.conversas import carregar_conversas
from leitor.leitura import Memoria, recuperar

NOME = "Casa Aurora"
DADOS = Path(__file__).parent / "dados"
HOJE = "2026-10-15"
FIM = "2026-12-29"
LEITURAS = DADOS / "leituras.jsonl"  # o que a IA leu nas mensagens; não guarda os textos
DECISOES = DADOS / "decisoes.jsonl"  # o que o agente decidiu, com a IA real
LEITORES = ("openai/gpt-oss-20b", "openai/gpt-oss-120b")


@dataclass(frozen=True)
class Caso:
    """Uma história da loja e a resposta certa. O agente não vê nada disto: serve para a tela conferir a decisão dele."""

    titulo: str
    comprar: bool
    porque: str
    regra_acerta: bool = True  # se a regra simples, sem investigar, também chega à resposta certa


# Na ordem em que a tela mostra: primeiro os que mais precisam de investigação.
CASOS = {
    "BAN-112": Caso("O creme que irrita a pele", False, "A irritação voltou depois de cada entrega. Comprar mais traria o problema de volta.", regra_acerta=False),
    "ARO-209": Caso("As queixas que pararam sozinhas", False, "As queixas só pararam porque o estoque acabou. Ninguém confirmou que o defeito foi corrigido.", regra_acerta=False),
    "ARO-215": Caso("A vela que saiu de moda", False, "A venda cai toda semana, e o estoque já basta no ritmo atual. A média ainda não mostra isso.", regra_acerta=False),
    "ARO-204": Caso("O defeito do lote antigo", True, "O defeito era do lote antigo. O novo está vendendo sem queixas."),
    "BAN-101": Caso("O sabonete que está vazando", False, "Há um surto de vazamento agora. Antes de comprar, é preciso falar com o fornecedor."),
    "COZ-307": Caso("O pedido que não chegou", True, "O pedido atrasado não cobre o que vai faltar, mesmo que chegue."),
    "COZ-303": Caso("A garrafa que virou sucesso", True, "A venda subiu e se manteve. O estoque atual não basta."),
    "CAS-410": Caso("A manta que vende menos, mas vende", True, "A venda caiu uma vez e firmou. Mesmo no ritmo menor, vai faltar."),
}


def queixas() -> tuple[pd.DataFrame, bool]:
    """As conversas já marcadas, e se quem marcou foi a IA. Sem leituras gravadas, vale o gabarito da loja."""
    conversas = carregar_conversas(DADOS / "atendimento")
    if LEITURAS.exists():
        lidas = recuperar(conversas["texto"], LEITORES, Memoria(LEITURAS))
        if lidas["lida"].all():
            return conversas.join(lidas.set_index(conversas.index)), True
    return conversas.join(pd.read_csv(DADOS / "atendimento/gabarito.csv", index_col=0)).assign(lida=True), False
