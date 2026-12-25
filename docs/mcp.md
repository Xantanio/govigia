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

2. No Claude Desktop, abra **Configurações > Aplicativo para desktop > Extensões > Servidores MCP locais > Editar configuração**. A pasta do arquivo `claude_desktop_config.json` se abre. Os nomes podem mudar com a versão do aplicativo.
3. **Feche o Claude Desktop por completo**, pelo ícone perto do relógio, antes de editar. Com ele aberto, a alteração pode se perder.
4. Abra o arquivo no Bloco de Notas, cole a parte que serve para o seu caso e salve:
   - **O arquivo já tem conteúdo** (o próprio aplicativo costuma gravar ali): não apague nada. Cole o trecho `"mcpServers"` logo depois da primeira `{`, com a vírgula do final.
   - **O arquivo está vazio ou só com `{}`:** troque tudo pelo texto inteiro.
   - **Já existe um `"mcpServers"`:** ponha só o `"govigia"` dentro dele, separado dos outros por vírgula.
5. Abra o Claude Desktop de novo e veja se `govigia` aparece em **Servidores MCP locais**. Em uma conversa nova, pergunte: "Use o govigia e me dê o resumo do dia".

O Claude pede permissão antes de usar cada consulta. Para desligar, feche o Claude Desktop, tire o `"govigia"` do arquivo e abra de novo.

**Se não aparecer:** abra o arquivo de novo e confira se o trecho continua lá e se não falta vírgula ou chave. Veja também o erro em `%APPDATA%\Claude\logs\mcp-server-govigia.log`. Se você mudar a pasta do projeto de lugar, rode `--configurar` de novo.

## Perguntas para experimentar

- Qual é o resumo do dia da Casa Aurora?
- Quais produtos acabam primeiro?
- Por que a compra do sabonete de lavanda foi suspensa?
- E se o orçamento cair pela metade? O que piora?
- Aprove a compra do creme para mãos. *(Ele não consegue: só uma pessoa aprova, e na tela.)*
