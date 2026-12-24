"""O aplicativo web: entrega a tela, os dados e recebe as respostas."""

import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from web.painel import Painel

ESTATICO = Path(__file__).parent / "estatico"
# No Windows, o registro do sistema pode dizer que .js é texto, e o navegador recusaria a tela.
for tipo, final in (("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg")):
    mimetypes.add_type(tipo, final)
LOCAIS = ("127.0.0.1", "localhost")
SEGURANCA = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class Resposta(BaseModel):
    aprovar: bool
    pessoa: str = Field(min_length=1, max_length=80)
    motivo: str = Field(default="", max_length=500)


def criar_app(painel: Painel, enderecos=LOCAIS) -> FastAPI:
    app = FastAPI(title="GoVigIA", docs_url=None, redoc_url=None, openapi_url=None)
    # Sem isto, outro site aberto no navegador poderia se passar por este endereço.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(enderecos))

    @app.middleware("http")
    async def proteger(pedido: Request, seguir):
        origem = pedido.headers.get("origin")
        if pedido.method != "GET" and origem and origem.split("://")[-1] != pedido.headers.get("host"):
            return JSONResponse({"detail": "Pedido vindo de outro site"}, status_code=403)
        resposta = await seguir(pedido)
        resposta.headers.update(SEGURANCA)
        return resposta

    @app.get("/")
    def inicio():
        return FileResponse(ESTATICO / "index.html")

    @app.get("/api/painel")
    def dados():
        return painel.dados()

    @app.post("/api/decisoes/{id_}/resposta")
    def responder(id_: int, r: Resposta):
        try:
            painel.responder(id_, r.aprovar, r.pessoa, r.motivo)
        except ValueError as erro:
            raise HTTPException(409, str(erro)) from erro
        return painel.dados()

    app.mount("/estatico", StaticFiles(directory=ESTATICO), name="estatico")
    return app
