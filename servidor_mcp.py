"""Servidor MCP: liga a loja inventada ao Claude Desktop, ou a outro programa que fale MCP. Só leitura.

Oferece as mesmas consultas do assistente da Ajuda (``assistente.consultas``). Roda só neste computador e não
faz parte do site. Não há como apontar para outros dados: o que for consultado vai para o programa que perguntou.

  python servidor_mcp.py --configurar   mostra o que colar na configuração do Claude Desktop
  python servidor_mcp.py                é assim que o Claude Desktop o inicia
"""

import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from assistente.consultas import DESCRICOES, LISTAS, Consultas
from avaliacao.assistente import montar_loja
from ferramentas import ErroDeFerramenta

NOME = "govigia"
INSTRUCOES = """Consultas do GoVigIA, um sistema de compras de estoque, sobre a Casa Aurora. A loja, os produtos e os números são inventados.
As consultas só leem. Nada aqui compra, aprova, recusa ou muda o plano. Para responder a uma decisão, a pessoa usa a tela do GoVigIA, na seção "Precisa de você".
Todo número da resposta deve vir de uma consulta. Diga que ganhos, faltas e cenários são estimativas."""
CENARIO = DESCRICOES["cenario"]["argumentos"]
Valor = float | None


def criar(consultas: Consultas) -> MCPServer:
    servidor = MCPServer(NOME, title="GoVigIA: Casa Aurora (loja inventada)", instructions=INSTRUCOES, log_level="WARNING")

    def oferecer(titulo: str, explicacao: str):
        leitura = ToolAnnotations(title=titulo, read_only_hint=True, open_world_hint=False)
        return servidor.tool(title=titulo, description=explicacao, annotations=leitura, structured_output=False)

    def fazer(consulta: str, /, **argumentos) -> str:
        try:
            r = consultas.fazer(consulta, argumentos)
        except ErroDeFerramenta as erro:
            raise ToolError(str(erro)) from None
        return "\n".join([f"{r['titulo']} (loja inventada)", *(f"- {f['rotulo']}: {f['valor']}" for f in r["fatos"])])

    @oferecer("Resumo do dia", f"Os {DESCRICOES['resumo']['faz']}.")
    def resumo() -> str:
        return fazer("resumo")

    @oferecer("Consultar um produto", f"Mostra {DESCRICOES['produto']['faz']}. Se o nome servir para vários, lista todos.")
    def produto(nome: Annotated[str, Field(description=DESCRICOES["produto"]["argumentos"]["nome"], max_length=100)]) -> str:
        return fazer("produto", nome=nome)

    @oferecer("Listar produtos", f"Mostra {DESCRICOES['lista']['faz']}.")
    def lista(quais: Annotated[Literal[*LISTAS], Field(description="; ".join(f"{n}: {o_que}" for n, o_que in LISTAS.items()))]) -> str:
        return fazer("lista", quais=quais)

    @oferecer("Simular um cenário", "Refaz o plano de compras com outro orçamento, outra Black Friday ou os dois, e compara com o atual. Não muda o plano. Use só os argumentos que mudam.")
    def cenario(
        orcamento: Annotated[Valor, Field(ge=0, description=CENARIO["orcamento"])] = None,
        orcamento_em_porcento: Annotated[Valor, Field(ge=0, description=CENARIO["orcamento_em_porcento"])] = None,
        black_friday_em_porcento: Annotated[Valor, Field(ge=0, description=CENARIO["black_friday_em_porcento"])] = None,
    ) -> str:
        return fazer("cenario", orcamento=orcamento, orcamento_em_porcento=orcamento_em_porcento, black_friday_em_porcento=black_friday_em_porcento)

    return servidor


def configuracao() -> str:
    """O texto para um arquivo vazio e o trecho para um que já tem conteúdo.

    Com os caminhos completos: o Claude Desktop não inicia o programa na pasta do projeto.
    """
    inteiro = json.dumps({"mcpServers": {NOME: {"command": sys.executable, "args": [str(Path(__file__).resolve())]}}}, indent=2, ensure_ascii=False)
    trecho = inteiro.removeprefix("{\n").removesuffix("\n}") + ","
    return f"""Feche o Claude Desktop por completo antes de editar o arquivo.

SE O ARQUIVO JÁ TEM CONTEÚDO, cole este trecho logo depois da primeira chave, com a vírgula do final:

{trecho}

SE O ARQUIVO ESTÁ VAZIO OU SÓ COM {{}}, troque tudo por este texto:

{inteiro}"""


def main() -> None:
    if sys.argv[1:] == ["--configurar"]:
        print(configuracao())
        return
    if sys.argv[1:]:
        sys.exit(__doc__)
    with redirect_stdout(sys.stderr):  # a saída normal é a conversa com o Claude: um aviso solto a quebraria
        painel = montar_loja()
    criar(Consultas(painel, painel.dados)).run()


if __name__ == "__main__":
    main()
