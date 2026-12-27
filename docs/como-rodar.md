# Como rodar

O caminho curto está no [README](../README.md).

## A tela

A tela é um aplicativo web que roda no seu computador. As ações são simuladas, e só a Ajuda e a mensagem ao fornecedor podem chamar a IA.

```powershell
pip install -r requirements.txt
python -m web --demo
```

O navegador abre sozinho em `http://127.0.0.1:8000`. A barra da esquerda leva às sete seções, e recolhe para dar mais espaço. No pé dela está o último dia dos dados. Os prazos são contados do dia seguinte:

| Seção | O que mostra |
|---|---|
| **Precisa de você** | O que responder primeiro (em alerta ou para pedir em até 7 dias). O resto fica em grupos fechados, pela data limite do pedido. Cada produto tem um cartão, com as decisões dele e os detalhes a um clique. No fim, as mensagens de clientes que tentam dar ordens à IA, para uma pessoa ler |
| **Decisões do agente comprador** | O que ele investigou e o que uma regra adiou, com o que espera resposta primeiro. Ao abrir uma linha, aparecem o motivo e os números que pesaram. Cada linha tem uma situação, a da etiqueta, e é por ela que o filtro procura |
| **Plano de compras** | Quanto do orçamento está livre, o prazo de cada pedido e o que ficou de fora. Dá para baixar em Excel ou CSV |
| **Produtos parados** | Quanto dinheiro está parado, quanto custa guardar e o que fazer. Cada recomendação é um cartão, que filtra a lista |
| **Cenários** | O que muda nas compras com outro orçamento ou outra Black Friday, as vendas com a previsão e os dias de estoque de cada produto |
| **Histórico** | O que foi aprovado, recusado ou resolvido pelo sistema, com quem respondeu, quando, o motivo e o que muda |
| **Log da IA** | Como a IA chegou a cada decisão: o que escreveu, o que consultou, o que propôs, o que o validador fez, o tempo, os tokens e o custo estimado. Dá para baixar em Excel ou CSV |

Em todas as listas, o botão **Filtros** abre os filtros e mostra quantos estão valendo.

O botão **Ajuda**, em todas as seções, responde dúvidas pelo manual, sem IA, e abre a página do manual, que explica cada tela. Para ele responder também às outras perguntas sobre a loja inventada, defina as variáveis `GOVIGIA_ASSISTENTE_*` de `.env.example` antes de abrir a tela.

Cada resposta fica gravada com o nome da pessoa, a hora e o motivo. Se o produto entrar em alerta de reclamações depois da proposta, a aprovação é bloqueada.

**Com `--demo`**, a tela abre a **Casa Aurora, uma loja que não existe**: 36 produtos, 18 meses de vendas, estoque, compras e reclamações inventados por `python -m loja.gerar`. Oito produtos têm uma história para o agente comprador investigar:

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

Cada caso mostra o que houve, tirado dos dados, e diz se a decisão confere com a resposta certa. O agente nunca vê essa resposta. As decisões do agente comprador nessa loja vieram **da IA real** e estão gravadas em `loja/dados/decisoes.jsonl`, então a tela não gasta cota. A IA acertou sete das oito e errou a vela. A regra simples erra três: o creme, o spray e a vela. Os detalhes estão em [resultados](resultados.md#a-loja-da-demonstração). `python -m loja.gravar` refaz a gravação. Sem o arquivo, as decisões são simuladas por regra, e a tela avisa. `--recomecar` apaga as respostas dadas. **Sem `--demo`**, a tela usa `decisoes.jsonl`, criado por `python -m agente rodar`.

Para consultar a loja inventada em uma conversa com o Claude Desktop, veja [mcp.md](mcp.md).

Sem `--demo`, os caminhos padrão são `Desafio_AI-First_dados/case_estoque` e `case_atendimento`. Para usar outros, veja `python -m web --help`. A tela só responde no próprio computador.

As cores se inspiram nas da Gocase, mas este não é um produto oficial da marca. As fontes Lato e Gabarito vêm junto, com as licenças em `web/estatico/fontes`. O visual usa só HTML, CSS e JavaScript do navegador, sem nada a mais para instalar.

Requer Python 3.12 ou mais novo. Os dados do desafio não estão no repositório. O orçamento e os custos de cada empresa ficam em `parametros.json`, na pasta dos CSVs de estoque; sem ele, valem os padrões inventados de `motor/parametros.py`. O arquivo tem três campos: `orcamento`, `custo_capital_ano` e `custo_armazenagem_mes`.

## Testes e medições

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

## Agente comprador

As ações são simuladas:

```
python -m motor.liquidacao caminho/para/case_estoque
python -m avaliacao.agente --simulado
python -m avaliacao.ataques --simulado
python -m avaliacao.assistente
python -m avaliacao.mensagem
python -m agente rodar caminho/para/case_estoque --sem-ia
python -m agente rodar caminho/para/case_estoque --atendimento caminho/para/case_atendimento --leituras leituras.jsonl
python -m agente pendentes
python -m agente aprovar 12 --por "Seu nome"
```

`leituras.jsonl` é gerado pelo leitor. Sem `--simulado` ou `--sem-ia`, o agente chama a IA configurada e usa de 3 a 8 chamadas por caso.

O leitor e o agente comprador precisam das variáveis de IA mostradas em `.env.example`. Para trocar de modelo ou provedor, basta mudar essas variáveis.
