"""A página do manual, em capítulos. As perguntas e respostas são as mesmas da Ajuda, para as duas nunca se contradizerem."""

from dataclasses import dataclass

from agente.triagem import DIAS_DE_MEMORIA, DIAS_DE_RITMO, MUDANCA_RELEVANTE
from assistente.manual import POR_ID, L, P, Topico
from web.painel import DIAS_URGENTE, PARADOS


@dataclass(frozen=True)
class Capitulo:
    id: str
    titulo: str
    texto: str
    partes: tuple[tuple[str, str], ...]  # o que há na tela: o nome que aparece nela e o que significa
    topicos: tuple[str, ...] = ()
    abrir: str = ""  # a seção de que o capítulo trata
    sobre: str = "O que há na tela"


CAPITULOS = (
    Capitulo(
        "inicio", "Primeiros passos",
        "O GoVigIA ajuda a decidir o que comprar, quanto e quando. Ele junta o estoque, as vendas e as reclamações dos clientes, propõe as compras e deixa as mais caras ou arriscadas para uma pessoa aprovar.",
        (
            ("Barra da esquerda", "Leva às sete seções e a este manual. No pé dela estão o último dia dos dados e o dia a partir do qual os prazos são contados."),
            ("Dia a dia", "Precisa de você, Plano de compras, Cenários, Produtos parados e Histórico."),
            ("Agente de IA", "Decisões do agente e Log da IA."),
            ("Ajuda", "O botão no canto de baixo, em todas as seções. Tem perguntas prontas e um campo para escrever a sua."),
            ("Pé da página", "Diz de onde vieram os dados e as decisões. No site publicado, tem também o botão Recomeçar."),
        ),
        ("navegar", "recolher", "procurar", "comecar", "guardado", "dados"),
    ),
    Capitulo(
        "precisa", "Precisa de você",
        "É a tela de todo dia: as decisões que esperam uma pessoa, com o que não pode esperar no alto.",
        (
            ("Resumo no alto", "Os produtos em alerta, as compras cortadas pelo orçamento e o dinheiro parado. Clique em um deles para ver a lista."),
            ("Responda primeiro", f"Produtos em alerta e compras para pedir em até {DIAS_URGENTE} dias. Já vem aberto."),
            ("Pedir até, Pedir depois de", "O resto das compras, separado pela data limite do pedido. Clique no grupo para abrir."),
            ("Liquidar estoque parado", "Os descontos propostos para produtos com estoque demais."),
            ("Cada linha", "O produto, o que foi proposto, por que precisa de você, o prazo, o valor e os botões Aprovar e Recusar."),
            ("Mensagens para ler", "Mensagens de clientes que tentam dar ordens à IA. Só aparece quando há alguma."),
        ),
        ("responder", "aprovar", "recusar", "desfazer", "aprovacao", "bloqueado", "prazo", "ordens", "resumo"), "precisa",
    ),
    Capitulo(
        "plano", "Plano de compras",
        "Mostra tudo o que vale comprar no período e como o orçamento foi usado.",
        (
            ("Barra do orçamento", "Verde é o que já foi comprado, laranja é o que espera aprovação e o resto está livre."),
            ("No plano", "As compras que couberam, com prazo, unidades, lotes, valor, ganho estimado e situação."),
            ("Fora do orçamento", "O que valeria comprar a mais se houvesse dinheiro, e quantas unidades faltariam sem isso."),
            ("Comprada", "Valeu na hora ou foi aprovada."),
            ("Aguardando aprovação", "Está na fila de Precisa de você."),
            ("Compra suspensa, Compra adiada", "O agente ou uma regra decidiu não comprar agora."),
            ("Sinal Orçamento", "O dinheiro acabou antes de comprar tudo o que valeria a pena desse produto."),
            ("Sinal Lote grande", f"Um lote só já dura mais de {P.dias_para_excesso} dias."),
            ("Sinal Histórico limitado", "Há poucas vendas, ou nenhuma Black Friday, para prever bem esse produto."),
            ("Sinal Reclamações", "O produto está em alerta de reclamações."),
        ),
        ("plano", "previsao", "ganho", "acaba_primeiro", "fora"), "plano",
    ),
    Capitulo(
        "cenarios", "Cenários",
        "Responde a perguntas do tipo \"e se\": o que mudaria nas compras com outro orçamento ou outra Black Friday.",
        (
            ("Orçamento", "Quanto dinheiro haveria para comprar. A marca embaixo mostra o valor de hoje."),
            ("Força da Black Friday", "Quantas vezes se vende um dia normal. O ponto de partida é a do ano anterior."),
            ("Exemplos prontos", "Metade do orçamento, Black Friday mais forte e Sem Black Friday. Voltar ao plano atual desfaz tudo."),
            ("Compras, falta e ganho", "Os três números do cenário, comparados com os do plano atual."),
            ("O que muda nas compras", "Os produtos que entram, saem, aumentam ou diminuem. Os que não aparecem ficam iguais."),
            ("Vendas e previsão", "O que foi vendido e o que se espera vender, por semana. Dá para escolher um produto e ver em tabela."),
            ("Dias de estoque por produto", "Quanto tempo cada produto dura, do que acaba primeiro ao que dura mais."),
        ),
        ("cenarios", "ler_grafico", "falta", "metade", "bf_forte"), "cenarios",
    ),
    Capitulo(
        "parados", "Produtos parados",
        "Mostra o dinheiro preso em estoque além do que se vende, e o que fazer com cada produto.",
        (
            ("Barra colorida", "Divide o valor parado pelo que se recomenda fazer. Clique no nome de um grupo para ver só ele."),
            *((titulo, explica) for _, titulo, explica in PARADOS.values()),
            ("Em excesso", f"As unidades que sobram depois de {P.dias_para_excesso} dias de venda. Embaixo está o estoque total."),
            ("Custo por mês", "Quanto custa guardar esse excesso."),
            ("Responder", "Aparece quando há um desconto esperando aprovação, e leva até ele."),
        ),
        ("parado", "liquidar", "maiores_parados"), "parados",
    ),
    Capitulo(
        "historico", "Histórico",
        "Guarda o que já saiu da fila: quem respondeu, quando, por quê e o que mudou.",
        (
            ("Respondidas por pessoas", "O que alguém aprovou ou recusou, com o nome e o motivo."),
            ("Resolvidas pelo sistema", "As compras que não precisaram de aprovação e as propostas canceladas por regra."),
            ("Aprovada, Recusada", "A resposta de uma pessoa."),
            ("Automática", "Não dependeu de ninguém."),
        ),
        (), "historico",
    ),
    Capitulo(
        "decisoes", "Decisões do agente",
        "Mostra o que o agente investigou, o que decidiu e por quê. As linhas começam fechadas. Clique em uma para ver os detalhes.",
        (
            ("Esperam sua resposta", "As decisões que dependem de você. O botão Responder leva até a proposta."),
            ("Resolvidos pelo agente", "Os casos que o agente fechou sozinho, como suspender uma compra."),
            ("Adiados por regra", "Casos de resposta direta, em que a IA nem é chamada."),
            ("Reclamações", "O produto está em alerta agora."),
            ("Reclamações recentes", f"O alerta acabou há no máximo {DIAS_DE_MEMORIA} dias."),
            ("Venda mudou", f"A venda subiu ou caiu {MUDANCA_RELEVANTE:.0%} ou mais em {DIAS_DE_RITMO // 7} semanas."),
            ("Pedido atrasado", "Um pedido anterior passou do prazo, e o plano contava com ele."),
            ("Confere com a resposta certa", "Só na loja de exemplo, em que a resposta certa de alguns casos é conhecida."),
            ("Fechar os detalhes abertos", "Aparece embaixo quando há linhas abertas, e fecha todas de uma vez."),
        ),
        ("agente", "porque_decidiu", "erro", "alerta", "ao_vivo", "em_alerta"), "decisoes",
    ),
    Capitulo(
        "log", "Log da IA",
        "Mostra, passo a passo, como a IA chegou a cada decisão. Serve para conferir o trabalho dela.",
        (
            ("Cada linha", "O produto, a decisão, o que o validador fez, o modelo usado, o tempo e os tokens. Clique para ver as etapas."),
            ("A IA escreveu, Dados recebidos", "De um lado, o texto dela. Do outro, o que o sistema respondeu."),
            ("Liberada pelo validador", "Passou nas contas e valeu na hora."),
            ("Enviada para aprovação", "Passou nas contas, mas depende de uma pessoa."),
            ("Sem decisão válida, Interrompida", "A IA não chegou a uma resposta aceita ou parou no meio. Nada é comprado nesse caso."),
            ("Baixar CSV", "Baixa as investigações que estão na lista, já com os filtros. Abre no Excel."),
        ),
        ("log", "simulada"), "log",
    ),
    Capitulo(
        "ajuda", "Ajuda",
        "Responde a dúvidas sobre o sistema e perguntas sobre os dados da loja.",
        (
            ("Perguntas prontas", "Mudam conforme a seção aberta. Clique para ver a resposta."),
            ("Escreva sua pergunta", "A resposta vem deste manual quando ele basta. Se não, uma IA consulta os dados da loja, quando está ligada."),
            ("Ver os dados usados", "Os números que sustentam a resposta da IA."),
            ("Ver este cenário na tela", "Abre os Cenários já com os controles no lugar."),
        ),
        ("assistente",),
    ),
    Capitulo(
        "palavras", "Palavras usadas no sistema", "",
        (
            ("Lote mínimo", "A menor quantidade que o fornecedor vende. A compra é sempre em lotes inteiros."),
            ("Orçamento", "O dinheiro para compras do período inteiro."),
            ("Alerta de reclamações", "Muitos clientes se queixaram do mesmo produto em pouco tempo."),
            ("Liquidar", f"Vender o excesso com desconto de até {L.desconto_maximo:.0%}."),
            ("Validador", "O código que refaz as contas de cada decisão da IA antes de ela valer."),
            ("Token", "A unidade em que se mede quanto texto uma IA leu e escreveu."),
        ),
        sobre="",
    ),
)

# O que a IA recebe do capítulo da seção aberta, para responder sobre botões e etiquetas.
TELAS = {
    f"tela_{c.id}": Topico(f"tela_{c.id}", f"O que há em {c.titulo}?", " ".join([c.texto, *(f"{nome}: {explica}" for nome, explica in c.partes)]).strip(), abrir=c.abrir)
    for c in CAPITULOS
}
CAPITULO_DE = {t: c for c in CAPITULOS for t in c.topicos}


def pagina() -> list[dict]:
    """O manual pronto para a tela. Pergunta que depende dos dados de agora vira um atalho para a Ajuda."""
    return [
        {
            "id": c.id, "titulo": c.titulo, "texto": c.texto, "sobre": c.sobre, "abrir": c.abrir,
            "partes": [{"nome": n, "explica": e} for n, e in c.partes],
            "perguntas": [{"pergunta": t.pergunta, "resposta": t.resposta} for t in (POR_ID[i] for i in c.topicos) if not t.consulta],
            "com_dados": [{"id": t.id, "pergunta": t.pergunta} for t in (POR_ID[i] for i in c.topicos) if t.consulta],
        }
        for c in CAPITULOS
    ]
