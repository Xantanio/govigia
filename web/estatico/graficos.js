// Os gráficos da seção Cenários, em SVG, sem biblioteca. As cores vêm do estilo.css.
import { dia, h, inteiro } from "./pecas.js";

const svg = (nome, atributos = {}, texto) => {
  const no = document.createElementNS("http://www.w3.org/2000/svg", nome);
  for (const [chave, valor] of Object.entries(atributos)) no.setAttribute(chave, valor);
  if (texto != null) no.textContent = texto;
  return no;
};
const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const curto = (v) => (v < 10 ? v.toLocaleString("pt-BR", { maximumFractionDigits: 1 }) : inteiro(v));

/** Marcas redondas do eixo, de zero até passar do maior valor. */
function marcas(maior) {
  const bruto = maior / 4, base = 10 ** Math.floor(Math.log10(bruto));
  const passo = [1, 2, 2.5, 5, 10].map((n) => n * base).find((n) => n >= bruto);
  return Array.from({ length: Math.ceil(maior / passo) + 1 }, (_, i) => i * passo);
}

export const chave = (classe, texto) => h("span", {}, h("i", { class: classe }), texto);

/** Vendas por semana e a previsão. ``largura``: o espaço que há, para a letra ter sempre o mesmo tamanho. */
export function graficoDeVendas(semanas, mudou, largura) {
  const alto = largura < 560 ? 240 : 300, esquerda = 46, direita = 14, topo = 26, base = alto - 30;
  const maior = Math.max(...semanas.flatMap((s) => [s.vendas ?? 0, s.atual ?? 0, s.cenario ?? 0]), 1);
  const eixo = marcas(maior), limite = eixo.at(-1);
  const x = (i) => esquerda + (i * (largura - esquerda - direita)) / (semanas.length - 1);
  const y = (v) => base - (v * (base - topo)) / limite;
  const traco = (pontos) => pontos.map(([i, v], n) => `${n ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join("");
  const hoje = semanas.findIndex((s) => s.atual != null);
  const linha = (campo) => semanas.map((s, i) => [i, s[campo]]).filter(([, v]) => v != null);

  const desenho = svg("svg", { viewBox: `0 0 ${largura} ${alto}`, width: largura, height: alto, tabindex: 0, role: "img",
    "aria-label": "Unidades vendidas por dia, em cada semana, e a previsão até o fim do período. Use as setas para ler cada semana, ou abra a tabela abaixo." });
  for (const m of eixo) {
    desenho.append(svg("line", { class: "grade", x1: esquerda, x2: largura - direita, y1: y(m), y2: y(m) }),
      svg("text", { class: "escala fim", x: esquerda - 8, y: y(m) + 4 }, curto(m)));
  }
  // Um nome de mês só onde cabe sem encostar no anterior.
  let ultimo = -99;
  semanas.forEach((s, i) => {
    const [ano, mes] = s.dia.split("-");
    const virou = i > 0 && semanas[i - 1].dia.slice(0, 7) !== s.dia.slice(0, 7);
    if (!virou || x(i) - ultimo < 52 || x(i) > largura - direita - 20) return;
    ultimo = x(i);
    desenho.append(svg("text", { class: "escala meio", x: x(i), y: base + 20 }, mes === "01" ? `jan ${ano}` : MESES[mes - 1]));
  });
  if (hoje > 0) {
    desenho.append(svg("line", { class: "hoje", x1: x(hoje), x2: x(hoje), y1: topo - 8, y2: base }),
      svg("text", { class: "escala fim", x: x(hoje) - 6, y: topo - 10 }, "Hoje"));
  }
  const vendas = linha("vendas"), atual = linha("atual"), cenario = linha("cenario");
  if (hoje > 0) atual.unshift(vendas.at(-1));  // liga a previsão à última semana vendida
  desenho.append(svg("path", { class: "traco vendas", d: traco(vendas) }), svg("path", { class: "traco atual", d: traco(atual) }));
  if (mudou) {  // só o trecho em que o cenário se separa da previsão
    const difere = ([i]) => semanas[i] && Math.abs(semanas[i].cenario - semanas[i].atual) > 1e-6;
    const trecho = cenario.filter(([i], n) => difere([i]) || (n && difere([i - 1])) || (n < cenario.length - 1 && difere([i + 1])));
    if (trecho.length) desenho.append(svg("path", { class: "traco cenario", d: traco(trecho) }));
  }

  const mira = svg("g", { class: "mira" });
  const caixa = h("div", { class: "leitura", hidden: true });
  desenho.append(mira);
  let onde = null;
  const mostrar = (i) => {
    onde = i;
    const s = semanas[i];
    const valores = [["vendas", "Vendas", s.vendas], ["atual", "Previsão atual", s.atual], ["cenario", "Previsão no cenário", mudou ? s.cenario : null]].filter(([, , v]) => v != null);
    mira.replaceChildren(svg("line", { x1: x(i), x2: x(i), y1: topo, y2: base }),
      ...valores.map(([classe, , v]) => svg("circle", { class: `ponto ${classe}`, cx: x(i), cy: y(v), r: 4.5 })));
    caixa.replaceChildren(h("p", {}, `Semana de ${dia(s.dia)}`), ...valores.map(([classe, nome, v]) => h("p", {}, h("i", { class: classe }), h("b", {}, curto(v)), ` por dia. ${nome}`)));
    caixa.hidden = false;
    const larga = caixa.offsetWidth;
    caixa.style.left = `${Math.max(0, x(i) + 14 + larga > largura ? x(i) - 14 - larga : x(i) + 14)}px`;
  };
  const esconder = () => { onde = null; mira.replaceChildren(); caixa.hidden = true; };
  desenho.addEventListener("pointermove", (e) => {
    const px = e.clientX - desenho.getBoundingClientRect().left;
    mostrar(Math.min(Math.max(Math.round(((px - esquerda) / (largura - esquerda - direita)) * (semanas.length - 1)), 0), semanas.length - 1));
  });
  desenho.addEventListener("pointerleave", esconder);
  desenho.addEventListener("blur", esconder);
  desenho.addEventListener("focus", () => { if (desenho.matches(":focus-visible")) mostrar(onde ?? Math.max(hoje, 0)); });
  desenho.addEventListener("keydown", (e) => {
    const passo = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!passo) return;
    e.preventDefault();
    mostrar(Math.min(Math.max((onde ?? Math.max(hoje, 0)) + passo, 0), semanas.length - 1));
  });
  return h("div", { class: "desenho" }, desenho, caixa);
}

export const ATE = 120;  // onde a barra para; o número ao lado segue até um ano
const emDias = (n) => (n >= 365 ? "mais de 365" : inteiro(n));

/** Uma linha por produto: o que há hoje, o que a compra do cenário acrescenta e onde o plano atual chegaria. */
export function graficoDeDuracao(itens, produtos, periodo, mudou) {
  const parte = (v) => `${(100 * Math.min(v, ATE)) / ATE}%`;
  const largo = (classe, campo, valor) => { const no = h("i", { class: classe }); no.style[campo] = valor; return no; };
  const trilho = (x) => h("div", { class: "trilho", "aria-hidden": "true" },
    largo("tem", "width", parte(x.hoje)),
    x.cenario > x.hoje && largo(mudou ? "compra" : "do-plano", "width", `${(100 * (Math.min(x.cenario, ATE) - Math.min(x.hoje, ATE))) / ATE}%`),
    x.atual !== x.cenario && largo("marca-atual", "left", parte(x.atual)),
    largo("fim-do-periodo", "left", parte(periodo)));
  return h("ul", { class: "duracao" }, itens.map((x) => h("li", {},
    h("span", { class: "de-quem" }, produtos[x.sku].nome),
    trilho(x),
    h("span", { class: "quanto" }, x.cenario > x.hoje ? [emDias(x.hoje), " → ", h("b", {}, emDias(x.cenario)), " dias"] : [h("b", {}, emDias(x.hoje)), x.hoje === 1 ? " dia" : " dias"],
      x.atual !== x.cenario && h("small", {}, `plano atual: ${emDias(x.atual)}`)))));
}
