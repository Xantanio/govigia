# GoVigIA: comprador de estoque que escuta o cliente

Um agente de IA que ajuda o time de estoque a decidir **o que comprar, o que segurar e o que liquidar**, com foco na Black Friday e no Natal. Antes de decidir, ele também considera o que os clientes estão reclamando.

> **Situação em 23/12/2026:** arquitetura definida, leitura de reclamações e método de previsão testados. A previsão de demanda, o plano de compras e o leitor de reclamações estão prontos; o restante do sistema ainda não foi construído.

## O problema

Alguns produtos faltam enquanto outros ficam parados. Pela análise dos dados:

- A falta de produto custou cerca de **R$ 650 mil de margem em 12 meses** (estimativa), e quase três quartos disso na Black Friday e no Natal.
- Há cerca de **R$ 1,2 milhão** em estoque acima de 180 dias de venda, sem contar lançamentos.
- Sem limite de dinheiro, valeria a pena comprar **R$ 4,2 milhões** até 29/12, contra um orçamento de **R$ 1,97 milhão**. É preciso escolher.

São tamanhos do problema, não ganhos garantidos.

## Como funciona

![Diagrama da arquitetura](docs/arquitetura.svg)

1. **O motor de estoque**, em código, limpa os dados, prevê a demanda (com o pico da Black Friday e do Natal), monta o plano de compras e aponta o que está parado.
2. **O leitor de reclamações**, com IA, classifica as mensagens dos clientes. Uma regra conta as queixas por produto e avisa quando há um surto.
3. **O comprador investigador**, o único agente, recebe o plano e os alertas, investiga os casos fora do comum e decide.
4. **O validador**, em código, barra qualquer decisão fora dos limites.
5. A ação é executada ou vai para a aprovação de uma pessoa. O resultado volta para a memória do agente.

### Um exemplo

O condicionador APC-1067 tem estoque para cerca de 7 meses, então o cálculo não vê problema. Mas 85 conversas relatam embalagem com falha: vazamento, tampa quebrada, frasco trincado ou conteúdo pela metade. O agente liga os dois fatos, segura novas compras, sugere pausar a venda das 1.584 unidades e prepara a mensagem ao fornecedor.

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

| Forma de comprar | Gasto | Margem salva (estimativa) |
|---|---|---|
| Média de vendas, sem considerar o pico | R$ 1,70 milhão | R$ 3,8 milhões |
| Com o pico, mais vendidos primeiro | R$ 1,97 milhão | R$ 4,4 milhões |
| **Plano do GoVigIA** | **R$ 1,97 milhão** | **R$ 5,6 milhões** |

A margem salva é medida contra não comprar nada, e as três linhas usam a nossa previsão. A tabela mostra que a escolha é melhor, não prova o retorno real. Essa prova virá do replay do histórico.

O plano também aponta o estoque parado e os cinco conflitos que o agente vai investigar: falta de orçamento, fornecedor irregular, produto sem histórico de pico, lote mínimo grande demais e produto com reclamações.

## Leitor de reclamações e alerta

1. Junta o que o cliente escreveu em cada conversa e troca CPF, telefone, cartão, e-mail, CEP e número do pedido por marcas como `[CPF]`. Só então o texto vai para a IA.
2. A IA responde duas perguntas: a embalagem falhou? Alguém teve reação ao produto? Se ela não responder direito, a conversa fica como **não lida**, e nunca como "sem queixa".
3. Cada leitura fica guardada, sem o texto do cliente, para não pagar duas vezes.
4. Uma regra decide se há surto. Ela conta pedidos diferentes em 14 dias e compara com o que seria normal para o volume que o produto vende.

A primeira regra (3 queixas em 7 dias) disparava para 13 produtos. Contando pedidos em vez de conversas e considerando o volume, foram 2 em três meses: `APC-1067`, com alerta quase contínuo desde o começo de julho, e `BBS-1193`, por 9 dias. Medido já com a leitura da IA.

**Histórico completo:** a IA leu as 2.495 conversas sobre produtos da base de estoque, sem deixar nenhuma para trás. Marcou 247 com falha de embalagem e 40 com reação. Comparada às marcações por busca e pela resposta do atendente, ela achou todas e teve 1 alarme falso.

## As duas bases de dados

| Base | Para que serve |
|---|---|
| **Estoque** (principal) | Vendas, estoque diário, compras e produtos. Sustenta a previsão e o plano |
| **Atendimento** (apoio) | Conversas de clientes. Mostra defeitos que os números de estoque não mostram |

As duas se ligam pelo código do produto: a conversa aponta para um pedido, e o pedido aponta para o produto. Os 196 produtos GoBeauté que aparecem no atendimento existem na base de estoque. Produtos Gocase não estão na base de estoque e ficam fora.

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
| **Pede aprovação** | Comprar acima de R$ 10 mil, liquidar, pausar venda, enviar mensagem ao fornecedor |
| **Nunca faz** | Passar do orçamento, ignorar o lote mínimo, dar mais de 40% de desconto, comprar produto em alerta sem uma pessoa |

Com esse limite, ele resolveria sozinho 100 das 169 compras do plano atual, que somam 19% do valor. As pessoas cuidam das que concentram o dinheiro. O limite pode subir conforme ele acerta [1, p. 93 a 96].

## Como vamos provar que funciona

1. **Regras em toda decisão:** o validador impede ações fora dos limites.
2. **Cenários inventados:** clientes irônicos, tentativas de dar ordens à IA, surtos falsos, atraso de fornecedor e picos de demanda. O código dá a nota, para uma IA não corrigir a outra [1, p. 300 e 407].
3. **Replay do histórico:** o sistema decide dia a dia sem ver o futuro, e comparamos com o que o time fez [1, p. 378].

O item 2 mede se ele é robusto. O item 3 dá evidência de retorno.

## Boas práticas de engenharia

Ainda a construir, junto com o sistema.

| Prática | Como será aplicada | Referência [1] |
|---|---|---|
| **Módulos separados** | Previsão, plano, leitor, agente, validador e tela se falam por interfaces claras e podem ser trocados sozinhos | p. 34 |
| **Independência de modelo** | O agente chama uma interface única. Trocar de modelo ou provedor é mudar a configuração, e os testes rodam em pelo menos dois modelos | p. 35 e 36 |
| **MCP** | As ferramentas do agente ficam em um servidor MCP, um padrão aberto que outro agente também pode usar | p. 127 e 128 |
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
ferramentas/    funções do agente e servidor MCP
agente/         decisão, memória e prompts
modelos/        conexão com cada provedor de IA
validador/      limites e níveis de autonomia
avaliacao/      cenários, notas e replay
web/            tela do usuário
testes/         testes automáticos
```

### O que não vamos usar, por enquanto

Vários agentes, banco vetorial, treino de modelo próprio e painéis de monitoramento de grande porte. Eles resolvem problemas que este projeto ainda não tem.

## Como rodar

### Visualização local do plano

Gere uma página HTML com os valores do plano e abra o arquivo indicado no navegador. A página é uma simulação de leitura e não executa compras. Não utiliza o Groq.

```powershell
python -m web caminho/para/case_estoque --inicio 2026-09-30 --fim 2026-12-29
```

O arquivo é gravado em `dados_limpos/plano.html` por padrão. Use `--saida` para escolher outro caminho. Ajuste as datas ao período da base utilizada.

Requer Python 3.12 ou mais novo. Os dados não estão no repositório.

```
pip install -r requirements.txt
pytest
python -m avaliacao.previsao caminho/para/case_estoque
python -m avaliacao.plano caminho/para/case_estoque
python -m leitor caminho/para/case_atendimento caminho/para/case_estoque
```

Sem os dados, os testes usam exemplos inventados e pulam os que dependem da base real. Para rodar todos, defina a variável `GOVIGIA_DADOS` com a pasta dos CSVs.

O leitor precisa das variáveis de IA mostradas em `.env.example`. Para trocar de modelo ou provedor, basta mudar essas variáveis.

## Limites conhecidos

- As ações são simuladas, porque o projeto não acessa os sistemas da empresa.
- Os dados são sintéticos e só têm uma Black Friday, então a previsão do pico depende de suposições.
- Só houve um nível de desconto no histórico (25%). Não dá para prever bem quanto cada desconto venderia.
- O alerta foi ajustado olhando os mesmos três meses em que foi medido. Só um surto claro existe nos dados.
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
- [ ] Construir o agente e o validador
- [ ] Criar os testes e o replay
- [ ] Fazer a interface e publicar

## Cuidados com a publicação

A chave do Groq, os dados, o enunciado do desafio e o PDF do livro **não entram** no repositório público. A chave fica só no servidor. CPF, telefone e cartão são mascarados antes de qualquer envio à IA.

## Referência

[1] ALBADA, Michael. *Building Applications with AI Agents*. O'Reilly, 2025. As páginas citadas são as do arquivo PDF.
