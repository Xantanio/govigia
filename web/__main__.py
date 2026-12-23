"""Gera uma página local do plano de compras sem chamar modelos de IA."""

import argparse
from pathlib import Path

from motor.dados import carregar, carregar_compras
from motor.plano import montar_plano
from web.pagina import renderizar


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pasta", type=Path, help="Pasta dos CSVs de estoque")
    parser.add_argument("--inicio", required=True, help="Data inicial, AAAA-MM-DD")
    parser.add_argument("--fim", required=True, help="Data final, AAAA-MM-DD")
    parser.add_argument("--saida", type=Path, default=Path("dados_limpos/plano.html"))
    args = parser.parse_args()
    base = carregar(args.pasta)
    compras = carregar_compras(args.pasta)
    plano = montar_plano(base, compras, args.inicio, args.fim)
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(renderizar(plano, args.inicio, args.fim), encoding="utf-8")
    print(f"Página criada em {args.saida.resolve()}")


if __name__ == "__main__":
    main()
