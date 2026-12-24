"""Roda o comprador e responde às aprovações. Todas as ações são simuladas.

  python -m agente rodar <pasta case_estoque> --atendimento <pasta> --leituras leituras.jsonl
  python -m agente rodar <pasta case_estoque> --sem-ia
  python -m agente pendentes
  python -m agente aprovar 12 --por "Nome"
  python -m agente recusar 12 --por "Nome"

As decisões ficam em decisoes.jsonl. Rodar de novo no mesmo dia não repete compras.
"""

import argparse
import os
import sys
from pathlib import Path

import pandas as pd

from agente.registro import AGUARDANDO, Registro
from agente.rotina import MAXIMO_DE_CASOS, MAXIMO_DE_LIQUIDACOES, trabalhar
from leitor.conversas import carregar_conversas
from leitor.leitura import Memoria, recuperar
from modelos import ErroDoModelo, modelos_do_ambiente
from motor.dados import carregar, carregar_compras
from motor.parametros import carregar_parametros


def reais(valor: float) -> str:
    return "R$ " + f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


def descrever(d: dict) -> str:
    detalhes = ", ".join(f"{c}={v}" for c, v in d["parametros"].items() if c != "mensagem")
    valor = f" {reais(d['valor'])}" if d["valor"] else ""
    linhas = [f"[{d['id']}] {d['sku']} {d['tipo']}{f' ({detalhes})' if detalhes else ''}{valor}: {d['status']}"]
    linhas += [f"      motivo: {m}" for m in d["motivos"]]
    if d.get("origem") == "agente" and d["justificativa"]:
        linhas.append(f"      agente: {d['justificativa']}")
    if e := d.get("estimativa"):
        linhas.append(
            f"      estimativa, comparada a manter o preço: de {reais(e['ganho_fraca'])} a {reais(e['ganho_forte'])}, "
            "conforme a reação dos clientes. É suposição, não previsão."
        )
        if e["ganho_com_25"] is not None:
            linhas.append(f"      com 25%, o único desconto que já aconteceu: cerca de {reais(e['ganho_com_25'])}")
    if "mensagem" in d["parametros"]:
        linhas.append(f"      mensagem: {d['parametros']['mensagem']}")
    return "\n".join(linhas)


def carregar_queixas(pasta: Path, leituras: Path, skus: pd.Index) -> pd.DataFrame:
    """Junta as conversas às leituras já guardadas. Não chama a IA."""
    if not leituras.exists():
        sys.exit(f"Não achei {leituras}. Gere com: python -m leitor <case_atendimento> <case_estoque>")
    conversas = carregar_conversas(pasta)
    conversas = conversas[conversas["sku"].isin(skus)]
    nomes = [os.environ.get(v) for v in ("GOVIGIA_IA_MODELO", "GOVIGIA_IA_MODELO_RESERVA")]
    lidas = recuperar(conversas["texto"], [n for n in nomes if n], Memoria(leituras))
    if not lidas["lida"].any():
        sys.exit("Nenhuma conversa tem leitura guardada para os modelos em GOVIGIA_IA_MODELO")
    return conversas.join(lidas.set_index(conversas.index))


def rodar(args) -> None:
    base = carregar(args.pasta)
    hoje = pd.Timestamp(args.hoje) if args.hoje else base.ultimo_dia + pd.Timedelta(days=1)
    try:
        modelos = [] if args.sem_ia else modelos_do_ambiente(do_agente=True)
    except ErroDoModelo as erro:
        sys.exit(f"{erro}. Ou use --sem-ia para seguir só com as regras.")
    queixas = None
    if args.atendimento:
        queixas = carregar_queixas(args.atendimento, args.leituras, base.skus.index)
    r = trabalhar(
        base, carregar_compras(args.pasta), hoje, args.fim, modelos, Registro(args.registro), queixas, carregar_parametros(args.pasta),
        maximo_de_casos=args.casos, maximo_de_liquidacoes=args.liquidacoes,
    )
    regra = [d for d in r.decisoes if d["origem"] == "regra" and d["tipo"] == "comprar"]
    liquidar = [d for d in r.decisoes if d["origem"] == "regra" and d["tipo"] == "liquidar"]
    print(f"Dia {hoje:%d/%m/%Y}")
    if queixas is None:
        print("Reclamações não lidas: nenhuma compra sai sem aprovação. Use --atendimento e --leituras.")
    elif not queixas["lida"].all():
        print(f"Atenção: {(~queixas['lida']).sum()} conversas sem leitura.")
    for status in ("executada", AGUARDANDO):
        grupo = [d for d in regra if d["status"] == status]
        print(f"Por regra, {status}: {len(grupo)} compras, {reais(sum(d['valor'] for d in grupo))}")
    for sku, motivo in r.barradas:
        print(f"Barrada: {sku}, {motivo}")
    for d in r.decisoes:
        if d["origem"] == "agente":
            print(descrever(d))
    if not r.parados.empty:
        print(f"Estoque parado: {len(r.parados)} produtos, {reais(r.parados['valor_parado'].sum())}")
        for acao, grupo in r.parados.groupby("acao"):
            print(f"  {acao}: {len(grupo)} produtos, {reais(grupo['valor_parado'].sum())}")
        if queixas is None:
            print("  Sem ler as reclamações, nenhuma liquidação é proposta.")
        for d in liquidar:
            print(descrever(d))
    if r.aviso:
        print(r.aviso)
    if r.na_fila:
        print(f"Na fila, sem compra até alguém investigar: {len(r.na_fila)} produtos")


def main(argumentos: list[str]) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    comandos = parser.add_subparsers(dest="comando", required=True)
    r = comandos.add_parser("rodar")
    r.add_argument("pasta", type=Path, help="Pasta dos CSVs de estoque")
    r.add_argument("--atendimento", type=Path, help="Pasta dos CSVs de atendimento")
    r.add_argument("--leituras", type=Path, default=Path("leituras.jsonl"))
    r.add_argument("--hoje", help="AAAA-MM-DD. Padrão: o dia seguinte ao último dado")
    r.add_argument("--fim", default="2026-12-29")
    r.add_argument("--casos", type=int, default=MAXIMO_DE_CASOS, help="Máximo de casos para o agente")
    r.add_argument("--liquidacoes", type=int, default=MAXIMO_DE_LIQUIDACOES, help="Máximo de liquidações novas para aprovar")
    r.add_argument("--sem-ia", action="store_true")
    outros = [r, comandos.add_parser("pendentes")]
    for nome in ("aprovar", "recusar"):
        c = comandos.add_parser(nome)
        c.add_argument("id", type=int)
        c.add_argument("--estoque", type=Path, default=Path("Desafio_AI-First_dados/case_estoque"), help="Pasta com o orçamento, em parametros.json")
        c.add_argument("--por", required=True, help="Quem está respondendo")
        c.add_argument("--motivo", default="", help="Por que aprovou ou recusou")
        outros.append(c)
    for c in outros:
        c.add_argument("--registro", type=Path, default=Path("decisoes.jsonl"))
    args = parser.parse_args(argumentos)

    if args.comando == "rodar":
        return rodar(args)
    registro = Registro(args.registro)
    if args.comando == "pendentes":
        for d in registro.itens(status=(AGUARDANDO,)):
            print(descrever(d))
        return None
    try:
        print(descrever(registro.responder(args.id, args.comando == "aprovar", args.por, carregar_parametros(args.estoque).orcamento, args.motivo)))
    except ValueError as erro:
        sys.exit(str(erro))


if __name__ == "__main__":
    main(sys.argv[1:])
