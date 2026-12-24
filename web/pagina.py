"""Página do comprador: as decisões, quando houver registro, e o plano de compras."""

from html import escape

from web.decisoes import painel
from web.moldura import cartoes, data, moldura, numero, reais

SINAIS = {
    "conflito_orcamento": "Orçamento",
    "conflito_fornecedor": "Prazo do fornecedor",
    "conflito_sem_historico": "Histórico limitado",
    "conflito_lote_grande": "Lote grande",
    "conflito_reclamacoes": "Reclamações",
}
FILTRO = """<script>const busca=document.getElementById('busca');const linhas=[...document.querySelectorAll('#linhas tr')];
const minusculas=t=>t.toLocaleLowerCase('pt-BR');
function filtrar(){let visiveis=0;for(const linha of linhas){const mostrar=minusculas(linha.textContent).includes(minusculas(busca.value));
linha.hidden=!mostrar;if(mostrar)visiveis++;}document.getElementById('contagem').textContent=visiveis+' linha(s) visível(is)';}
busca.addEventListener('input',filtrar);filtrar();</script>"""


def renderizar(plano, inicio, fim, decisoes=None):
    """``decisoes`` None: ainda não há registro, então a página mostra só o plano."""
    periodo = f"<p>Período de {data(inicio)} a {data(fim)}</p>"
    if decisoes is None:
        return moldura("Plano de compras", f"<h1>Plano de compras</h1>{periodo}{_plano(plano)}")
    corpo = f"<h1>Decisões do comprador</h1>{painel(decisoes)}<h2>Plano calculado, antes das decisões</h2>{periodo}{_plano(plano)}"
    return moldura("Decisões do comprador", corpo)


def _plano(plano) -> str:
    itens = plano.itens
    compras = itens[itens["lotes"] > 0].sort_values("ganho_esperado", ascending=False)
    conflitos = [c for c in itens.columns if c.startswith("conflito_")]
    linhas = []
    for sku, item in compras.iterrows():
        sinais = ", ".join(SINAIS.get(c, c) for c in conflitos if item[c]) or "Nenhum sinal nos dados de estoque"
        linhas.append(
            f"<tr><td>{escape(str(sku))}</td><td>{escape(str(item['fornecedor']))}</td>"
            f"<td>{numero(item['unidades'])}</td><td>{reais(item['valor'])}</td>"
            f"<td>{reais(item['ganho_esperado'])}</td><td>{escape(sinais)}</td></tr>"
        )
    tabela = "".join(linhas) or '<tr><td colspan="6">Nenhuma compra proposta.</td></tr>'
    orcamento = plano.parametros.orcamento
    percentual = 100 * plano.gasto / orcamento if orcamento else 0
    cartoes_do_plano = cartoes(
        [
            ("Orçamento", reais(orcamento)), ("Compras propostas", reais(plano.gasto)),
            ("Produtos com compra", numero(len(compras))), ("Ganho estimado", reais(compras["ganho_esperado"].sum())),
        ]
    )
    return f"""{cartoes_do_plano}
<label for="uso">Uso do orçamento: {numero(percentual, 1)}% comprometido</label>
<progress id="uso" max="100" value="{min(percentual, 100):.2f}"></progress>
<section class="rolar" style="margin-top:16px"><h3>Compras propostas pelo cálculo</h3>
<p><strong>As reclamações de clientes não foram consideradas neste cálculo.</strong> Os sinais vêm só dos dados de estoque.</p>
<label for="busca">Buscar produto ou fornecedor</label><br>
<input id="busca" type="search" placeholder="Digite para filtrar"><p id="contagem" aria-live="polite"></p>
<table><thead><tr><th>Produto</th><th>Fornecedor</th><th>Unidades</th><th>Valor</th><th>Ganho estimado</th><th>Sinais</th></tr></thead>
<tbody id="linhas">{tabela}</tbody></table></section>
<p><small>Os valores são estimativas.</small></p>{FILTRO}"""
