"""Gera a página do comprador: decisões registradas e plano de compras. Não chama a IA.

As decisões vêm do arquivo criado por ``python -m agente rodar``. Sem ele, a página mostra só o plano.
"""

import argparse
import re
from datetime import date, timedelta
from pathlib import Path

from agente.registro import Registro
from motor.dados import carregar, carregar_compras
from motor.plano import montar_plano
from web.pagina import renderizar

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


def main(argumentos=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pasta", type=Path, help="Pasta dos CSVs de estoque")
    parser.add_argument("--inicio", type=ler_data, required=True, help="Data inicial, AAAA-MM-DD")
    parser.add_argument("--fim", type=ler_data, required=True, help="Data final, AAAA-MM-DD")
    parser.add_argument("--saida", type=Path, default=Path("dados_limpos/plano.html"))
    parser.add_argument("--registro", type=Path, default=Path("decisoes.jsonl"), help="Decisões do agente")
    args = parser.parse_args(argumentos)
    base = carregar(args.pasta)
    problema = conferir_periodo(args.inicio, args.fim, base.vendas.index[0].date(), base.ultimo_dia.date())
    if problema:
        parser.error(problema)
    compras = carregar_compras(args.pasta)
    plano = montar_plano(base, compras, args.inicio, args.fim)
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    decisoes = Registro(args.registro).itens() if args.registro.exists() else None
    args.saida.write_text(renderizar(plano, args.inicio, args.fim, decisoes), encoding="utf-8")
    if decisoes is None:
        print(f"Não achei {args.registro}. A página mostra só o plano.")
    print(f"Página criada em {args.saida.resolve()}")


if __name__ == "__main__":
    main()
