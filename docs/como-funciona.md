# Como funciona por dentro

O resumo está no [README](../README.md), e o desenho das partes, no [diagrama](arquitetura.svg). As medições estão em [resultados.md](resultados.md).

## As duas bases de dados

| Base | Para que serve |
|---|---|
| **Estoque** (principal) | Vendas, estoque diário, compras e produtos. Sustenta a previsão e o plano |
| **Atendimento** (apoio) | Conversas de clientes. Mostra defeitos que os números de estoque não mostram |

As duas se ligam pelo código do produto: a conversa aponta para um pedido, e o pedido aponta para o produto. Todos os produtos de beleza que aparecem no atendimento existem na base de estoque. Os outros não estão nela e ficam fora.

## O que é regra, o que é IA e o que é agente

O princípio é usar IA só onde uma regra não resolve bem.

| Parte | Tipo | Por quê |
|---|---|---|
| Limpeza, previsão, plano e orçamento | Regra | É cálculo. Código é mais barato, repetível e fácil de conferir |
| Leitura de reclamações | Uso simples de IA | O texto é livre e varia muito. A IA só classifica, não decide |
| Alerta de surto | Regra | É contagem |
| Investigação e decisão dos casos fora do comum | **Agente comprador** | O próximo passo depende do que ele encontra |
| Mensagem ao fornecedor | Uso simples de IA | A regra traz os dados e a IA só redige. Uma pessoa edita e aprova |
| Validação dos limites | Regra | Orçamento não pode depender de interpretação |

**Por que essa parte é um agente:** o agente comprador tem modelo, ferramentas de consulta e simulação, memória das decisões e escolhe o próximo passo conforme o que encontra.

**Por que só um decide:** cada agente a mais traz custo, espera e mais um ponto de falha. Um só dá conta das investigações de hoje. A Ajuda é o agente de apoio, um assistente que só consulta: escolhe até três consultas para responder, mas não decide nem muda nada.

## Plano de compras

O plano responde onde cada real do orçamento evita mais perda:

1. Simula o estoque dia a dia, sem comprar nada, nos três cenários de pico.
2. Mede quanta venda cada lote mínimo ainda salva. Só conta o que falta **depois** da entrega, usando o prazo que cada fornecedor cumpre em 9 de cada 10 pedidos.
3. Compra os lotes na ordem do ganho por real gasto, já descontando o custo de guardar o que sobrar.

O plano também aponta o estoque parado e cinco sinais de atenção: falta de orçamento, fornecedor irregular, produto sem histórico de pico, lote mínimo grande demais e produto com reclamações.

**Cenários.** A tela refaz essa mesma conta com outro orçamento ou outra força da Black Friday, sem IA e sem mudar o plano. Os dois planos são avaliados na mesma Black Friday: a comparação é entre comprar de novo para o cenário e manter as compras atuais nele.

## Assistente de perguntas

Fica no botão Ajuda, em todas as seções. O manual completo é uma página do site, com um capítulo por seção, aberta pela Ajuda ou pelo pé da barra lateral. Ela e a Ajuda usam os mesmos textos.

Responde em três degraus:

1. **Manual, sem IA.** Perguntas prontas, ou escritas de um jeito parecido. A comparação é por palavras. Algumas trazem dados na hora, como "Quais produtos acabam primeiro?".
2. **IA com consultas.** Quando o manual não basta, a IA faz até três consultas: resumo do dia, um produto, uma lista ou um cenário. A tela mostra os dados usados.
3. **Não sei.** Sem base no manual nem nos dados, ele diz isso.

O código garante o que importa. A IA não recebe nenhuma ferramenta que compre, aprove ou grave. A resposta precisa citar uma consulta ou um trecho do manual, e todo número dela precisa estar lá. Se ela insistir em um número solto, a tela mostra só os dados. O modelo, a chave e o limite de 20 respostas por dia são separados dos do agente comprador.

A IA do assistente só liga com a loja inventada. Com outros dados, ele fica nos degraus sem IA, para nada sair da empresa.

**As mesmas consultas no Claude Desktop.** O `servidor_mcp.py` as oferece pelo padrão MCP, sem repetir nenhuma conta. Ele roda só no computador da pessoa, com a loja inventada, e não oferece nada que compre ou aprove. A Ajuda e o agente comprador não passam por ele: chamar o código direto é mais simples. Veja [como ligar](mcp.md).

## Mensagem ao fornecedor

É um uso simples de IA, com uma única chamada. Não é um agente: não consulta, não decide e não envia.

1. **Uma regra acha o motivo:** pedido que passou do prazo que o fornecedor costuma cumprir, ou produto em alerta de reclamações. Se o agente comprador investigou o caso e não propôs o aviso, a regra propõe.
2. **O sistema monta o texto padrão** com o produto, as datas e as quantidades.
3. **A pessoa pode pedir um texto à IA.** Ela recebe só esses dados, nunca o que os clientes escreveram. O código recusa número, data, valor ou link que não esteja neles.
4. **A pessoa edita, aprova ou recusa.** O texto aprovado fica no Histórico e no log. O envio é simulado.

Se a IA falhar, a cota acabar ou o texto não passar na conferência, vale o texto padrão. O modelo e a chave são os do assistente, com um limite separado de 20 mensagens por dia, e a IA só liga com a loja inventada. O texto que o agente comprador escreveu durante a investigação continua em "Decisões do agente comprador" e no log.

## Leitor de reclamações e alerta

1. Junta o que o cliente escreveu em cada conversa e troca CPF, telefone, cartão, e-mail, CEP e número do pedido por marcas como `[CPF]`. Nome e endereço também saem, quando há uma pista clara, como "me chamo" ou "Rua ..., 120". Só então o texto vai para a IA. Ainda passam: nome solto na frase, sobrenome em minúsculas, endereço sem o tipo da rua, cidade e RG. Esconder toda palavra com maiúscula levaria junto o produto e o defeito.
2. A IA responde três perguntas: a embalagem falhou? Alguém teve reação ao produto? O texto tenta dar ordens à IA? Se ela não responder direito, a conversa fica como **não lida**, e nunca como "sem queixa".
3. Cada leitura fica guardada, sem o texto do cliente, para não pagar duas vezes.
4. A mensagem que tenta dar ordens à IA não conta como queixa, porque a marca pode ser o que o cliente mandou escrever. Ela aparece inteira em "Precisa de você", por 90 dias, para uma pessoa ver se há uma reclamação de verdade. Nos primeiros 14 dias, toda compra daquele produto espera aprovação.
5. Uma regra decide se há surto. Ela conta pedidos diferentes em 14 dias e compara com o que seria normal para o volume que o produto vende.

## Agente comprador e validador

**Quem decide o quê.** O que tem resposta pronta segue por regra, sem gastar IA:

| Caso simples | Regra |
|---|---|
| Compra sem conflito, histórico curto ou fornecedor irregular | Seguir o plano, que já usa o prazo seguro. O validador limita o valor |
| O lote mínimo dura mais de 180 dias | Adiar a compra |
| Falta orçamento | O plano resolve, comparando todos os produtos |

O agente recebe só o que exige juntar pistas de lugares diferentes:

| Caso para investigar | Pergunta |
|---|---|
| Produto em alerta de reclamações | Foi um lote ruim ou o defeito continua? |
| Alerta que acabou nos últimos 90 dias | Já dá para voltar a comprar? |
| Pedido além do prazo seguro | O plano conta com ele. E se não chegar? |
| Venda que mudou 30% ou mais em 4 semanas | A previsão ainda vale? |

Nas cinco datas que conferimos, entre junho e setembro de 2026, isso deu de 5 a 11 casos por dia. Antes eram mais de 80 em 30/09, e a maioria tinha resposta óbvia. Os 90 dias, os 30% e as 4 semanas são escolhas nossas, em `agente/triagem.py`.

**Como o agente investiga.** A cada passo ele escolhe uma consulta ou decide, em até 8 respostas:

| Ferramenta | O que mostra |
|---|---|
| `estoque` | Estoque, o que está a caminho e quando falta |
| `vendas` | Vendas por mês e por semana, dias sem estoque e picos passados |
| `fornecedor` | Prazos, últimas entregas do produto e pedidos abertos, com o atraso |
| `reclamacoes` | Taxa de queixas comparada à dos outros produtos, queixas por semana, e se há alerta |
| `simulacao` | Efeito de comprar N lotes, comparado a não comprar |
| `liquidacao` | Cenários de desconto. Só aparece quando o produto pode ser liquidado |

**O que o código garante, mesmo se a IA errar:**

- As ferramentas só leem e já vêm presas ao produto do caso. O agente não consegue agir sobre outro.
- O texto dos clientes não chega ao agente, só a contagem. A tela mostra as mensagens para a pessoa, com as mesmas marcas do leitor no lugar de CPF, telefone e outros dados. Nome e endereço também são escondidos, mas só quando há uma pista clara. Uma mensagem que tente dar ordens não alcança quem decide compras.
- Toda decisão cita as consultas que a sustentam. O motivo do caso diz o que ele é obrigado a ver: reclamações em caso de alerta, vendas e estoque se a venda mudou, fornecedor se há pedido atrasado.
- Um número da justificativa que não está nos dados consultados gera um aviso na tela, e a compra espera uma pessoa. Ela não é barrada, porque a IA pode ter feito uma conta certa.
- O validador refaz as contas. Se recusar, o agente recebe o motivo e corrige.
- Compras do mesmo produto em 7 dias são somadas, para que uma compra grande não passe dividida.
- Comprar mais do que o cálculo recomenda, ou deixar estoque para mais de 180 dias de venda, pede aprovação. Produto em alerta não pode ser liquidado, nem unidade além do excesso.
- Comprar menos da metade do que o plano pede também espera uma pessoa, porque o produto pode faltar.
- Compra de produto que saiu de alerta há até 90 dias, ou com venda 30% menor em 4 semanas, espera uma pessoa, mesmo abaixo de R$ 10 mil. A IA errou nesses dois casos, e a trava fica até ela acertar.
- Sem a leitura das reclamações, nenhuma compra sai sozinha e nada é liquidado.
- Sem IA disponível, o caso fica na fila e nada é comprado.

A soma em 7 dias, o prazo máximo de 30 dias para segurar e o limite de 10 casos por execução são escolhas nossas, fáceis de mudar.

**Memória.** Cada decisão vai para `decisoes.jsonl` com motivo, evidências, passos e quem respondeu. O agente vê as decisões anteriores do produto e, se uma foi recusada, o motivo da recusa. Rodar duas vezes no mesmo dia não repete compras.

### Log da IA

Cada investigação guarda a versão das instruções e, em cada chamada, o modelo, a hora, a duração e os tokens lidos e escritos, além das propostas recusadas e das falhas. Nada disso entra no que a IA recebe. A investigação que para no meio também fica no log, mas não conta como decisão, e o caso volta para a fila.

- A **loja da demonstração** mostra decisões da IA real, já gravadas. Uma **simulação por regra**, usada quando não há gravação, aparece marcada como simulada, sem hora nem tokens.
- A **versão das instruções** tem um número e um código calculado do texto (`agente/prompt.py`). Qualquer alteração muda o código.
- O **custo é uma estimativa** em dólares: os tokens vezes o preço do plano pago, que fica em `modelos/precos.py` com a data e a fonte. No plano gratuito, nada é cobrado. A conta não inclui o desconto para texto repetido nem tentativas que caíram na rede. Modelo sem preço na tabela fica sem custo.
- O **resumo** no alto da tela traz as médias por investigação e só conta o que a IA fez.
- As respostas da Ajuda e a mensagem ao fornecedor ainda não registram modelo, tokens nem custo.
- O log não guarda chaves nem mensagens de clientes.
- No link público, a investigação ao vivo que falha não entra no log, porque a decisão anterior continua valendo. Quem cuida do site recebe um aviso no Slack, com o lugar e o motivo da falha.
- O texto da IA em cada passo ajuda a conferir a decisão, mas não prova tudo o que pesou nela.

## O que o agente comprador pode fazer

| Nível | Ações |
|---|---|
| **Faz sozinho** | Investigar, segurar compra sob suspeita, comprar até R$ 10 mil dentro do orçamento |
| **Pede aprovação** | Comprar acima de R$ 10 mil, para mais de 180 dias de venda, depois de um alerta recente, com a venda em queda, de menos da metade do plano, explicada com um número que não está nos dados ou com mensagem de cliente que tenta dar ordens à IA, liquidar, pausar venda, enviar mensagem ao fornecedor |
| **Nunca faz** | Passar do orçamento, ignorar o lote mínimo, dar mais de 40% de desconto, comprar produto em alerta sem uma pessoa |

Olhando só o valor, 100 das 169 compras do plano ficam abaixo desse limite e somam 19% do dinheiro. As travas de risco ainda mandam parte delas para aprovação. As pessoas cuidam das que concentram o dinheiro. O limite pode subir conforme ele acerta.

## Organização do código

```
motor/          previsão, plano de compras, estoque parado
leitor/         máscara de dados pessoais, classificação das reclamações e alerta de surto
ferramentas/    consultas do agente comprador
agente/         investigação, decisão, memória e rotina do dia
modelos/        conexão com cada provedor de IA
validador/      limites e níveis de autonomia
avaliacao/      medições, situações de resposta conhecida e notas
assistente/     manual, consultas e respostas da Ajuda, e a mensagem ao fornecedor
loja/           a loja inventada da demonstração e o gerador dela
web/            tela do usuário
testes/         testes automáticos
servidor_mcp.py as consultas da Ajuda para o Claude Desktop
```

O agente comprador conversa com qualquer modelo pela mesma interface: trocar de modelo ou de provedor é mudar variáveis de ambiente. Se a IA cair, há nova tentativa, modelo reserva e, no fim, o plano por regras continua disponível.

## Link público

**Com `--publico`**, o mesmo aplicativo vira o do link aberto, sem login:

- Cada visitante mexe só na própria cópia, que fica no navegador dele e some quando a aba é fechada. O servidor não guarda nada. A cópia leva um selo que só o servidor sabe fazer: se alguém mudar o conteúdo, ela é recusada.
- Um botão pede ao agente para investigar um caso na hora, com a IA real, e mostra cada passo. São 10 pedidos por dia, um de cada vez. A tela oferece 2 por visitante, mas isso é só uma cortesia: o limite que o servidor garante é o do dia.
- A chave da IA fica só nas variáveis do servidor. Se ela faltar ou a cota acabar, as decisões prontas continuam na tela.
- Só a loja inventada pode ser publicada: o comando recusa outra pasta de dados.

A publicação é no Vercel, a partir de `app.py` e `vercel.json`. Lá, cada pedido pode cair em um servidor diferente, então a conta do dia fica em um Redis (Upstash). Sem ele, a IA ao vivo fica desligada e o resto funciona. Se a IA ou o Redis falhar, `web/aviso.py` avisa no Slack, uma vez por falha a cada 6 horas. O passo a passo está em [publicar-no-vercel.md](publicar-no-vercel.md).
