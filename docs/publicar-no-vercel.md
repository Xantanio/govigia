# Publicar no Vercel

O link abre a Casa Aurora, a loja inventada. O plano gratuito (Hobby) basta e é para uso pessoal, não comercial.

## 1. Criar o projeto

1. O repositório precisa estar público. No plano gratuito, o Vercel não publica commits de outras pessoas em repositório privado.
2. Abra <https://vercel.com/new>, entre com a conta do GitHub dona do repositório e importe `govigia`.
3. Não mude o que o Vercel detectar (FastAPI).
4. Em **Environment Variables**, crie `GOVIGIA_SEGREDO`. O valor é um texto sorteado por este comando:

   ```
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

   Ele protege as respostas dos visitantes. Se mudar, quem estiver com a tela aberta recomeça.
5. Clique em **Deploy** e abra o endereço em uma janela anônima. Se ele pedir login, desligue **Vercel Authentication** em **Settings, Deployment Protection**.

O link já funciona assim, com as decisões prontas e sem gastar IA.

## 2. Ligar a IA ao vivo (opcional)

1. Instale o [Upstash Redis](https://vercel.com/marketplace/upstash/upstash-kv), escolha o plano gratuito e conecte ao projeto. Ele cria `KV_REST_API_URL` e `KV_REST_API_TOKEN` sozinho.
2. Em **Settings, Environment Variables**, crie:

   | Nome | Valor |
   |---|---|
   | `GOVIGIA_IA_URL` | `https://api.groq.com/openai/v1` |
   | `GOVIGIA_IA_MODELO` | `openai/gpt-oss-120b` |
   | `GOVIGIA_IA_CHAVE` | a chave do Groq, marcada como **Sensitive** |

3. Em **Deployments**, use **Redeploy** na publicação mais recente. As variáveis novas só valem depois disso.

A chave nunca vai para o navegador nem para o repositório. Não crie `GOVIGIA_IA_MODELO_RESERVA`: sem ela, só responde o modelo que testamos.

O site faz até 10 investigações por dia, e a conta zera às 21h de Fortaleza (meia-noite UTC). Cada uma gasta em média 4 chamadas e 10 mil tokens. As dez usam cerca de metade da cota gratuita do Groq, de 200 mil tokens por dia. Se a cota acabar, a decisão gravada continua valendo.

## 3. Ligar a IA da Ajuda e da mensagem ao fornecedor (opcional)

O botão Ajuda já responde pelo manual, sem nada disto. Para as outras perguntas, ele usa o mesmo Upstash da parte 2, com uma conta separada de 20 respostas por dia, e as variáveis abaixo. Elas também ligam o botão "Escrever com IA" da mensagem ao fornecedor, com outras 20 por dia. Sem elas, a mensagem usa o texto padrão.

| Nome | Valor |
|---|---|
| `GOVIGIA_ASSISTENTE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` |
| `GOVIGIA_ASSISTENTE_MODELO` | `gemini-3.5-flash-lite` |
| `GOVIGIA_ASSISTENTE_CHAVE` | a chave do Gemini, marcada como **Sensitive** |

No plano gratuito do Gemini, o Google pode usar e ler o que é enviado, e o serviço não pode atender quem está na União Europeia, no Reino Unido ou na Suíça ([termos](https://ai.google.dev/gemini-api/terms)). Por isso a tela pede para não escrever dados pessoais, e a IA só responde a visitantes do Brasil. Os outros usam o manual.

## 4. Receber um aviso quando a IA falhar (opcional)

Quando a IA falha, o visitante vê a decisão gravada, o manual ou o texto padrão. Para você ficar sabendo:

1. Em <https://api.slack.com/apps>, clique em **Create New App**, dê um nome e escolha o seu espaço de trabalho. No app, abra **Incoming Webhooks**, ligue **Activate Incoming Webhooks**, clique em **Add New Webhook to Workspace**, escolha o canal e clique em **Authorize**. Copie o endereço que aparece em **Webhook URLs for Your Workspace**.
2. Teste no seu computador, sem gastar IA. O programa pede o endereço e não o mostra nem guarda:

   ```
   .venv\Scripts\python -m web.aviso
   ```

3. No Vercel, crie `GOVIGIA_AVISO_URL` com o mesmo endereço, do tipo **Secret**, só em **Production**, e use **Redeploy**. Para conferir, abra o site e procure em **Logs** a frase "Aviso de falha ligado". Ela aparece quando o servidor liga.

Esse endereço vale como uma senha: quem o tem escreve no seu canal. O aviso diz onde e por que falhou, sem chave e sem o que o visitante escreveu. A mesma falha avisa uma vez a cada 6 horas. Se a cota gratuita do provedor acabar, vem um aviso por dia, dizendo que não é defeito. O limite de 10 investigações do site não gera aviso. O endereço errado também não: nesse caso, o motivo fica só nos logs do Vercel.

## Limites que importam

| O que | Limite do plano gratuito | Neste projeto |
|---|---|---|
| Tamanho do pacote Python | 500 MB | cerca de 190 MB |
| Memória | 2 GB | cerca de 115 MB |
| Tempo de cada pedido | 300 segundos | a investigação para em 220, mais a última chamada |
| Upstash Redis | 500 mil comandos por mês | poucos por visita |

Depois de um tempo sem visitas, a primeira abertura demora alguns segundos a mais, porque o servidor liga e calcula o plano do dia.

Com um domínio próprio, crie também `GOVIGIA_ENDERECO` com o endereço, sem `https://`.
