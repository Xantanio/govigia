/** O log em CSV para o Excel em português: ponto e vírgula, vírgula nos decimais e a marca que preserva os acentos. */

const COLUNAS = [
  "Investigação", "Dia da decisão", "Início", "Código", "Produto", "Decisão", "Valor (R$)", "Resultado", "Modelo", "Simulada",
  "Ordem", "Etapa", "Texto escrito", "Dados e detalhes", "Recusa ou falha", "Modelo da etapa", "Segundos", "Tokens", "Respondida em",
];

/** Um texto que começa como fórmula viraria código no Excel, e parte dos textos vem de uma IA. */
function celula(valor) {
  if (valor == null) return "";
  if (typeof valor === "number") return String(valor).replace(".", ",");
  const texto = /^\s*[=+\-@]/.test(valor) || /^[\t\r\n]/.test(valor) ? `'${valor}` : valor;
  return `"${texto.replaceAll('"', '""')}"`;
}

const dia = (texto) => texto.split("-").reverse().join("/");
const hora = (iso) => (iso ? new Date(iso).toLocaleString("pt-BR").replace(",", "") : "");

/** Uma linha por etapa. As primeiras colunas se repetem, para dar para filtrar por investigação. */
export function montarCsv(log, produtos) {
  const linhas = log.flatMap((x) => x.etapas.map((e, n) => [
    x.chave, dia(x.dia), hora(x.inicio), x.sku, produtos[x.sku].nome, x.acao, x.valor, x.situacao.texto, x.modelo, x.simulada ? "Sim" : "Não",
    n + 1, e.titulo, e.escreveu, e.fatos.join("\n"), e.problema, e.modelo, e.segundos, e.tokens, hora(e.quando),
  ]));
  return "\ufeff" + [COLUNAS, ...linhas].map((l) => l.map(celula).join(";")).join("\r\n") + "\r\n";
}
