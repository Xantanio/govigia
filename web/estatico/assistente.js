// O assistente de perguntas, em todas as seções. Responde pelo manual; a IA só entra quando ele não basta.
import { contar, h, semMovimento } from "./pecas.js";

const $ = (id) => document.getElementById(id);
const NOMES = { precisa: "Precisa de você", plano: "Plano de compras", cenarios: "Cenários", parados: "Produtos parados", historico: "Histórico", decisoes: "Decisões do agente comprador", log: "Log da IA", manual: "o sistema" };
const SUGERIDAS = 5;

export function ligarAssistente({ buscar, enviar, secao, estado, abrir }) {
  const botao = $("abrir-ajuda"), painel = $("ajuda");
  const conversa = h("div", { class: "conversa", role: "log", "aria-live": "polite" });
  const prontas = h("div", { class: "prontas" }), aviso = h("p", { class: "miudos" });
  const campo = h("input", { id: "ajuda-pergunta", maxlength: 300, autocomplete: "off", placeholder: "Escreva sua pergunta", "aria-label": "Sua pergunta", enterkeyhint: "send" });
  const mandar = h("button", { class: "botao sim", type: "submit" }, "Perguntar");
  let topicos = null, esperando = false;

  const sugerir = () => {
    const daqui = topicos.filter((t) => t.secoes.includes(secao())).slice(0, SUGERIDAS);
    consultar.hidden = secao() === "manual";
    prontas.replaceChildren(h("p", { class: "miudos" }, `Perguntas sobre ${NOMES[secao()]}`), ...daqui.map(pronta));
  };
  const pronta = (t) => h("button", { type: "button", class: "pronta", onclick: () => perguntar(t.pergunta, { topico: t.id }) }, t.pergunta);

  const avisar = ({ restam, quem }) => {
    aviso.textContent = restam == null ? ""
      : restam ? `Se o manual não bastar, a pergunta vai para ${quem}. Não escreva dados pessoais. ${restam === 1 ? "Resta" : "Restam"} ${contar(restam, "pergunta", "perguntas")} hoje.`
        : "As perguntas livres acabaram por hoje. O manual continua funcionando.";
    aviso.hidden = !aviso.textContent;
  };

  const fatos = (c) => h("div", { class: "fatos" }, h("b", {}, c.titulo), h("dl", {}, c.fatos.map((f) => h("div", {}, h("dt", {}, f.rotulo), h("dd", {}, f.valor)))));

  function resposta(r) {
    const dados = r.consultas.map(fatos);
    return h("div", { class: "resposta" },
      h("p", {}, r.texto),
      dados.length > 0 && (r.origem === "ia" ? h("details", {}, h("summary", {}, "Ver os dados usados"), dados) : dados),
      r.sugestoes.length > 0 && h("div", { class: "prontas" }, h("p", { class: "miudos" }, "Talvez ajude:"), r.sugestoes.map(pronta)),
      (r.ajuste || (r.secao && r.secao !== secao())) && h("button", { type: "button", class: "link", onclick: () => {
        abrir(r.ajuste ? "cenarios" : r.secao, r.ajuste);
        if (innerWidth <= 860) fechar();  // no celular, a ajuda cobre a tela inteira
      } }, r.ajuste ? "Ver este cenário na tela" : `Abrir ${NOMES[r.secao]}`));
  }

  async function perguntar(texto, corpo) {
    if (esperando) return;
    esperando = mandar.disabled = true;
    const lugar = h("div", { class: "resposta esperando" }, h("p", {}, "Procurando a resposta…"));
    const pergunta = h("p", { class: "pergunta" }, texto);
    conversa.append(pergunta, lugar);
    prontas.hidden = true;
    rolagem.scrollTop = rolagem.scrollHeight;
    try {
      const r = await enviar("/api/assistente", { ...corpo, secao: secao(), estado: estado() });
      lugar.replaceWith(resposta(r));
      avisar(r);
    } catch (erro) {
      lugar.replaceWith(h("div", { class: "resposta" }, h("p", {}, erro instanceof TypeError ? "Sem resposta do servidor. Tente de novo." : erro.message)));
    } finally {
      esperando = mandar.disabled = false;
      sugerir();
      prontas.hidden = false;
      rolar(pergunta);
    }
  }
  /** A pergunta fica no alto, para a resposta ser lida do começo. */
  const rolar = (no) => rolagem.scrollTo({ top: no.offsetTop - 12, behavior: semMovimento.matches ? "auto" : "smooth" });

  // Abre no capítulo da seção em que a pessoa está, e sai da frente do texto.
  const consultar = h("a", { class: "consultar", href: "#manual", onclick: (e) => {
    e.preventDefault();
    const destino = `manual/${secao()}`;
    fechar();
    abrir(destino);
  } }, "Consultar o manual");
  const rolagem = h("div", { class: "rolagem" }, conversa, prontas);
  painel.append(
    h("div", { class: "topo" }, h("h2", { id: "ajuda-titulo" }, "Ajuda"), h("button", { type: "button", class: "fechar", "aria-label": "Fechar a ajuda", onclick: () => fechar() }, "Fechar")),
    consultar,
    rolagem,
    h("form", { onsubmit: (e) => {
      e.preventDefault();
      const texto = campo.value.trim();
      if (!texto || esperando) return;
      campo.value = "";
      perguntar(texto, { pergunta: texto });
    } }, h("div", { class: "campo" }, campo, mandar), aviso));

  const fechar = () => { painel.hidden = true; botao.hidden = false; botao.setAttribute("aria-expanded", "false"); botao.focus(); };
  const mostrar = async () => {
    if (!painel.hidden) return;
    painel.hidden = false;
    botao.hidden = true;
    botao.setAttribute("aria-expanded", "true");
    campo.focus();
    if (!topicos) {
      try {
        const r = await buscar("/api/assistente");
        topicos = r.topicos;
        avisar(r);
      } catch {
        prontas.replaceChildren(h("p", {}, "Não deu para carregar a ajuda. Feche e abra de novo."));
        return;
      }
    }
    sugerir();
  };
  botao.addEventListener("click", mostrar);
  painel.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); fechar(); } });
  addEventListener("hashchange", () => { if (topicos && !painel.hidden) sugerir(); });
  botao.hidden = false;
  return { perguntar: async (t) => { await mostrar(); if (topicos) perguntar(t.pergunta, { topico: t.id }); } };
}
