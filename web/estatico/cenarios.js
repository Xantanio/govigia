// O simulador de cenários: dois controles, a comparação com o plano atual e dois gráficos. Sem IA.
import { ATE, chave, graficoDeDuracao, graficoDeVendas } from "./graficos.js";
import { contar, dia, h, inteiro, reais } from "./pecas.js";

const ESPERA = 180;  // ms sem mexer no controle antes de pedir a conta
const LINHAS = 10;
const escolha = { orcamento: null, forca: null, sku: "" };  // null: o do plano atual
const mostrar = { duracao: LINHAS, mudancas: 5 };
let ultimo = null, pedido = 0, relogio = null, redesenhar = null;

const vezes = (n) => `${n.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} ${n === 1 ? "vez" : "vezes"}`;
const frente = (v, texto) => `${texto(Math.abs(v))} a ${v > 0 ? "mais" : "menos"}`;
const comSinal = (v, texto) => (v > 0 ? `+${texto(v)}` : v < 0 ? `−${texto(-v)}` : "igual");
const dinheiro = (v) => reais(v, 0);

function controle({ id, rotulo, minimo, maximo, passo, valor, atual, texto, explica, ao }) {
  const saida = h("output", { for: id }, texto(valor));
  const barra = h("input", { type: "range", id, min: minimo, max: maximo, step: passo, "aria-describedby": `${id}-explica` });
  barra.value = valor;
  const contarNaVoz = (v) => barra.setAttribute("aria-valuetext", texto(v));
  contarNaVoz(valor);
  barra.addEventListener("input", () => { const v = Number(barra.value); saida.textContent = texto(v); contarNaVoz(v); ao(v); });
  const marca = h("i", { class: "onde-esta", "aria-hidden": "true" });
  marca.style.setProperty("--onde", (atual - minimo) / (maximo - minimo));
  return h("div", { class: "controle" },
    h("div", { class: "rotulo" }, h("label", { for: id }, rotulo), saida),
    h("div", { class: "regua" }, marca, barra),
    h("p", { class: "miudos", id: `${id}-explica` }, explica));
}

/** Os três números do alto. Mudam junto com os controles. */
function comparar(r, indicador) {
  const { atual, simulado } = r;
  const caixa = (icone, titulo, campo, texto, nota) => {
    const muda = simulado[campo] - atual[campo], relevante = r.mudou && Math.round(muda) !== 0;
    return indicador(icone, texto(simulado[campo]), [h("strong", {}, titulo),
      h("span", { class: "miudos" }, !r.mudou ? "no plano atual" : relevante ? `${frente(muda, texto)} que no plano atual (${texto(atual[campo])})` : "igual ao plano atual"),
      nota && h("span", { class: "miudos" }, nota)]);
  };
  const unidades = (v) => `${inteiro(v)} un.`;
  return [
    caixa("comprar", "Compras", "compras", dinheiro),
    caixa("alerta", "Falta estimada", "falta", unidades, r.inevitavel >= 1 && `${unidades(r.inevitavel)} já não dá para evitar: o fornecedor não entrega a tempo.`),
    caixa("feito", "Ganho estimado", "ganho", dinheiro),
  ];
}

/** A resposta em uma frase, antes dos números. */
function resumo(r) {
  if (!r.mudou) return "Este é o plano atual. Mova um controle ou escolha um exemplo para comparar.";
  const n = (tipo) => r.mudancas.filter((m) => m.tipo === tipo).length;
  const partes = [[n("entra"), "entra", "entram"], [n("sai"), "sai", "saem"], [n("aumenta"), "aumenta", "aumentam"], [n("diminui"), "diminui", "diminuem"]]
    .filter(([q]) => q).map(([q, um, varios], i) => `${i ? inteiro(q) : contar(q, "produto", "produtos")} ${q === 1 ? um : varios}`);
  if (!partes.length) return "Neste cenário, as compras são as mesmas do plano atual.";
  const lista = partes.length > 1 ? `${partes.slice(0, -1).join(", ")} e ${partes.at(-1)}` : partes[0];
  return `Neste cenário, ${lista}.${r.cabe ? "" : " O plano atual não cabe neste orçamento."}`;
}

const TIPOS = { entra: ["Entra", "feita"], aumenta: ["Aumenta", "feita"], diminui: ["Diminui", "espera"], sai: ["Sai", "suspensa"] };

function tabelaDeMudancas(r) {
  const linhas = r.mudancas.slice(0, mostrar.mudancas), restam = r.mudancas.length - linhas.length;
  return h("section", {}, h("h2", {}, "O que muda nas compras"),
    h("p", { class: "miudos" }, "Os outros produtos ficam com a mesma quantidade. É a conta do plano, antes das decisões do agente comprador."),
    h("div", { class: "tabela" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Produto"), h("th", {}, "Mudança"), h("th", { class: "numero" }, "Plano atual"), h("th", { class: "numero" }, "Cenário"),
        h("th", { class: "numero" }, "Diferença"), h("th", { class: "numero" }, "Falta, antes e depois"))),
      h("tbody", {}, linhas.map((m) => h("tr", {},
        h("td", { class: "nome" }, h("b", {}, r.produtos[m.sku].nome), h("p", { class: "codigo" }, m.sku, r.produtos[m.sku].em_alerta && h("span", { class: "atrasado" }, " · em alerta de reclamações"))),
        h("td", {}, h("span", { class: `selo ${TIPOS[m.tipo][1]}` }, TIPOS[m.tipo][0])),
        h("td", { class: "numero" }, `${inteiro(m.antes)} un.`), h("td", { class: "numero" }, `${inteiro(m.depois)} un.`),
        h("td", { class: "numero" }, comSinal(m.valor, dinheiro)),
        h("td", { class: "numero" }, `${inteiro(m.falta_antes)} → ${inteiro(m.falta_depois)} un.`)))))),
    restam > 0 && h("button", { class: "botao mais", onclick: () => { mostrar.mudancas = Infinity; redesenhar(); } }, `Mostrar mais (${inteiro(restam)})`));
}

function vendas(r, largura) {
  const picoMudou = r.black_friday && r.black_friday.simulada !== r.black_friday.atual;
  const campo = h("select", { "aria-label": "Produto do gráfico", onchange: (e) => { escolha.sku = e.target.value; pedir(0); } },
    h("option", { value: "" }, "Todos os produtos"),
    Object.entries(r.produtos).sort(([, a], [, b]) => a.nome.localeCompare(b.nome, "pt-BR")).map(([sku, p]) => h("option", { value: sku, selected: sku === escolha.sku }, p.nome)));
  const n = (v) => (v == null ? "" : v.toLocaleString("pt-BR", { maximumFractionDigits: 1 }));
  return h("section", { class: "grafico" },
    h("div", { class: "cabeca" }, h("h2", {}, "Vendas e previsão"), h("div", { class: "filtros" }, campo)),
    h("p", { class: "miudos" }, "Unidades por dia, na média de cada semana. A previsão é o que os clientes devem procurar, haja ou não estoque."),
    h("p", { class: "legenda" }, chave("vendas", "Vendas"), chave("atual", "Previsão atual"), picoMudou && chave("cenario", "Previsão no cenário")),
    graficoDeVendas(r.semanas, picoMudou, largura),
    h("details", { class: "em-tabela" }, h("summary", {}, "Ver em tabela"),
      h("div", { class: "tabela" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Semana de"), h("th", { class: "numero" }, "Vendas"), h("th", { class: "numero" }, "Previsão atual"), h("th", { class: "numero" }, "No cenário"))),
        h("tbody", {}, [...r.semanas].reverse().map((s) => h("tr", {}, h("td", {}, dia(s.dia)), h("td", { class: "numero" }, n(s.vendas)), h("td", { class: "numero" }, n(s.atual)), h("td", { class: "numero" }, n(s.cenario)))))))));
}

function duracao(r) {
  const linhas = r.duracao.slice(0, mostrar.duracao), restam = r.duracao.length - linhas.length;
  return h("section", { class: "grafico" }, h("h2", {}, "Dias de estoque por produto"),
    h("p", { class: "miudos" }, `Quanto tempo o estoque dura com a venda prevista, do menor para o maior. Conta o que já está a caminho e supõe que as compras cheguem a tempo. A barra para em ${ATE} dias.`),
    h("p", { class: "legenda" }, chave("tem", "Estoque de hoje e a caminho"), r.mudou ? chave("compra", "Compra do cenário") : chave("do-plano", "Compra do plano atual"),
      r.duracao.some((x) => x.atual !== x.cenario) && chave("marca-atual", "Onde o plano atual chega"),
      chave("fim-do-periodo", `Fim do período, em ${r.dias_do_periodo} dias`)),
    graficoDeDuracao(linhas, r.produtos, r.dias_do_periodo, r.mudou),
    restam > 0 && h("button", { class: "botao mais", onclick: () => { mostrar.duracao = Infinity; redesenhar(); } }, `Mostrar mais (${inteiro(restam)})`));
}

/** Leva para os controles o cenário que o assistente calculou. */
export function usarCenario({ orcamento, forca }) {
  Object.assign(escolha, { orcamento, forca, sku: "" });
}

let buscar = null, pedir = () => {};

export function telaCenarios(buscarNoServidor, indicador) {
  buscar = buscarNoServidor;
  const controles = h("div", { class: "controles" }), resultado = h("div", { class: "resultado" }, );
  const estado = h("p", { role: "status" }, "Calculando…");
  const alto = h("section", { class: "destaque" }, h("h1", {}, "E se o orçamento ou a Black Friday mudarem?"), estado,
    h("div", { class: "andamento" }, h("p", {}, "Simulação sem IA. Nada muda no plano de verdade.")));
  const numeros = h("div", { class: "dia" }, alto);
  const dentro = () => document.contains(resultado);

  const montarControles = (r) => {
    const o = r.orcamento, b = r.black_friday;
    const usar = (mudanca) => { Object.assign(escolha, { orcamento: null, forca: null }, mudanca); montarControles(ultimo); pedir(0); };
    const exemplo = (texto, mudanca) => h("button", { class: "botao", onclick: () => usar(mudanca) }, texto);
    controles.replaceChildren(
      controle({ id: "c-orcamento", rotulo: "Orçamento", minimo: 0, maximo: o.maximo, passo: o.passo, valor: escolha.orcamento ?? o.atual, atual: o.atual, texto: dinheiro,
        explica: `Hoje: ${dinheiro(o.atual)}.`, ao: (v) => { escolha.orcamento = v === o.atual ? null : v; pedir(); } }),
      ...(b ? [controle({ id: "c-forca", rotulo: "Força da Black Friday", minimo: 1, maximo: b.maxima, passo: 0.1, valor: escolha.forca ?? b.atual, atual: b.atual, texto: vezes,
        explica: `Quantas vezes se vende um dia normal. Em ${b.ano} foram ${vezes(b.atual)}.`, ao: (v) => { escolha.forca = v === b.atual ? null : v; pedir(); } })] : []),
      h("div", { class: "exemplos", role: "group", "aria-label": "Exemplos" },
        exemplo("Metade do orçamento", { orcamento: Math.round(o.atual / 2 / o.passo) * o.passo }),
        b && exemplo("Black Friday mais forte", { forca: Math.min(Math.round(15 * b.atual) / 10, b.maxima) }),
        b && exemplo("Sem Black Friday", { forca: 1 }),
        h("button", { class: "link", onclick: () => usar({}) }, "Voltar ao plano atual")));
  };

  redesenhar = () => {
    if (!dentro() || !ultimo) return;
    const r = ultimo, noSeletor = document.activeElement?.closest(".grafico select");
    estado.textContent = resumo(r);
    numeros.replaceChildren(alto, ...comparar(r, indicador));
    resultado.replaceChildren(...(r.mudancas.length ? [tabelaDeMudancas(r)] : []), vendas(r, Math.max(Math.floor(resultado.clientWidth) - (innerWidth <= 640 ? 32 : 48), 260)), duracao(r));
    if (noSeletor) resultado.querySelector(".grafico select").focus();  // o seletor foi refeito
  };

  pedir = (espera = ESPERA) => {
    clearTimeout(relogio);
    const este = ++pedido;
    relogio = setTimeout(async () => {
      for (const no of [numeros, resultado]) no.classList.add("calculando");  // o resultado anterior fica no lugar até o novo chegar
      const pergunta = new URLSearchParams();
      for (const [nome, valor] of Object.entries(escolha)) if (valor != null && valor !== "") pergunta.set(nome, valor);
      try {
        const novo = await buscar(`/api/cenario?${pergunta}`);
        if (este !== pedido || !dentro()) return;
        const primeiro = !controles.children.length;
        ultimo = novo;
        if (primeiro) montarControles(novo);
        redesenhar();
      } catch (erro) {
        if (este !== pedido || !dentro()) return;
        estado.textContent = `Não deu para calcular este cenário. ${erro instanceof TypeError ? "O servidor não respondeu." : erro.message}`;
        if (!ultimo) resultado.replaceChildren();
      }
      for (const no of [numeros, resultado]) no.classList.remove("calculando");
    }, espera);
  };
  pedir(0);
  return [numeros, controles, resultado];
}

let larguraAntes = innerWidth;
addEventListener("resize", () => {
  if (innerWidth === larguraAntes) return;  // no celular, a barra do navegador muda só a altura
  larguraAntes = innerWidth;
  redesenhar?.();
});
