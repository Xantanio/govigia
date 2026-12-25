// O que todas as telas usam para escrever na página. Texto só entra por textContent.

export function h(nome, atributos = {}, ...filhos) {
  const no = document.createElement(nome);
  for (const [chave, valor] of Object.entries(atributos)) {
    if (!valor && valor !== 0 && valor !== "") continue;
    if (chave.startsWith("on")) {
      if (typeof valor === "function") no.addEventListener(chave.slice(2), valor);
    } else if (valor === true) no.setAttribute(chave, "");
    else no.setAttribute(chave, valor);
  }
  no.append(...filhos.flat(Infinity).filter((f) => f != null && f !== false && f !== ""));
  return no;
}

export const reais = (v, casas = 2) =>
  v.toLocaleString("pt-BR", { style: "currency", currency: "BRL", minimumFractionDigits: casas, maximumFractionDigits: casas });
export const inteiro = (v) => Math.round(v).toLocaleString("pt-BR");
export const dia = (texto) => texto.split("-").reverse().join("/");
export const contar = (n, um, varios) => `${inteiro(n)} ${n === 1 ? um : varios}`;

export const semMovimento = matchMedia("(prefers-reduced-motion: reduce)");
