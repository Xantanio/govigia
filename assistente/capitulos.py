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
    essencial: tuple[tuple[str, str], ...] = ()  # o que levar daqui, em até três pontos
    grupos: tuple[tuple[str, tuple[tuple[str, ...], ...]], ...] = ()  # título e linhas: o nome que aparece na tela, o que significa e, se for etiqueta, a classe dela
    topicos: tuple[str, ...] = ()
    abrir: str = ""  # a seção de que o capítulo trata
    parte: str = ""  # em que parte do índice fica
    imagem: str = ""  # descrição do recorte em web/estatico/manual/<id>.webp
    curto: str = ""  # o nome no índice, quando a parte já diz o resto


COMECO, DIA, AGENTE, CONSULTA = "Comece aqui", "Dia a dia", "Agente comprador", "Para consultar"
CAPITULOS = (
    Capitulo(
        "inicio", "Primeiros passos",
        "O GoVigIA ajuda a decidir o que comprar, quanto e quando. Ele junta o estoque, as vendas e as reclamações dos clientes para propor cada compra.",
        (
            ("O sistema propõe", "Ele calcula as compras e segura as que parecem arriscadas."),
            ("Você decide", "O que é caro ou arriscado espera a sua aprovação."),
            ("Nada sai daqui", "Tudo é simulado: nenhum pedido vai para o fornecedor."),
        ),
        (("Onde fica cada coisa", (
            ("Dia a dia", "Precisa de você, Plano de compras, Produtos parados, Cenários e Histórico."),
            ("Agente comprador", "Decisões, com o que ele e as regras resolveram, e Log da IA."),
            ("Ajuda", "O botão no canto de baixo, em todas as seções. Tem perguntas prontas e um campo para escrever a sua."),
            ("Pé da barra", "Este manual, o último dia dos dados e o dia a partir do qual os prazos são contados."),
            ("Pé da página", "Diz de onde vieram os dados e as decisões. No site publicado, tem também o botão Recomeçar."),
        )),),
        ("navegar", "recolher", "procurar", "comecar", "dados"), parte=COMECO,
    ),
    Capitulo(
        "precisa", "Precisa de você",
        "É a tela de todo dia: as decisões que esperam uma pessoa.",
        (
            ("Comece pelo alto", f"Responda primeiro reúne os produtos em alerta e as compras para pedir em até {DIAS_URGENTE} dias."),
            ("Leia o cartão", "À esquerda está o que houve com o produto. À direita, o que se propõe, até quando e quanto custa."),
            ("Aprove ou recuse", "A resposta vai para o Histórico, com o seu nome."),
        ),
        (("O que há na tela", (
            ("Resumo no alto", "Quantas decisões vêm primeiro e quantas você já respondeu. Ao lado, os produtos em alerta, as compras cortadas pelo orçamento e o dinheiro parado. Clique em um deles para ver a lista."),
            ("Faixa de boas-vindas", "Na loja fictícia, diz o que é o GoVigIA e leva a um caso que o agente comprador investigou. O botão Fechar a tira daqui."),
            ("Responda primeiro", "Começa com três decisões, ou pouco mais quando um produto tem várias. O botão Ver as outras mostra o resto."),
            ("Um cartão por produto", "As decisões sobre o mesmo produto ficam juntas. Cada uma tem a própria resposta."),
            ("Ver detalhes", "Os números, por que a decisão precisa de você (em amarelo), a mensagem ao fornecedor e o caminho até a investigação do agente comprador."),
            ("Filtros", "Marca, fornecedor e tipo. O botão mostra quantos estão valendo."),
            ("Pedir até, Pedir depois de", "O resto das compras, separado pela data limite do pedido. Clique no grupo para abrir."),
            ("Liquidar estoque parado", "Os descontos propostos para produtos com estoque demais."),
            ("Cliente tentou dar ordens à IA", "O aviso amarelo, no fim da tela, traz a mensagem inteira. Ela não conta como queixa, e o agente comprador não a lê. Veja se há uma reclamação de verdade."),
        )),),
        ("responder", "aprovar", "recusar", "aprovacao", "bloqueado", "prazo", "ordens", "resumo"), "precisa", DIA,
        "O cartão de um produto: à esquerda, o que houve; à direita, a compra proposta, o valor, o prazo e os botões Aprovar e Recusar",
    ),
    Capitulo(
        "mensagem", "Avisar o fornecedor",
        "Quando um pedido atrasa ou muitos clientes reclamam de defeito, o sistema propõe uma mensagem ao fornecedor.",
        (
            ("Revise o texto", "Ele já vem preenchido com os dados do caso. Mude o que quiser."),
            ("Aprove ou recuse", "Nenhuma mensagem é aprovada sem uma pessoa ler."),
            ("O envio é simulado", "Nada sai do sistema. O texto aprovado fica no Histórico, com o botão Copiar o texto."),
        ),
        (("Na janela da mensagem", (
            ("Texto padrão", "O sistema monta com o produto, as datas e as quantidades."),
            ("Escrever com IA", "Uma IA redige com os mesmos dados. O sistema confere os números e as datas antes de mostrar. O botão só aparece quando a IA está ligada."),
            ("Desfazer e Refazer", "Desfazer volta ao texto de antes da IA. Refazer traz de novo o texto seguinte, com o que você tinha mudado."),
            ("Para", "O e-mail do fornecedor. Na loja da demonstração, ele é inventado."),
            ("Dados usados na mensagem", "Tudo o que o sistema sabe do caso, para você conferir."),
        )),),
        ("mensagem",), "precisa", DIA,
        "A janela da mensagem: o texto para o fornecedor, o botão Escrever com IA e o aviso de que o envio é simulado",
    ),
    Capitulo(
        "plano", "Plano de compras",
        "Mostra tudo o que vale comprar no período e como o orçamento foi usado.",
        (
            ("Olhe o prazo", "Peça até é o último dia para pedir e receber a tempo."),
            ("Veja quanto resta", "O bloco no alto diz quanto do orçamento está livre. A barra separa o comprado, o que espera aprovação e o livre."),
            ("Confira o que ficou fora", "Fora do orçamento traz o que valeria comprar a mais se houvesse dinheiro. O cartão dos produtos cortados abre a mesma lista."),
        ),
        (
            ("Baixar o plano", (
                ("Excel", "As duas listas completas, cada uma em uma aba, com totais. A aba Sobre traz o período, o orçamento e a origem dos dados."),
                ("CSV", "Só a lista aberta na tela, completa e sem totais. Serve para levar a outro sistema."),
            )),
            ("Situação de cada compra", (
                ("Comprada", "Valeu na hora ou foi aprovada.", "selo feita"),
                ("Aguardando aprovação", "Está na fila de Precisa de você.", "selo espera"),
                ("Compra adiada", "O agente comprador ou uma regra decidiu não comprar agora.", "selo adiada"),
                ("Compra suspensa", "Parou por causa das reclamações dos clientes.", "selo suspensa"),
            )),
            ("Sinais", (
                ("Orçamento", "O dinheiro acabou antes de comprar tudo o que valeria a pena desse produto.", "sinal"),
                ("Lote grande", f"Um lote só já dura mais de {P.dias_para_excesso} dias.", "sinal"),
                ("Histórico limitado", "Há poucas vendas, ou nenhuma Black Friday, para prever bem esse produto.", "sinal"),
                ("Reclamações", "O produto está em alerta de reclamações.", "sinal"),
            )),
        ),
        ("plano", "excel", "previsao", "ganho", "acaba_primeiro", "fora"), "plano", DIA,
        "O resumo do orçamento: quanto está livre, a barra com o comprado em verde e o que espera aprovação em laranja, e três números ao lado",
    ),
    Capitulo(
        "parados", "Produtos parados",
        "Mostra o dinheiro preso em estoque além do que se vende, e o que fazer com cada produto.",
        (
            ("Só o excesso conta", f"É o que passa de {P.dias_para_excesso} dias de venda."),
            ("Cada produto tem uma saída", "Cada cartão no alto é uma recomendação, com a mesma cor da barra. Clique nele para ver só esses produtos. Ele fica marcado, e outro clique mostra todos."),
            ("Desconto espera você", "Ele só vale depois da aprovação."),
        ),
        (
            ("Recomendações", tuple((titulo, explica, f"cor {tipo}") for tipo, titulo, explica in PARADOS.values())),
            ("Na lista", (
                ("Em excesso", "As unidades que sobram. Embaixo está o estoque total."),
                ("Custo por mês", "Quanto custa guardar esse excesso."),
                ("Responder", "Aparece quando há um desconto esperando aprovação, e leva até ele."),
            )),
        ),
        ("parado", "liquidar", "maiores_parados"), "parados", DIA,
    ),
    Capitulo(
        "cenarios", "Cenários",
        "Responde a perguntas do tipo \"e se\": o que mudaria nas compras com outro orçamento ou outra Black Friday.",
        (
            ("Mova um controle", "Mude o orçamento ou a força da Black Friday. A conta é refeita na hora."),
            ("Compare", "Compras, falta e ganho aparecem no alto, com a diferença para o plano atual."),
            ("Teste à vontade", "Nada muda no plano de verdade."),
        ),
        (
            ("Controles", (
                ("Orçamento", "Quanto dinheiro haveria para comprar. A marca embaixo mostra o valor de hoje."),
                ("Força da Black Friday", "Quantas vezes se vende um dia normal. O ponto de partida é a do ano anterior."),
                ("Exemplos prontos", "Metade do orçamento, Black Friday mais forte e Sem Black Friday. Voltar ao plano atual desfaz tudo."),
            )),
            ("Resultado", (
                ("O que muda nas compras", "Os produtos que entram, saem, aumentam ou diminuem. Os que não aparecem ficam iguais."),
                ("Vendas e previsão", "O que foi vendido e o que se espera vender, por semana. Dá para escolher um produto e ver em tabela."),
                ("Dias de estoque por produto", "Quanto tempo cada produto dura, do que acaba primeiro ao que dura mais."),
            )),
        ),
        ("cenarios", "ler_grafico", "falta", "metade", "bf_forte"), "cenarios", DIA,
        "Os controles de orçamento e de força da Black Friday, com os exemplos prontos",
    ),
    Capitulo(
        "historico", "Histórico",
        "Guarda o que já saiu da fila: quem respondeu, quando, por quê e o que mudou.",
        (
            ("Respondidas por pessoas", "O que alguém aprovou ou recusou, com o nome e o motivo. O agente comprador leva essas respostas em conta nos próximos dias."),
            ("Resolvidas pelo sistema", "As compras que não precisaram de aprovação e as propostas canceladas por regra."),
        ),
        (("Etiquetas", (
            ("Aprovada", "Uma pessoa aprovou.", "selo feita"),
            ("Recusada", "Uma pessoa recusou.", "selo"),
            ("Automática", "Não dependeu de ninguém.", "selo feita"),
        )),),
        ("guardado", "desfazer"), "historico", DIA,
    ),
    Capitulo(
        "decisoes", "Decisões do agente comprador",
        "Mostra o que o agente comprador investigou, o que decidiu e por quê.",
        (
            ("Clique na linha", "Ela abre com o motivo, os números que pesaram e as mensagens dos clientes."),
            ("Veja quem decidiu", "O agente cuida dos casos difíceis. Os simples seguem uma regra."),
            ("Responda daqui", "O botão Responder leva até a proposta que espera você."),
        ),
        (
            ("No alto", (
                ("Casos investigados", "Os casos difíceis que o agente analisou, e quantos têm algo para você responder. Um caso é um produto e pode ter mais de uma decisão. Por isso o número não é o de Precisa de você, que conta decisões e traz também as que vieram das regras."),
                ("Em compras aguardando aprovação", "Quanto somam as compras destes casos que esperam você."),
                ("Compras que o agente segurou sozinho", "Compras do plano que ele suspendeu ou adiou sem precisar de você, e quanto somam. Não é economia: segurar também pode fazer o produto faltar."),
            )),
            ("Grupos", (
                ("Esperam sua resposta", "As decisões que dependem de você."),
                ("Já resolvidos", "Os casos que você já respondeu ou que o agente fechou sozinho."),
                ("Adiados por regra", "Casos de resposta direta, em que a IA nem é chamada."),
            )),
            ("Por que foi investigado", (
                ("Reclamações", "O produto está em alerta agora.", "sinal"),
                ("Reclamações recentes", f"O alerta acabou há no máximo {DIAS_DE_MEMORIA} dias.", "sinal"),
                ("Venda mudou", f"A venda subiu ou caiu {MUDANCA_RELEVANTE:.0%} ou mais em {DIAS_DE_RITMO // 7} semanas.", "sinal"),
                ("Pedido atrasado", "Um pedido anterior passou do prazo, e o plano contava com ele.", "sinal"),
            )),
            ("Ao abrir uma linha", (
                ("Um bloco por assunto", "Cada tipo de dado tem o seu. O amarelo diz por que a decisão precisa de uma pessoa."),
                ("Confira este número", "A IA escreveu um número que não está nos dados que ela consultou. Pode ser uma conta dela ou um erro, então a compra espera você."),
                ("Confere com a resposta certa", "Só na loja de exemplo, em que a resposta certa de alguns casos é conhecida."),
                ("Fechar os detalhes abertos", "Aparece embaixo quando há linhas abertas, e fecha todas de uma vez."),
            )),
        ),
        ("agente", "porque_decidiu", "erro", "alerta", "ao_vivo", "em_alerta"), "decisoes", AGENTE,
        "Uma decisão fechada: o que houve com o produto, o que foi decidido e a situação", curto="Decisões",
    ),
    Capitulo(
        "log", "Log da IA",
        "Mostra, passo a passo, como a IA do agente comprador chegou a cada decisão. Serve para conferir o trabalho dela.",
        (
            ("Comece pelo resumo", "Ele mostra a média por investigação de custo, tokens e tempo, além das falhas. Só entra o que foi feito com a IA."),
            ("Siga os passos", "Clique em uma linha para ver, em ordem, o que a IA consultou. Compare o que ela escreveu com os dados que recebeu: o texto ajuda a conferir, mas não prova tudo o que pesou na decisão."),
            ("Baixe o que está na lista", "Baixar traz as investigações da lista, já com os filtros, em Excel ou em CSV."),
        ),
        (("Resultado de cada investigação", (
            ("Liberada pelo validador", "Passou nas contas e valeu na hora.", "selo feita"),
            ("Enviada para aprovação", "Passou nas contas, mas depende de uma pessoa.", "selo espera"),
            ("Sem decisão válida", "A IA não chegou a uma resposta aceita. Nada é comprado.", "selo suspensa"),
            ("Interrompida", "A investigação parou no meio. Nada é comprado.", "selo suspensa"),
        )),),
        ("log", "simulada", "custo", "versao"), "log", AGENTE,
    ),
    Capitulo(
        "ajuda", "Ajuda",
        "Responde a dúvidas sobre o sistema e perguntas sobre os dados da loja.",
        (
            ("Use as perguntas prontas", "Elas mudam conforme a seção aberta."),
            ("Ou escreva a sua", "A resposta vem deste manual quando ele basta. Se não, uma IA consulta os dados da loja, quando está ligada."),
            ("Ela só lê", "Não compra, não aprova e não muda nada."),
        ),
        (("Junto da resposta", (
            ("Ver os dados usados", "Os números que sustentam a resposta da IA."),
            ("Ver este cenário na tela", "Abre os Cenários já com os controles no lugar."),
        )),),
        ("assistente",), parte=CONSULTA,
    ),
    Capitulo(
        "palavras", "Palavras usadas", "O que querem dizer os termos que aparecem nas telas.",
        grupos=(("", (
            ("Alerta de reclamações", "Muitos clientes se queixaram do mesmo produto em pouco tempo."),
            ("Liquidar", f"Vender o excesso com desconto de até {L.desconto_maximo:.0%}."),
            ("Lote mínimo", "A menor quantidade que o fornecedor vende. A compra é sempre em lotes inteiros."),
            ("Orçamento", "O dinheiro para compras do período inteiro."),
            ("Token", "A unidade em que se mede quanto texto uma IA leu e escreveu."),
            ("Validador", "O código que refaz as contas de cada decisão da IA antes de ela valer."),
        )),),
        parte=CONSULTA,
    ),
)


def _em_texto(c: Capitulo) -> str:
    linhas = [(f"{grupo}, {n}" if grupo else n, e) for grupo, partes in (("", c.essencial), *c.grupos) for n, e, *_ in partes]
    return " ".join([c.texto, *(f"{n}: {e}" for n, e in linhas)])


# O que a IA recebe do capítulo da seção aberta, para responder sobre botões e etiquetas.
TELAS = {
    f"tela_{c.id}": Topico(f"tela_{c.id}", f"O que há em {c.titulo}?", _em_texto(c), abrir=c.abrir)
    for c in CAPITULOS
}
CAPITULO_DE = {t: c for c in CAPITULOS for t in c.topicos}


def pagina() -> list[dict]:
    """O manual pronto para a tela. Pergunta que depende dos dados de agora vira um atalho para a Ajuda."""
    return [
        {
            "id": c.id, "titulo": c.titulo, "curto": c.curto, "texto": c.texto, "abrir": c.abrir, "parte": c.parte, "imagem": c.imagem,
            "essencial": [{"nome": n, "explica": e} for n, e in c.essencial],
            "grupos": [{"titulo": g, "partes": [{"nome": n, "explica": e, "classe": "".join(classe)} for n, e, *classe in partes]} for g, partes in c.grupos],
            "perguntas": [{"pergunta": t.pergunta, "resposta": t.resposta} for t in (POR_ID[i] for i in c.topicos) if not t.consulta],
            "com_dados": [{"id": t.id, "pergunta": t.pergunta} for t in (POR_ID[i] for i in c.topicos) if t.consulta],
        }
        for c in CAPITULOS
    ]
