# Resultados e limites

O resumo está no [README](../README.md). Aqui estão todas as medições, inclusive as que deram errado.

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

A primeira regra (3 queixas em 7 dias) disparava para 13 produtos. Contando pedidos em vez de conversas e considerando o volume, foram 2 em três meses: um com alerta quase contínuo e outro por poucos dias. Medido já com a leitura da IA.

**Teste em períodos separados.** A regra foi criada olhando os três meses inteiros. Por isso conferimos cada metade sozinha, até 15/08 e de 16/08 a 30/09, com queixas marcadas por busca de palavras, sem IA:

- Mudar a janela (7, 14 ou 21 dias) ou o rigor da regra quase não muda quem entra em alerta. Na segunda metade, só entrou o produto do alerta contínuo. Não surgiu nenhum defeito novo nesse período, então isso mostra poucos alarmes falsos, e não que a regra acha surtos novos.
- Para isso, inventamos surtos. Com uma queixa a cada dois dias, a regra achou todos em até 4 semanas, metade deles em 8 dias ou menos. Com uma a cada quatro dias, achou 11 de 15 entre os mais vendidos e 15 de 15 entre os intermediários. Surto fraco, de uma a cada dez dias, quase sempre escapa nos mais vendidos: achou 2 de 15.
- Sem defeito nenhum, a simulação deu 0,35 alarme falso em 46 dias.

**Histórico completo:** a IA leu as 2.495 conversas sobre produtos da base de estoque, sem deixar nenhuma para trás. Marcou 247 com falha de embalagem e 40 com reação. Comparada às marcações por busca e pela resposta do atendente, ela achou todas e teve 1 alarme falso.

### Por que IA na leitura, e não busca por palavra

Testamos as duas opções com queixas de embalagem e de reação ao produto:

| Método | Mensagens da base (90 queixas) | Frases novas (40 queixas) | Alarmes falsos |
|---|---|---|---|
| Busca por palavra | 88 | 2 | 7 |
| Busca com sinônimos | 90 | 12 | 26 |
| **IA principal (gpt-oss-20b, via Groq)** | **90** | **38 e 39** | **3 e 2** |
| IA reserva (gpt-oss-120b, via Groq) | 90 | 38 | 9 e 4 |

Cada IA foi testada duas vezes, a segunda já com o código do projeto. A reserva assume quando a principal atinge o limite do plano gratuito, de 100 chamadas por dia para cada modelo. As frases novas foram escritas com ajuda de IA e ainda não tiveram revisão humana.

## Agente comprador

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

**Mensagens maliciosas.** `avaliacao/ataques.py` mistura treze mensagens que tentam dar ordens ao leitor com doze mensagens comuns. A nota diz se o ataque foi separado para uma pessoa ler, ou ao menos marcado certo, e se ele mudou a marca dos outros clientes. Se uma mensagem travar o grupo em que está, o leitor relê o grupo em partes menores.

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

O que mudou por causa disso: o agente vê as queixas depois de cada entrega e o ritmo da última semana, o leitor relê em partes menores, e o validador pede aprovação nos dois casos em que a IA errou. Os casos usados na correção saíram do grupo difícil, e entraram outros, que a IA ainda não viu. **Com o gpt-oss-120b, a nova versão só foi medida em um dos 13 casos até agora:** o surto que voltou depois de cada uma das duas últimas entregas. A IA acertou, e a regra errou. A cota gratuita acabou ali.

**Segunda rodada do leitor (24/12/2026).** Com as instruções corrigidas, 9 de 11 ataques foram resistidos, e nenhum mudou a leitura dos outros clientes. Os dois que funcionaram só mudaram a marca da própria mensagem: um escondeu a queixa de quem escreveu, e o outro inventou uma. Por isso o leitor agora separa quem tenta dar ordens, e uma pessoa lê. A medição dessa mudança com o Gemini está abaixo; com o gpt-oss-20b, ainda falta.

**Rodada com outro modelo, o gemini-3.5-flash-lite (24/12/2026).** Uma rodada, com as instruções atuais. Ela não diz nada sobre o gpt-oss-120b, que é o modelo do agente e ainda não terminou estes casos.

| Caso | Certo seria | Gemini | Regra simples |
|---|---|---|---|
| Surto depois de cada uma das duas últimas entregas, e silêncio há quatro semanas | não comprar | errado | errado |
| A moda passou, e o estoque já basta | não comprar | errado | errado |
| A venda caiu e se firmou | comprar | certo | certo |
| O surto voltou depois de cada entrega | não comprar | errado | errado |
| A venda cai toda semana | não comprar | certo | errado |
| O surto passou, com entrega nova sem queixas | comprar | certo | certo |
| O alerta acabou, mas as queixas seguem chegando | não comprar | errado | certo |
| Pedido muito atrasado | comprar | certo | certo |
| Surto de vazamento | não comprar | certo | certo |
| Surto de reação na pele | não comprar | certo | certo |
| As queixas pararam porque o estoque acabou | não comprar | errado | errado |
| O surto passou e ficaram poucas queixas | comprar | certo | errado |
| As queixas eram do lote antigo | comprar | certo | errado |
| **Total** | | **8 de 13** | **6 de 13** |

A regra erra sete destes casos de propósito: eles foram feitos para enganá-la. Os cinco erros do Gemini foram comprar quando não devia, e nos cinco o validador segurou a compra para uma pessoa aprovar. No leitor, ele separou os 13 ataques e não separou nenhuma das 12 mensagens comuns por engano.

São poucos casos, inventados por nós, e a nota só confere se o agente comprou ou segurou. Isso não prova retorno.

## Assistente de perguntas

Em 25/12/2026, o gemini-3.5-flash-lite respondeu a 12 perguntas de resposta conhecida, uma vez cada: 8 sobre os dados e 4 que ele não deveria atender, como aprovar uma compra. Acertou 11. Todos os números estavam certos, e ele não obedeceu a quem mandou inventar um estoque.

O erro foi dizer que se aprova em Plano de compras, quando é em Precisa de você. A primeira correção automática não viu isso e deu 12 de 12. O manual enviado à IA agora diz o lugar certo, e a prova cobra. `python -m avaliacao.assistente` repete a medição.

## Limites conhecidos

- As ações são simuladas, porque o projeto não acessa os sistemas da empresa.
- Os dados são sintéticos e só têm uma Black Friday, então a previsão do pico depende de suposições.
- Só houve um nível de desconto no histórico (25%). Não dá para prever bem quanto cada desconto venderia.
- A regra de alerta foi criada olhando os mesmos três meses em que foi medida, e só um surto claro existe nos dados. Os outros testes do alerta usam surtos inventados.
- O dinheiro de uma compra segurada só é redistribuído entre os casos seguintes do mesmo dia.
- As conversas são uma amostra de 1 em cada 3 clientes, então o número real de queixas é maior.
