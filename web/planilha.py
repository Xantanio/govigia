"""O plano de compras e o Log da IA em arquivo, para o Excel (.xlsx) ou em CSV.

Tudo sai dos mesmos dados da tela, e os dois formatos usam as mesmas colunas, então nunca se contradizem.
"""

import csv
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from io import BytesIO, StringIO

import xlsxwriter
from xlsxwriter.utility import xl_range

EXCEL, CSV = "xlsx", "csv"
TIPOS = {EXCEL: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", CSV: "text/csv; charset=utf-8"}
MAIOR_TEXTO = 32_000  # o Excel aceita 32.767 letras em cada célula

DINHEIRO, INTEIRO, DECIMAL = '"R$" #,##0.00', "#,##0", "#,##0.0"
DOLAR = "#,##0.000000"
DIA, HORA, COMPRIDO = "dd/mm/yyyy", "dd/mm/yyyy hh:mm", "comprido"
# Título, largura, formato e se entra na soma do fim. O Excel não aceita dois títulos iguais na mesma tabela.
PRODUTO = [("Código", 11, None, False), ("Produto", 38, None, False), ("Marca", 20, None, False), ("Fornecedor", 24, None, False)]
PRAZO = [("Pedir até", 12, DIA, False), ("Começa a faltar", 16, DIA, False)]
FIM = [("Sinais", 30, None, False), ("Situação", 24, None, False)]
COLUNAS_DO_PLANO = [
    *PRODUTO, *PRAZO, ("Lotes", 9, INTEIRO, True), ("Unidades", 11, INTEIRO, True), ("Valor", 17, DINHEIRO, True),
    ("Ganho estimado", 18, DINHEIRO, True), *FIM, ("Respondida por", 22, None, False), ("Motivo da resposta", 36, None, False),
]
COLUNAS_DE_FORA = [
    *PRODUTO, *PRAZO, ("Lotes a mais", 14, INTEIRO, True), ("Unidades que faltariam", 23, INTEIRO, True), ("Custaria mais", 17, DINHEIRO, True),
    ("Ganho perdido", 18, DINHEIRO, True), *FIM,
]
# O valor se repete em cada etapa da mesma investigação, então não entra na soma.
COLUNAS_DO_LOG = [
    ("Investigação", 20, None, False), ("Dia da decisão", 15, DIA, False), ("Início", 17, HORA, False), ("Código", 11, None, False),
    ("Produto", 34, None, False), ("Decisão", 32, None, False), ("Valor", 16, DINHEIRO, False), ("Resultado", 26, None, False),
    ("Modelo", 26, None, False), ("Simulada", 10, None, False), ("Ordem", 8, INTEIRO, False), ("Etapa", 34, COMPRIDO, False),
    ("Texto escrito", 60, COMPRIDO, False), ("Dados e detalhes", 60, COMPRIDO, False), ("Recusa ou falha", 40, COMPRIDO, False),
    ("Modelo da etapa", 26, None, False), ("Segundos", 10, DECIMAL, True), ("Tokens", 10, INTEIRO, True),
    ("Tokens de entrada", 18, INTEIRO, True), ("Tokens de saída", 16, INTEIRO, True),
    ("Custo estimado (US$)", 21, DOLAR, True), ("Versão das instruções", 22, None, False), ("Respondida em", 17, HORA, False),
]
LEIA_O_PLANO = (
    "O plano é o que o cálculo recomenda, inclusive compras que depois foram adiadas, suspensas ou recusadas. Veja a coluna Situação. "
    "Os ganhos são estimativas, e nenhum pedido foi enviado."
)
LEIA_O_LOG = "Cada linha é uma etapa, e as primeiras colunas se repetem na mesma investigação. O texto da IA ajuda a conferir a decisão, mas não prova tudo o que pesou nela. O custo é o que o uso custaria no plano pago. Nos planos gratuitos, nada é cobrado."


@dataclass(frozen=True)
class Aba:
    nome: str
    tabela: str
    colunas: list[tuple]
    linhas: list[list]
    vazia: str


def plano(dados: Mapping) -> Aba:
    linhas = [
        [*_do_produto(x, dados["produtos"], x["unidades"]), x["situacao"].get("pessoa", ""), x["situacao"].get("motivo", "")] for x in dados["plano"]
    ]
    return Aba("Compras do plano", "Compras", COLUNAS_DO_PLANO, linhas, "Nenhuma compra no plano.")


def fora(dados: Mapping) -> Aba:
    linhas = [_do_produto(x, dados["produtos"], round(x["falta"])) for x in dados["fora"]]
    return Aba("Fora do orçamento", "Fora", COLUNAS_DE_FORA, linhas, "Tudo coube no orçamento.")


def log(dados: Mapping, chaves: Sequence[str] | None = None, fuso: int = 0) -> Aba:
    """``chaves``: as investigações da lista, na ordem da tela. ``fuso``: minutos a somar à hora universal."""
    do_log = {x["chave"]: x for x in dados["log"]}
    escolhidas = do_log.values() if chaves is None else [do_log[c] for c in dict.fromkeys(chaves) if c in do_log]
    linhas = [
        [
            x["chave"], _dia(x["dia"]), _hora(x["inicio"], fuso), x["sku"], dados["produtos"][x["sku"]]["nome"], x["acao"], x["valor"],
            x["situacao"]["texto"], x["modelo"], "Sim" if x["simulada"] else "Não", n, e["titulo"], e["escreveu"], "\n".join(e["fatos"]),
            e["problema"], e["modelo"], e["segundos"], e["tokens"], e["entrada"], e["saida"], e["custo"], x["instrucoes"], _hora(e["quando"], fuso),
        ]
        for x in escolhidas for n, e in enumerate(x["etapas"], 1)
    ]
    return Aba("Log da IA", "Log", COLUNAS_DO_LOG, linhas, "Nenhuma investigação.")


def _dia(texto: str | None) -> date | None:
    return date.fromisoformat(texto) if texto else None


def _hora(texto: str, fuso: int) -> datetime | None:
    if not texto:
        return None
    return datetime.fromisoformat(texto).astimezone(UTC).replace(tzinfo=None) + timedelta(minutes=fuso)


def _do_produto(x: dict, produtos: dict, quantidade: int) -> list:
    p, prazo, s = produtos[x["sku"]], x["prazo"] or {}, x["situacao"]
    return [
        x["sku"], p["nome"], p["marca"], p["fornecedor"], _dia(prazo.get("data")), _dia(prazo.get("primeira_falta")),
        x["lotes"], quantidade, x["valor"], x["ganho"], ", ".join(x["sinais"]), s["texto"],
    ]


# CSV

def em_csv(aba: Aba) -> bytes:
    """Do jeito que o Excel em português abre certo: ponto e vírgula, vírgula nos decimais e a marca que preserva os acentos."""
    texto = StringIO()
    escritor = csv.writer(texto, delimiter=";", lineterminator="\r\n")
    escritor.writerow([titulo for titulo, *_ in aba.colunas])
    escritor.writerows([_celula(v if c[2] != DOLAR or v is None else f"{v:.6f}".replace(".", ",")) for c, v in zip(aba.colunas, linha)] for linha in aba.linhas)
    return texto.getvalue().encode("utf-8-sig")


def _celula(valor) -> str:
    match valor:
        case None:
            return ""
        case int():
            return str(valor)
        case float():
            return str(round(valor, 2)).replace(".", ",")
        case datetime():
            return f"{valor:%d/%m/%Y %H:%M}"
        case date():
            return f"{valor:%d/%m/%Y}"
    # Um texto que começa como fórmula viraria código, e parte dos textos vem da IA ou de quem responde.
    return f"'{valor}" if re.match(r"\s*[=+\-@]|[\t\r\n]", valor) else valor


# Excel

def em_excel(abas: Sequence[Aba], dados: Mapping, leia: str) -> bytes:
    arquivo = BytesIO()
    # Sem as duas opções, um texto que comece com "=" viraria fórmula, e um endereço viraria link.
    livro = xlsxwriter.Workbook(arquivo, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False})
    for aba in abas:
        _escrever(livro, aba)
    _sobre(livro, dados, leia)
    livro.close()
    return arquivo.getvalue()


def _formato(livro, qual: str | None):
    if qual in (None, COMPRIDO):
        return livro.add_format({"valign": "top", "align": "left", "indent": 1, "text_wrap": qual == COMPRIDO})
    return livro.add_format({"valign": "top", "num_format": qual})


def _escrever(livro, aba: Aba) -> None:
    folha, colunas, linhas = livro.add_worksheet(aba.nome), aba.colunas, aba.linhas
    for n, (_, largura, _, _) in enumerate(colunas):
        folha.set_column(n, n, largura)
    if not linhas:
        folha.write_string(0, 0, aba.vazia)
        return
    opcoes, com_total = [], any(soma for *_, soma in colunas)
    for n, (titulo, _, formato, soma) in enumerate(colunas):
        texto = formato in (None, COMPRIDO)
        cabeca = {"bold": True, "font_color": "#FFFFFF", "bg_color": "#20265C", "align": "left" if texto else "right", "indent": int(texto)}
        coluna = {"header": titulo, "format": _formato(livro, formato), "header_format": livro.add_format(cabeca)}
        if n == 0:
            coluna["total_string"] = "Total"
        elif soma:  # a soma acompanha o filtro que a pessoa usar. Com o intervalo escrito, vale também fora do Excel
            coluna |= {"total_function": f"=SUBTOTAL(109,{xl_range(1, n, len(linhas), n)})", "total_value": sum(linha[n] or 0 for linha in linhas)}
        opcoes.append(coluna)
    folha.add_table(
        0, 0, len(linhas) + com_total, len(colunas) - 1,
        {"name": aba.tabela, "columns": opcoes, "data": [[v[:MAIOR_TEXTO] if isinstance(v, str) else v for v in linha] for linha in linhas],
         "total_row": com_total, "style": "Table Style Light 1"},
    )
    folha.freeze_panes(1, 2 if aba.tabela != "Log" else 0)
    folha.set_landscape()
    folha.fit_to_pages(1, 0)
    folha.repeat_rows(0)


def _sobre(livro, dados: Mapping, leia: str) -> None:
    folha, nome = livro.add_worksheet("Sobre"), livro.add_format({"bold": True, "valign": "top"})
    dia, dinheiro, texto = (livro.add_format({"align": "left", "valign": "top", **f}) for f in ({"num_format": DIA}, {"num_format": DINHEIRO}, {"text_wrap": True}))
    o = dados["orcamento"]
    linhas = [
        ("Loja", (dados["loja"] or {}).get("nome"), texto), ("Dados até", _dia(dados["dados_ate"]), dia), ("Plano de", _dia(dados["hoje"]), dia), ("Até", _dia(dados["fim"]), dia),
        ("Orçamento", o["total"], dinheiro), ("Já comprado", o["feito"], dinheiro), ("Aguardando aprovação", o["reservado"], dinheiro), ("Livre", o["livre"], dinheiro),
        ("Leia antes de usar", leia, texto), ("Origem", dados["rodape"], texto),
    ]
    folha.set_column(0, 0, 24)
    folha.set_column(1, 1, 70)
    for n, (rotulo, valor, formato) in enumerate(linha for linha in linhas if linha[1] not in (None, "")):
        folha.write(n, 0, rotulo, nome)
        folha.write(n, 1, valor, formato)
