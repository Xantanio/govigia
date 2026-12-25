// O botão "Baixar" e o seu menu, iguais em todas as telas que geram arquivo.
import { h } from "./pecas.js";

/** ``opcoes``: [nome, explicação, o que fazer]. Setas, Home, End e Esc funcionam como em um menu do sistema. */
export function menuBaixar(opcoes) {
  const itens = opcoes.map(([nome, explicacao, baixar]) =>
    h("button", { type: "button", role: "menuitem", tabindex: "-1", onclick: async () => {
      fechar(true);
      botao.disabled = true;  // um clique, um arquivo
      await baixar();
      botao.disabled = false;
    } }, h("strong", {}, nome), h("span", {}, explicacao)));
  const menu = h("div", { class: "menu-baixar", role: "menu", "aria-label": "Baixar", hidden: true }, itens);
  const botao = h("button", { class: "botao", type: "button", "aria-haspopup": "menu", "aria-expanded": "false", onclick: () => (menu.hidden ? abrir(0) : fechar(true)) }, "Baixar");
  const caixa = h("div", { class: "baixar", onkeydown: tecla, onfocusout: (e) => { if (e.relatedTarget && !caixa.contains(e.relatedTarget)) fechar(); } }, botao, menu);
  const fora = (e) => { if (!caixa.contains(e.target)) fechar(); };

  function abrir(qual) {
    menu.hidden = false;
    menu.classList.remove("a-esquerda");
    menu.classList.toggle("a-esquerda", menu.getBoundingClientRect().left < 0);  // no celular, o botão desce para a esquerda
    botao.setAttribute("aria-expanded", "true");
    document.addEventListener("pointerdown", fora);
    itens.at(qual).focus();
  }

  function fechar(devolverFoco) {
    menu.hidden = true;
    botao.setAttribute("aria-expanded", "false");
    document.removeEventListener("pointerdown", fora);
    if (devolverFoco) botao.focus();
  }

  function tecla(e) {
    if (menu.hidden) {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      abrir(e.key === "ArrowDown" ? 0 : -1);
    } else if (e.key === "Escape") fechar(true);
    else if (e.key === "Tab") return fechar(true);  // o foco segue do botão para o próximo item da página
    else {
      const atual = itens.indexOf(document.activeElement);
      const destino = { ArrowDown: (atual + 1) % itens.length, ArrowUp: atual - 1, Home: 0, End: -1 }[e.key];
      if (destino === undefined) return;
      itens.at(destino).focus();
    }
    e.preventDefault();
    e.stopPropagation();
  }
  return caixa;
}
