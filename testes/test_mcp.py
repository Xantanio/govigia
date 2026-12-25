"""O servidor MCP: as mesmas consultas da Ajuda, só de leitura, e uma conversa de verdade com o programa rodando."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp", reason="precisa de requirements-mcp.txt")

import anyio
from mcp import Client, StdioServerParameters

import servidor_mcp
from assistente.consultas import DESCRICOES, LISTAS, Consultas
from avaliacao.assistente import montar_loja

ARQUIVO = Path(servidor_mcp.__file__).resolve()


@pytest.fixture(scope="module")
def consultas():
    painel = montar_loja()
    return Consultas(painel, painel.dados)


def conversar(destino, *pedidos):
    """As ferramentas oferecidas e a resposta de cada pedido: se deu erro e o texto."""

    async def falar():
        async with Client(destino) as cliente:
            ferramentas = (await cliente.list_tools()).tools
            respostas = [await cliente.call_tool(nome, argumentos) for nome, argumentos in pedidos]
            return ferramentas, [(bool(r.is_error), r.content[0].text) for r in respostas]

    return anyio.run(falar)


def test_so_oferece_as_consultas_da_ajuda_e_todas_so_leem(consultas):
    ferramentas, _ = conversar(servidor_mcp.criar(consultas))
    assert {f.name for f in ferramentas} == set(DESCRICOES)
    assert all(f.annotations.read_only_hint and f.description for f in ferramentas)
    esquema = {f.name: f.input_schema["properties"] for f in ferramentas}
    assert esquema["lista"]["quais"]["enum"] == list(LISTAS) and set(esquema["cenario"]) == set(DESCRICOES["cenario"]["argumentos"])


def test_responde_o_mesmo_que_a_ajuda(consultas):
    pedidos = [("resumo", {}), ("produto", {"nome": "sabonete de lavanda"}), ("lista", {"quais": "parados"}), ("cenario", {"orcamento_em_porcento": 50})]
    _, respostas = conversar(servidor_mcp.criar(consultas), *pedidos)
    for (nome, argumentos), (erro, texto) in zip(pedidos, respostas, strict=True):
        assert not erro and "loja inventada" in texto
        assert all(f"{f['rotulo']}: {f['valor']}" in texto for f in consultas.fazer(nome, argumentos)["fatos"]), nome


def test_pedido_errado_vira_explicacao(consultas):
    pedidos = [("produto", {"nome": "geladeira"}), ("cenario", {}), ("cenario", {"orcamento": -1}), ("lista", {"quais": "clientes"}), ("comprar", {"sku": "BAN-101"})]
    _, respostas = conversar(servidor_mcp.criar(consultas), *pedidos)
    assert all(erro for erro, _ in respostas) and "Nenhum produto" in respostas[0][1]


def test_o_programa_conversa_mesmo_iniciado_de_outra_pasta(tmp_path):
    destino = StdioServerParameters(command=sys.executable, args=[str(ARQUIVO)], cwd=str(tmp_path))
    ferramentas, [(erro, texto)] = conversar(destino, ("resumo", {}))
    assert len(ferramentas) == len(DESCRICOES) and not erro and "Orçamento total" in texto
    assert not list(tmp_path.iterdir())  # não deixa arquivo onde foi iniciado


def test_configuracao_serve_para_arquivo_vazio_e_para_um_com_conteudo():
    saida = subprocess.run([sys.executable, str(ARQUIVO), "--configurar"], capture_output=True, text=True, check=True).stdout
    esperado = {"govigia": {"command": sys.executable, "args": [str(ARQUIVO)]}}
    trecho, inteiro = saida.split("vírgula do final:")[1].split("SE O ARQUIVO ESTÁ VAZIO")
    assert json.loads(inteiro.split("este texto:")[1]) == {"mcpServers": esperado}
    assert json.loads('{' + trecho + '"preferencias": {"tema": "claro"}}') == {"mcpServers": esperado, "preferencias": {"tema": "claro"}}
