"""O que há para dizer ao fornecedor sobre um produto, achado por regra: pedido atrasado ou surto de defeito.

Os fatos saem das mesmas consultas do comprador. Com eles se monta o texto padrão, que não depende de IA.
"""

from dataclasses import dataclass

from ferramentas import Consultas
from ferramentas.consultas import JANELA_QUEIXAS

DIAS_ATE_COBRAR_DE_NOVO = 14
PROBLEMAS = {"embalagem": "problema na embalagem, como vazamento ou lacre rompido", "reacao": "irritação ou alergia depois do uso"}


@dataclass(frozen=True)
class Ocorrencia:
    fatos: tuple[tuple[str, str], ...]  # rótulo e valor. É tudo o que a mensagem pode afirmar
    essenciais: tuple[str, ...]  # sem estes valores, o fornecedor não sabe do que se trata
    paragrafos: tuple[str, ...]
    pedidos: tuple[str, ...]  # o que se pede ao fornecedor

    def texto_padrao(self, fornecedor: str = "", loja: str = "") -> str:
        saudacao = f"Olá, equipe da {fornecedor}." if fornecedor else "Olá."
        assinatura = f"Equipe de compras da {loja}" if loja else "Equipe de compras"
        return "\n\n".join([saudacao, *self.paragrafos, " ".join(self.pedidos), f"Agradecemos o retorno.\n{assinatura}"])


def _dia(texto: str) -> str:
    return "/".join(reversed(texto.split("-")))


def _pedidos(quantos: int) -> str:
    return f"{quantos} pedido" if quantos == 1 else f"{quantos} pedidos"


def achar(consultas: Consultas, sku: str, nome: str) -> Ocorrencia | None:
    """``None``: não há atraso nem surto, então a regra não tem o que dizer."""
    queixas = consultas.reclamacoes(sku)
    surtos = queixas.get("em_alerta_por", [])
    try:
        entregas = consultas.fornecedor(sku)
    except KeyError:  # nenhum pedido recebido deste fornecedor: não há prazo para comparar
        entregas = {"abertos": [], "ultimas_entregas": []}
    atrasados = [a for a in entregas["abertos"] if a["dias_alem_do_prazo_seguro"] > 0]
    if not surtos and not atrasados:
        return None
    produto = f"{nome} ({sku})" if nome != sku else sku
    fatos, essenciais, paragrafos, pedidos = [("Produto", produto)], [sku], [], []
    for a in atrasados:
        dia, unidades = _dia(a["pedido_em"]), a["unidades"]
        prazo, alem = entregas["prazo_seguro_dias"], a["dias_alem_do_prazo_seguro"]
        fatos += [
            ("Pedido que não chegou", f"feito em {dia}, com {unidades} unidades"),
            ("Dias desde o pedido", str(prazo + alem)),
            ("Prazo que o fornecedor costuma cumprir", f"até {prazo} dias"),
            ("Dias além desse prazo", str(alem)),
        ]
        essenciais += [dia, str(prazo + alem)]
        paragrafos.append(
            f"O nosso pedido de {dia}, com {unidades} unidades de {produto}, ainda não chegou. "
            f"Já são {prazo + alem} dias. O prazo que vocês costumam cumprir é de até {prazo}."
        )
    if atrasados:
        pedidos.append("Qual é a nova data de entrega? Se uma parte puder vir antes, também ajuda.")
    if surtos:
        periodo, linhas = queixas[f"ultimos_{JANELA_QUEIXAS}_dias"], []
        for tipo in surtos:
            quantos = periodo[tipo]["pedidos_com_queixa"]
            fatos.append((f"Clientes com queixa nos últimos {JANELA_QUEIXAS} dias", f"{_pedidos(quantos)}, por {PROBLEMAS[tipo]}"))
            essenciais.append(str(quantos))
            linhas.append(f"{_pedidos(quantos)} com {PROBLEMAS[tipo]}")
        paragrafo = f"Nos últimos {JANELA_QUEIXAS} dias, clientes reclamaram do produto {produto}: {' e '.join(linhas)}. É bem acima do normal."
        por_entrega = queixas["depois_de_cada_entrega"]
        if por_entrega:
            ultima = por_entrega[-1]
            dia, depois = _dia(ultima["chegou_em"]), ultima["pedidos_com_queixa_ate_a_entrega_seguinte"]
            fatos += [("Última entrega", f"em {dia}, com {ultima['unidades']} unidades"), ("Queixas depois da última entrega", _pedidos(depois))]
            paragrafo += f" A última entrega chegou em {dia}, com {ultima['unidades']} unidades."
            if len(por_entrega) > 1 and depois and not por_entrega[-2]["pedidos_com_queixa_ate_a_entrega_seguinte"]:
                fatos.append(("Queixas entre a entrega anterior e a última", "nenhuma"))
                paragrafo += " Entre a entrega anterior e essa, não houve queixas."
        paragrafos.append(paragrafo)
        pedidos.append("Podem verificar esse lote e nos dizer o que encontraram? Precisamos saber também o que fazer com as unidades que ainda temos.")
    return Ocorrencia(tuple(fatos), tuple(essenciais), tuple(paragrafos), tuple(pedidos))
