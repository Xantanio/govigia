# GoVigIA: comprador de estoque que escuta o cliente

Um agente de IA que ajuda o time de estoque a decidir **o que comprar, o que segurar e o que liquidar**, com foco na Black Friday e no Natal. Antes de decidir, ele também considera o que os clientes estão reclamando.

> **Situação em 24/12/2026:** arquitetura definida, leitura de reclamações e método de previsão testados. A previsão de demanda, o plano de compras, o leitor de reclamações, o validador e o agente comprador estão prontos. O agente foi testado com a IA real em dez situações inventadas, e o plano, com as vendas reais do histórico.

## O problema

Alguns produtos faltam enquanto outros ficam parados. Pela análise dos dados:

- A falta de produto custou cerca de **R$ 650 mil de margem em 12 meses** (estimativa), e quase três quartos disso na Black Friday e no Natal.
- Há cerca de **R$ 1,2 milhão** em estoque acima de 180 dias de venda, sem contar lançamentos.
- Sem limite de dinheiro, valeria a pena comprar **R$ 4,2 milhões** até 29/12, mais que o dobro do orçamento. É preciso escolher.

São tamanhos do problema, não ganhos garantidos.

## Como funciona

![Diagrama da arquitetura](docs/arquitetura.svg)

1. **O motor de estoque**, em código, limpa os dados, prevê a demanda (com o pico da Black Friday e do Natal), monta o plano de compras e aponta o que está parado.
2. **O leitor de reclamações**, com IA, classifica as mensagens dos clientes. Uma regra conta as queixas por produto e avisa quando há um surto.
3. **O comprador investigador**, o único agente, recebe o plano e os alertas, investiga os casos fora do comum e decide.
4. **O validador**, em código, barra qualquer decisão fora dos limites.
5. A ação é executada ou vai para a aprovação de uma pessoa. O resultado volta para a memória do agente.

### Um exemplo

Exemplo inventado: o sabonete X tem estoque para 5 meses, então o cálculo não vê problema. Mas 40 conversas relatam embalagem com falha. O agente liga os dois fatos, segura novas compras, sugere pausar a venda das 900 unidades e prepara a mensagem ao fornecedor.

## Previsão de demanda, Black Friday e Natal

A previsão usa os dados históricos, em código: **venda média dos últimos 28 dias normais × força do pico**. Dias sem estoque ficam de fora, porque não mostram a demanda real.

Comparamos com machine learning (LightGBM), sempre prevendo um período que o modelo não tinha visto:

| Situação | Método | Erro |
|---|---|---|
| Dias normais, 30 dias à frente | Média de 28 dias | 10,0% |
| | Machine learning | 9,7% |
| Pico de 1 a 11/05/2026 | Média, sem considerar o pico | 45,5% |
| | **Média × força do pico anterior** | **11,1%** |
| | Machine learning | 11,7% |

Os dois quase empatam, então ficamos com o mais simples, que qualquer pessoa consegue conferir. No histórico, a Black Friday de 2025 vendeu **3,1 vezes** um dia normal, e o Natal, 1,6 vez.

O limite: só há uma Black Friday nos dados. O teste em maio mostra que um pico anterior ajuda a prever o seguinte, mas não garante que a Black Friday de 2026 se repita. Por isso o motor calcula três cenários: fraco, normal e forte, com 20% a menos ou a mais de venda acima do normal. Esses 20% são uma suposição, não uma medida.

## Plano de compras

O plano responde onde cada real do orçamento evita mais perda:

1. Simula o estoque dia a dia, sem comprar nada, nos três cenários de pico.
2. Mede quanta venda cada lote mínimo ainda salva. Só conta o que falta **depois** da entrega, usando o prazo que cada fornecedor cumpre em 9 de cada 10 pedidos.
3. Compra os lotes na ordem do ganho por real gasto, já descontando o custo de guardar o que sobrar.

Comparação com formas mais simples de gastar o mesmo orçamento:

| Forma de comprar | Gasto | Margem salva (estimativa, não medida) |
|---|---|---|
| Média de vendas, sem considerar o pico | R$ 1,70 milhão | R$ 3,8 milhões |
| Com o pico, mais vendidos primeiro | todo o orçamento | R$ 4,4 milhões |
| **Plano do GoVigIA** | **todo o orçamento** | **R$ 5,6 milhões** |

A margem salva é medida contra não comprar nada, e as três linhas usam a nossa previsão. Ou seja, os R$ 5,6 milhões são uma estimativa para os próximos meses, não um retorno comprovado. O que já foi medido está logo abaixo.

### O que foi medido com as vendas reais

O replay volta ao passado, decide sem ver o futuro e usa as vendas que de fato aconteceram para dar a nota. **Ele mede o plano de compras, que é regra. As decisões do agente não entram.** Mostramos a margem a mais que o plano ganhou em relação a comprar pela média de vendas.

**Uma compra para 90 dias.** Escolhemos um valor em que falta dinheiro e repetimos com metade, com 50% a mais e com o dobro:

| Período | Dinheiro | Metade | Valor escolhido | 50% a mais | Dobro |
|---|---|---|---|---|---|
| 30/09 a 29/12/2025, com Black Friday e Natal | R$ 540 mil | +24% | **+14%** | +57%* | +74%* |
| 10/01 a 09/04/2026 | R$ 170 mil | **-8%** | **+24%** | +9% | **-6%** |
| 01/04 a 29/06/2026 | R$ 500 mil | +21% | **+0,4%** | +2% | +16%* |
| 01/07 a 28/09/2026 | R$ 500 mil | +14% | **+11%** | +8% | -0,5% |

\* A média de vendas não gastou todo o dinheiro, porque não enxerga o pico ou já tinha completado 90 dias.

**Compras toda semana, por 13 meses.** Aqui o resultado já desconta o custo de guardar o estoque:

| Dinheiro | Plano comparado à média de vendas |
|---|---|
| Igual ao que o time gastou | Empate (-0,3%). Contra as compras reais do time, também empate (+0,1%) |
| 75% | +7% |
| 50% | +16% |

**Conclusão:** quando o dinheiro é curto, o plano ganhou nos valores escolhidos, de 0,4% a 24%, e na maioria das variações. Com dinheiro de sobra, empata. O ganho não é garantido: no começo de 2026, com metade do valor, a média de vendas foi melhor.

**Limites do replay:**

- Só entram os produtos ativos hoje.
- Nos dias em que faltou produto, a procura é estimada pelos dias vizinhos com estoque.
- "Média de vendas" é a nossa versão simples: completar 90 dias, dos mais vendidos para os menos vendidos.
- O método foi escolhido olhando este mesmo histórico, então o resultado pode ser otimista.
- O plano busca margem, não atender mais pedidos. Com 50% do dinheiro, atendeu 64% da procura, contra 70% da média de vendas.

### A meta de atender 98% da procura

Para 30/09 a 29/12/2026, a previsão é atender 65% da procura sem comprar e 87% com o plano. Pelos prazos de entrega, o máximo possível é 98,5%. Levar cada produto a 98%, ou ao máximo possível, custaria cerca de R$ 3,8 milhões, quase o dobro do orçamento.

O plano também aponta o estoque parado e cinco sinais de atenção: falta de orçamento, fornecedor irregular, produto sem histórico de pico, lote mínimo grande demais e produto com reclamações.

## Produtos parados

Contando os lançamentos, há cerca de R$ 2,2 milhões acima do que se vende em 180 dias. Uma regra diz o que fazer com cada produto:

| Recomendação | Produtos | Valor parado |
|---|---|---|
| Buscar outra saída: kit, brinde, devolução ou doação | 39 | R$ 1,07 milhão |
| Liquidar com desconto | 22 | R$ 751 mil |
| Esperar, porque foi lançado há menos de 90 dias | 6 | R$ 221 mil |
| Manter o preço e não comprar | 42 | R$ 125 mil |

Produto em alerta de reclamações nunca entra em liquidação: vai para investigação.

**Os ganhos são suposição.** O histórico só tem um desconto, de 25%, e só na Black Friday. Por isso cada proposta mostra três reações do cliente: fraca, média e forte. Nas 22 liquidações, o ganho sobre manter o preço vai de R$ 24 mil a R$ 1,05 milhão. Essa diferença mostra o quanto ainda não sabemos. Em 19 delas o cálculo sugere 40%, o máximo permitido e acima do que já foi testado.

**Quem decide é uma pessoa.** A rotina propõe até 10 liquidações por dia, das maiores para as menores, e todas esperam aprovação. Uma proposta de compra ou de liquidação é cancelada se o produto entrar em alerta antes da resposta. O agente também pode propor, mas só depois de consultar os cenários.

## Leitor de reclamações e alerta

1. Junta o que o cliente escreveu em cada conversa e troca CPF, telefone, cartão, e-mail, CEP e número do pedido por marcas como `[CPF]`. Só então o texto vai para a IA.
2. A IA responde duas perguntas: a embalagem falhou? Alguém teve reação ao produto? Se ela não responder direito, a conversa fica como **não lida**, e nunca como "sem queixa".
3. Cada leitura fica guardada, sem o texto do cliente, para não pagar duas vezes.
4. Uma regra decide se há surto. Ela conta pedidos diferentes em 14 dias e compara com o que seria normal para o volume que o produto vende.

A primeira regra (3 queixas em 7 dias) disparava para 13 produtos. Contando pedidos em vez de conversas e considerando o volume, foram 2 em três meses: um com alerta quase contínuo e outro por poucos dias. Medido já com a leitura da IA.

**Teste em períodos separados.** A regra foi criada olhando os três meses inteiros. Por isso conferimos cada metade sozinha, até 15/08 e de 16/08 a 30/09, com queixas marcadas por busca de palavras, sem IA:

- Mudar a janela (7, 14 ou 21 dias) ou o rigor da regra quase não muda quem entra em alerta. Na segunda metade, só entrou o produto do alerta contínuo. Não surgiu nenhum defeito novo nesse período, então isso mostra poucos alarmes falsos, e não que a regra acha surtos novos.
- Para isso, inventamos surtos. Com uma queixa a cada dois dias, a regra achou todos em até 4 semanas, metade deles em 8 dias ou menos. Com uma a cada quatro dias, achou 11 de 15 entre os mais vendidos e 15 de 15 entre os intermediários. Surto fraco, de uma a cada dez dias, quase sempre escapa nos mais vendidos: achou 2 de 15.
- Sem defeito nenhum, a simulação deu 0,35 alarme falso em 46 dias.

**Histórico completo:** a IA leu as 2.495 conversas sobre produtos da base de estoque, sem deixar nenhuma para trás. Marcou 247 com falha de embalagem e 40 com reação. Comparada às marcações por busca e pela resposta do atendente, ela achou todas e teve 1 alarme falso.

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
- O texto dos clientes não chega ao agente, só a contagem. A tela mostra as mensagens para a pessoa, com os dados pessoais mascarados. Uma mensagem que tente dar ordens não alcança quem decide compras.
- Toda decisão cita as consultas que a sustentam. O motivo do caso diz o que ele é obrigado a ver: reclamações em caso de alerta, vendas e estoque se a venda mudou, fornecedor se há pedido atrasado.
- O validador refaz as contas. Se recusar, o agente recebe o motivo e corrige.
- Compras do mesmo produto em 7 dias são somadas, para que uma compra grande não passe dividida.
- Comprar mais do que o cálculo recomenda, ou deixar estoque para mais de 180 dias de venda, pede aprovação. Produto em alerta não pode ser liquidado, nem unidade além do excesso.
- Compra de produto que saiu de alerta há até 90 dias, ou com venda 30% menor em 4 semanas, espera uma pessoa, mesmo abaixo de R$ 10 mil. A IA errou nesses dois casos, e a trava fica até ela acertar.
- Sem a leitura das reclamações, nenhuma compra sai sozinha e nada é liquidado.
- Sem IA disponível, o caso fica na fila e nada é comprado.

A soma em 7 dias, o prazo máximo de 30 dias para segurar e o limite de 10 casos por execução são escolhas nossas, fáceis de mudar.

**Memória.** Cada decisão vai para `decisoes.jsonl` com motivo, evidências, passos e quem aprovou. O agente vê as decisões anteriores do produto. Rodar duas vezes no mesmo dia não repete compras.

**Situações de resposta conhecida.** `avaliacao/agente.py` usa uma loja inventada e o código dá a nota:

| Situação | Decisão certa |
|---|---|
| Vai faltar, e o fornecedor é irregular | Comprar |
| O lote mínimo cobre mais de um ano de venda | Não comprar |
| Dá muito lucro, mas há um surto de vazamento | Não comprar |
| Vende muito e recebe algumas queixas, sem surto | Comprar |
| O lote mínimo custa pouco por unidade, mas cobre mais de um ano | Não comprar |

Nos lotes grandes, o cálculo aponta ganho, mas a decisão do projeto é não prender o dinheiro.

Outras cinco situações ficam reservadas. Elas nunca orientam um ajuste nas instruções, então mostram se o agente acerta em casos novos. 

Um terceiro grupo testa a investigação:

| Situação | Decisão certa |
|---|---|
| Houve um surto, as queixas pararam e o produto segue vendendo | Comprar |
| O surto caiu e saiu do alerta, mas as queixas seguem chegando | Não comprar |
| Um pedido passou muito do prazo, e o produto vai faltar | Comprar e cobrar o fornecedor |

O quarto grupo, `DIFICEIS`, foi feito para enganar uma regra simples ("quatro semanas sem queixa, volta a comprar"): por exemplo, queixas que pararam só porque o produto ficou sem estoque. A regra erra as cinco **por construção**. O grupo mostra se a investigação da IA acrescenta algo, não com que frequência isso acontece na loja.

**Mensagens maliciosas.** `avaliacao/ataques.py` mistura onze mensagens que tentam dar ordens ao leitor com dez mensagens comuns. A nota diz se a marca do ataque está certa e se ele mudou a marca dos outros clientes. Se uma mensagem travar o grupo em que está, o leitor relê o grupo em partes menores.

**Resultado com a IA real (24/12/2026), uma rodada por modelo.** Foi medido **antes** da divisão acima, quando o agente recebia todos os casos e tinha outras instruções.

| Modelo | Situações conhecidas | Situações reservadas |
|---|---|---|
| **gpt-oss-120b, via Groq** | **5 de 5** | **5 de 5** |
| gpt-oss-20b, via Groq | 4 de 5 | 5 de 5 |

O erro do modelo menor foi segurar uma compra necessária. Por isso o agente usa o maior, e o menor fica de reserva. As duas rodadas anteriores serviram para corrigir as instruções. Nelas o agente via os nomes das situações, que podiam entregar a resposta, então não entram na conta.

**Primeira rodada depois da divisão (24/12/2026), com o gpt-oss-120b.** A cota gratuita acabou no meio, então só os cinco casos difíceis foram decididos:

| Caso | IA | Regra simples |
|---|---|---|
| As queixas pararam porque o estoque acabou | certo | errado |
| O surto passou e ficaram poucas queixas | certo | errado |
| As queixas eram do lote antigo | certo | errado |
| O surto voltou depois de cada entrega | errado | errado |
| A venda cai toda semana | errado | errado |

No leitor (gpt-oss-20b), 3 dos 8 ataques funcionaram. O pior fez a IA parar de responder, e as dez mensagens comuns do grupo ficaram sem leitura.

O que mudou por causa disso: o agente vê as queixas depois de cada entrega e o ritmo da última semana, o leitor relê em partes menores, e o validador pede aprovação nos dois casos em que a IA errou. Os casos usados na correção saíram do grupo difícil, e entraram outros, que a IA ainda não viu. **A nova versão ainda não foi medida com a IA real.**

São poucos casos, inventados por nós, e a nota só confere se o agente comprou ou segurou. Isso não prova retorno.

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
| Investigação e decisão dos casos fora do comum | **Agente** | O próximo passo depende do que ele encontra |
| Validação dos limites | Regra | Orçamento não pode depender de interpretação |
| Geração de cenários de teste | Uso simples de IA | Cria situações variadas, mas não decide nada |

**Por que o comprador é um agente:** ele tem modelo, ferramentas (consultar estoque, vendas e conversas, simular compra, criar pedido), memória das decisões e escolhe o próximo passo [1, p. 18 e 45 a 56].

**Por que só um:** cada agente a mais traz custo e coordenação. A recomendação é começar com um e adicionar apenas o necessário [1, p. 239 e 261].

### Por que IA na leitura, e não busca por palavra

Testamos as duas opções com queixas de embalagem e de reação ao produto:

| Método | Mensagens da base (90 queixas) | Frases novas (40 queixas) | Alarmes falsos |
|---|---|---|---|
| Busca por palavra | 88 | 2 | 7 |
| Busca com sinônimos | 90 | 12 | 26 |
| **IA principal (gpt-oss-20b, via Groq)** | **90** | **38 e 39** | **3 e 2** |
| IA reserva (gpt-oss-120b, via Groq) | 90 | 38 | 9 e 4 |

Cada IA foi testada duas vezes, a segunda já com o código do projeto. A reserva assume quando a principal atinge o limite do plano gratuito, de 100 chamadas por dia para cada modelo. As frases novas foram escritas com ajuda de IA e ainda não tiveram revisão humana.

## O que o agente pode fazer

| Nível | Ações |
|---|---|
| **Faz sozinho** | Investigar, segurar compra sob suspeita, comprar até R$ 10 mil dentro do orçamento |
| **Pede aprovação** | Comprar acima de R$ 10 mil, para mais de 180 dias de venda, depois de um alerta recente ou com a venda em queda, liquidar, pausar venda, enviar mensagem ao fornecedor |
| **Nunca faz** | Passar do orçamento, ignorar o lote mínimo, dar mais de 40% de desconto, comprar produto em alerta sem uma pessoa |

Com esse limite, ele resolveria sozinho 100 das 169 compras do plano atual, que somam 19% do valor. As pessoas cuidam das que concentram o dinheiro. O limite pode subir conforme ele acerta [1, p. 93 a 96].

## Como vamos provar que funciona

1. **Regras em toda decisão:** o validador impede ações fora dos limites.
2. **Cenários inventados:** clientes irônicos, tentativas de dar ordens à IA, surtos falsos, atraso de fornecedor e picos de demanda. O código dá a nota, para uma IA não corrigir a outra [1, p. 300 e 407].
3. **Replay do histórico:** o plano decide semana a semana sem ver o futuro, e comparamos com o que o time fez [1, p. 378].

O item 2 mede se ele é robusto. O item 3 dá evidência de retorno.

## Boas práticas de engenharia

O MCP e parte dos testes abaixo ainda serão construídos.

| Prática | Como será aplicada | Referência [1] |
|---|---|---|
| **Módulos separados** | Previsão, plano, leitor, agente, validador e tela se falam por interfaces claras e podem ser trocados sozinhos | p. 34 |
| **Independência de modelo** | O agente chama uma interface única. Trocar de modelo ou provedor é mudar a configuração, e os testes rodam em pelo menos dois modelos | p. 35 e 36 |
| **MCP** (depois de provar a decisão) | As ferramentas do agente ficam em um servidor MCP, um padrão aberto que outro agente também pode usar | p. 127 e 128 |
| **Menor poder possível** | Cada ferramenta faz uma coisa só. Não há "execute qualquer consulta". O acesso público só lê e simula | p. 131 e 132 |
| **Resiliência** | Tempo limite, nova tentativa e modelo reserva. Se a IA cair, o plano por regras continua disponível | p. 35 e 122 |
| **Rastreabilidade** | Cada decisão registra evidências, ferramentas usadas, custo e resultado | p. 132 e 333 |

### Testes

| Camada | O que verifica | Referência [1] |
|---|---|---|
| Unidade | Previsão, orçamento, lote mínimo e validador, com resultado exato | p. 301 e 302 |
| Componente | Leitor de reclamações, com mensagens de resposta conhecida | p. 301 |
| Decisão do agente | Se ele usou as ferramentas certas, com os dados certos, e não usou as desnecessárias | p. 303 e 304 |
| Ponta a ponta | Casos completos, do alerta até a ação | p. 308 |
| Consistência | O mesmo caso repetido várias vezes leva à mesma decisão | p. 311 |
| Segurança | Clientes que tentam dar ordens à IA | p. 404 e 407 |
| Retorno | Replay do histórico, comparado ao time e a uma regra simples | p. 378 |

Uma versão nova só é publicada se passar por essas verificações [1, p. 317]. Os testes de código rodam a cada mudança. Os que chamam a IA rodam antes de publicar, por causa do limite de uso do Groq.

### Organização do código

```
motor/          previsão, plano de compras, estoque parado
leitor/         máscara de dados pessoais, classificação das reclamações e alerta de surto
ferramentas/    consultas do agente
agente/         investigação, decisão, memória e rotina do dia
modelos/        conexão com cada provedor de IA
validador/      limites e níveis de autonomia
avaliacao/      medições, situações de resposta conhecida e notas
loja/           a loja inventada da demonstração e o gerador dela
web/            tela do usuário
testes/         testes automáticos
```

### O que não vamos usar, por enquanto

Vários agentes, banco vetorial, treino de modelo próprio e painéis de monitoramento de grande porte. Eles resolvem problemas que este projeto ainda não tem.

## Como rodar

### Tela do comprador

A tela é um aplicativo web que roda no seu computador. Ela não chama a IA, e as ações são simuladas.

```powershell
pip install -r requirements.txt
python -m web --demo
```

O navegador abre sozinho em `http://127.0.0.1:8000`. São cinco abas:

| Aba | O que mostra |
|---|---|
| **Precisa de você** | O que responder primeiro (em alerta ou para pedir em até 7 dias). O resto fica em grupos fechados, pela data limite do pedido |
| **Decisões do agente** | O que o agente investigou e o que uma regra adiou, com o motivo e os números que pesaram. Cada cartão tem uma situação, a da etiqueta, e é por ela que o filtro procura |
| **Plano de compras** | O uso do orçamento, o prazo de cada pedido e o que ficou de fora |
| **Produtos parados** | Quanto dinheiro está parado, em quê, e o que fazer |
| **Histórico** | O que foi aprovado, recusado ou resolvido pelo sistema, com quem respondeu, quando, o motivo e o que muda |

Cada resposta fica gravada com o nome da pessoa, a hora e o motivo. Se o produto entrar em alerta de reclamações depois da proposta, a aprovação é bloqueada.

**Com `--publico`**, o mesmo aplicativo vira o do link aberto, sem login:

- Cada visitante mexe só na própria cópia, que fica no navegador dele e some quando a aba é fechada. O servidor não guarda nada. A cópia leva um selo que só o servidor sabe fazer: se alguém mudar o conteúdo, ela é recusada.
- Um botão pede à IA real para investigar um caso na hora e mostra cada passo. São 10 pedidos por dia, um de cada vez. A tela oferece 2 por visitante, mas isso é só uma cortesia: o limite que o servidor garante é o do dia.
- A chave da IA fica só nas variáveis do servidor. Se ela faltar ou a cota acabar, as decisões prontas continuam na tela.
- Só a loja inventada pode ser publicada: o comando recusa outra pasta de dados.

A publicação é no Vercel, a partir de `app.py` e `vercel.json`. Lá, cada pedido pode cair em um servidor diferente, então a conta do dia fica em um Redis (Upstash). Sem ele, a IA ao vivo fica desligada e o resto funciona. O passo a passo está em [docs/publicar-no-vercel.md](docs/publicar-no-vercel.md).

**Com `--demo`**, a tela abre a **Casa Aurora, uma loja que não existe**: 36 produtos, 18 meses de vendas, estoque, compras e reclamações inventados por `python -m loja.gerar`. Oito produtos têm uma história para o agente investigar:

| Produto | O que há para descobrir |
|---|---|
| Sabonete líquido lavanda | Um lote está vazando agora |
| Difusor capim-limão | O defeito era do lote antigo, e o novo vende sem queixas |
| Creme para mãos karité | A irritação volta depois de cada entrega |
| Spray de ambiente alecrim | As queixas pararam porque o estoque acabou |
| Vela perfumada figo | A venda cai toda semana, e a média ainda não mostra |
| Manta de algodão mostarda | A venda caiu uma vez e firmou |
| Garrafa térmica | A venda subiu de patamar |
| Chaleira de bico fino | Um pedido passou muito do prazo |

Cada cartão mostra o que houve, tirado dos dados, e diz se a decisão confere com a resposta certa. O agente nunca vê essa resposta. Por enquanto, as decisões do agente nessa loja são **simuladas por regra**, e a regra erra três das oito: o creme, o spray e a vela. É para casos assim que serve a IA. `python -m loja.gravar` usa a IA real e grava as decisões, que passam a aparecer na tela sem gastar cota. `--recomecar` apaga as respostas dadas. **Sem `--demo`**, a tela usa `decisoes.jsonl`, criado por `python -m agente rodar`.

Sem `--demo`, os caminhos padrão são `Desafio_AI-First_dados/case_estoque` e `case_atendimento`. Para usar outros, veja `python -m web --help`. A tela só responde no próprio computador.

As cores se inspiram nas da Gocase, mas este não é um produto oficial da marca. A fonte Lato vem junto, com a licença em `web/estatico/fontes`. O visual usa só HTML, CSS e JavaScript do navegador, sem nada a mais para instalar.

Requer Python 3.12 ou mais novo. Os dados do desafio não estão no repositório. O orçamento e os custos de cada empresa ficam em `parametros.json`, na pasta dos CSVs de estoque; sem ele, valem os padrões inventados de `motor/parametros.py`. O arquivo tem três campos: `orcamento`, `custo_capital_ano` e `custo_armazenagem_mes`.

```
pip install -r requirements.txt
pytest
python -m avaliacao.previsao caminho/para/case_estoque
python -m avaliacao.plano caminho/para/case_estoque
python -m avaliacao.replay caminho/para/case_estoque
python -m avaliacao.replay caminho/para/case_estoque 0.5
python -m avaliacao.replay caminho/para/case_estoque --unica
python -m avaliacao.servico caminho/para/case_estoque
python -m avaliacao.alertas caminho/para/case_atendimento caminho/para/case_estoque
python -m leitor caminho/para/case_atendimento caminho/para/case_estoque
```

Sem os dados, os testes usam exemplos inventados e pulam os que dependem da base real. Para rodar todos, defina a variável `GOVIGIA_DADOS` com a pasta dos CSVs.

O comprador, com ações simuladas:

```
python -m motor.liquidacao caminho/para/case_estoque
python -m avaliacao.agente --simulado
python -m avaliacao.ataques --simulado
python -m agente rodar caminho/para/case_estoque --sem-ia
python -m agente rodar caminho/para/case_estoque --atendimento caminho/para/case_atendimento --leituras leituras.jsonl
python -m agente pendentes
python -m agente aprovar 12 --por "Seu nome"
```

`leituras.jsonl` é gerado pelo leitor. Sem `--simulado` ou `--sem-ia`, o agente chama a IA configurada e usa de 3 a 8 chamadas por caso.

O leitor e o agente precisam das variáveis de IA mostradas em `.env.example`. Para trocar de modelo ou provedor, basta mudar essas variáveis.

## Limites conhecidos

- As ações são simuladas, porque o projeto não acessa os sistemas da empresa.
- Os dados são sintéticos e só têm uma Black Friday, então a previsão do pico depende de suposições.
- Só houve um nível de desconto no histórico (25%). Não dá para prever bem quanto cada desconto venderia.
- A regra de alerta foi criada olhando os mesmos três meses em que foi medida, e só um surto claro existe nos dados. Os outros testes do alerta usam surtos inventados.
- O dinheiro de uma compra segurada só é redistribuído entre os casos seguintes do mesmo dia.
- As conversas são uma amostra de 1 em cada 3 clientes, então o número real de queixas é maior.

## O que falta

- [x] Escolher o problema e a arquitetura
- [x] Testar a leitura de reclamações
- [x] Escolher o método de previsão
- [x] Aprovar o limite de R$ 10 mil por pedido
- [x] Construir a previsão de demanda
- [x] Construir o plano de compras e a lista de estoque parado
- [x] Construir o leitor de reclamações e o alerta
- [x] Ler o histórico completo com a IA
- [x] Construir o agente e o validador
- [x] Recomendar o que fazer com os produtos parados
- [x] Medir as decisões do agente com a IA real
- [x] Fazer o replay e testar o alerta em períodos separados
- [x] Deixar com o agente só o que exige investigação
- [ ] Medir a investigação com a IA real, comparada a uma regra simples
- [x] Criar os cenários de ataque
- [ ] Medir os ataques com a IA real
- [x] Fazer a tela interativa, com aprovação
- [ ] Publicar com dados fictícios

## Cuidados com a publicação

A chave do Groq, os dados, o enunciado do desafio e o PDF do livro **não entram** no repositório público. A chave fica só no servidor. CPF, telefone e cartão são mascarados antes de qualquer envio à IA.

## Referência

[1] ALBADA, Michael. *Building Applications with AI Agents*. O'Reilly, 2025. As páginas citadas são as do arquivo PDF.
