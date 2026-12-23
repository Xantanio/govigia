"""Página de leitura do plano de compras, gerada sem serviços externos."""

from html import escape


def reais(valor):
    numero = f"{float(valor):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {numero}"


def renderizar(plano, inicio, fim):
    itens = plano.itens
    compras = itens[itens["lotes"] > 0].sort_values("ganho_esperado", ascending=False)
    conflitos = [c for c in itens.columns if c.startswith("conflito_")]
    nomes = {
        "conflito_orcamento": "Orçamento",
        "conflito_fornecedor": "Prazo do fornecedor",
        "conflito_sem_historico": "Histórico limitado",
        "conflito_lote_grande": "Lote grande",
        "conflito_reclamacoes": "Reclamações",
    }
    linhas = []
    for sku, item in compras.iterrows():
        sinais = ", ".join(nomes.get(c, c) for c in conflitos if item[c]) or "Nenhum sinal nos dados de estoque"
        linhas.append(
            f"<tr><td>{escape(str(sku))}</td><td>{escape(str(item['fornecedor']))}</td>"
            f"<td>{int(item['unidades'])}</td><td>{reais(item['valor'])}</td>"
            f"<td>{reais(item['ganho_esperado'])}</td><td>{escape(sinais)}</td></tr>"
        )
    tabela = "".join(linhas) or '<tr><td colspan="6">Nenhuma compra proposta.</td></tr>'
    orcamento = plano.parametros.orcamento
    percentual = 100 * plano.gasto / orcamento if orcamento else 0
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>GoVigIA · Plano de compras</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f3f5fa;color:#202942;font:16px/1.5 system-ui,sans-serif}}
header{{background:#172648;color:white;padding:26px max(5vw,20px)}}header strong{{font-size:26px}}header p{{margin:4px 0 0;color:#cdd8ef}}
main{{max-width:1200px;margin:auto;padding:28px 20px}}h1,h2{{line-height:1.2}}h1{{margin:0}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px;margin:24px 0}}
.card,section{{background:white;border:1px solid #dce2ed;border-radius:12px;padding:18px}}.card span{{color:#52617b}}.card b{{display:block;font-size:24px;margin-top:5px}}
section{{overflow:auto}}table{{width:100%;border-collapse:collapse;text-align:left}}th,td{{padding:12px 8px;border-bottom:1px solid #e2e6ef;white-space:nowrap}}th{{color:#425474}}
input{{padding:10px;border:1px solid #9caac2;border-radius:7px;font:inherit;max-width:100%}}progress{{width:100%;accent-color:#4269c7}}small{{color:#52617b}}footer{{margin-top:18px;color:#52617b}}
</style></head><body><header><strong>GoVigIA</strong><p>Compras de estoque · visão do plano</p></header><main>
<h1>Plano de compras</h1><p>Período de {escape(str(inicio))} a {escape(str(fim))}</p>
<div class="cards"><div class="card"><span>Orçamento</span><b>{reais(orcamento)}</b></div>
<div class="card"><span>Compras propostas</span><b>{reais(plano.gasto)}</b></div>
<div class="card"><span>Produtos com compra</span><b>{len(compras)}</b></div>
<div class="card"><span>Ganho estimado</span><b>{reais(compras['ganho_esperado'].sum())}</b></div></div>
<section><h2>Uso do orçamento</h2><progress max="100" value="{min(percentual, 100):.2f}"></progress><small>{percentual:.1f}% comprometido</small></section>
<section style="margin-top:16px"><h2>Compras propostas</h2><label for="busca">Buscar produto ou fornecedor</label><br>
<input id="busca" type="search" placeholder="Digite para filtrar"><p id="contagem" aria-live="polite"></p>
<p><strong>As reclamações de clientes não foram consideradas nesta página.</strong> Os sinais vêm só dos dados de estoque.</p>
<table><thead><tr><th>Produto</th><th>Fornecedor</th><th>Unidades</th><th>Valor</th><th>Ganho estimado</th><th>Sinais</th></tr></thead><tbody id="linhas">{tabela}</tbody></table></section>
<footer>Simulação local. Os valores são estimativas e nenhuma compra é executada por esta página.</footer></main>
<script>const busca=document.getElementById('busca');const linhas=[...document.querySelectorAll('#linhas tr')];
function filtrar(){{let visiveis=0;for(const linha of linhas){{const mostrar=linha.textContent.toLocaleLowerCase('pt-BR').includes(busca.value.toLocaleLowerCase('pt-BR'));linha.hidden=!mostrar;if(mostrar)visiveis++;}}document.getElementById('contagem').textContent=visiveis+' linha(s) visível(is)';}}busca.addEventListener('input',filtrar);filtrar();</script>
</body></html>"""
