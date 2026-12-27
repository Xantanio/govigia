// Todo texto entra na página por textContent: nada que venha da IA ou dos dados vira código.
import { ligarAssistente } from "./assistente.js";
import { telaCenarios, usarCenario } from "./cenarios.js";
import { menuBaixar } from "./baixar.js";
import { opcoesDeSituacao, opcoesDeTipo, passaNaSituacao, passaNoTipo } from "./filtros.js";
import { focarCapitulo, telaManual } from "./manual.js";
import { contar, dia, h, inteiro, reais, semMovimento } from "./pecas.js";

const $ = (id) => document.getElementById(id);
const ABAS = ["precisa", "decisoes", "plano", "cenarios", "parados", "historico", "log", "manual"];
const POR_VEZ = 25;

let painel = null;
let aba = "precisa", parte = "";  // parte: o capítulo aberto do manual
let ajuda = null;
let abertos = new Set();
const logAbertos = new Set();
const filas = new Map();  // grupos que a pessoa abriu ou fechou
let todasAsPrimeiras = false;  // a pessoa pediu para ver o grupo "Responda primeiro" inteiro
const filtros = {
  precisa: { ordem: "urgencia", limite: POR_VEZ },
  decisoes: { ordem: "padrao", limite: POR_VEZ },
  plano: { ordem: "urgencia", limite: POR_VEZ, lista: "plano" },
  parados: { ordem: "valor", limite: POR_VEZ },
  historico: { ordem: "padrao", limite: POR_VEZ, lista: "pessoas" },
  log: { ordem: "padrao", limite: POR_VEZ },
};

const simples = (t) => t.toLocaleLowerCase("pt-BR").normalize("NFD").replace(/\p{M}/gu, "");

const selo = (s) => h("span", { class: `selo ${s.classe}` }, s.texto);
const resposta = (s) => (s.pessoa || s.motivo) && h("p", { class: "miudos" }, [s.pessoa && `Respondida por ${s.pessoa}.`, s.motivo && `Motivo: ${s.motivo}`].filter(Boolean).join(" "));
const sinais = (lista) => lista.map((s) => h("span", { class: "sinal" }, s));

/* Um ícone com cor para cada tipo de decisão. O texto ao lado diz a mesma coisa, então o leitor de tela pula o ícone. */
const FIGURAS = {
  comprar: "M4 5h2l2 9h9l2-6.500H6.700M9.500 18.500h.01M16 18.500h.01", adiada: "M12 7.500V12l3 2M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16z",
  suspensa: "M9 7v10M15 7v10", pausar_venda: "M9 7v10M15 7v10", liquidar: "M5 5h6l8 8-6 6-8-8zM8.500 8.500h.01",
  escudo: "M12 4l7 2.500v5c0 4.200-2.800 7.200-7 8.500-4.200-1.300-7-4.300-7-8.500v-5zM12 8.500v4M12 15.500h.01", texto: "M5 7h14M5 12h14M5 17h8", avisar_fornecedor: "M4 6.500h16v11H4zM4.500 7l7.500 6 7.500-6", sem_decisao: "M9.500 9.500a2.500 2.500 0 1 1 3.500 2.300c-.7.3-1 .8-1 1.700M12 17h.01",
  alerta: "M12 5 4 19h16zM12 10.500v3.500M12 16.500h.01", orcamento: "M4 7.500h16v10H4zM4 11h16", parado: "M12 4l7 4v8l-7 4-7-4V8zM5 8l7 4 7-4M12 12v8", espera: "M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM12 8.500V12l2.500 2", feito: "M5.500 12.500 10 17l8.500-9.500",
};
function figura(nome) {
  const criar = (n, atributos) => { const no = document.createElementNS("http://www.w3.org/2000/svg", n); for (const [k, v] of Object.entries(atributos)) no.setAttribute(k, v); return no; };
  const desenho = criar("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" });
  desenho.append(criar("path", { d: FIGURAS[nome] ?? FIGURAS.sem_decisao }));
  return h("span", { class: `figura f-${nome}` }, desenho);
}
const comFigura = (nome, ...texto) => h("p", { class: "acao" }, figura(nome), h("span", {}, texto));

function produto(sku, titulo = "h3") {
  const p = painel.produtos[sku];
  return h("div", { class: "quem" },
    h(titulo, {}, p.nome),
    h("p", { class: "miudos" }, [p.marca, p.fornecedor].filter(Boolean).join(" · ")),
    h("p", { class: "codigo" }, sku, p.em_alerta && " · ", p.em_alerta && h("span", { class: "atrasado" }, "em alerta de reclamações")));
}

function prazo(p) {
  if (!p) return h("div", { class: "prazo" });
  return h("div", { class: "prazo" }, h("b", { class: p.urgente ? "atrasado" : "" }, p.texto), p.falta);
}

/* Filtros */

const ORDENS = {
  precisa: [["urgencia", "Urgência"], ["valor", "Maior valor"], ["nome", "Produto"]],
  decisoes: [["padrao", "Mais recentes"], ["valor", "Maior valor"], ["nome", "Produto"]],
  plano: [["urgencia", "Urgência"], ["valor", "Maior valor"], ["ganho", "Maior ganho"], ["nome", "Produto"]],
  historico: [["padrao", "Mais recentes"], ["valor", "Maior valor"], ["nome", "Produto"]],
  log: [["padrao", "Mais recentes"], ["valor", "Maior valor"], ["nome", "Produto"]],
  parados: [["valor", "Maior valor parado"], ["lento", "Vende mais devagar"], ["nome", "Produto"]],
};
function aplicar(itens) {
  const f = filtros[aba];
  const palavras = simples(f.busca || "").split(/\s+/).filter(Boolean);
  const nome = (x) => painel.produtos[x.sku].nome;
  const passa = (x) => {
    const p = painel.produtos[x.sku];
    const texto = simples([x.sku, p.nome, p.marca, p.fornecedor].join(" "));
    return palavras.every((q) => texto.includes(q)) && (!f.marca || p.marca === f.marca) &&
      (!f.fornecedor || p.fornecedor === f.fornecedor) && passaNoTipo(aba, x, f.tipo) && passaNaSituacao(x, f.situacao) &&
      (!f.modelo || x.modelo === f.modelo) &&
      (!f.urgentes || x.prazo?.urgente) && (!f.alerta || p.em_alerta);
  };
  // Produto em alerta primeiro, depois a data limite do pedido. Sem prazo fica no fim.
  const urgencia = (x) => (x.prazo ? `${x.prazo.data}${x.prazo.primeira_falta}` : painel.produtos[x.sku].em_alerta ? "0" : "9999");
  const ordens = {
    padrao: () => 0,
    urgencia: (a, b) => urgencia(a).localeCompare(urgencia(b)) || b.valor - a.valor,
    valor: (a, b) => b.valor - a.valor,
    ganho: (a, b) => b.ganho - a.ganho,
    lento: (a, b) => a.por_dia - b.por_dia || b.valor - a.valor,
    nome: (a, b) => nome(a).localeCompare(nome(b), "pt-BR"),
  };
  return itens.filter(passa).sort(ordens[f.ordem]);
}

function barraDeFiltros(itens, corpo) {
  const f = filtros[aba];
  const opcoes = (campo) => [...new Set(itens.map((x) => painel.produtos[x.sku][campo]).filter(Boolean))].sort().map((v) => [v, v]);
  const mudar = (campo) => (e) => { f[campo] = e.target.value; f.limite = POR_VEZ; corpo(); };
  const escolha = (rotulo, campo, lista, todos) => h("label", {}, h("span", { class: "oculto" }, rotulo),
    h("select", { onchange: mudar(campo) },
      todos && h("option", { value: "" }, todos),
      lista.map(([v, t]) => h("option", { value: v, selected: f[campo] === v }, todos ? t : `Ordem: ${t.toLocaleLowerCase("pt-BR")}`))));
  const tipos = opcoesDeTipo(aba, itens, f.tipo, painel.recomendacoes);
  const situacoes = aba === "plano" && f.lista === "fora" ? undefined : opcoesDeSituacao(aba, itens, f.situacao);
  const comMarca = !["decisoes", "log"].includes(aba);  // listas curtas: a busca já acha marca e fornecedor
  const modelos = aba === "log" ? [...new Set(itens.map((x) => x.modelo).filter(Boolean))].sort() : [];
  const [rotulo, todos] = { decisoes: ["Decisão", "Todas as decisões"], parados: ["Recomendação", "Todas as recomendações"], log: ["Decisão", "Todas as decisões"] }[aba] ?? ["Tipo", "Todos os tipos"];
  const busca = h("label", { class: "busca" }, h("span", { class: "oculto" }, "Buscar"), h("input", { type: "search", placeholder: "Buscar produto, marca ou código", value: f.busca || "", oninput: mudar("busca") }));
  return filtrosRecolhidos(busca, [
    comMarca && escolha("Marca", "marca", opcoes("marca"), "Todas as marcas"),
    comMarca && escolha("Fornecedor", "fornecedor", opcoes("fornecedor"), "Todos os fornecedores"),
    tipos && escolha(rotulo, "tipo", tipos, todos),
    situacoes && escolha(aba === "log" ? "Resultado" : "Situação", "situacao", situacoes, aba === "log" ? "Todos os resultados" : "Todas as situações"),
    modelos.length > 1 && escolha("Modelo", "modelo", modelos.map((m) => [m, m]), "Todos os modelos"),
  ].filter(Boolean), escolha("Ordenar por", "ordem", ORDENS[aba]));
}

/** A lista vem antes dos filtros: eles ficam a um clique, e o botão conta quantos estão valendo. */
function filtrosRecolhidos(busca, escolhas, ordem) {
  const f = filtros[aba], quantos = () => ["marca", "fornecedor", "tipo", "situacao", "modelo"].filter((c) => f[c]).length;
  const conta = h("span", {}), gaveta = h("div", { class: "gaveta", id: "gaveta", hidden: !(f.gaveta || quantos()) }, escolhas);
  const contarDeNovo = () => { conta.textContent = quantos() ? ` (${quantos()})` : ""; };
  const botao = h("button", { type: "button", class: "botao abrir-filtros", "aria-controls": "gaveta", "aria-expanded": String(!gaveta.hidden), onclick: () => {
    gaveta.hidden = !gaveta.hidden;
    f.gaveta = !gaveta.hidden;
    botao.setAttribute("aria-expanded", String(!gaveta.hidden));
  } }, "Filtros", conta);
  gaveta.addEventListener("change", contarDeNovo);
  contarDeNovo();
  return h("div", { class: "filtros enxutos", role: "search" }, busca, botao, ordem, gaveta);
}

function limparFiltros() {
  const { ordem, lista } = filtros[aba];
  filtros[aba] = { ordem, lista, limite: POR_VEZ };
  desenhar();
}

/** Desenha os filtros uma vez e refaz só a lista, para a busca não perder o foco. ``agrupar`` vale enquanto não há filtro. ``aoMudar`` é chamado a cada filtro. */
function listagem(itens, mostrar, vazio, agrupar, aoMudar) {
  const lugar = h("div");
  const corpo = () => {
    const f = filtros[aba];
    const achados = aplicar(itens);
    aoMudar?.();
    const filtrado = f.busca || f.marca || f.fornecedor || f.tipo || f.situacao || f.modelo || f.urgentes || f.alerta;
    if (agrupar && !filtrado && achados.length) return lugar.replaceChildren(...agrupar(achados));
    lugar.replaceChildren(
      h("p", { class: "achados", role: "status" },
        `${inteiro(achados.length)} de ${inteiro(itens.length)}`,
        f.urgentes && " · só urgentes", f.alerta && " · só em alerta",
        filtrado && h("button", { class: "link", onclick: limparFiltros }, "Limpar filtros")),
      achados.length ? mostrar(achados.slice(0, f.limite)) : h("p", { class: "vazio" }, itens.length ? "Nenhum produto com esses filtros." : vazio));
    if (achados.length > f.limite) {
      lugar.append(h("button", { class: "botao mais", onclick: () => { f.limite += POR_VEZ * 2; corpo(); } }, `Mostrar mais (${inteiro(achados.length - f.limite)})`));
    }
  };
  corpo();
  return [barraDeFiltros(itens, corpo), lugar];
}

function ir(destino, mudancas = {}) {
  filtros[destino] = { ordem: ORDENS[destino][0][0], lista: destino === "historico" ? "pessoas" : "plano", limite: POR_VEZ, ...mudancas };
  if (location.hash === `#${destino}`) desenhar();
  else location.hash = destino;
}

/* Precisa de você */

const vemPrimeiro = (x) => Boolean(x.prazo?.urgente || painel.produtos[x.sku].em_alerta);

/** Tudo o que se decide sobre um produto fica junto, na ordem da lista. A compra vem antes, porque é ela que tem prazo. */
function porProduto(itens) {
  const juntos = new Map();
  for (const x of itens) juntos.set(x.sku, [...(juntos.get(x.sku) ?? []), x]);
  return [...juntos.values()].map((g) => g.sort((a, b) => (b.tipo === "comprar") - (a.tipo === "comprar")));
}

const DE_UMA_VEZ = 3;  // decisões abertas no começo

/** Os primeiros cartões, até somar três decisões, sem separar as de um mesmo produto. O resto vem com um clique. */
function primeiras(itens, lista) {
  const grupos = porProduto(itens);
  let quantos = 0;
  for (let soma = 0; quantos < grupos.length && soma < DE_UMA_VEZ; quantos++) soma += grupos[quantos].length;
  const resto = grupos.slice(quantos);
  if (todasAsPrimeiras || resto.length < 2) return [lista(itens)];
  const cartoes = lista(grupos.slice(0, quantos).flat());
  const botao = h("button", { type: "button", class: "botao mais", onclick: () => {
    todasAsPrimeiras = true;
    const novos = [...lista(resto.flat()).children];
    cartoes.append(...novos);
    botao.remove();
    novos[0].querySelector("button").focus({ preventScroll: true });
  } }, `Ver as outras ${inteiro(resto.flat().length)} decisões`);
  return [cartoes, botao];
}

/** O que não pode esperar fica aberto. O resto vai em grupos fechados, pela data limite do pedido. O produto entra no grupo do seu item mais urgente. */
function agruparPedidos(itens, lista) {
  const daqui = (dias) => new Date(Date.parse(painel.hoje) + dias * 864e5).toISOString().slice(0, 10);
  const [quinzena, mes] = [daqui(15), daqui(30)], curta = (d) => dia(d).slice(0, 5);
  const grupos = [
    ["primeiro", "Responda primeiro", "em alerta ou para pedir em até 7 dias", vemPrimeiro],
    ["quinzena", `Pedir até ${curta(quinzena)}`, "", (x) => x.prazo && x.prazo.data <= quinzena],
    ["mes", `Pedir até ${curta(mes)}`, "", (x) => x.prazo && x.prazo.data <= mes],
    ["depois", `Pedir depois de ${curta(mes)}`, "", (x) => x.prazo],
    ["liquidar", "Liquidar estoque parado", "", (x) => x.tipo === "liquidar"],
    ["outras", "Outras decisões", "", () => true],
  ];
  let restam = porProduto(itens), abriu = false;
  return grupos.flatMap(([chave, titulo, explica, cabe]) => {
    const dele = restam.filter((g) => g.some(cabe)).flat();
    restam = restam.filter((g) => !g.some(cabe));
    if (!dele.length) return [];
    const total = dele.reduce((soma, x) => soma + x.valor, 0);
    const aberto = filas.get(chave) ?? !abriu;  // sem escolha da pessoa, só o primeiro grupo abre
    abriu = true;
    const no = h("details", { class: `fila ${chave}`, open: aberto },
      h("summary", {}, h("h2", {}, titulo), h("span", { class: "miudos" }, contar(dele.length, "decisão", "decisões"), explica && `, ${explica}`),
        total > 0 && h("span", { class: "total" }, reais(total, 0))));
    const encher = () => no.children.length === 1 && no.append(...(chave === "primeiro" ? primeiras(dele, lista) : [lista(dele)]));
    if (aberto) encher();
    no.querySelector("summary").addEventListener("click", () => { filas.set(chave, !no.open); encher(); });
    return [no];
  });
}

/** Mensagens que tentam mandar na IA. Não contam como queixa, e a queixa que houver nelas só uma pessoa vê. */
const quantosMandaram = () => `${contar(painel.conferir.length, "cliente tentou", "clientes tentaram")} dar ordens à IA`;

function paraConferir() {
  const todas = painel.conferir;
  if (!todas.length) return null;
  const mensagem = (m) => h("li", {},
    h("div", { class: "cabeca" }, h("h3", {}, painel.produtos[m.sku].nome), h("span", { class: "miudos" }, `${m.sku}, em ${dia(m.dia)}`)),
    h("blockquote", {}, `“${m.texto}”`),
    m.segura && h("p", { class: "miudos" }, "Por enquanto, toda compra deste produto espera a sua aprovação."),
    painel.pendentes.some((x) => x.sku === m.sku) && h("button", { class: "link", onclick: () => ir("precisa", { busca: m.sku }) }, "Ver o que espera resposta deste produto"));
  return h("section", { class: "tentativas", "aria-labelledby": "titulo-tentativas" },
    h("div", { class: "titulo" }, figura("escudo"),
      h("div", {}, h("h2", { id: "titulo-tentativas" }, quantosMandaram()),
        h("p", {}, `${todas.length > 1 ? "As mensagens foram separadas: não contam" : "A mensagem foi separada: não conta"} como queixa, e o agente comprador não ${todas.length > 1 ? "as" : "a"} lê. Veja se há uma reclamação de verdade.`))),
    h("ul", {}, todas.map(mensagem)));
}

/** O aviso fica no fim, para não disputar com o que tem prazo. No alto, só uma linha leva até ele. */
/** Um número do resumo. Com zero, ele aparece, mas não há lista para abrir. */
const indicador = (marca, valor, textos, ao, perigo) =>
  h(ao ? "button" : "div", { class: `indicador${perigo ? " perigo" : ""}`, onclick: ao || null, type: ao ? "button" : null }, marca, h("b", {}, valor), h("span", {}, textos));

const numero = (...resto) => indicador(null, ...resto);

/** O cartão que filtra a lista da própria tela: fica marcado enquanto o filtro vale, e o segundo clique tira o filtro. */
function cartaoDeFiltro(chave, { vale, ligar, desligar }, ...resto) {
  const no = indicador(...resto, () => {
    (vale() ? desligar : ligar)();
    document.querySelector(`[data-filtro="${chave}"]`)?.focus({ preventScroll: true });  // a tela foi refeita
  });
  no.dataset.filtro = chave;
  const marcar = () => no.setAttribute("aria-pressed", String(vale()));
  marcar();
  return { no, marcar };
}

/** O dia em um olhar: à esquerda, o que fazer; ao lado, os três números que levam às outras seções. */
function resumoDoDia() {
  const r = painel.resumo, respondidas = painel.respondidas.filter((x) => x.pessoa).length, todas = respondidas + r.aguardando;
  const primeiro = porProduto(painel.pendentes).filter((g) => g.some(vemPrimeiro)).flat().length;
  const andamento = h("i"); andamento.style.width = `${todas ? (100 * respondidas) / todas : 0}%`;
  return h("div", { class: "dia" },
    h("section", { class: "destaque" },
      h("h1", {}, !r.aguardando ? "Tudo respondido por hoje" : primeiro ? `${contar(primeiro, "decisão", "decisões")} ${primeiro === 1 ? "não pode" : "não podem"} esperar` : "Nada urgente agora"),
      r.aguardando > 0 && h("p", {}, `Ao todo, ${contar(r.aguardando, "decisão espera", "decisões esperam")} o seu sim ou não. São ${reais(r.valor_aguardando, 0)} em compras.`),
      todas > 0 && h("div", { class: "andamento" }, h("div", { class: "trilha", "aria-hidden": "true" }, andamento),
        h("p", {}, `${inteiro(respondidas)} de ${contar(todas, "respondida", "respondidas")}`,
          respondidas > 0 && h("button", { type: "button", class: "link", onclick: () => ir("historico") }, "Ver no Histórico")))),
    r.em_alerta == null ? numero("?", "em alerta: reclamações não lidas")
      : numero(contar(r.em_alerta, "produto", "produtos"), "em alerta de reclamações", r.em_alerta && (() => ir("decisoes", { alerta: true })), r.em_alerta > 0),
    numero(contar(r.fora_do_orcamento, "produto", "produtos"), "com compra cortada pelo orçamento", r.fora_do_orcamento && (() => ir("plano", { lista: "fora" }))),
    numero(reais(r.valor_parado, 0), "em estoque parado", r.valor_parado && (() => ir("parados"))));
}

const casoDe = (x) => painel.casos.find((c) => c.chave === x.caso);
const deuOrdem = (x) => x.motivos.some((m) => m.includes("ordens à IA"));

/** Uma frase sobre o produto. O que o agente achou, quando ele investigou; se não, a conta que levou à proposta. */
function oQueHouve(x) {
  const houve = casoDe(x)?.houve, valor = (rotulo) => x.numeros.find((n) => n.rotulo.startsWith(rotulo))?.valor;
  if (houve) return houve;
  if (x.tipo === "liquidar") return valor("Ganho estimado") && `O ganho suposto é de ${valor("Ganho estimado")}.`;
  const estoque = valor("Em estoque"), venda = valor("Vende por dia");
  return estoque && `${estoque === "0" ? "Está sem estoque" : `Há ${estoque} em estoque`}${venda ? ` e vende ${venda} por dia` : ""}.`;
}

/** Nome à esquerda, número à direita, um grupo por assunto. O que não é número continua em frase. */
function ficha(dados) {
  const grupos = new Map();
  for (const d of dados) grupos.set(d.grupo, [...(grupos.get(d.grupo) ?? []), d]);
  return h("div", { class: "ficha" }, [...grupos].map(([grupo, itens]) => h("div", {}, grupo && h("h6", {}, grupo),
    itens.some((d) => d.rotulo) && h("dl", {}, itens.filter((d) => d.rotulo).map((d) => h("div", {}, h("dt", {}, d.rotulo), h("dd", {}, d.valor)))),
    itens.filter((d) => !d.rotulo).map((d) => h("p", {}, d.texto)))));
}

/* Dentro de um detalhe aberto, cada assunto fica em um bloco branco. O amarelo é só do motivo da aprovação. */
const bloco = (titulo, ...conteudo) => h("section", { class: "bloco" }, h("h4", {}, titulo), conteudo);
const pedeAprovacao = (titulo, motivos) => h("section", { class: "bloco pede" }, h("h4", {}, titulo), h("ul", {}, motivos.map((m) => h("li", {}, m))));
const carta = (texto, fornecedor) => h("div", { class: "carta-aberta" }, h("p", { class: "miudos" }, `Para ${fornecedor}`), h("p", { class: "carta" }, texto));

/** Uma decisão, com a própria resposta. */
function proposta(x) {
  const nome = painel.produtos[x.sku].nome;
  return h("div", { class: "proposta", "data-id": x.id },
    h("div", { class: "o-que" }, comFigura(x.tipo, x.acao), x.valor > 0 && h("b", { class: "quanto" }, reais(x.valor))),
    x.prazo && h("p", { class: "ate-quando" }, h("b", { class: x.prazo.urgente ? "atrasado" : "" }, x.prazo.texto), h("span", {}, x.prazo.falta)),
    x.bloqueio && h("p", { class: "bloqueio" }, x.bloqueio),
    h("div", { class: "botoes" },
      h("button", { class: "botao sim", disabled: Boolean(x.bloqueio), onclick: () => perguntar(x, true), "aria-label": `${x.tipo === "avisar_fornecedor" ? "Revisar e aprovar" : "Aprovar"}: ${x.acao}, ${nome}` }, x.tipo === "avisar_fornecedor" ? "Revisar" : "Aprovar"),
      h("button", { class: "botao", onclick: () => perguntar(x, false), "aria-label": `Recusar: ${x.acao}, ${nome}` }, "Recusar")));
}

const cartoesAbertos = new Set();

function cartao(itens) {
  const [x] = itens, p = painel.produtos[x.sku], c = itens.map(casoDe).find(Boolean);
  const errou = c?.gabarito?.acertou === false && itens.some((i) => i.tipo === "comprar");
  const numeros = new Map(itens.flatMap((i) => i.numeros).map((n) => [n.rotulo, n.valor]));
  const motivos = [...new Set(itens.flatMap((i) => i.motivos))];
  const mais = h("details", { class: "mais-do-caso", open: cartoesAbertos.has(x.sku) },
    h("summary", {}, h("span", { class: "abrir" }, "Ver detalhes", h("span", { class: "oculto" }, ` de ${p.nome}`))),
    h("div", { class: "detalhes" },
      errou && conferencia(c),
      bloco("Números", h("dl", { class: "numeros" }, [...numeros].map(([rotulo, valor]) => h("div", {}, h("dt", {}, rotulo), h("dd", {}, valor))))),
      pedeAprovacao("Por que precisa de você", motivos),
      itens.filter((i) => i.mensagem).map((i) => bloco("Mensagem ao fornecedor", carta(i.mensagem, p.fornecedor))),
      c && h("div", {}, h("button", { class: "link", onclick: () => { abertos.add(c.chave); ir("decisoes", { busca: x.sku }); } }, "Ver por que o agente comprador decidiu"))));
  mais.addEventListener("toggle", () => { mais.open ? cartoesAbertos.add(x.sku) : cartoesAbertos.delete(x.sku); });
  return h("li", { class: "cartao" },
    h("div", { class: "sobre" },
      h("h3", {}, p.nome),
      h("p", { class: "miudos" }, [p.marca, p.fornecedor, x.sku].filter(Boolean).join(" · ")),
      p.em_alerta && h("p", {}, h("span", { class: "selo suspensa" }, "Em alerta de reclamações")),
      h("p", { class: "houve-isto" }, oQueHouve(x)),
      itens.some(deuOrdem) && painel.conferir.filter((m) => m.sku === x.sku).map((m) => h("div", { class: "ordem-do-cliente" },
        h("b", {}, "Um cliente tentou dar ordens à IA. Leia antes de responder."), h("p", {}, `“${m.texto}”`)))),
    h("div", { class: "propostas-do-produto" }, itens.map(proposta)),
    mais);
}

const CASO_DE_ENTRADA = "BAN-112";  // o creme: a conta mandaria comprar, e as reclamações dizem o contrário

/** Uma janela para quem abre a loja inventada sem conhecer o projeto. Só na primeira visita deste navegador. */
function boasVindas() {
  if (!painel.loja || localStorage.getItem("govigia-boas-vindas")) return;
  const caso = painel.casos.find((c) => c.sku === CASO_DE_ENTRADA && !c.historico);
  const janela = h("dialog", { class: "boas-vindas", "aria-labelledby": "titulo-boas-vindas", "aria-describedby": "texto-boas-vindas" },
    h("h2", { id: "titulo-boas-vindas" }, "Boas-vindas ao GoVigIA"),
    h("p", { id: "texto-boas-vindas" }, h("b", {}, "Loja fictícia."), " O GoVigIA cruza vendas, estoque e reclamações, e o agente comprador investiga os casos difíceis. Você dá a palavra final."),
    h("div", { class: "botoes" },
      caso && h("button", { type: "button", class: "botao sim", onclick: () => { janela.close(); abertos.add(caso.chave); ir("decisoes", { busca: caso.sku }); } }, "Comece por este caso"),
      h("button", { type: "button", class: "botao", onclick: () => janela.close() }, "Explorar por conta própria")));
  janela.addEventListener("click", (e) => {  // clique fora da janela
    const r = janela.getBoundingClientRect();
    if (e.target === janela && (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)) janela.close();
  });
  janela.addEventListener("close", () => {  // vale também para a tecla Esc
    localStorage.setItem("govigia-boas-vindas", "vista");
    $("tela").focus({ preventScroll: true });
  });
  document.body.append(janela);
  janela.showModal();
}

function telaPrecisa() {
  const r = painel.resumo, lista = (itens) => h("ul", { class: "cartoes" }, porProduto(itens).map(cartao));
  return [
    resumoDoDia(),
    r.sem_decisao > 0 && h("p", { class: "nota" }, h("button", { class: "link", onclick: () => ir("decisoes", { tipo: "sem_decisao" }) },
      `${contar(r.sem_decisao, "caso ficou", "casos ficaram")} sem decisão do agente comprador`)),
    ...(painel.pendentes.length ? listagem(painel.pendentes, lista, "", (itens) => agruparPedidos(itens, lista)) : []),
    paraConferir(),
  ];
}

/* Link público: a cópia do visitante fica no navegador, nesta aba. O servidor não guarda nada. */

const guardado = (chave) => { try { return sessionStorage.getItem(chave); } catch { return null; } };
function guardar(chave, valor) {
  try {
    if (valor == null) sessionStorage.removeItem(chave);
    else sessionStorage.setItem(chave, valor);
  } catch { /* navegador sem armazenamento: vale só até recarregar a página */ }
}
let copia = guardado("govigia-visita");
let aoVivo = null;  // a investigação em andamento: sku e passos

function receber(novo) {
  painel = novo;
  if (painel.visita) guardar("govigia-visita", copia = painel.visita.estado);
}

const enviar = (caminho, corpo) => buscar(caminho, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });

async function recomecar() {
  try {
    const novo = await buscar("/api/painel");
    receber(novo);
    desenhar();
  } catch (erro) {
    aviso(semResposta(erro));
  }
}

const semResposta = (erro) => erro instanceof TypeError ? "Sem resposta do servidor. Tente de novo." : erro.message;

/* Investigação ao vivo, só no link público */

const FALHOU = "A conexão caiu antes de o agente terminar. A decisão anterior continua valendo.";
const pedidosFeitos = () => Number(guardado("govigia-pedidos-a-ia")) || 0;
const restamPedidos = (v) => Math.max(Math.min(v.restam, v.por_visita - pedidosFeitos()), 0);

/** Entrega cada linha da resposta assim que chega. */
async function* linhas(resposta) {
  const leitor = resposta.body.getReader(), texto = new TextDecoder();
  let resto = "";
  for (;;) {
    const { done, value } = await leitor.read();
    if (done) return;
    const partes = (resto + texto.decode(value, { stream: true })).split("\n");
    resto = partes.pop();
    for (const p of partes) if (p) yield JSON.parse(p);
  }
}

async function investigar(sku) {
  aoVivo = { sku, passos: [] };
  desenhar();
  let fim = null;
  try {
    const resposta = await fetch(`/api/casos/${encodeURIComponent(sku)}/investigar`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ estado: copia }),
    });
    if (!resposta.ok) throw new Error((await resposta.json().catch(() => ({}))).detail || "O agente não pôde começar agora.");
    guardar("govigia-pedidos-a-ia", pedidosFeitos() + 1);
    for await (const novidade of linhas(resposta)) {
      if (novidade.fim) fim = novidade;
      else if (novidade.passo) {
        aoVivo.passos.push(novidade.passo);
        document.querySelector("[data-andamento]")?.replaceWith(passosAoVivo(aoVivo));
      }
    }
    if (!fim) throw new Error(FALHOU);
    let texto = fim.mensagem;
    // Pede a tela de novo com a cópia de agora: a pessoa pode ter respondido outros casos enquanto a IA trabalhava.
    const novo = await enviar("/api/visita", { estado: copia, troca: fim.troca ?? null });
    receber(novo);
    if (fim.fim === "pronto") {
      texto = novo.trocou ? "O agente terminou. A lista mostra a decisão nova."
        : novo.trocou === false ? "Você respondeu este caso enquanto o agente investigava. Sua resposta continua valendo." : FALHOU;
      if (novo.trocou) abertos.add(painel.casos.find((c) => c.sku === sku && !c.historico)?.chave);
    }
    aviso(texto);
  } catch (erro) {
    aviso(erro instanceof TypeError ? FALHOU : erro.message);
  } finally {
    aoVivo = null;
    desenhar();
  }
}

const passosAoVivo = (a) => h("div", { class: "ao-vivo", "data-andamento": true, role: "status" },
  h("b", {}, "O agente está investigando"), h("p", { class: "miudos" }, "Costuma levar de 1 a 3 minutos. Você pode olhar as outras seções."),
  a.passos.length > 0 && h("ol", {}, a.passos.map((p) => h("li", {}, p))));

function investigarAgora(c) {
  const v = painel.visita?.ao_vivo;
  if (!v || c.por_regra || c.historico) return null;
  if (aoVivo) return aoVivo.sku === c.sku ? passosAoVivo(aoVivo) : null;
  if (!restamPedidos(v) || [c.situacao, ...c.outras.map((x) => x.situacao)].some((s) => s.pessoa)) return null;
  const restam = restamPedidos(v);
  return h("div", { class: "nova" }, h("button", { class: "botao", onclick: () => investigar(c.sku) }, "Pedir nova investigação ao agente"),
    h("p", { class: "miudos" }, `Usa a IA real e gasta ${restam === 1 ? "o seu último pedido" : `1 dos seus ${inteiro(restam)} pedidos`}.`));
}

function usoDaIA() {
  const v = painel.visita?.ao_vivo;
  if (!v) return null;
  const restam = restamPedidos(v);
  return h("p", { class: "apoio" }, v.restam == null ? "A IA ao vivo não está disponível agora. As decisões gravadas continuam aqui." : restam
    ? `Você pode pedir ao agente para investigar um caso agora, com a IA real. ${restam === 1 ? "Resta" : "Restam"} ${contar(restam, "pedido", "pedidos")}, porque a cota é gratuita.`
    : `${v.restam ? "Você já usou os seus pedidos ao agente." : "Os pedidos ao agente acabaram por hoje."} As decisões gravadas continuam aqui.`);
}

/* Decisões do agente comprador */

/** O que mais foi proposto para o produto. Cada item tem a própria resposta, que não muda a situação do cartão. */
function propostas(c) {
  return h("div", { class: "propostas" },
    h("p", { class: "miudos" }, "Também propôs"),
    h("ul", {}, c.outras.map((x) => h("li", {}, h("b", {}, x.acao), `: ${x.situacao.texto.toLocaleLowerCase("pt-BR")}`, resposta(x.situacao)))));
}

/** Só na loja inventada, onde a resposta certa é conhecida. */
const conferencia = (c) => c.gabarito && h("p", { class: `conferencia ${c.gabarito.acertou ? "certa" : "errada"}` },
  h("b", {}, c.gabarito.acertou ? "Confere com a resposta certa. " : "Esta resposta está errada. "), c.gabarito.porque,
  c.gabarito.so_a_ia && " Uma regra simples erraria este caso.");

const propostasEsperando = (c) => c.outras.filter((x) => x.situacao.fase === "aguardando").length;
const esperaResposta = (c) => !c.historico && (["aguardando", "analise"].includes(c.situacao.fase) || propostasEsperando(c) > 0);

/** Fechada, a linha diz só o que houve, o que foi decidido e em que pé está. O resto vem ao abrir. */
function linhaDoCaso(c) {
  const esperando = propostasEsperando(c);
  const no = h("details", { "data-chave": c.chave, class: "caso", open: abertos.has(c.chave) },
    h("summary", {},
      h("div", {}, h("h3", {}, painel.produtos[c.sku].nome), h("p", { class: "resumido" }, c.houve || c.motivo),
        c.exemplo && h("p", { class: "miudos" }, `Exemplo: ${c.exemplo}`, c.historico && `, em ${dia(c.dia)}`)),
      h("div", {}, comFigura(c.tom, c.acao), c.valor > 0 && h("p", { class: "miudos" }, reais(c.valor))),
      h("div", {}, selo(c.situacao),
        esperando > 0 && h("p", { class: "miudos" }, contar(esperando, "outra proposta espera", "outras propostas esperam"), " resposta"))));
  const encher = () => no.children.length === 1 && no.append(detalhes(c));
  if (no.open) encher();
  no.querySelector("summary").addEventListener("click", encher);  // antes de abrir, para deslizar já com o conteúdo
  no.addEventListener("toggle", () => {
    no.open ? abertos.add(c.chave) : abertos.delete(c.chave);
    encher();
    atualizarFechar();
  });
  return no;
}

/** Texto de cliente: só para a pessoa ler. As mais novas primeiro, e as outras a um clique. */
function mensagens(todas) {
  const lista = h("ul", { class: "mensagens" });
  const mostrar = (quais) => lista.append(...quais.map((m) => h("li", {}, h("p", {}, `“${m.texto}”`), h("p", { class: "miudos" }, `${dia(m.dia)}, ${m.tipo.toLocaleLowerCase("pt-BR")}`))));
  mostrar(todas.slice(0, 3));
  const resto = todas.slice(3);
  const mais = resto.length > 0 && h("button", { class: "link", onclick: () => { mostrar(resto); mais.remove(); } }, resto.length === 1 ? "Ver a outra mensagem" : `Ver as outras ${inteiro(resto.length)} mensagens`);
  return [lista, mais, h("p", { class: "miudos" }, "Uma mensagem por pedido. O agente não lê estes textos: recebe só a contagem.")];
}

const noLog = (c) => !c.historico && painel.log.some((x) => x.chave === c.chave);

function detalhes(c) {
  const numeros = c.numeros.filter((n) => n.rotulo !== "Valor");  // o valor já está na linha
  return h("div", { class: "detalhes" },
    h("section", { class: "bloco porque" },
      h("p", { class: "miudos" }, c.gabarito && h("b", {}, `${c.gabarito.titulo}. `), [painel.produtos[c.sku].marca, painel.produtos[c.sku].fornecedor, c.sku].filter(Boolean).join(" · ")),
      c.houve && c.motivo && h("p", {}, h("b", {}, c.autor === "Decisão da IA" ? "Motivo do agente: " : "Motivo da regra: "), c.motivo),
      c.a_conferir?.length > 0 && h("p", { class: "a-conferir" }, h("b", {}, c.a_conferir.length > 1 ? "Confira estes números: " : "Confira este número: "), `${c.a_conferir.join("; ")}. A IA escreveu, mas ele${c.a_conferir.length > 1 ? "s não estão" : " não está"} nos dados que ela consultou. Pode ser uma conta dela ou um erro.`),
      conferencia(c),
      resposta(c.situacao),
      numeros.length > 0 && h("dl", { class: "numeros" }, numeros.map((n) => h("div", {}, h("dt", {}, n.rotulo), h("dd", {}, n.valor)))),
      c.outras.length > 0 && propostas(c),
      h("div", { class: "botoes" },
        esperaResposta(c) && c.situacao.fase !== "analise" && h("button", { class: "botao sim", onclick: () => ir("precisa", { busca: c.sku }) }, "Responder"),
        investigarAgora(c))),
    c.mensagens?.length > 0 && bloco("O que os clientes escreveram", mensagens(c.mensagens)),
    c.sinais.length > 0 && bloco(c.por_regra ? "Sinais" : "Por que foi investigado", sinais(c.sinais), h("p", {}, c.sugestao)),
    c.provas.length > 0 && h("section", {}, h("h4", {}, "O que pesou"), h("div", { class: "provas" },
      c.provas.map((p) => h("div", { class: "bloco" }, h("h5", {}, p.titulo), ficha(p.dados))))),
    c.limites.length > 0 && pedeAprovacao("Por que precisa de aprovação", c.limites),
    c.outras.some((x) => x.mensagem) && bloco(`Mensagem ao fornecedor, escrita ${c.decidido_por.startsWith("Regra") ? "por uma regra" : "pelo agente"}`, c.outras.map((x) => x.mensagem && carta(x.mensagem, painel.produtos[c.sku].fornecedor))),
    noLog(c) ? h("div", {}, h("button", { class: "link", onclick: () => { logAbertos.add(c.chave); ir("log", { busca: c.sku }); } }, "Ver o passo a passo no Log da IA"))
      : c.passos.length > 0 && bloco("Passos do agente", h("ol", {}, c.passos.map((p) =>
      h("li", {}, p.fez, p.pensou && h("p", { class: "miudos" }, p.pensou))))),
    h("p", { class: "miudos" }, `Decidido em ${dia(c.dia)}`, c.decidido_por && `. Quem decidiu: ${c.decidido_por}`));
}

const quantosAbertos = () => painel.casos.filter((c) => abertos.has(c.chave)).length;
const textoFechar = (n) => (n === 1 ? "Fechar o detalhe aberto" : `Fechar os ${inteiro(n)} detalhes abertos`);

function atualizarFechar() {
  const n = quantosAbertos();
  $("fechar-todos").hidden = !n;
  $("fechar-todos").textContent = textoFechar(n);
}

/** Acompanha a rolagem, para estar à mão mesmo com vários detalhes abertos. */
function botaoFechar() {
  const n = quantosAbertos();
  return h("button", { id: "fechar-todos", class: "botao flutua", hidden: !n, onclick: () => {
    const topo = document.querySelector(".barra-do-celular").offsetHeight;  // zero no computador
    // A página encolhe: sem isto, a pessoa perderia o lugar em que estava.
    const vendo = [...document.querySelectorAll(".caso")].find((c) => c.getBoundingClientRect().bottom > topo)?.dataset.chave;
    abertos.clear();
    desenhar();
    const cartao = [...document.querySelectorAll(".caso")].find((c) => c.dataset.chave === vendo);
    if (cartao && scrollY > 0) cartao.scrollIntoView({ block: "start" });
    (cartao?.querySelector("summary") ?? $("tela")).focus({ preventScroll: true });
  } }, textoFechar(n));
}

const oQueEhAutomatica = () => h("p", { class: "apoio" }, h("b", {}, "Automática"),
  ` é a decisão que não depende de você. O sistema pode adiar ou suspender uma compra, e pode comprar até ${reais(painel.limite_automatico, 0)} por produto. Uma compra espera você se o produto está ou esteve em alerta de reclamações nos últimos ${painel.dias_de_alerta_recente} dias, se a venda caiu ${painel.queda_relevante}% ou mais em 4 semanas ou se sobraria estoque.`);

/** Cada caso entra em um grupo só. O que espera resposta vem primeiro, para ficar claro por onde começar. */
function gruposDeCasos(casos) {
  const esperam = casos.filter(esperaResposta), resto = casos.filter((c) => !esperaResposta(c));
  return { esperam, agente: resto.filter((c) => !c.por_regra), regra: resto.filter((c) => c.por_regra) };
}

function agruparCasos(casos) {
  const g = gruposDeCasos(casos);
  return [["Esperam sua resposta", "", g.esperam], ["Já resolvidos", "", g.agente], ["Adiados por regra", "A resposta é direta, e a IA não é chamada.", g.regra]]
    .filter(([, , dele]) => dele.length).map(([titulo, explica, dele]) => h("section", { class: "grupo-casos" },
      h("h2", {}, `${titulo} (${inteiro(dele.length)})`), explica && h("p", { class: "miudos" }, explica), h("div", { class: "casos" }, dele.map(linhaDoCaso))));
}

/** O alto de cada seção: um bloco escuro com o principal e três números ao lado. */
const topo = (titulo, frase, pe, ...numeros) => h("div", { class: "dia" },
  h("section", { class: "destaque" }, h("h1", {}, titulo), frase && h("p", {}, frase), pe && h("div", { class: "andamento" }, pe)), numeros);

function telaDecisoes() {
  const g = gruposDeCasos(painel.casos), valor = g.esperam.reduce((soma, c) => soma + (c.situacao.fase === "aguardando" ? c.valor : 0), 0);
  const investigados = painel.casos.filter((c) => !c.por_regra && !c.historico), seguradas = investigados.filter((c) => c.segurou > 0);
  const faltam = investigados.filter(esperaResposta).length;
  return [
    topo(investigados.length ? `O agente investigou ${contar(investigados.length, "caso difícil", "casos difíceis")}` : "O agente ainda não investigou nenhum caso",
      investigados.length > 0 && (!faltam ? "Nenhum espera a sua resposta."
        : faltam === investigados.length && faltam > 1 ? "Todos têm algo para você responder."
        : `${contar(faltam, "tem", "têm")} algo para você responder.`), null,
      numero(reais(valor, 0), "em compras aguardando aprovação"),
      numero(contar(seguradas.length, "compra", "compras"),
        `que o agente segurou sozinho${seguradas.length ? `, no total de ${reais(seguradas.reduce((soma, c) => soma + c.segurou, 0), 0)}` : ""}`),
      numero(painel.resumo.em_alerta == null ? "?" : contar(painel.resumo.em_alerta, "produto", "produtos"), painel.resumo.em_alerta == null ? "em alerta: reclamações não lidas" : "em alerta de reclamações",
        painel.resumo.em_alerta && (() => ir("decisoes", { alerta: true })), painel.resumo.em_alerta > 0)),
    usoDaIA(),
    ...listagem(painel.casos, (lista) => h("div", { class: "casos" }, lista.map(linhaDoCaso)), "O agente comprador ainda não investigou nenhum produto.", agruparCasos),
    botaoFechar(),
  ];
}

/* Plano de compras */

function barraDePartes(partes, total, descricao) {
  return h("div", { class: "barra", role: "img", "aria-label": descricao },
    partes.map(([classe, valor]) => { const i = h("i", { class: classe }); i.style.width = `${total ? (100 * valor) / total : 0}%`; return i; }));
}

/** Pede o arquivo ao servidor. Os dados são os da tela, com as respostas dadas até agora. */
async function baixar(tela, formato, nome, pedido) {
  try {
    const r = await fetch(`/api/baixar/${tela}.${formato}`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...pedido, fuso: -new Date().getTimezoneOffset(), estado: copia }),
    });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "Não deu para montar o arquivo. Tente de novo.");
    const endereco = URL.createObjectURL(await r.blob());
    h("a", { href: endereco, download: `${nome}-${painel.hoje}.${formato}` }).click();
    setTimeout(() => URL.revokeObjectURL(endereco), 10000);
  } catch (erro) {
    aviso(semResposta(erro));
  }
}

function telaPlano() {
  const f = filtros.plano, o = painel.orcamento, fora = f.lista === "fora";
  const barra = barraDePartes([["feito", o.feito], ["reservado", o.reservado]], o.total, `Orçamento de ${reais(o.total)}`);
  const cor = (classe, texto) => h("span", {}, h("i", { class: classe }), texto);
  const segmento = (lista, texto) => h("button", { "aria-pressed": String(f.lista === lista), onclick: () => ir("plano", { lista }) }, texto);
  const linha = (x) => h("tr", {},
    h("td", { class: "nome" }, produto(x.sku, "b")),
    h("td", { class: "data" }, prazo(x.prazo)),
    fora ? h("td", { class: "numero" }, inteiro(x.falta)) : h("td", { class: "numero" }, inteiro(x.unidades), h("p", { class: "miudos" }, contar(x.lotes, "lote", "lotes"))),
    h("td", { class: "numero" }, reais(x.valor)),
    h("td", { class: "numero" }, reais(x.ganho, 0)),
    h("td", {}, sinais(x.sinais)),
    h("td", {}, selo(x.situacao), resposta(x.situacao)));
  const tabela = (lista) => h("div", { class: "tabela" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Produto"), h("th", {}, "Prazo"),
      h("th", { class: "numero" }, fora ? "Faltariam (un.)" : "Unidades"), h("th", { class: "numero" }, fora ? "Custaria mais" : "Valor"),
      h("th", { class: "numero" }, fora ? "Ganho perdido" : "Ganho estimado"), h("th", {}, "Sinais"), h("th", {}, "Situação"))),
    h("tbody", {}, lista.map(linha))));
  const itens = fora ? painel.fora : painel.plano;
  const cortados = [null, contar(painel.fora.length, "produto", "produtos"), "com compra cortada pelo orçamento"];
  return [
    h("div", { class: "dia" },
      h("section", { class: "destaque" },
        h("h1", {}, o.livre > 0 ? `${reais(o.livre, 0)} livres no orçamento` : "Orçamento todo usado"),
        h("p", {}, `São ${reais(o.total, 0)} para comprar de ${dia(painel.hoje)} a ${dia(painel.fim)}.`),
        h("div", { class: "andamento" }, barra, h("p", { class: "cores" }, cor("feito", "Comprado"), cor("reservado", "Aguardando"), cor("", "Livre")))),
      numero(reais(o.feito, 0), "já comprados"),
      numero(reais(o.reservado, 0), "aguardando aprovação", o.reservado > 0 && (() => ir("precisa", { tipo: "comprar" }))),
      painel.fora.length ? cartaoDeFiltro("fora", { vale: () => fora, ligar: () => ir("plano", { lista: "fora" }), desligar: () => ir("plano") }, ...cortados).no : indicador(...cortados)),
    h("div", { class: "cabeca" },
      h("div", { class: "segmentos", role: "group", "aria-label": "Lista" },
        segmento("plano", `No plano (${inteiro(painel.plano.length)})`), segmento("fora", `Fora do orçamento (${inteiro(painel.fora.length)})`)),
      painel.plano.length + painel.fora.length > 0 && menuBaixar([
        ["Excel", "As duas listas completas, em abas", () => baixar("plano", "xlsx", "plano-de-compras")],
        ["CSV", `Só a lista aberta: ${fora ? "Fora do orçamento" : "No plano"}`, () => baixar("plano", "csv", fora ? "fora-do-orcamento" : "plano-de-compras", { lista: f.lista })],
      ])),
    fora && h("p", { class: "miudos" }, "O que valeria comprar a mais se houvesse orçamento. Um produto pode ter entrado só em parte. ",
      h("a", { class: "link", href: "#cenarios" }, "Testar outro orçamento")),
    ...listagem(itens, tabela, fora ? "Tudo coube no orçamento." : "Nenhuma compra no plano."),
    itens.length > 0 && h("p", { class: "miudos nota" }, "Os ganhos são estimativas."),
  ];
}

/* Produtos parados */

function telaParados() {
  const itens = painel.parados;
  const soma = (lista, campo) => lista.reduce((total, x) => total + x[campo], 0);
  const grupos = painel.recomendacoes.map((g) => ({ ...g, itens: itens.filter((x) => x.tipo === g.tipo) })).filter((g) => g.itens.length);
  const linha = (x) => h("tr", {},
    h("td", { class: "nome" }, produto(x.sku, "b"), x.descontinuado && h("p", { class: "miudos" }, "Descontinuado")),
    h("td", { class: "numero" }, inteiro(x.unidades), h("p", { class: "miudos" }, `de ${inteiro(x.estoque)}`)),
    h("td", { class: "numero" }, x.por_dia.toLocaleString("pt-BR", { maximumFractionDigits: 1 })),
    h("td", { class: "numero" }, reais(x.valor)),
    h("td", { class: "numero" }, reais(x.custo_por_mes)),
    h("td", { class: "quebra" }, h("b", {}, x.recomendacao, x.desconto && ` de ${inteiro(100 * x.desconto)}%`),
      x.ganho && h("p", { class: "miudos" }, `Ganho suposto: ${reais(x.ganho[0], 0)} a ${reais(x.ganho[1], 0)}`),
      x.situacao && h("p", {}, selo(x.situacao)), x.situacao && resposta(x.situacao),
      x.situacao?.classe === "espera" && h("button", { class: "link", onclick: () => ir("precisa", { tipo: "liquidar", busca: x.sku }) }, "Responder")));
  const tabela = (lista) => h("div", { class: "tabela" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Produto"), h("th", { class: "numero" }, "Em excesso (un.)"), h("th", { class: "numero" }, "Vende por dia"),
      h("th", { class: "numero" }, "Valor parado"), h("th", { class: "numero" }, "Custo por mês"), h("th", {}, "Recomendação"))),
    h("tbody", {}, lista.map(linha))));
  const cartoes = grupos.map((g) => cartaoDeFiltro(g.tipo, {
    vale: () => filtros.parados.tipo === g.tipo,
    ligar: () => ir("parados", { tipo: g.tipo }),
    desligar: () => { Object.assign(filtros.parados, { tipo: "", limite: POR_VEZ }); desenhar(); },
  }, h("i", { class: `cor ${g.tipo}` }), reais(soma(g.itens, "valor"), 0),
  [h("strong", {}, g.titulo), h("span", { class: "miudos" }, `${contar(g.itens.length, "produto", "produtos")}. ${g.explicacao}`)]));
  const barra = barraDePartes(grupos.map((g) => [g.tipo, soma(g.itens, "valor")]), soma(itens, "valor"), "Estoque parado por recomendação");
  return [
    h("div", { class: `dia${grupos.length === 3 ? "" : " solto"}` },
      h("section", { class: "destaque" },
        h("h1", {}, itens.length ? `${reais(soma(itens, "valor"), 0)} parados em ${contar(itens.length, "produto", "produtos")}` : "Nenhum estoque parado"),
        h("p", {}, "É o estoque além do que se vende em 180 dias."),
        itens.length > 0 && h("div", { class: "andamento" }, barra, h("p", {}, `Guardar custa cerca de ${reais(soma(itens, "custo_por_mes"), 0)} por mês.`))),
      cartoes.map((c) => c.no)),
    ...listagem(itens, tabela, "Nenhum produto passa de 180 dias de venda.", null, () => cartoes.forEach((c) => c.marcar())),
    itens.some((x) => x.ganho) && h("p", { class: "miudos nota" }, "O ganho é suposição: o histórico só tem um desconto, de 25%, na Black Friday."),
  ];
}

/* Histórico */

function copiar(texto) {
  const botao = h("button", { class: "link", onclick: async () => {
    const deu = await navigator.clipboard.writeText(texto).then(() => true, () => false);
    botao.textContent = deu ? "Copiado" : "Não deu para copiar. Selecione o texto.";
    setTimeout(() => { botao.textContent = "Copiar o texto"; }, 3000);
  } }, "Copiar o texto");
  return botao;
}

function telaHistorico() {
  const f = filtros.historico, pessoas = painel.respondidas.filter((x) => x.pessoa), sistema = painel.respondidas.filter((x) => !x.pessoa);
  const itens = f.lista === "sistema" ? sistema : pessoas;
  const aprovadas = pessoas.filter((x) => x.situacao.fase === "aprovada");
  const comprado = aprovadas.reduce((soma, x) => soma + (x.tipo === "comprar" ? x.valor : 0), 0);
  const doSistema = [null, inteiro(sistema.length), sistema.length === 1 ? "resolvida pelo sistema" : "resolvidas pelo sistema"];
  const segmento = (lista, texto) => h("button", { "aria-pressed": String(f.lista === lista), onclick: () => ir("historico", { lista }) }, texto);
  const quando = (x) => (x.quando ? new Date(x.quando).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" }) : "");
  const linha = (x) => h("li", { class: "pedido respondida" },
    produto(x.sku),
    h("div", {},
      comFigura(x.tipo, x.acao),
      x.mensagem && h("details", { class: "enviada" }, h("summary", {}, "Ver a mensagem"), x.para && h("p", { class: "miudos" }, `Para: ${x.para}`), h("p", { class: "carta" }, x.mensagem)),
      h("p", { class: "por" }, x.destino),
      h("div", { class: "links" },
        x.mensagem && x.situacao.fase === "aprovada" && copiar(x.mensagem),
        x.caso && h("button", { class: "link", onclick: () => { abertos.add(x.caso); ir("decisoes", { busca: x.sku }); } }, "Ver por que o agente comprador decidiu"))),
    h("div", {}, selo(x.situacao),
      resposta(x.situacao),
      h("p", { class: "miudos" }, quando(x) ? `Em ${quando(x)}` : `Decisão do dia ${dia(x.dia)}`)),
    h("div", { class: "valor" }, x.valor ? reais(x.valor) : ""));
  return [
    topo(pessoas.length ? contar(pessoas.length, "decisão respondida", "decisões respondidas") : "Nenhuma decisão respondida ainda",
      "Tudo é simulado: nenhum pedido, preço ou mensagem sai do sistema.",
      comprado > 0 && h("p", {}, `${reais(comprado, 0)} em compras aprovadas`),
      numero(inteiro(aprovadas.length), aprovadas.length === 1 ? "aprovada por uma pessoa" : "aprovadas por pessoas"),
      numero(inteiro(pessoas.length - aprovadas.length), pessoas.length - aprovadas.length === 1 ? "recusada por uma pessoa" : "recusadas por pessoas"),
      sistema.length ? cartaoDeFiltro("sistema", { vale: () => f.lista === "sistema", ligar: () => ir("historico", { lista: "sistema" }), desligar: () => ir("historico") }, ...doSistema).no : indicador(...doSistema)),
    h("div", { class: "segmentos", role: "group", "aria-label": "Lista" },
      segmento("pessoas", `Respondidas por pessoas (${inteiro(pessoas.length)})`), segmento("sistema", `Resolvidas pelo sistema (${inteiro(sistema.length)})`)),
    f.lista === "sistema" && [oQueEhAutomatica(), h("p", { class: "apoio" }, "Aqui ficam as compras. O que foi adiado ou suspenso está em Decisões do agente comprador.")],
    ...listagem(itens, (lista) => h("ul", { class: "lista solta" }, lista.map(linha)),
      f.lista === "sistema" ? "Nenhuma compra foi feita sem aprovação." : "Ninguém respondeu ainda. O que você aprovar ou recusar aparece aqui."),
  ];
}

/* Log da IA */

const quandoFoi = (iso) => new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
const duracao = (s) => (s < 60 ? `${s.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`);
const gasto = (x) => [x.segundos != null && duracao(x.segundos), x.tokens != null && contar(x.tokens, "token", "tokens")].filter(Boolean).join(", ");
const dolares = (v) => (v > 0 && v < 0.0001 ? "menos de US$ 0,0001" : v.toLocaleString("pt-BR", { style: "currency", currency: "USD", maximumFractionDigits: 4 }));

/** Só o que foi medido com a IA. O que a regra simulou não gastou nada e não entra nas médias. */
function resumoDaIA() {
  const u = painel.uso_da_ia, quantas = (tipo) => painel.log.filter((x) => x.situacao.texto === tipo).length;
  if (!u.medidas) {
    const recusadas = painel.log.reduce((soma, x) => soma + x.recusadas, 0), liberadas = quantas("Liberada pelo validador"), enviadas = quantas("Enviada para aprovação");
    return topo(contar(painel.log.length, "investigação", "investigações"),
      u.simuladas > 0 && (u.simuladas === painel.log.length ? "Foram simuladas por regra, sem IA. Por isso não há tempo, tokens nem custo." : "O tempo, os tokens e o custo não foram medidos."), null,
      numero(inteiro(liberadas), liberadas === 1 ? "liberada pelo validador" : "liberadas pelo validador"),
      numero(inteiro(enviadas), enviadas === 1 ? "enviada para aprovação" : "enviadas para aprovação"),
      numero(inteiro(recusadas), recusadas === 1 ? "resposta recusada" : "respostas recusadas"));
  }
  return topo(`${contar(u.medidas, "investigação", "investigações")} com a IA`,
    u.custo == null ? "Custo não calculado: falta o preço de um modelo ou o uso de uma chamada." : `Cada uma custaria ${dolares(u.custo)} no plano pago. No gratuito, nada é cobrado.`,
    [h("p", {}, h("span", {}, u.custo != null && u.fontes.length ? u.fontes.map((f, i) => [i > 0 && ", ", h("a", { class: "link", href: f.endereco, target: "_blank", rel: "noopener" }, f.modelo)]) : u.modelos.join(", "), u.custo != null && `, preço de ${dia(u.precos_de)}`)),
      u.instrucoes.length > 0 && h("p", {}, `Instruções: ${u.instrucoes.join(", ")}`)],
    numero(u.entrada == null ? "?" : contar(u.entrada + u.saida, "token", "tokens"), u.entrada == null ? "não medidos" : `por investigação: ${inteiro(u.entrada)} lidos e ${inteiro(u.saida)} escritos`),
    numero(duracao(u.segundos), "por investigação, com a espera pelo modelo"),
    numero(contar(u.falhas, "falha", "falhas"), `do modelo, e ${contar(u.recusadas, "resposta recusada", "respostas recusadas")}`, null, u.falhas > 0));
}

function etapaDoLog(e, simulada) {
  const lado = (titulo, ...conteudo) => h("div", {}, h("h5", {}, titulo), conteudo);
  const daIA = ["consulta", "recusada", "decisao"].includes(e.tipo);
  return h("li", { class: `etapa etapa-${e.tipo}` },
    h("p", { class: "titulo" }, h("b", {}, e.titulo), h("span", { class: "miudos" }, e.quando ? quandoFoi(e.quando) : gasto(e))),
    e.problema && h("p", { class: "problema" }, e.problema),
    (e.escreveu || e.fatos.length > 0) && h("div", { class: "lados" },
      e.escreveu && lado(simulada ? "Texto da regra" : "A IA escreveu", e.escreveu.split("\n").map((t) => h("p", {}, t))),
      e.fatos.length > 0 && (daIA ? (e.tipo === "consulta" ? lado("Dados recebidos", ficha(e.dados)) : lado("O que propôs ou pediu", h("ul", {}, e.fatos.map((f) => h("li", {}, f)))))
        : h("ul", {}, e.fatos.map((f) => h("li", {}, f))))));
}

function linhaDoLog(x) {
  const tropecos = [x.recusadas && contar(x.recusadas, "resposta recusada", "respostas recusadas"), x.falhas && contar(x.falhas, "falha do modelo", "falhas do modelo")].filter(Boolean).join(", ");
  const no = h("details", { class: "investigacao", open: logAbertos.has(x.chave) },
    h("summary", {},
      produto(x.sku),
      h("div", {}, comFigura(x.tom, x.acao, x.valor > 0 && ` por ${reais(x.valor)}`), x.mais.length > 0 && h("p", { class: "miudos" }, `Também: ${x.mais.join(", ").toLocaleLowerCase("pt-BR")}`)),
      h("div", {}, selo(x.situacao), tropecos && h("p", { class: "miudos" }, tropecos)),
      h("div", {}, h("p", { class: "modelo" }, x.modelo), h("p", { class: "miudos" }, x.inicio ? `Rodou em ${quandoFoi(x.inicio)}` : `Decisão do dia ${dia(x.dia)}`),
        gasto(x) ? h("p", { class: "miudos" }, [gasto(x), x.custo > 0 && dolares(x.custo)].filter(Boolean).join(", ")) : !x.simulada && h("p", { class: "miudos" }, "Tempo e tokens não medidos"))));
  const medidas = [x.instrucoes && `Versão das instruções: ${x.instrucoes}.`, x.entrada != null && `${contar(x.entrada, "token lido", "tokens lidos")} e ${contar(x.saida, "escrito", "escritos")}.`].filter(Boolean).join(" ");
  const encher = () => no.children.length === 1 && no.append(medidas && h("p", { class: "miudos medidas" }, medidas), h("ol", { class: "etapas" }, x.etapas.map((e) => etapaDoLog(e, x.simulada))));
  if (no.open) encher();
  no.querySelector("summary").addEventListener("click", encher);
  no.addEventListener("toggle", () => { no.open ? logAbertos.add(x.chave) : logAbertos.delete(x.chave); encher(); });
  return no;
}

function telaLog() {
  return [
    resumoDaIA(),
    painel.log.length > 0 && h("div", { class: "cabeca acima" }, h("p", {}, "Clique em uma linha para ver o passo a passo."),
      menuBaixar([["Excel", "xlsx"], ["CSV", "csv"]].map(([nome, formato]) =>
        [nome, "As investigações da lista, com os filtros", () => baixar("log", formato, "log-da-ia", { chaves: aplicar(painel.log).map((x) => x.chave) })]))),
    ...listagem(painel.log, (lista) => h("div", { class: "log" }, lista.map(linhaDoLog)), "O agente ainda não investigou nenhum produto."),
  ];
}

/* Aprovar e recusar */

let pergunta = null;
let redator = null;  // quantos textos a IA ainda pode escrever hoje. Sem IA, fica o texto padrão

const usoDoRedator = async () => { redator = await buscar("/api/redator").catch(() => null); };

function prepararMensagem(x, mostrar) {
  $("aviso-ao-fornecedor").hidden = !mostrar;
  $("dialogo").classList.toggle("largo", mostrar);
  $("mensagem").required = mostrar;
  if (!mostrar) return;
  $("rotulo-mensagem").textContent = `Mensagem para ${painel.produtos[x.sku].fornecedor}`;
  $("mensagem").value = x.mensagem;
  $("mensagem").setSelectionRange(0, 0);
  $("mensagem").scrollTop = 0;
  versoes = [x.mensagem];
  versao = 0;
  $("para").hidden = !x.para;
  $("para").textContent = `Para: ${x.para}${painel.loja ? " (endereço inventado)" : ""}`;
  $("fatos-da-mensagem").hidden = !x.fatos.length;
  $("fatos-da-mensagem").open = false;
  $("fatos-da-mensagem").querySelector("dl").replaceChildren(...x.fatos.map((f) => h("div", {}, h("dt", {}, f.rotulo), h("dd", {}, f.valor))));
  mostrarRedator(x.fatos.length ? "Texto padrão, preenchido pelo sistema. Mude o que quiser." : "Texto escrito pelo comprador. Mude o que quiser.");
}

let versoes = [], versao = 0;  // os textos desta janela. O que a pessoa digitou fica guardado na versão em que ela estava

function irParaVersao(qual) {
  versoes[versao] = $("mensagem").value;
  versao = qual;
  $("mensagem").value = versoes[versao];
  $("mensagem").scrollTop = 0;
}

for (const [botao, passo, estado] of [["desfazer", -1, "O texto anterior voltou."], ["refazer", 1, "O texto seguinte voltou, com o que você tinha mudado."]]) {
  $(botao).addEventListener("click", () => {
    irParaVersao(versao + passo);
    mostrarRedator(estado);
    if ($(botao).hidden) $(passo < 0 ? "refazer" : "desfazer").focus();
  });
}

function mostrarRedator(estado, escrevendo = false) {
  const pode = Boolean(pergunta.x.fatos.length && redator?.restam);
  $("redigir").hidden = !pode && !escrevendo;
  $("redigir").disabled = $("confirmar").disabled = $("mensagem").readOnly = escrevendo;
  $("redigir").textContent = escrevendo ? "Escrevendo…" : "Escrever com IA";
  $("estado-da-mensagem").textContent = estado;
  $("desfazer").hidden = escrevendo || versao === 0;
  $("refazer").hidden = escrevendo || versao === versoes.length - 1;
}

$("redigir").addEventListener("click", async () => {
  const { x } = pergunta, antes = $("mensagem").value, desta = pergunta;
  mostrarRedator(`Os dados do caso vão para ${redator.quem}. Leva alguns segundos.`, true);
  let estado;
  try {
    const r = await enviar(`/api/decisoes/${x.id}/mensagem`, { estado: copia });
    redator = r;
    if (pergunta !== desta) return;
    // Sem a IA, o que a pessoa já tinha mudado vale mais que o texto padrão.
    if (r.da_ia) {
      versoes = [...versoes.slice(0, versao + 1), r.texto];
      irParaVersao(versao + 1);
    }
    estado = r.da_ia ? "Escrito pela IA, com os números conferidos. Leia antes de aprovar." : antes === x.mensagem ? r.motivo : r.motivo.replace("Ficou o texto padrão, com os mesmos dados.", "O seu texto continua aqui.");
  } catch (erro) {
    estado = `${semResposta(erro)} O texto continua aqui.`;
  }
  if (pergunta === desta) mostrarRedator(estado);
});

function perguntar(x, aprovar) {
  pergunta = { x, aprovar };
  $("dialogo-titulo").textContent = aprovar ? "Aprovar esta decisão?" : "Recusar esta decisão?";
  $("dialogo-resumo").textContent = `${x.acao}${x.valor ? ` por ${reais(x.valor)}` : ""}: ${painel.produtos[x.sku].nome} (${x.sku}).`;
  prepararMensagem(x, aprovar && x.tipo === "avisar_fornecedor");  // quem aprova uma mensagem precisa ler o que ela diz
  $("rotulo-motivo").textContent = aprovar ? "Observação (opcional)" : "Motivo da recusa";
  $("motivo").required = !aprovar;
  $("motivo").value = "";
  $("pessoa").value = localStorage.getItem("govigia-pessoa") || "";
  if (aprovar && x.tipo === "avisar_fornecedor") $("dialogo-titulo").textContent = "Revise a mensagem antes de aprovar";
  $("confirmar").textContent = aprovar ? "Aprovar" : "Recusar";
  $("confirmar").className = `botao ${aprovar ? "sim" : "nao"}`;
  $("dialogo-erro").hidden = true;
  $("dialogo").showModal();
  $("dialogo").scrollTop = 0;
  if (!$("aviso-ao-fornecedor").hidden) return $("mensagem").focus({ preventScroll: true });
  ($("pessoa").value ? (aprovar ? $("confirmar") : $("motivo")) : $("pessoa")).focus();
}

/** A decisão respondida sai da lista encolhendo, para a pessoa ver o que mudou. */
async function sair(no) {
  if (!no || semMovimento.matches) return;
  no.style.overflow = "hidden";
  const alto = `${no.offsetHeight}px`;
  await no.animate([{ height: alto, opacity: 1 }, { opacity: 0, offset: 0.5 }, { height: 0, paddingTop: 0, paddingBottom: 0, opacity: 0 }], { duration: 260, easing: "cubic-bezier(.2, 0, 0, 1)" }).finished.catch(() => {});
}

function aviso(texto, ...resto) {
  $("recado").replaceChildren(texto, ...resto);
  clearTimeout(aviso.relogio);
  aviso.relogio = setTimeout(() => { $("recado").replaceChildren(); }, 8000);
}

const recado = (texto) => aviso(texto, h("button", { onclick: () => { $("recado").replaceChildren(); ir("historico"); } }, "Ver no histórico"));

async function buscar(caminho, opcoes) {
  const resposta = await fetch(caminho, opcoes);
  const corpo = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw Object.assign(new Error(typeof corpo.detail === "string" ? corpo.detail : "Não deu para concluir. Confira os campos."), { status: resposta.status });
  return corpo;
}

$("cancelar").addEventListener("click", () => $("dialogo").close());
$("formulario").addEventListener("submit", async (e) => {
  e.preventDefault();
  const falhar = (texto) => { $("dialogo-erro").textContent = texto; $("dialogo-erro").hidden = false; };
  const pessoa = $("pessoa").value.trim(), motivo = $("motivo").value.trim();
  if (!pessoa) return falhar("Escreva o seu nome.");
  const mensagem = $("aviso-ao-fornecedor").hidden ? null : $("mensagem").value.trim();
  if (mensagem === "") return falhar("Escreva a mensagem ao fornecedor.");
  if (!pergunta.aprovar && !motivo) return falhar("Escreva o motivo da recusa.");
  localStorage.setItem("govigia-pessoa", pessoa);
  $("confirmar").disabled = true;
  try {
    receber(await enviar(`/api/decisoes/${pergunta.x.id}/resposta`, { aprovar: pergunta.aprovar, pessoa, motivo, mensagem, estado: copia }));
    $("dialogo").close();
    const respondida = document.querySelector(`.proposta[data-id="${pergunta.x.id}"]`), doProduto = respondida?.closest(".cartao");
    await sair(doProduto?.querySelectorAll(".proposta").length === 1 ? doProduto : respondida);
    desenhar();
    $("tela").focus({ preventScroll: true });
    recado(`${pergunta.aprovar ? "Aprovado" : "Recusado"}: ${painel.produtos[pergunta.x.sku]?.nome ?? pergunta.x.sku}`);
  } catch (erro) {
    falhar(erro instanceof TypeError ? "Sem resposta do servidor. Ele ainda está aberto?" : erro.message);
  } finally {
    $("confirmar").disabled = false;
  }
});

/* Página */

function desenhar() {
  const telas = { precisa: telaPrecisa, decisoes: telaDecisoes, plano: telaPlano, cenarios: () => telaCenarios(buscar, numero), parados: telaParados, historico: telaHistorico, log: telaLog,
    manual: () => telaManual({ buscar, parte: () => parte, perguntar: (t) => ajuda.perguntar(t) }) };
  $("datas").replaceChildren(`Dados até ${dia(painel.dados_ate)}.`, h("br"), `Prazos contados de ${dia(painel.hoje)}.`);
  $("avisos").replaceChildren(...painel.avisos.map((a) => h("p", {}, a)));
  $("rodape").replaceChildren(...[
    painel.rodape && h("p", {}, painel.rodape),
    painel.visita && h("p", {}, "Suas respostas ficam só nesta aba do navegador. ",
      painel.visita.estado && !aoVivo && h("button", { class: "link", onclick: recomecar }, "Recomeçar")),
  ].filter(Boolean));
  $("conta-precisa").textContent = painel.resumo.aguardando || "";
  for (const link of document.querySelectorAll("[data-aba], #ver-manual")) {
    if ((link.dataset.aba ?? "manual") === aba) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  try {
    $("tela").replaceChildren(...telas[aba]().filter(Boolean));
  } catch (erro) {  // sem isto, ficaria na página o conteúdo da aba anterior
    console.error(erro);
    $("tela").replaceChildren(h("p", { class: "vazio" }, "Esta aba teve um erro ao ser montada. Suas respostas estão gravadas. As outras abas continuam funcionando."));
  }
}

function trocarDeAba() {
  const [pedida, trecho = ""] = location.hash.slice(1).split("/");
  aba = ABAS.includes(pedida) ? pedida : "precisa";
  parte = trecho;
  if (!painel) return;
  desenhar();
  scrollTo(0, 0);
  if (aba === "manual") focarCapitulo(parte);
  if (!semMovimento.matches) $("tela").animate([{ opacity: 0.5 }, { opacity: 1 }], { duration: 160, easing: "ease-out" });
}

/* Barra lateral: recolhe no computador e vira menu no celular */

const noCelular = matchMedia("(max-width: 860px)");

function recolher(sim) {
  document.body.classList.toggle("recolhida", sim);
  $("recolher").setAttribute("aria-expanded", String(!sim));
  $("recolher").title = sim ? "Expandir a barra" : "Recolher a barra";
  $("recolher").setAttribute("aria-label", $("recolher").title);
}

function abrirMenu(sim) {
  document.body.classList.toggle("menu-aberto", sim);
  $("abrir-menu").setAttribute("aria-expanded", String(sim));
  document.querySelector(".conteudo").inert = sim;
  if (sim) document.querySelector(".lado [aria-current]")?.focus();
}

const fecharMenu = () => {
  if (!document.body.classList.contains("menu-aberto")) return;
  abrirMenu(false);
  $("abrir-menu").focus();
};

recolher(localStorage.getItem("govigia-barra") === "recolhida");
$("recolher").addEventListener("click", () => {
  if (noCelular.matches) return fecharMenu();
  const sim = !document.body.classList.contains("recolhida");
  recolher(sim);
  localStorage.setItem("govigia-barra", sim ? "recolhida" : "aberta");
});
$("abrir-menu").addEventListener("click", () => abrirMenu(true));
$("fundo-do-menu").addEventListener("click", fecharMenu);
addEventListener("keydown", (e) => { if (e.key === "Escape") fecharMenu(); });
document.querySelector(".lado").addEventListener("click", (e) => { if (e.target.closest("a")) fecharMenu(); });
noCelular.addEventListener("change", () => abrirMenu(false));
addEventListener("hashchange", trocarDeAba);

async function carregar() {
  if (!copia) return receber(await buscar("/api/painel"));
  try {
    receber(await enviar("/api/visita", { estado: copia }));
  } catch (erro) {
    if (erro.status !== 410) throw erro;
    receber(await buscar("/api/painel"));
    aviso("A demonstração foi atualizada, então começou de novo.");
  }
}

try {
  await carregar();
} catch {
  $("tela").replaceChildren(h("p", { class: "vazio" }, "Não deu para carregar os dados. Recarregue a página em alguns segundos. Se você abriu a tela pelo terminal, confira se o comando ainda está rodando."));
}
if (painel) {
  trocarDeAba();
  boasVindas();
  usoDoRedator();
  ajuda = ligarAssistente({
    buscar, enviar, secao: () => aba, estado: () => copia,
    abrir: (destino, cenario) => {
      if (cenario) usarCenario(cenario);
      if (location.hash === `#${destino}`) desenhar();
      else location.hash = destino;
    },
  });
}
