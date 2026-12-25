// A página do manual. O texto vem do servidor e é o mesmo das respostas da Ajuda.
import { h, semMovimento } from "./pecas.js";

let capitulos = null;

/** Leva ao capítulo e põe o foco no título, para quem usa teclado ou leitor de tela continuar dali. */
export function irAoCapitulo(id) {
  const titulo = id && document.getElementById(`manual-${id}`);
  if (!titulo) return;
  titulo.scrollIntoView({ behavior: semMovimento.matches ? "auto" : "smooth", block: "start" });
  titulo.focus({ preventScroll: true });
}

function capitulo(c, perguntar) {
  return h("section", { "aria-labelledby": `manual-${c.id}` },
    h("div", { class: "cabeca" }, h("h2", { id: `manual-${c.id}`, tabindex: -1 }, c.titulo), c.abrir && h("a", { class: "link", href: `#${c.abrir}` }, "Abrir esta seção")),
    c.texto && h("p", {}, c.texto),
    c.sobre && h("h3", {}, c.sobre),
    h("dl", {}, c.partes.map((p) => h("div", {}, h("dt", {}, p.nome), h("dd", {}, p.explica)))),
    c.perguntas.length > 0 && h("div", { class: "duvidas" }, h("h3", {}, "Dúvidas comuns"), c.perguntas.map((p) => h("div", {}, h("h4", {}, p.pergunta), h("p", {}, p.resposta)))),
    c.com_dados.length > 0 && h("div", { class: "agora" }, h("h3", {}, "Ver com os dados de agora"),
      c.com_dados.map((p) => h("button", { type: "button", class: "pronta", onclick: () => perguntar(p) }, p.pergunta))));
}

export function telaManual({ buscar, perguntar, parte }) {
  const lugar = h("div", { class: "manual" }, h("p", { class: "carregando" }, "Carregando…"));
  const montar = () => {
    const link = (c) => h("a", { href: `#manual/${c.id}`, onclick: () => { if (location.hash === `#manual/${c.id}`) irAoCapitulo(c.id); } }, c.titulo);
    lugar.replaceChildren(
      h("nav", { class: "indice", "aria-label": "Capítulos do manual" }, capitulos.map(link)),
      h("div", { class: "capitulos" }, capitulos.map((c) => capitulo(c, perguntar))));
  };
  if (capitulos) montar();
  else {
    buscar("/api/manual").then((r) => {
      capitulos = r.capitulos;
      if (!lugar.isConnected) return;
      montar();
      irAoCapitulo(parte());
    }).catch(() => lugar.replaceChildren(h("p", { class: "vazio" }, "Não deu para carregar o manual. Recarregue a página.")));
  }
  return [h("h1", {}, "Manual"), h("p", { class: "apoio" }, "O que cada tela mostra, como usar e o que as palavras querem dizer."), lugar];
}
