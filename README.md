# GoVigIA

**Um comprador de estoque com IA que escuta o cliente antes de comprar.** Ele ajuda o time de estoque a decidir o que comprar, o que segurar e o que liquidar, com foco na Black Friday e no Natal.

> **Demonstração:** [govigia.vercel.app](https://govigia.vercel.app). Abre sem login, com uma loja inventada. As decisões do agente comprador são de uma IA real e já vêm gravadas. Dentro de um caso, o botão **Pedir nova investigação ao agente** chama o agente ao vivo, até 10 vezes por dia. Para ver no seu computador, siga [Como rodar](#como-rodar).

![Tela Decisões com o caso do creme para mãos aberto: a compra suspensa, o motivo do agente e o botão Pedir nova investigação ao agente](docs/tela-decisoes.png)

*Um caso aberto, com a decisão gravada do agente. Uma regra simples mandaria comprar este creme; o agente viu que a irritação voltou depois de cada entrega e segurou. O botão **Pedir nova investigação ao agente** refaz a investigação ao vivo e aparece no site publicado.*

## O problema

Nos dados do desafio, alguns produtos faltam enquanto outros ficam parados:

- A falta de produto custou de **R$ 490 mil a R$ 600 mil de margem em 12 meses**, três quartos disso na Black Friday e no Natal.
- Há cerca de **R$ 2,2 milhões** em estoque além de 180 dias de venda. Desses, R$ 1 milhão é de produtos lançados há menos de 180 dias.
- O cálculo de estoque não enxerga reclamações. Ele pode mandar comprar mais de um produto que está chegando vazado ao cliente.

São estimativas do tamanho do problema, não ganhos garantidos. As contas e a nossa recomendação estão em [as cinco perguntas do case](docs/perguntas-do-case.md).

## Como funciona

1. **Um cálculo** prevê a demanda e monta o plano de compras que cabe no orçamento.
2. **A IA lê as reclamações** dos clientes. Antes, o código esconde CPF, telefone, e-mail, cartão, CEP, número do pedido e, quando há uma pista clara, nome e endereço. Uma regra avisa quando há um surto.
3. **O agente comprador investiga os casos difíceis**: consulta vendas, estoque, fornecedor e reclamações, um passo de cada vez, e decide.
4. **Um validador em código** barra o que passa dos limites, mesmo que a IA erre.
5. **Uma pessoa aprova** o que é caro ou arriscado.
6. **O Log da IA** guarda a história de cada decisão: o que a IA escreveu, os dados que recebeu, o validador, o tempo, os tokens, o custo estimado e a versão das instruções. Dá para baixar em Excel ou CSV.

Em todas as telas, o botão **Ajuda** abre um assistente. Ele responde primeiro pelo manual, sem IA. Se não bastar, uma IA consulta os dados e responde, sem poder comprar nem aprovar.

Quando um pedido atrasa ou surge um surto de defeito, o sistema prepara uma **mensagem ao fornecedor**. Uma IA pode redigir, e uma pessoa edita e aprova. O envio é simulado.

Na tela, a seção **Cenários** mostra o que mudaria nas compras com outro orçamento ou outra Black Friday, sem usar IA.

| O agente comprador | |
|---|---|
| Faz sozinho | Investigar, segurar uma compra suspeita, comprar até R$ 10 mil por produto |
| Pede aprovação | Compras maiores ou de risco, pausar a venda, liquidar, escrever ao fornecedor |
| Nunca faz | Passar do orçamento, comprar produto em alerta sem uma pessoa |

As ações são simuladas: o projeto não acessa os sistemas da empresa. Veja o [diagrama](docs/arquitetura.svg) e [como funciona por dentro](docs/como-funciona.md).

## Por que IA, e só onde precisa

- **Ler reclamações:** em 40 frases novas, a busca por palavra achou 2 queixas, a busca com sinônimos achou 12, e a IA achou 38.
- **Investigar:** "as queixas pararam" pode ser defeito resolvido ou estoque zerado. Descobrir qual dos dois exige escolher o que consultar.
- **Todo o resto é regra:** previsão, orçamento e limites. Testamos machine learning na previsão, e ele empatou com uma conta simples.

## O que medimos

| O que | Resultado |
|---|---|
| Plano de compras contra comprar pela média de vendas, em 4 períodos do histórico | **Com pouco dinheiro, ganhou de 0,4% a 24%** nos valores escolhidos. Variando o orçamento, foi de -8% a +74% |
| O mesmo plano, com o orçamento que o time gastou | Empate |
| Agente comprador, em 13 casos inventados, 7 deles feitos para enganar a regra | **gpt-oss-120b, o modelo escolhido: 12**. Gemini 3.5 Flash-Lite: 8. Regra simples: 6 |
| Agente comprador, nos 8 casos da loja da demonstração, em 4 rodadas | **gpt-oss-120b: 27 de 32** (7, 7, 6 e 7). Regra simples: 20 de 32 (sempre 5) |
| Leitor contra 13 mensagens maliciosas | gpt-oss-20b, o modelo escolhido: resistiu a **12**. Gemini: 13 |
| Assistente da Ajuda, em 12 perguntas, com o Gemini | **11** certas |
| Mensagem ao fornecedor, em 5 textos, com o Gemini | 4 e, depois de corrigida, **5** |

Os erros do agente comprador foram sempre comprar quando não devia, e em todos o validador segurou a compra para uma pessoa. Na loja, ele errou nas quatro rodadas a vela que saiu de moda e, em uma delas, o creme que irrita a pele. O erro do creme também apareceu em uma tentativa avulsa no site, fora dessa conta. Ou seja, **a mesma pergunta pode ter respostas diferentes**, e é para isso que existem as travas. **Os limites:** são poucos casos, escritos por nós, e os 13 foram medidos uma vez por modelo. A nota só diz se ele acertou em comprar ou segurar, não a quantidade: em alguns acertos, ele comprou bem menos do que o plano pedia. Isso mostra capacidade, não retorno financeiro.

Todas as medições e os limites estão em [resultados](docs/resultados.md).

## Como rodar

Requer Python 3.12 ou mais novo.

```
pip install -r requirements.txt
python -m web --demo
```

O navegador abre a **Casa Aurora**, uma loja inventada com oito casos para investigar. Cada caso mostra o que houve e se a decisão está certa. O agente comprador investigou os oito uma vez, com a IA real, e as respostas foram gravadas como saíram, com o erro. Por isso a tela abre sem chave e sem gastar cota.

Para rodar os testes, use `pytest`. Para usar a IA real, outros dados ou refazer as medições, veja [como rodar](docs/como-rodar.md). Para publicar, veja [publicar no Vercel](docs/publicar-no-vercel.md). Para consultar a loja inventada pelo Claude Desktop, veja [MCP](docs/mcp.md).

## Próximos passos

1. **Aprender com as recusas.** Juntar os motivos das recusas e sugerir regras novas, testadas no histórico e aprovadas por uma pessoa.
2. **Medir mais.** Repetir os testes, com mais casos, e avaliar também a quantidade comprada.
3. **Conferir o resultado depois.** Comparar cada decisão com o que aconteceu na venda, para saber se a IA acertou na prática.
4. **Registrar todo uso da IA.** Guardar modelo, tokens, custo e versão das instruções também na Ajuda e na mensagem ao fornecedor.
5. **Conversar com o fornecedor.** Acompanhar a conversa com o fornecedor: ler a resposta, cobrar de novo e atualizar o plano, com uma pessoa aprovando cada envio.
6. **Ligar aos sistemas da empresa.** Ler o estoque do ERP e enviar compras e mensagens de verdade, com login e permissões por pessoa.
7. **Avisar o time.** Mandar por Slack ou e-mail as decisões que esperam aprovação.

## Dados

Os dados e o enunciado do desafio não estão no repositório. A chave da IA fica só no servidor. As cores se inspiram nas da Gocase, mas este não é um produto oficial da marca.
