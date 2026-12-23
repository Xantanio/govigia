"""Leitura e limpeza da base de estoque.

Os arquivos originais nunca são alterados. Cada correção é contada em
``BaseEstoque.correcoes``, para que nenhuma mudança nos dados fique escondida.
"""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

COLUNAS = {
    "skus": {"sku", "categoria", "status", "custo_unitario", "preco_venda", "fornecedor", "unidade_compra", "moq"},
    "vendas_diarias": {"sku", "data", "unidades_vendidas"},
    "estoque_diario": {"sku", "data", "estoque_disponivel"},
    "compras": {"sku", "fornecedor", "data_pedido", "data_recebimento", "quantidade", "unidade"},
}
DATAS = ("data", "data_pedido", "data_recebimento")
UNIDADES_POR_EMBALAGEM = {"un": 1, "cx 12 un": 12}


class DadosInvalidos(ValueError):
    """A base não tem o formato esperado."""


@dataclass(frozen=True)
class BaseEstoque:
    skus: pd.DataFrame  # índice: sku
    vendas: pd.DataFrame  # dias x sku; vazio antes de o produto existir
    estoque: pd.DataFrame  # dias x sku; vazio antes de o produto existir
    correcoes: dict[str, int]

    @property
    def ultimo_dia(self) -> pd.Timestamp:
        return self.vendas.index[-1]

    @property
    def demanda_observada(self) -> pd.DataFrame:
        """Vendas só nos dias com estoque.

        Num dia em ruptura a venda é baixa porque faltou produto, não porque
        faltou cliente. Usar esse dia ensinaria o motor a comprar menos.
        """
        return self.vendas.where(self.estoque > 0)


def _ler(pasta: Path, nome: str) -> pd.DataFrame:
    caminho = pasta / f"{nome}.csv"
    if not caminho.exists():
        raise DadosInvalidos(f"Arquivo não encontrado: {caminho.name}")
    tabela = pd.read_csv(caminho)
    faltam = COLUNAS[nome] - set(tabela.columns)
    if faltam:
        raise DadosInvalidos(f"{caminho.name} sem as colunas: {', '.join(sorted(faltam))}")
    for coluna in tabela.columns.intersection(DATAS):
        tabela[coluna] = pd.to_datetime(tabela[coluna], format="%Y-%m-%d")
    return tabela


def em_unidades(embalagem: pd.Series) -> pd.Series:
    """Quantas unidades há em cada embalagem de compra."""
    fator = embalagem.map(UNIDADES_POR_EMBALAGEM)
    if fator.isna().any():
        raise DadosInvalidos(f"Embalagem desconhecida: {embalagem[fator.isna()].iloc[0]}")
    return fator.astype(int)


def montar_base(skus: pd.DataFrame, vendas: pd.DataFrame, estoque: pd.DataFrame) -> BaseEstoque:
    if skus["sku"].duplicated().any():
        raise DadosInvalidos("Há códigos repetidos no cadastro de produtos")
    skus = skus.set_index("sku")
    for nome, tabela in (("vendas", vendas), ("estoque", estoque)):
        if not tabela["sku"].isin(skus.index).all():
            raise DadosInvalidos(f"Há produtos em {nome} que não estão no cadastro")

    unicas = vendas.drop_duplicates()
    for nome, tabela in (("vendas", unicas), ("estoque", estoque)):
        if tabela.duplicated(["sku", "data"]).any():
            raise DadosInvalidos(f"{nome}: o mesmo produto e dia aparece com valores diferentes")

    dias = pd.date_range(
        min(unicas["data"].min(), estoque["data"].min()),
        max(unicas["data"].max(), estoque["data"].max()),
        name="data",
    )
    bruto = estoque.pivot(index="data", columns="sku", values="estoque_disponivel")
    bruto = bruto.reindex(index=dias, columns=skus.index)
    existe = bruto.notna().cummax()
    posicao = bruto.ffill().clip(lower=0)

    diarias = unicas.pivot(index="data", columns="sku", values="unidades_vendidas")
    diarias = diarias.reindex(index=dias, columns=skus.index).fillna(0).where(existe)

    correcoes = {
        "vendas_repetidas_removidas": len(vendas) - len(unicas),
        "estoque_negativo_zerado": int((bruto < 0).sum().sum()),
        "dias_sem_estoque_preenchidos": int((existe & bruto.isna()).sum().sum()),
    }
    return BaseEstoque(skus, diarias, posicao, correcoes)


def carregar(pasta: str | Path) -> BaseEstoque:
    pasta = Path(pasta)
    return montar_base(_ler(pasta, "skus"), _ler(pasta, "vendas_diarias"), _ler(pasta, "estoque_diario"))


def carregar_compras(pasta: str | Path) -> pd.DataFrame:
    """Pedidos de compra, com a quantidade convertida para unidades."""
    compras = _ler(Path(pasta), "compras")
    compras["unidades"] = compras["quantidade"] * em_unidades(compras["unidade"])
    return compras
