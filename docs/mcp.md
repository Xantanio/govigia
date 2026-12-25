# Usar no Claude Desktop (MCP)

O MCP é um padrão que deixa programas de IA usarem ferramentas de outros sistemas. O arquivo `servidor_mcp.py` oferece ao Claude Desktop quatro consultas da **Casa Aurora, a loja inventada**:

| Consulta | O que traz |
|---|---|
| `resumo` | O que espera aprovação, o orçamento, os alertas e o dinheiro parado |
| `produto` | Estoque, venda, prazo, compra e decisão de um produto |
| `lista` | Até 8 produtos: os que acabam primeiro, os parados, os que ficaram fora do orçamento e outras |
| `cenario` | O que mudaria nas compras com outro orçamento ou outra Black Friday |

São as mesmas consultas do assistente da Ajuda, com os mesmos números da tela. **Só leem:** nenhuma compra, aprova ou muda algo. O programa roda no seu computador, não faz parte do site e só abre a loja inventada, porque o que ele responde vai para a conversa com o Claude.

As decisões são as originais da demonstração. As respostas que você der na tela não aparecem aqui.

## Ligar no Windows

1. Na pasta do projeto, instale e peça a configuração:

   ```powershell
   .venv\Scripts\python -m pip install -r requirements-mcp.txt
   .venv\Scripts\python servidor_mcp.py --configurar
   ```

2. No Claude Desktop, abra **Settings > Developer > Edit Config**. Abra o arquivo `claude_desktop_config.json` no Bloco de Notas.
3. Se o arquivo estiver vazio ou só com `{}`, cole o texto inteiro. Se já tiver conteúdo, **não apague nada**: acrescente só a parte `"mcpServers"`, separada do resto por vírgula. Se já existir um `"mcpServers"`, ponha `"govigia"` dentro dele.
4. Salve e feche o Claude Desktop por completo, pelo ícone perto do relógio. Abra de novo.
5. Em uma conversa nova, clique no **+** e veja se `govigia` aparece em **Connectors**. Pergunte: "Use o govigia e me dê o resumo do dia".

O Claude pede permissão antes de usar cada consulta. Para desligar, tire o `"govigia"` do arquivo e reinicie.

**Se não aparecer:** confira se não falta vírgula ou chave no arquivo, e veja o erro em `%APPDATA%\Claude\logs\mcp-server-govigia.log`. Se você mudar a pasta do projeto de lugar, rode `--configurar` de novo.

## Perguntas para experimentar

- Qual é o resumo do dia da Casa Aurora?
- Quais produtos acabam primeiro?
- Por que a compra do sabonete de lavanda foi suspensa?
- E se o orçamento cair pela metade? O que piora?
- Aprove a compra do creme para mãos. *(Ele não consegue: só uma pessoa aprova, e na tela.)*
