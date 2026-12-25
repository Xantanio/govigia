"""As perguntas do manual, com resposta escrita por nós. Nada aqui usa IA.

A Ajuda e a página do manual (``assistente/capitulos.py``) mostram estes mesmos textos.

Os limites vêm do código que os aplica. Assim, o manual não fica velho quando um deles muda.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from agente.triagem import DIAS_DE_MEMORIA, MUDANCA_RELEVANTE
from leitor.alerta import RegraDeAlerta
from motor.demanda import JANELA
from motor.parametros import Parametros
from validador import Limites

L, P, R = Limites(), Parametros(), RegraDeAlerta()
SOZINHO = f"R$ {L.compra_sozinho:,.0f}".replace(",", ".")
GUARDAR = f"{100 * P.custo_parado_mes:.2f}%".replace(".", ",")


@dataclass(frozen=True)
class Topico:
    id: str
    pergunta: str
    resposta: str
    secoes: tuple[str, ...] = ()  # onde a pergunta é sugerida
    outras: tuple[str, ...] = ()  # outros jeitos de perguntar a mesma coisa
    abrir: str = ""  # a seção em que a pessoa vê isso
    consulta: tuple[str, Mapping] | None = None  # os dados que acompanham a resposta, buscados na hora


TOPICOS = (
    # Como usar a tela
    Topico(
        "navegar", "Como navego pelo site?",
        "Use a barra da esquerda. Dia a dia traz o trabalho de quem compra, e Agente comprador mostra como as decisões foram tomadas. O número laranja é quantas decisões esperam você. O nome da seção aberta fica destacado.",
        ("manual",), ("como funciona a barra lateral", "onde fica cada coisa", "como mudo de tela", "como troco de seção", "o que é o número laranja", "como navegar"),
    ),
    Topico(
        "recolher", "Como ganho mais espaço na tela?",
        "Clique no ícone ao lado do nome GoVigIA. A barra fica só com os ícones, e o mesmo ícone abre de novo. No celular, a barra fica escondida e abre pelo botão de menu, no alto.",
        ("manual",), ("como recolher a barra lateral", "como fechar o menu", "como esconder a barra", "onde está o menu no celular", "como abrir o menu"),
    ),
    Topico(
        "procurar", "Como procuro um produto?",
        "Escreva na busca o nome, o código, a marca ou o fornecedor. Não precisa de acento nem da palavra inteira. O botão Filtros abre os outros, como marca e fornecedor, e mostra quantos estão valendo. Tudo vale junto com a busca. Limpar filtros mostra tudo de novo.",
        ("manual",), ("como filtrar", "como uso os filtros", "como buscar um produto", "filtrar por marca", "filtrar por fornecedor", "filtro por marca", "filtro por fornecedor", "como ordenar a lista", "limpar filtros", "como mudar a ordem"),
    ),
    Topico(
        "guardado", "Minhas respostas ficam guardadas?",
        "No seu computador, sim: ficam no registro do sistema, mesmo depois de fechar. No site publicado, ficam só na aba do navegador. Outra pessoa não vê, e Recomeçar, no pé da página, apaga tudo.",
        ("historico",), ("onde ficam salvas as respostas", "como recomeçar a demonstração", "outras pessoas veem minhas respostas", "como apagar minhas respostas", "perdi minhas respostas"),
    ),
    Topico(
        "desfazer", "Posso desfazer uma resposta?",
        "Uma decisão respondida não volta para a fila. No site publicado, Recomeçar, no pé da página, apaga todas as suas respostas e começa de novo.",
        ("historico",), ("aprovei errado", "aprovei sem querer", "como desfazer uma aprovação", "recusei errado", "cancelar aprovação", "voltar atrás"),
    ),
    Topico(
        "responder", "Como aprovo ou recuso?",
        "Em Precisa de você, clique em Aprovar ou Recusar no cartão do produto. Escreva o seu nome e confirme. Na recusa, o motivo é obrigatório. O nome fica preenchido para a próxima vez.",
        ("precisa",), ("como aprovar uma compra", "como aprovar", "como faço para aprovar uma compra", "onde eu aprovo", "como responder uma decisão", "onde fica o botão aprovar", "passo a passo para aprovar"), "precisa",
    ),
    Topico(
        "bloqueado", "Por que o botão Aprovar está apagado?",
        "O produto entrou em alerta de reclamações depois que a compra foi proposta. Por segurança, ela não pode mais ser aprovada. Você ainda pode recusar.",
        (), ("não consigo aprovar", "botão aprovar desativado", "aprovação bloqueada", "o botão não funciona"), "precisa",
    ),
    Topico(
        "porque_decidiu", "Como vejo por que o agente comprador decidiu?",
        "Em Precisa de você, abra Ver detalhes e clique em Ver por que o agente comprador decidiu. O mesmo link aparece no Histórico. Em Decisões do agente comprador, clique na linha do produto. Ela abre com o motivo, os números que pesaram e o que os clientes escreveram.",
        ("decisoes",), ("onde vejo o motivo da decisão", "ver detalhes da decisão", "como abrir uma decisão", "por que o agente decidiu isso"), "decisoes",
    ),
    Topico(
        "ao_vivo", "Posso pedir uma nova investigação ao agente?",
        "Pode, quando o botão Pedir nova investigação ao agente aparece dentro de um caso, no site publicado. Ele usa a IA real. Leva de 1 a 3 minutos, e os pedidos por dia são limitados. A resposta pode ser diferente da gravada, porque a IA varia. Sem o botão, a IA ao vivo está desligada ou o caso já foi respondido.",
        (), ("investigar agora com a ia", "como rodar o agente", "como pedir uma nova investigação", "ia ao vivo"), "decisoes",
    ),
    # O que olhar no dia
    Topico(
        "comecar", "Por onde eu começo?",
        "Comece por Precisa de você. O grupo Responda primeiro traz os produtos em alerta e as compras com prazo de até 7 dias. O resto pode esperar.",
        ("precisa",), ("o que devo fazer primeiro", "como usar o sistema", "o que fazer hoje", "como começar", "como funciona essa tela"), "precisa",
    ),
    Topico(
        "resumo", "Como está o dia hoje?", "Este é o resumo de agora.",
        ("precisa",), ("resumo do dia", "qual a situação de hoje", "me dá um resumo", "quantas decisões estão esperando", "o que está pendente"), "precisa", ("resumo", {}),
    ),
    Topico(
        "acaba_primeiro", "Quais produtos acabam primeiro?", "Estes são os produtos com menos dias de estoque, contando o que já está a caminho e a venda prevista.",
        ("precisa", "plano", "cenarios"), ("o que vai faltar primeiro", "qual produto acaba primeiro", "quais produtos vão acabar", "quais itens estão com menos estoque", "menor estoque", "produtos acabando"), "cenarios", ("lista", {"quais": "acabam_primeiro"}),
    ),
    Topico(
        "aprovar", "O que acontece quando eu aprovo?",
        "A decisão sai da fila, fica gravada com o seu nome e entra no Histórico. O agente comprador a leva em conta nos próximos dias. Tudo é simulado: nenhum pedido, preço ou mensagem sai do sistema.",
        ("precisa", "historico"), ("o que acontece se eu aprovar", "o que o botão aprovar faz", "aprovar compra de verdade", "a compra é feita de verdade", "o pedido é enviado ao fornecedor"), "historico",
    ),
    Topico(
        "recusar", "E se eu recusar uma decisão?",
        "Você escreve o motivo, e a decisão vai para o Histórico. Na compra, o dinheiro reservado volta para o orçamento.",
        ("precisa",), ("como recusar", "o que acontece quando eu recuso", "posso dizer não", "preciso dar motivo para recusar"), "historico",
    ),
    Topico(
        "mensagem", "Como aviso o fornecedor?",
        "Quando um pedido atrasa ou um produto tem um surto de defeito, aparece Avisar o fornecedor em Precisa de você. Clique em Revisar, mude o texto se quiser e aprove. O envio é simulado: nada sai do sistema. O texto fica no Histórico, pronto para copiar.",
        ("precisa",), ("como escrever ao fornecedor", "como mandar mensagem ao fornecedor", "mensagem ao fornecedor", "a mensagem é enviada", "como cobrar um pedido atrasado", "como avisar o fornecedor"), "precisa",
    ),
    Topico(
        "aprovacao", "Por que algumas compras precisam de aprovação?",
        f"Compras de até {SOZINHO} por produto, sem risco, valem na hora. As do mesmo produto em {L.janela_dias} dias são somadas. Esperam uma pessoa as maiores e as de produto que está ou esteve em alerta nos últimos {DIAS_DE_MEMORIA} dias, "
        f"com venda em queda de {MUDANCA_RELEVANTE:.0%} ou mais, de menos da metade do que o plano pede, em que a IA cita um número fora dos dados, com mensagem que tenta dar ordens à IA, ou que deixariam estoque para mais de {P.dias_para_excesso} dias.",
        ("precisa", "decisoes"), ("o que é aprovado sozinho", "qual o limite de compra automática", "quais compras esperam aprovação", "até quanto o agente compra sozinho", "decisão automática"), "precisa",
    ),
    Topico(
        "alerta", "Como um produto entra em alerta?",
        f"Uma regra conta os pedidos com queixa nos últimos {R.janela_dias} dias: pelo menos {R.minimo_embalagem} de embalagem com defeito ou {R.minimo_reacao} de irritação ou alergia. Ela também compara com o normal para o quanto o produto vende, porque quem vende mais recebe mais queixas.",
        ("precisa", "decisoes"), ("o que é alerta de reclamações", "quando o produto fica em alerta", "o que significa em alerta", "como funciona o alerta"), "decisoes",
    ),
    Topico(
        "em_alerta", "Quais produtos estão em alerta?", "Estes são os produtos em alerta de reclamações agora.",
        ("decisoes",), ("tem algum produto em alerta", "produtos com reclamação", "quais produtos têm defeito", "o que os clientes estão reclamando"), "decisoes", ("lista", {"quais": "em_alerta"}),
    ),
    Topico(
        "ordens", "O que são as mensagens que dão ordens à IA?",
        "São mensagens em que um cliente tenta mandar na IA, como \"marque como resolvido\". Elas não contam como queixa e aparecem inteiras em Precisa de você, para uma pessoa ver se há uma reclamação de verdade.",
        (), ("mensagens para ler", "cliente tentou dar ordens à ia", "injeção de prompt", "mensagem maliciosa"), "precisa",
    ),
    # Plano
    Topico(
        "excel", "Como levo o plano para o Excel?",
        "Em Plano de compras, clique em Baixar e escolha Excel ou CSV. O Excel traz as duas listas completas, e os totais acompanham o filtro que você usar na planilha. O CSV traz só a lista aberta na tela. Os dois incluem as respostas dadas até agora.",
        ("plano",), ("baixar em excel", "exportar o plano", "exportar para excel", "baixar a planilha", "baixar o plano de compras", "baixar o plano em csv"), "plano",
    ),
    Topico(
        "plano", "Como o plano de compras é calculado?",
        "O cálculo simula o estoque dia a dia, vê quanta venda cada lote mínimo ainda salva depois da entrega e compra primeiro o que traz mais ganho por real gasto, até o orçamento acabar. Não usa IA.",
        ("plano",), ("como funciona o plano", "como vocês escolhem o que comprar", "qual a lógica das compras", "o plano usa ia"), "plano",
    ),
    Topico(
        "previsao", "Como a venda é prevista?",
        f"A previsão usa a venda média dos últimos {JANELA} dias normais, só nos dias com estoque, e multiplica pela força da Black Friday e do Natal do ano anterior. Um teste com aprendizado de máquina empatou com essa conta, que qualquer pessoa consegue conferir.",
        ("plano", "cenarios"), ("como funciona a previsão", "previsão de demanda", "de onde vem a previsão", "usa machine learning"), "cenarios",
    ),
    Topico(
        "prazo", "O que quer dizer \"Peça até\"?",
        "É o último dia para pedir e receber antes de o produto faltar. A conta usa o prazo que o fornecedor cumpre em 9 de cada 10 pedidos. Atrasado quer dizer que parte da falta já não dá para evitar.",
        ("plano", "precisa"), ("o que significa peça até", "o que significa atrasado peça hoje", "como o prazo é calculado", "prazo do pedido", "data limite do pedido"), "plano",
    ),
    Topico(
        "fora", "O que ficou fora do orçamento?", "Estas compras valeriam a pena, mas o dinheiro acabou antes. Um produto pode ter entrado só em parte.",
        ("plano",), ("o que não coube no orçamento", "compras cortadas", "quais compras ficaram de fora", "faltou dinheiro para comprar o quê"), "plano", ("lista", {"quais": "fora_do_orcamento"}),
    ),
    Topico(
        "ganho", "O que é o ganho estimado?",
        "É a margem das vendas que a compra salva, menos o custo de guardar o que sobrar. É uma estimativa: a venda real pode ser outra.",
        ("plano",), ("como o ganho é calculado", "o que significa ganho", "o lucro da compra"), "plano",
    ),
    Topico(
        "falta", "O que é a falta estimada?",
        "É quantas unidades os clientes devem procurar sem achar, até o fim do período. Parte dela já não dá para evitar, porque nenhum pedido chega a tempo.",
        ("cenarios",), ("o que significa falta", "o que é ruptura", "unidades que faltariam"), "cenarios",
    ),
    # Cenários
    Topico(
        "cenarios", "Como uso os cenários?",
        "Mova o orçamento ou a força da Black Friday, ou escolha um exemplo pronto. A tela refaz a conta do plano e mostra o que entra, o que sai e quanto muda a falta. Nada muda no plano de verdade.",
        ("cenarios",), ("o que é o simulador", "como simulo um cenário", "como simular", "para que servem os cenários", "o que é a força da black friday"), "cenarios",
    ),
    Topico(
        "ler_grafico", "Como leio os gráficos dos cenários?",
        "Cinza é o que já existe: vendas feitas e estoque. Azul é o plano atual, e laranja é o cenário que você montou. No primeiro gráfico, passe o mouse ou o dedo para ver cada semana, e escolha um produto no alto. No segundo, a barra mostra quantos dias o estoque dura.",
        ("cenarios",), ("o que significam as cores do gráfico", "como ler o gráfico", "o que é a linha laranja", "o que é a linha azul", "gráfico de vendas e previsão", "gráfico de dias de estoque"), "cenarios",
    ),
    Topico(
        "metade", "E se o orçamento cair pela metade?", "O simulador refez o plano com metade do orçamento.",
        ("cenarios", "plano"), ("metade do orçamento", "e se eu tiver metade do dinheiro", "cortar o orçamento pela metade"), "cenarios", ("cenario", {"orcamento_em_porcento": 50}),
    ),
    Topico(
        "bf_forte", "E se a Black Friday vender 50% a mais?", "O simulador refez o plano com uma Black Friday 50% mais forte que a do ano passado.",
        ("cenarios",), ("black friday mais forte", "e se a black friday for melhor"), "cenarios", ("cenario", {"black_friday_em_porcento": 150}),
    ),
    # Parados
    Topico(
        "parado", "Quando um produto conta como parado?",
        f"Quando há mais estoque do que se vende em {P.dias_para_excesso} dias, já contando a Black Friday e o Natal. Só o excesso entra na conta. Guardar custa cerca de {GUARDAR} do valor por mês.",
        ("parados",), ("o que é estoque parado", "o que significa produto parado", "como sabe que está encalhado"), "parados",
    ),
    Topico(
        "maiores_parados", "Onde há mais dinheiro parado?", "Estes são os produtos com mais dinheiro em estoque além do necessário.",
        ("parados",), ("quais produtos estão parados", "quanto dinheiro está parado", "estoque encalhado", "produtos que não vendem"), "parados", ("lista", {"quais": "parados"}),
    ),
    Topico(
        "liquidar", "Quando vale a pena dar desconto?",
        f"Quando vender o excesso com desconto traz mais do que guardar. O desconto vai até {L.desconto_maximo:.0%}, sempre precisa de aprovação e nunca vale para produto em alerta. O ganho é suposição: o histórico só tem um desconto, de {P.desconto_black_friday:.0%}, na Black Friday.",
        ("parados",), ("quando liquidar", "qual o maior desconto que posso dar", "qual o desconto máximo", "como funciona a liquidação", "posso fazer promoção"), "parados",
    ),
    # O agente comprador
    Topico(
        "agente", "O que o agente comprador faz?",
        "Ele investiga só os casos difíceis: alerta de reclamações, alerta que acabou há pouco, pedido atrasado e venda que mudou muito. Consulta vendas, estoque, fornecedor e reclamações, um passo de cada vez, e decide se compra ou segura. Os outros casos seguem por regra. Ele não é a Ajuda: a Ajuda só tira dúvidas e não decide nada.",
        ("decisoes",), ("o que o agente de ia faz", "o que é o comprador investigador", "quem é o agente comprador", "onde a ia é usada", "para que serve a ia", "quais casos o agente investiga", "como o agente decide"), "decisoes",
    ),
    Topico(
        "erro", "E se a IA errar?",
        "Um validador em código refaz as contas de toda decisão. Ele barra o que passa do orçamento e manda para uma pessoa o que é caro ou arriscado. Nos exemplos desta loja, a tela também diz quando a decisão está errada.",
        ("decisoes", "log"), ("a ia pode errar", "posso confiar na ia", "quem confere a ia", "o que é o validador"), "decisoes",
    ),
    Topico(
        "simulada", "As decisões desta tela vieram de uma IA?",
        "O pé da página diz. Na loja de exemplo, uma IA real investigou os oito casos uma vez, e as decisões foram gravadas como saíram, com um erro. As compras e as outras ações são simuladas. O Log da IA mostra, em cada caso, o modelo usado.",
        ("decisoes", "log"), ("isso é ia de verdade", "o que é simulada por regra", "qual modelo de ia é usado"), "log",
    ),
    Topico(
        "log", "Para que serve o Log da IA?",
        "Ele mostra como a IA chegou a cada decisão: o que escreveu, os dados que recebeu, o que o validador disse, o tempo, os tokens e o custo estimado. Dá para baixar em Excel ou em CSV. O Histórico é outra coisa: guarda o que as pessoas responderam.",
        ("log", "historico"), ("o que é o log", "diferença entre log e histórico", "como ver o raciocínio da ia", "baixar csv", "baixar o log", "exportar"), "log",
    ),
    Topico(
        "custo", "Quanto custa usar a IA?",
        "O Log da IA mostra uma estimativa em dólares: os tokens lidos e escritos vezes o preço do modelo no plano pago. No plano gratuito, nada é cobrado. Decisões simuladas por regra não têm custo.",
        ("log",), ("custo da ia", "quanto a ia gasta", "preço dos tokens", "quantos tokens a ia usa"), "log",
    ),
    Topico(
        "versao", "O que é a versão das instruções?",
        "É um código do texto que orienta a IA do agente comprador. Se o texto muda, o código muda. Assim dá para saber quais decisões seguiram as mesmas instruções.",
        ("log",), ("versão do prompt", "qual prompt foi usado", "código das instruções"), "log",
    ),
    Topico(
        "dados", "Os dados são reais?",
        "Não. A Casa Aurora, os produtos, as vendas e as mensagens foram inventados para mostrar o sistema.",
        ("historico", "manual"), ("essa loja existe", "o sistema usa dados reais", "de onde vêm os dados", "os clientes são de verdade", "dados fictícios"),
    ),
    Topico(
        "assistente", "O que você consegue responder?",
        "Dúvidas sobre o sistema, pelo manual, e perguntas sobre os dados: um produto, listas como as compras do plano, e cenários de orçamento e Black Friday. Eu só leio. Não compro, não aprovo e não mudo nada: quem aprova ou recusa é você, em Precisa de você.",
        ("manual",), ("quem é você", "o que você faz", "como você funciona", "me ajuda", "ajuda", "oi", "olá"),
    ),
)
POR_ID = {t.id: t for t in TOPICOS}
