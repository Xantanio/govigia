// A página do manual, um capítulo por vez. O texto vem do servidor e é o mesmo das respostas da Ajuda.
import { h } from "./pecas.js";

let capitulos = null;

/** O mesmo ícone da barra lateral, para a pessoa ligar o capítulo à seção. */
function icone(c) {
  const origem = document.querySelector(c.abrir ? `[data-aba="${c.abrir}"] svg` : { inicio: "#ver-manual svg", ajuda: "#abrir-ajuda svg" }[c.id]);
  return h("span", { class: "icone-do-capitulo", "aria-hidden": "true" }, origem ? origem.cloneNode(true) : "Aa");
}

const partes = () => [...new Set(capitulos.map((c) => c.parte))].map((p) => [p, capitulos.filter((c) => c.parte === p)]);

function indice(aberto) {
  return h("nav", { class: "indice", "aria-label": "Capítulos do manual" },
    partes().map(([nome, dela]) => h("div", {}, h("p", { class: "miudos" }, nome),
      dela.map((c) => h("a", { href: `#manual/${c.id}`, "aria-current": c === aberto && "page" }, c.curto || c.titulo)))));
}

/** No celular, a lista inteira empurraria o texto para baixo. */
function seletor(aberto) {
  return h("label", { class: "seletor" }, h("span", {}, "Capítulo"),
    h("select", { onchange: (e) => { location.hash = `manual/${e.target.value}`; } },
      partes().map(([nome, dela]) => h("optgroup", { label: nome }, dela.map((c) => h("option", { value: c.id, selected: c === aberto }, c.curto || c.titulo))))));
}

function nome(p) {
  if (p.classe.startsWith("cor ")) return h("dt", {}, h("i", { class: p.classe }), p.nome);
  return h("dt", {}, p.classe ? h("span", { class: p.classe }, p.nome) : p.nome);
}

function capitulo(c, perguntar) {
  const n = capitulos.indexOf(c), vizinho = (v, rotulo, classe) => v && h("a", { class: classe, href: `#manual/${v.id}` }, h("span", { class: "miudos" }, rotulo), v.titulo);
  return h("article", { class: "capitulo", "aria-labelledby": "capitulo-titulo" },
    h("header", {}, icone(c), h("h2", { id: "capitulo-titulo", tabindex: -1 }, c.titulo), c.abrir && h("a", { class: "botao", href: `#${c.abrir}` }, "Abrir esta seção")),
    h("p", { class: "abertura" }, c.texto),
    c.essencial.length > 0 && h("dl", { class: "essencial" }, c.essencial.map((p) => h("div", {}, h("dt", {}, p.nome), h("dd", {}, p.explica)))),
    c.imagem && h("figure", {}, h("img", { src: `/estatico/manual/${c.id}.webp`, alt: c.imagem, loading: "lazy" }), h("figcaption", {}, "Um pedaço da tela, como exemplo")),
    c.grupos.map((g) => h("section", {}, g.titulo && h("h3", {}, g.titulo),
      h("dl", { class: "folha" }, g.partes.map((p) => h("div", {}, nome(p), h("dd", {}, p.explica)))))),
    c.perguntas.length > 0 && h("section", {}, h("h3", {}, "Dúvidas comuns"),
      h("div", { class: "folha duvidas" }, c.perguntas.map((p) => h("details", {}, h("summary", {}, p.pergunta), h("p", {}, p.resposta))))),
    c.com_dados.length > 0 && h("section", {}, h("h3", {}, "Pergunte à Ajuda"),
      h("div", { class: "agora" }, c.com_dados.map((p) => h("button", { type: "button", class: "pronta", onclick: () => perguntar(p) }, p.pergunta)))),
    h("nav", { class: "vizinhos", "aria-label": "Outros capítulos" }, vizinho(capitulos[n - 1], "Anterior", "antes"), vizinho(capitulos[n + 1], "Próximo", "depois")));
}

/** ``parte``: o capítulo pedido no endereço. Sem ele, abre o primeiro. */
export function telaManual({ buscar, perguntar, parte }) {
  const lugar = h("div", { class: "manual" }, h("p", { class: "carregando" }, "Carregando…"));
  const montar = () => {
    const c = capitulos.find((x) => x.id === parte()) ?? capitulos[0];
    lugar.replaceChildren(h("div", { class: "ao-lado" }, h("h1", {}, "Manual"), indice(c), seletor(c)), capitulo(c, perguntar));
  };
  if (capitulos) montar();
  else {
    buscar("/api/manual").then((r) => {
      capitulos = r.capitulos;
      montar();
      if (lugar.isConnected) focarCapitulo(parte());
    }).catch(() => lugar.replaceChildren(h("p", { class: "vazio" }, "Não deu para carregar o manual. Recarregue a página.")));
  }
  return [lugar];
}

/** O foco vai para o título, para quem usa teclado ou leitor de tela continuar dali. */
export function focarCapitulo(id) {
  if (id) document.getElementById("capitulo-titulo")?.focus({ preventScroll: true });
}
