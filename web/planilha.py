"""O plano de compras em um arquivo do Excel, com número como número e data como data.

Sai dos mesmos dados da tela, então os dois nunca se contradizem.
"""

from datetime import date
from io import BytesIO

import xlsxwriter
from xlsxwriter.utility import xl_range

TIPO = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DINHEIRO, INTEIRO, DATA = '"R$" #,##0.00', "#,##0", "dd/mm/yyyy"
# Título, largura, formato e se entra na soma do fim. O Excel não aceita dois títulos iguais na mesma tabela.
PRODUTO = [("Código", 11, None, False), ("Produto", 38, None, False), ("Marca", 20, None, False), ("Fornecedor", 24, None, False)]
PRAZO = [("Pedir até", 12, DATA, False), ("Começa a faltar", 16, DATA, False)]
FIM = [("Sinais", 30, None, False), ("Situação", 24, None, False)]
COMPRAS = [
    *PRODUTO, *PRAZO, ("Lotes", 9, INTEIRO, True), ("Unidades", 11, INTEIRO, True), ("Valor", 17, DINHEIRO, True),
    ("Ganho estimado", 18, DINHEIRO, True), *FIM, ("Respondida por", 22, None, False), ("Motivo da resposta", 36, None, False),
]
FORA = [
    *PRODUTO, *PRAZO, ("Lotes a mais", 14, INTEIRO, True), ("Unidades que faltariam", 23, INTEIRO, True), ("Custaria mais", 17, DINHEIRO, True),
    ("Ganho perdido", 18, DINHEIRO, True), *FIM,
]


def _dia(texto: str | None) -> date | None:
    return date.fromisoformat(texto) if texto else None


def _linha(x: dict, produtos: dict, quantidade: int) -> list:
    p, prazo, s = produtos[x["sku"]], x["prazo"] or {}, x["situacao"]
    return [
        x["sku"], p["nome"], p["marca"], p["fornecedor"], _dia(prazo.get("data")), _dia(prazo.get("primeira_falta")),
        x["lotes"], quantidade, x["valor"], x["ganho"], ", ".join(x["sinais"]), s["texto"],
    ]


def montar(dados: dict) -> bytes:
    """``dados``: o que ``Painel.dados`` devolve."""
    produtos, arquivo = dados["produtos"], BytesIO()
    # Sem as duas opções, um motivo que comece com "=" viraria fórmula, e um endereço viraria link.
    livro = xlsxwriter.Workbook(arquivo, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False})
    compras = [
        [*_linha(x, produtos, x["unidades"]), x["situacao"].get("pessoa", ""), x["situacao"].get("motivo", "")] for x in dados["plano"]
    ]
    _aba(livro, "Compras do plano", "Compras", COMPRAS, compras, "Nenhuma compra no plano.")
    _aba(livro, "Fora do orçamento", "Fora", FORA, [_linha(x, produtos, round(x["falta"])) for x in dados["fora"]], "Tudo coube no orçamento.")
    _sobre(livro, dados)
    livro.close()
    return arquivo.getvalue()


def _aba(livro, nome: str, tabela: str, colunas: list[tuple], linhas: list[list], vazio: str) -> None:
    aba = livro.add_worksheet(nome)
    formatos = [livro.add_format({"valign": "top", **({"num_format": f} if f else {"align": "left", "indent": 1})}) for _, _, f, _ in colunas]
    titulos = [livro.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#20265C", "align": "right" if f else "left", "indent": 0 if f else 1}) for _, _, f, _ in colunas]
    for n, (_, largura, _, _) in enumerate(colunas):
        aba.set_column(n, n, largura)
    if not linhas:
        aba.write_string(0, 0, vazio)
        return
    opcoes = []
    for n, ((titulo, _, _, soma), formato) in enumerate(zip(colunas, formatos, strict=True)):
        coluna = {"header": titulo, "format": formato, "header_format": titulos[n]}
        if n == 0:
            coluna["total_string"] = "Total"
        elif soma:  # a soma acompanha o filtro que a pessoa usar. Com o intervalo escrito, vale também fora do Excel
            coluna |= {"total_function": f"=SUBTOTAL(109,{xl_range(1, n, len(linhas), n)})", "total_value": sum(linha[n] for linha in linhas)}
        opcoes.append(coluna)
    aba.add_table(
        0, 0, len(linhas) + 1, len(colunas) - 1,
        {"name": tabela, "columns": opcoes, "data": linhas, "total_row": True, "style": "Table Style Light 1"},
    )
    aba.freeze_panes(1, 2)
    aba.set_landscape()
    aba.fit_to_pages(1, 0)
    aba.repeat_rows(0)


def _sobre(livro, dados: dict) -> None:
    aba, nome = livro.add_worksheet("Sobre"), livro.add_format({"bold": True, "valign": "top"})
    dia, dinheiro, texto = (livro.add_format({"align": "left", "valign": "top", **f}) for f in ({"num_format": DATA}, {"num_format": DINHEIRO}, {"text_wrap": True}))
    o = dados["orcamento"]
    linhas = [
        ("Loja", (dados["loja"] or {}).get("nome"), texto), ("Dados até", _dia(dados["dados_ate"]), dia), ("Plano de", _dia(dados["hoje"]), dia), ("Até", _dia(dados["fim"]), dia),
        ("Orçamento", o["total"], dinheiro), ("Já comprado", o["feito"], dinheiro), ("Aguardando aprovação", o["reservado"], dinheiro), ("Livre", o["livre"], dinheiro),
        ("Leia antes de usar", "O plano é o que o cálculo recomenda, inclusive compras que depois foram adiadas, suspensas ou recusadas. Veja a coluna Situação. Os ganhos são estimativas, e nenhum pedido foi enviado.", texto),
        ("Origem", dados["rodape"], texto),
    ]
    aba.set_column(0, 0, 24)
    aba.set_column(1, 1, 70)
    for n, (rotulo, valor, formato) in enumerate(linha for linha in linhas if linha[1] not in (None, "")):
        aba.write(n, 0, rotulo, nome)
        aba.write(n, 1, valor, formato)
