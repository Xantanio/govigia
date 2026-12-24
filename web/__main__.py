"""Abre a tela do comprador no navegador. Não chama a IA.

  python -m web --demo      um dia do histórico, com respostas simuladas por regra
  python -m web             as decisões de decisoes.jsonl, criado por: python -m agente rodar

As respostas dadas na tela ficam gravadas no registro de decisões.
"""

import argparse
import re
import webbrowser
from datetime import date, timedelta
from pathlib import Path
from threading import Timer

import pandas as pd
import uvicorn

from agente.__main__ import carregar_queixas
from avaliacao.alertas import marcar
from leitor.conversas import carregar_conversas
from motor.dados import DadosInvalidos, carregar, carregar_compras
from web import demo
from web.painel import Painel
from web.servidor import criar_app

DADOS = Path("Desafio_AI-First_dados")
REGISTRO_DA_DEMO = Path("dados_limpos/decisoes_demo.jsonl")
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


def montar(args, erro) -> Painel:
    base, compras = carregar(args.estoque), carregar_compras(args.estoque)
    hoje = pd.Timestamp(args.hoje) if args.hoje else base.ultimo_dia + pd.Timedelta(days=1)
    problema = conferir_periodo(hoje.date(), args.fim, base.vendas.index[0].date(), base.ultimo_dia.date())
    if problema:
        erro(problema)
    comum = {
        "base": base, "compras": compras, "hoje": hoje, "fim": pd.Timestamp(args.fim),
        "fornecedores": nomes_dos_fornecedores(args.estoque),
    }
    if not args.demo:
        queixas = carregar_queixas(args.atendimento, args.leituras, base.skus.index) if args.leituras.exists() else None
        return Painel(**comum, registro=args.registro, queixas=queixas)
    conversas = carregar_conversas(args.atendimento)
    queixas = marcar(conversas[conversas["sku"].isin(base.skus.index)]).assign(lida=True)
    if args.recomecar:
        REGISTRO_DA_DEMO.unlink(missing_ok=True)
    REGISTRO_DA_DEMO.parent.mkdir(parents=True, exist_ok=True)
    historico = demo.preparar(base, compras, queixas, hoje, comum["fim"], REGISTRO_DA_DEMO)
    return Painel(
        **comum, registro=REGISTRO_DA_DEMO, queixas=queixas, avisos=[demo.AVISO], exemplos=demo.exemplos(hoje), historico=historico
    )


def main(argumentos=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="Usa respostas simuladas por regra")
    parser.add_argument("--recomecar", action="store_true", help="Apaga as respostas dadas na demonstração")
    parser.add_argument("--estoque", type=Path, default=DADOS / "case_estoque")
    parser.add_argument("--atendimento", type=Path, default=DADOS / "case_atendimento")
    parser.add_argument("--leituras", type=Path, default=Path("leituras.jsonl"))
    parser.add_argument("--registro", type=Path, default=Path("decisoes.jsonl"))
    parser.add_argument("--hoje", type=ler_data, help="AAAA-MM-DD. Padrão: o dia seguinte ao último dado")
    parser.add_argument("--fim", type=ler_data, default=date(2026, 12, 29))
    parser.add_argument("--porta", type=int, default=8000)
    parser.add_argument("--sem-abrir", action="store_true", help="Não abre o navegador")
    args = parser.parse_args(argumentos)
    print("Carregando os dados. Leva alguns segundos.")
    try:
        painel = montar(args, parser.error)
    except DadosInvalidos as erro:
        parser.error(str(erro))
    endereco = f"http://127.0.0.1:{args.porta}"
    print(f"Tela pronta em {endereco}. Para fechar, aperte Ctrl+C aqui.")
    if not args.sem_abrir:
        Timer(1, webbrowser.open, [endereco]).start()
    uvicorn.run(criar_app(painel), host="127.0.0.1", port=args.porta, log_level="warning")


if __name__ == "__main__":
    main()
