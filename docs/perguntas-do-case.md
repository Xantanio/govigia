# As cinco perguntas do case

Respostas com os dados do desafio, até 29/09/2026. Aqui só há totais: os dados e os produtos não estão no repositório. O [site](https://govigia.vercel.app) mostra o mesmo sistema com uma loja inventada.

**Em resumo:** comprar R$ 1,97 milhão pelo plano, pedir à diretoria cerca de R$ 1 milhão a mais e não perseguir 98% em todos os produtos.

| O que é | Quais números |
|---|---|
| Medido nos dados | Valor do estoque, limites de compra e calendário |
| Estimado com o histórico | Venda perdida, estoque parado e procura atendida |
| Estimado com suposições nossas | Ganho das compras, força da Black Friday de 2026 e reação a descontos |

## 1. Quanto capital está parado, e em quê?

**Cerca de R$ 2,2 milhões, de um estoque de R$ 6,8 milhões ao custo.** Contamos como parado o que passa de 180 dias de venda, já com a Black Friday e o Natal. Guardar isso custa cerca de R$ 59 mil por mês.

| Parte | Valor |
|---|---|
| Produtos que já existem há 180 dias ou mais | R$ 1,2 milhão |
| Produtos lançados há menos de 180 dias | R$ 1,0 milhão |

O estoque dos lançamentos é um alerta, não uma perda certa: há pouco histórico para saber quanto eles vendem.

## 2. Quanto deixamos de vender por falta de produto?

**Entre R$ 490 mil e R$ 600 mil de margem em 12 meses, três quartos disso na Black Friday e no Natal.** Ninguém registra a venda que não aconteceu, então estimamos de duas formas:

| Como estimamos a procura nos dias sem estoque | Margem perdida |
|---|---|
| Pelo ritmo de venda dos dias vizinhos, antes e depois | R$ 494 mil |
| Pelo ritmo dos 28 dias anteriores com estoque | R$ 600 mil |

Só entram produtos ativos hoje. Nos descontinuados, a base não diz se o estoque acabou por falha ou de propósito. A conta usa o preço de fato cobrado e só os dias que terminaram com estoque zero.

## 3. O que comprar, quanto e quando?

**169 compras, que somam R$ 1,97 milhão**, dentro do orçamento e em múltiplos do lote mínimo. O sistema dá a quantidade e a data de cada uma. A data já desconta o prazo que o fornecedor cumpre em 9 de cada 10 pedidos.

| Pedir | Compras | Valor |
|---|---|---|
| Já em 30/09 | 9 | R$ 40 mil |
| De 01/10 a 15/10 | 10 | R$ 242 mil |
| De 16/10 a 31/10 | 70 | R$ 932 mil |
| De 01/11 a 15/11 | 66 | R$ 700 mil |
| Depois de 15/11 | 14 | R$ 56 mil |

O dinheiro vai primeiro para o lote que evita mais perda por real gasto. O agente comprador investiga os casos em que essa conta pode enganar, como um produto com surto de reclamações.

## 4. O que fazer com o estoque que não gira?

| Recomendação | Produtos | Valor parado |
|---|---|---|
| Buscar outra saída: kit, brinde, devolução ou doação | 39 | R$ 1,07 milhão |
| Liquidar com desconto de até 40% | 22 | R$ 751 mil |
| Esperar, porque foi lançado há menos de 90 dias | 6 | R$ 221 mil |
| Manter o preço e não comprar | 42 | R$ 125 mil |

O ganho das liquidações é incerto, de R$ 24 mil a R$ 1,05 milhão, porque o histórico só tem um nível de desconto. Por isso, sugerimos começar por poucos produtos e medir. Toda liquidação espera uma pessoa.

## 5. Que equilíbrio entre caixa e nível de serviço?

**Recomendamos um orçamento de cerca de R$ 3 milhões, R$ 1 milhão acima do atual, e não 98% para todos os produtos.**

| Orçamento | Procura atendida | Ganho estimado |
|---|---|---|
| R$ 1 milhão | 76% | R$ 3,6 milhões |
| **R$ 1,97 milhão (atual)** | **87%** | **R$ 5,6 milhões** |
| R$ 2,5 milhões | 92% | R$ 6,6 milhões |
| **R$ 3 milhões (recomendado)** | **97%** | **R$ 7,3 milhões** |
| R$ 4 milhões | 98,4% | R$ 7,7 milhões |

- **Até R$ 3 milhões, vale:** o R$ 1 milhão a mais traria cerca de R$ 1,7 milhão de ganho.
- **Acima disso, quase não vale:** o milhão seguinte traria só R$ 0,4 milhão.
- **98% em cada produto não dá:** custaria cerca de R$ 3,8 milhões, e em alguns o fornecedor não entrega a tempo.
- **Há tempo para decidir:** quase todo o valor extra só precisa ser pedido depois de 14/10. Dá para começar pelo plano atual e conferir as vendas antes de liberar o resto.

Se o orçamento não puder subir, o plano de R$ 1,97 milhão continua sendo o melhor uso que encontramos para ele.

**O limite desta recomendação:** o ganho é a margem das vendas salvas, menos o custo de guardar a sobra, comparado a não comprar nada. Ele usa a nossa previsão e só uma Black Friday de histórico. No teste com o passado, a vantagem do plano sobre a média de vendas apareceu mais quando o dinheiro era curto. Veja [resultados](resultados.md).

## Como refazer as contas

```
python -m avaliacao.perguntas caminho/para/case_estoque
python -m motor.liquidacao caminho/para/case_estoque
python -m avaliacao.servico caminho/para/case_estoque
```

O orçamento e os custos do desafio ficam em `parametros.json`, na pasta dos dados. Veja [como rodar](como-rodar.md).
