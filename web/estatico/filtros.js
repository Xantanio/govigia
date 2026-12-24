/** O que cada filtro mostra. Fica separado da tela para ter teste. */

const ACOES = [["comprar", "Comprar"], ["liquidar", "Liquidar"], ["pausar_venda", "Pausar a venda"], ["avisar_fornecedor", "Avisar o fornecedor"]];
const TIPOS = {
  precisa: ACOES,
  decisoes: [["comprar", "Comprar"], ["adiada", "Adiar"], ["suspensa", "Suspender"], ["sem_decisao", "Sem decisão"]],
  historico: ACOES,
  log: [["comprar", "Comprar"], ["adiada", "Adiar"], ["suspensa", "Suspender"], ["sem_decisao", "Nenhuma decisão"]],
};
const COM_SITUACAO = ["decisoes", "plano", "historico", "log"];

const tipoDe = (aba, x) => (aba === "decisoes" || aba === "log" ? x.tom : x.tipo);

export const passaNoTipo = (aba, x, tipo) => !tipo || tipoDe(aba, x) === tipo;

/** Compara com o texto da etiqueta, para o filtro nunca trazer um item com outra situação à mostra. */
export const passaNaSituacao = (x, situacao) => !situacao || x.situacao.texto === situacao;

/** Só o que existe na lista. O escolhido fica, mesmo se o último dele acabou de ser respondido. */
export function opcoesDeTipo(aba, itens, atual, recomendacoes = []) {
  const todos = aba === "parados" ? recomendacoes.map((r) => [r.tipo, r.titulo]) : TIPOS[aba];
  return todos?.filter(([tipo]) => tipo === atual || itens.some((x) => passaNoTipo(aba, x, tipo)));
}

export function opcoesDeSituacao(aba, itens, atual) {
  if (!COM_SITUACAO.includes(aba)) return undefined;
  const textos = new Set(itens.map((x) => x.situacao.texto));
  if (atual) textos.add(atual);
  return [...textos].sort((a, b) => a.localeCompare(b, "pt-BR")).map((texto) => [texto, texto]);
}
