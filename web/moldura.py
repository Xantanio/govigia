"""O que todas as páginas têm em comum: formatos brasileiros, estilo e estrutura."""

from html import escape

import pandas as pd


def numero(valor, casas=0) -> str:
    return f"{float(valor):,.{casas}f}".translate(str.maketrans(",.", ".,"))


def reais(valor) -> str:
    return f"R$ {numero(valor, 2)}"


def data(valor) -> str:
    return f"{pd.Timestamp(valor):%d/%m/%Y}"


def plural(quantos: int, um: str, varios: str) -> str:
    return f"{numero(quantos)} {um if quantos == 1 else varios}"


ESTILO = """
*{box-sizing:border-box}
body{margin:0;background:#f3f5fa;color:#202942;font:16px/1.5 system-ui,sans-serif}
header{background:#172648;color:#fff;padding:22px max(5vw,20px)}
header strong{font-size:24px}header p{margin:2px 0 0;color:#cdd8ef}
main{max-width:1080px;margin:auto;padding:28px 20px 40px}
h1,h2,h3{line-height:1.25;margin:0;text-wrap:balance}h1{font-size:30px}h2{font-size:22px;margin-top:40px}h3{font-size:20px}
p{margin:8px 0;max-width:70ch}
small,.leve{color:#52617b}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin:22px 0}
.card,section,.caso{background:#fff;border:1px solid #dce2ed;border-radius:12px;padding:18px}
.card span{color:#52617b}.card b{display:block;font-size:22px;margin-top:4px;white-space:nowrap;font-variant-numeric:tabular-nums}
.aviso{background:#fff6dc;border:1px solid #e6cf87;border-radius:12px;padding:14px 18px;margin:18px 0}.aviso p{margin:0}
.rolar{overflow-x:auto}
table{width:100%;border-collapse:collapse;text-align:left}
th,td{padding:10px 12px 10px 0;border-bottom:1px solid #e2e6ef;white-space:nowrap}th{color:#425474}
td{font-variant-numeric:tabular-nums}.quebra{white-space:normal;min-width:220px}
input{padding:10px;border:1px solid #9caac2;border-radius:7px;font:inherit;max-width:100%}
progress{width:100%;accent-color:#4269c7}
.caso{margin-top:16px;padding:22px}
.topo{display:flex;flex-wrap:wrap;gap:6px 14px;justify-content:space-between;align-items:center;margin-bottom:8px}
.selo{display:inline-block;border-radius:7px;padding:3px 10px;font-size:14px;font-weight:600;background:#e8ecf5;color:#33425f}
.selo.feito{background:#dff3e6;color:#17552f}.selo.espera{background:#ffe9c2;color:#6b4300}.selo.recusado{background:#fbe0de;color:#7d1f18}
h4{margin:18px 0 6px;font-size:16px}
ul{margin:0;padding-left:20px}li{margin:4px 0}
.provas{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:14px 26px}
.provas h5{margin:0 0 2px;font-size:15px;color:#33425f}.provas ul{list-style:none;padding:0}
details{margin-top:16px}summary{cursor:pointer;color:#2a4fa8;font-weight:600}
summary:focus-visible,input:focus-visible{outline:3px solid #8fb0ff;outline-offset:2px}
code{background:#eef1f7;border-radius:6px;padding:2px 6px;font-size:14px;overflow-wrap:anywhere}
footer{margin-top:28px;color:#52617b}
"""


def cartoes(valores: list[tuple[str, str]]) -> str:
    return '<div class="cards">' + "".join(
        f'<div class="card"><span>{escape(nome)}</span><b>{escape(valor)}</b></div>' for nome, valor in valores
    ) + "</div>"


def moldura(titulo: str, corpo: str) -> str:
    """``corpo`` já vem com os textos protegidos por ``escape``."""
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>GoVigIA · {escape(titulo)}</title><style>{ESTILO}</style></head><body>
<header><strong>GoVigIA</strong><p>Compras de estoque</p></header><main>
{corpo}
<footer>Todas as ações são simuladas. Nenhuma compra, pausa ou mensagem é enviada de verdade.</footer></main></body></html>"""
