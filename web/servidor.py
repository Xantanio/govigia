"""O aplicativo web: entrega a tela, os dados e recebe as respostas."""

import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from web.ao_vivo import AoVivo, NaoPode
from web.painel import Painel
from web.visitas import HORAS, MuitasVisitas, Visita, Visitas

ESTATICO = Path(__file__).parent / "estatico"
# No Windows, o registro do sistema pode dizer que .js é texto, e o navegador recusaria a tela.
for tipo, final in (("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg")):
    mimetypes.add_type(tipo, final)
LOCAIS = ("127.0.0.1", "localhost")
COOKIE = "visita"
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


def criar_app(painel: Painel, enderecos=LOCAIS, visitas: Visitas | None = None, ao_vivo: AoVivo | None = None) -> FastAPI:
    """Com ``visitas``, o aplicativo é o do link público: cada visitante mexe só na própria cópia."""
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

    def abrir(pedido: Request) -> Visita | None:
        return visitas.abrir(pedido.cookies.get(COOKIE)) if visitas else None

    def abrir_ou_criar(pedido: Request, resposta: Response) -> Visita | None:
        visita = abrir(pedido)
        if visitas and not visita:
            try:
                visita = visitas.criar()
            except MuitasVisitas as erro:
                raise HTTPException(429, str(erro)) from erro
            seguro = pedido.url.hostname not in LOCAIS
            resposta.set_cookie(COOKIE, visita.id, max_age=HORAS * 3600, httponly=True, secure=seguro, samesite="strict")
        return visita

    # Quem ainda não respondeu nada vê sempre o mesmo: calcular uma vez basta.
    parado = painel.dados(visitas.inicial) if visitas else None

    def montar(visita: Visita | None) -> dict:
        if not visitas:
            return painel.dados()
        d = painel.dados(visita.registro) if visita else parado
        uso = {"restam": ao_vivo.restam(visita), "andamento": visita and visita.andamento} if ao_vivo else None
        return d | {"visita": {"iniciada": visita is not None, "horas": HORAS, "ao_vivo": uso}}

    @app.get("/api/painel")
    def dados(pedido: Request):
        return montar(abrir(pedido))

    @app.post("/api/decisoes/{id_}/resposta")
    def responder(id_: int, r: Resposta, pedido: Request, resposta: Response):
        visita = abrir_ou_criar(pedido, resposta)
        try:
            painel.responder(id_, r.aprovar, r.pessoa, r.motivo, visita and visita.registro)
        except ValueError as erro:
            raise HTTPException(409, str(erro)) from erro
        return montar(visita)

    if visitas:
        @app.post("/api/recomecar")
        def recomecar(pedido: Request):
            if visita := abrir(pedido):
                if visita.andamento and visita.andamento["estado"] == "rodando":
                    raise HTTPException(409, "Espere a IA terminar o caso antes de recomeçar.")
                visitas.recomecar(visita)
            return montar(visita)

    if visitas and ao_vivo:
        @app.post("/api/casos/{sku}/investigar")
        def investigar(sku: str, pedido: Request, resposta: Response):
            visita = abrir_ou_criar(pedido, resposta)
            try:
                ao_vivo.iniciar(painel, visita, sku)
            except NaoPode as erro:
                raise HTTPException(409, str(erro)) from erro
            return montar(visita)

        @app.get("/api/andamento")
        def andamento(pedido: Request):
            visita = abrir(pedido)
            return {"andamento": visita and visita.andamento}

    app.mount("/estatico", StaticFiles(directory=ESTATICO), name="estatico")
    return app
