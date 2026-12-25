"""Abre a tela do comprador no navegador. Só a Ajuda e a mensagem ao fornecedor podem chamar a IA, se houver GOVIGIA_ASSISTENTE_*.

  python -m web --demo      a Casa Aurora, uma loja inventada, com as decisões já prontas
  python -m web --publico   a mesma loja, para um link aberto: cada visitante tem a própria cópia
  python -m web             as decisões de decisoes.jsonl, criado por: python -m agente rodar

As respostas dadas na tela ficam gravadas no registro de decisões.
"""

import argparse
import os
import re
import webbrowser
from datetime import date, timedelta
from pathlib import Path
from threading import Timer

import pandas as pd
import uvicorn

import loja
from agente.__main__ import carregar_queixas
from assistente.conversa import Assistente
from assistente.redator import Redator
from avaliacao.alertas import marcar
from leitor.conversas import carregar_conversas
from modelos import modelo_do_assistente
from motor.dados import DadosInvalidos, carregar, carregar_compras
from motor.parametros import carregar_parametros
from web import demo
from web.cota import MENSAGENS, PERGUNTAS, CotaLocal
from web.painel import Painel
from web.publico import criar_publico
from web.servidor import criar_app

DADOS = Path("Desafio_AI-First_dados")
REGISTRO_DA_DEMO = Path("dados_limpos/decisoes_da_loja.jsonl")
REGISTRO_DA_IA = REGISTRO_DA_DEMO.with_name("decisoes_da_loja_ia.jsonl")  # separado: um registro simulado antigo não pode passar por decisão da IA
FOLGA_DIAS = 7  # depois disso, o último estoque conhecido já está velho demais para o plano


def ler_data(texto):
    """Só aceita AAAA-MM-DD: em outros formatos, dia e mês podem ser trocados sem aviso."""
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", texto):
        try:
            return date.fromisoformat(texto)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(f"data inválida: {texto}. Use AAAA-MM-DD, por exemplo 2026-10-01")


def conferir_periodo(inicio, fim, primeiro_dia, ultimo_dia):
    """Devolve o problema do período, ou ``None`` se ele puder ser usado."""
    if fim < inicio:
        return "a data final vem antes da inicial"
    # O plano parte do último estoque conhecido antes do início.
    if not primeiro_dia < inicio <= ultimo_dia + timedelta(days=FOLGA_DIAS):
        return (
            f"a data inicial precisa ficar entre {primeiro_dia + timedelta(days=1)} e "
            f"{ultimo_dia + timedelta(days=FOLGA_DIAS)}, conforme os dados de estoque"
        )
    return None


def nomes_dos_fornecedores(pasta: Path) -> dict[str, str]:
    """O arquivo é opcional. Sem ele, a tela mostra o código."""
    arquivo = pasta / "fornecedores.csv"
    return dict(pd.read_csv(arquivo)[["fornecedor", "nome_fornecedor"]].values) if arquivo.exists() else {}


def emails_dos_fornecedores(pasta: Path) -> dict[str, str]:
    """Só para a tela mostrar. O comprador e a IA não recebem o endereço."""
    arquivo = pasta / "fornecedores.csv"
    tabela = pd.read_csv(arquivo) if arquivo.exists() else pd.DataFrame()
    return dict(tabela[["fornecedor", "email"]].dropna().values) if "email" in tabela else {}


def preparar_demo(args, base, compras, hoje, fim) -> dict:
    """As queixas, as decisões e o rodapé da demonstração, com a loja inventada ou com outra pasta."""
    da_loja = args.atendimento == loja.DADOS / "atendimento"
    if da_loja:
        queixas, lidas_pela_ia = loja.queixas()
    else:
        conversas = carregar_conversas(args.atendimento)
        queixas, lidas_pela_ia = marcar(conversas[conversas["sku"].isin(base.skus.index)]).assign(lida=True), False
    gravadas = loja.DECISOES if lidas_pela_ia and loja.DECISOES.exists() else None
    if args.recomecar:
        args.registro.unlink(missing_ok=True)
    args.registro.parent.mkdir(parents=True, exist_ok=True)
    historico, exemplos = demo.preparar(
        base, compras, queixas, hoje, fim, args.registro, gravadas,
        outra_data=not da_loja,  # a loja inventada já tem um alerta no dia
        p=carregar_parametros(args.estoque),
    )
    aviso = demo.AVISO_GRAVADAS if gravadas else demo.AVISO
    if da_loja:  # cada caso da loja já tem título e resposta certa
        return {"queixas": queixas, "rodape": f"Loja e dados fictícios. {aviso}", "gabarito": loja.CASOS, "loja": {"nome": loja.NOME}}
    return {"queixas": queixas, "rodape": aviso, "exemplos": exemplos, "historico": historico}


def montar(args, erro) -> Painel:
    padrao = (loja.DADOS / "estoque", loja.DADOS / "atendimento") if args.demo else (DADOS / "case_estoque", DADOS / "case_atendimento")
    args.estoque, args.atendimento = args.estoque or padrao[0], args.atendimento or padrao[1]
    args.registro = args.registro or ((REGISTRO_DA_IA if loja.DECISOES.exists() else REGISTRO_DA_DEMO) if args.demo else Path("decisoes.jsonl"))
    base, compras = carregar(args.estoque), carregar_compras(args.estoque)
    hoje = pd.Timestamp(args.hoje) if args.hoje else base.ultimo_dia + pd.Timedelta(days=1)
    problema = conferir_periodo(hoje.date(), args.fim, base.vendas.index[0].date(), base.ultimo_dia.date())
    if problema:
        erro(problema)
    comum = {
        "base": base, "compras": compras, "hoje": hoje, "fim": pd.Timestamp(args.fim),
        "fornecedores": nomes_dos_fornecedores(args.estoque), "emails": emails_dos_fornecedores(args.estoque), "parametros": carregar_parametros(args.estoque),
        "registro": args.registro,
    }
    if not args.demo:
        queixas = carregar_queixas(args.atendimento, args.leituras, base.skus.index) if args.leituras.exists() else None
        return Painel(**comum, queixas=queixas)
    return Painel(**comum, **preparar_demo(args, base, compras, hoje, comum["fim"]))


def leitor_de_argumentos() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="Abre a loja inventada")
    parser.add_argument("--publico", action="store_true", help="Abre a loja inventada para um link aberto")
    parser.add_argument("--recomecar", action="store_true", help="Apaga as respostas dadas na demonstração")
    parser.add_argument("--estoque", type=Path, help="Pasta dos CSVs de estoque")
    parser.add_argument("--atendimento", type=Path, help="Pasta dos CSVs de atendimento")
    parser.add_argument("--leituras", type=Path, default=Path("leituras.jsonl"))
    parser.add_argument("--registro", type=Path, help="Onde ficam as decisões e as respostas")
    parser.add_argument("--hoje", type=ler_data, help="AAAA-MM-DD. Padrão: o dia seguinte ao último dado")
    parser.add_argument("--fim", type=ler_data, default=date(2026, 12, 29))
    parser.add_argument("--porta", type=int, default=int(os.environ.get("PORT", 8000)))
    parser.add_argument("--sem-abrir", action="store_true", help="Não abre o navegador")
    return parser


def main(argumentos=None):
    parser = leitor_de_argumentos()
    args = parser.parse_args(argumentos)
    if args.publico:
        if args.estoque or args.atendimento or args.registro:
            parser.error("--publico mostra só a loja inventada. Tire --estoque, --atendimento e --registro")
        args.demo = args.recomecar = True
    print("Carregando os dados. Leva alguns segundos.")
    try:
        painel = montar(args, parser.error)
    except DadosInvalidos as erro:
        parser.error(str(erro))
    if args.publico:
        print(f"Link público na porta {args.porta}")
        return uvicorn.run(criar_publico(painel), host="0.0.0.0", port=args.porta, log_level="warning")
    endereco = f"http://127.0.0.1:{args.porta}"
    print(f"Tela pronta em {endereco}. Para fechar, aperte Ctrl+C aqui.")
    if not args.sem_abrir:
        Timer(1, webbrowser.open, [endereco]).start()
    modelos = modelo_do_assistente()
    assistente = Assistente(modelos, CotaLocal(regra=PERGUNTAS)) if modelos else None
    redator = Redator(modelos, CotaLocal(regra=MENSAGENS)) if modelos else None
    uvicorn.run(criar_app(painel, assistente=assistente, redator=redator), host="127.0.0.1", port=args.porta, log_level="warning")


if __name__ == "__main__":
    main()
