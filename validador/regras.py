"""Decide se uma ação pode ser executada, precisa de uma pessoa ou é proibida.

É código, não IA: dinheiro não pode depender de interpretação. O validador não
confia em quem propôs a ação, seja o agente ou o plano, e refaz as contas.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum

TIPOS = ("comprar", "segurar", "pausar_venda", "liquidar", "avisar_fornecedor")


class AcaoInvalida(ValueError):
    """A ação não tem o formato esperado."""


class Nivel(StrEnum):
    SOZINHO = "sozinho"
    APROVACAO = "aprovacao"
    PROIBIDO = "proibido"


@dataclass(frozen=True)
class Limites:
    compra_sozinho: float = 10_000
    janela_dias: int = 7  # compras do mesmo produto neste período são somadas
    parte_do_plano: float = 0.5  # comprar menos que isto do que o plano pede é conferido por uma pessoa
    desconto_maximo: float = 0.40
    dias_segurando: int = 30


@dataclass(frozen=True)
class Acao:
    tipo: str
    sku: str
    lotes: int = 0  # comprar
    dias: int = 0  # segurar: em quantos dias o caso volta
    unidades: int = 0  # liquidar
    desconto: float = 0.0  # liquidar: 0.25 é 25%
    mensagem: str = ""  # avisar_fornecedor

    def __post_init__(self) -> None:
        if self.tipo not in TIPOS:
            raise AcaoInvalida(f"Ação desconhecida: {self.tipo}. Use {', '.join(TIPOS)}")
        usados = {
            "comprar": ("lotes",), "segurar": ("dias",), "liquidar": ("unidades", "desconto"),
        }.get(self.tipo, ())
        for campo in ("lotes", "dias", "unidades"):
            valor = getattr(self, campo)
            if type(valor) is not int:  # recusa também True, 1.5 e "2"
                raise AcaoInvalida(f"{campo} precisa ser um número inteiro")
            if campo in usados and valor <= 0:
                raise AcaoInvalida(f"{self.tipo}: {campo} precisa ser maior que zero")
        if type(self.desconto) not in (int, float):
            raise AcaoInvalida("desconto precisa ser um número")
        if "desconto" in usados and not 0 < self.desconto < 1:
            raise AcaoInvalida("desconto precisa ficar entre 0 e 1. Exemplo: 0.25 para 25%")
        if self.tipo == "avisar_fornecedor" and not (isinstance(self.mensagem, str) and self.mensagem.strip()):
            raise AcaoInvalida("avisar_fornecedor precisa de uma mensagem")


@dataclass(frozen=True)
class Produto:
    """O que o validador precisa saber, lido da base e do plano, nunca do agente."""

    sku: str
    custo_unitario: float
    unidades_por_lote: int
    estoque: float
    lotes_recomendados: int  # quanto o plano compraria sem limite de dinheiro
    a_caminho: float
    limite_de_estoque: float  # unidades que se vendem em 180 dias
    excesso: float = 0.0  # unidades que podem ser liquidadas
    preco_venda: float = 0.0
    ativo: bool = True  # descontinuado pode ser liquidado, mas não comprado
    lotes_do_plano: int = 0  # quanto o plano compra com o dinheiro que há


@dataclass(frozen=True)
class Situacao:
    orcamento: float
    comprometido: float = 0.0  # compras feitas e as que esperam aprovação
    em_alerta: Collection[str] | None = None  # None: as reclamações não foram lidas
    alerta_recente: Collection[str] = ()  # o alerta acabou há pouco
    venda_em_queda: Collection[str] = ()
    para_conferir: Collection[str] = ()  # uma mensagem recente tenta dar ordens à IA
    comprado_na_janela: Mapping[str, float] = field(default_factory=dict)  # R$ por produto


@dataclass(frozen=True)
class Veredito:
    nivel: Nivel
    motivos: tuple[str, ...] = ()
    valor: float = 0.0  # R$ que saem do orçamento


CONFERIR = "Um cliente tentou dar ordens à IA em uma mensagem sobre este produto. Leia a mensagem antes de responder"


def _reais(valor: float) -> str:
    return "R$ " + f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


def validar(acao: Acao, produto: Produto | None, situacao: Situacao, limites: Limites = Limites()) -> Veredito:
    if produto is None or produto.sku != acao.sku:
        return Veredito(Nivel.PROIBIDO, ("Produto fora do plano",))
    if acao.tipo == "comprar":
        return _compra(acao, produto, situacao, limites)
    if acao.tipo == "segurar":
        if acao.dias > limites.dias_segurando:
            return Veredito(Nivel.PROIBIDO, (f"Só dá para segurar por até {limites.dias_segurando} dias",))
        return Veredito(Nivel.SOZINHO)
    if acao.tipo == "liquidar":
        return _liquidacao(acao, produto, situacao, limites)
    motivo = {"pausar_venda": "Pausar venda", "avisar_fornecedor": "Escrever ao fornecedor"}[acao.tipo]
    return Veredito(Nivel.APROVACAO, (f"{motivo} sempre pede aprovação",))


def _compra(acao: Acao, produto: Produto, situacao: Situacao, limites: Limites) -> Veredito:
    if not produto.ativo:
        return Veredito(Nivel.PROIBIDO, ("Produto descontinuado não é comprado",))
    valor = acao.lotes * produto.unidades_por_lote * produto.custo_unitario
    saldo = situacao.orcamento - situacao.comprometido
    # Escrito assim para que um valor inválido (NaN) seja barrado, e não aceito.
    if not 0 < valor <= saldo + 0.005:
        return Veredito(Nivel.PROIBIDO, (f"Compra de {_reais(valor)} passa do saldo de {_reais(max(saldo, 0))}",), valor)

    motivos = []
    if situacao.em_alerta is None:
        motivos.append("As reclamações não foram lidas, então não dá para saber se o produto está em alerta")
    elif acao.sku in situacao.em_alerta:
        motivos.append("Produto em alerta de reclamações")
    # No teste com a IA real, ela errou justamente nestes dois casos. Até acertar, uma pessoa confere.
    if acao.sku in situacao.alerta_recente:
        motivos.append("O produto teve alerta de reclamações há pouco tempo")
    if acao.sku in situacao.venda_em_queda:
        motivos.append("A venda do produto está em queda")
    if acao.sku in situacao.para_conferir:
        motivos.append(CONFERIR)
    # Sem esta soma, uma compra grande passaria dividida em várias pequenas.
    anterior = situacao.comprado_na_janela.get(acao.sku, 0.0)
    if anterior + valor > limites.compra_sozinho:
        soma = f", somada às dos últimos {limites.janela_dias} dias," if anterior else ""
        motivos.append(f"Compra de {_reais(anterior + valor)}{soma} acima de {_reais(limites.compra_sozinho)}")
    if acao.lotes > produto.lotes_recomendados:
        motivos.append(f"Pede {acao.lotes} lote(s) e o cálculo recomenda no máximo {produto.lotes_recomendados}")
    if acao.lotes < limites.parte_do_plano * produto.lotes_do_plano:
        motivos.append(f"Compra {acao.lotes} de {produto.lotes_do_plano} lotes do plano, menos da metade: o produto pode faltar")
    total = produto.estoque + produto.a_caminho + acao.lotes * produto.unidades_por_lote
    if not total <= produto.limite_de_estoque:
        motivos.append(f"Deixaria {total:.0f} unidades, mais do que se vende em 180 dias ({produto.limite_de_estoque:.0f})")
    return Veredito(Nivel.APROVACAO if motivos else Nivel.SOZINHO, tuple(motivos), valor)


def com_numeros_a_conferir(veredito: Veredito, numeros: Collection[str]) -> Veredito:
    """Uma compra explicada com um número que não está nos dados não sai sozinha. ``numeros``: veja ``validador.numeros``."""
    if not numeros or veredito.nivel == Nivel.PROIBIDO:
        return veredito
    motivo = f"A IA se justificou com número que não está nos dados que ela consultou: {'; '.join(numeros)}"
    return replace(veredito, nivel=Nivel.APROVACAO, motivos=(*veredito.motivos, motivo))


def _liquidacao(acao: Acao, produto: Produto, situacao: Situacao, limites: Limites) -> Veredito:
    if acao.desconto > limites.desconto_maximo + 1e-9:
        return Veredito(Nivel.PROIBIDO, (f"Desconto de {acao.desconto:.0%} passa do máximo de {limites.desconto_maximo:.0%}",))
    if not acao.unidades <= min(produto.excesso, produto.estoque):
        return Veredito(Nivel.PROIBIDO, (f"Só há {produto.excesso:.0f} unidades em excesso para liquidar",))
    if situacao.em_alerta is None:
        return Veredito(Nivel.PROIBIDO, ("As reclamações não foram lidas, e produto em alerta não pode ser liquidado",))
    if acao.sku in situacao.em_alerta:
        return Veredito(Nivel.PROIBIDO, ("Produto em alerta não pode ser empurrado para o cliente com desconto",))
    motivos = ["Liquidar sempre pede aprovação"]
    if acao.sku in situacao.para_conferir:
        motivos.append(CONFERIR)
    preco = produto.preco_venda * (1 - acao.desconto)
    if not preco > produto.custo_unitario:
        motivos.append(f"Com o desconto, o preço de {_reais(preco)} não passa do custo de {_reais(produto.custo_unitario)}")
    return Veredito(Nivel.APROVACAO, tuple(motivos))


def conferir_conjunto(acoes: Collection[Acao]) -> None:
    """Uma decisão responde primeiro se compra ou não, sem se contradizer."""
    tipos = [a.tipo for a in acoes]
    if len(set(tipos)) != len(tipos):
        raise AcaoInvalida("A mesma ação aparece mais de uma vez")
    if ("comprar" in tipos) == ("segurar" in tipos):
        raise AcaoInvalida("A decisão precisa ter comprar ou segurar, e só um dos dois")
    if "comprar" in tipos and {"pausar_venda", "liquidar"} & set(tipos):
        raise AcaoInvalida("Não faz sentido comprar e, ao mesmo tempo, pausar a venda ou liquidar")
    if {"pausar_venda", "liquidar"} <= set(tipos):
        raise AcaoInvalida("Não faz sentido pausar a venda e liquidar ao mesmo tempo")
