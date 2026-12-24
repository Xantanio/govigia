"""Entrada do Vercel: a loja inventada, em um link aberto. No computador, use: python -m web --publico"""

import tempfile
from pathlib import Path

from web.__main__ import leitor_de_argumentos, montar
from web.publico import criar_publico

leitor = leitor_de_argumentos()
# No Vercel, só a pasta temporária aceita gravação.
registro = Path(tempfile.mkdtemp()) / "decisoes.jsonl"
app = criar_publico(montar(leitor.parse_args(["--demo", "--registro", str(registro)]), leitor.error))
