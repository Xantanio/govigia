"""O aplicativo web: entrega a tela, os dados e recebe as respostas."""

import json
import mimetypes
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agente.registro import Registro
from web import cenarios
from web.ao_vivo import POR_VISITA, AoVivo
from web.cota import NaoPode
from web.painel import Painel
from web.visitas import TAMANHO_MAXIMO, SemSegredo, Visitas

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


class Visita(BaseModel):
    """O que o navegador do visitante guarda. Só vale com o selo do servidor."""

    estado: str | None = Field(default=None, max_length=TAMANHO_MAXIMO)
    troca: str | None = Field(default=None, max_length=TAMANHO_MAXIMO)


class Resposta(BaseModel):
    aprovar: bool
    pessoa: str = Field(min_length=1, max_length=80)
    motivo: str = Field(default="", max_length=500)
    estado: str | None = Field(default=None, max_length=TAMANHO_MAXIMO)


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

    @app.exception_handler(SemSegredo)
    def sem_segredo(_: Request, erro: SemSegredo):
        return JSONResponse({"detail": str(erro)}, status_code=503)

    @app.get("/")
    def inicio():
        return FileResponse(ESTATICO / "index.html")

    # Quem ainda não respondeu nada vê sempre o mesmo: calcular uma vez basta.
    parado = painel.dados(visitas.inicial) if visitas else None

    def montar(registro: Registro | None = None) -> dict:
        if not visitas:
            return painel.dados()
        estado = visitas.fechar(registro) if registro else None
        uso = {"restam": ao_vivo.cota.restam(), "por_visita": POR_VISITA} if ao_vivo else None
        return (painel.dados(registro) if estado else parado) | {"visita": {"estado": estado, "ao_vivo": uso}}

    def abrir(estado: str | None) -> Registro:
        registro = visitas.abrir(estado)
        if registro is None:
            raise HTTPException(410, "A demonstração mudou desde a sua última resposta. Recomece para continuar.")
        return registro

    @app.get("/api/painel")
    def dados():
        return montar()

    @app.get("/api/cenario")
    def cenario(
        orcamento: float | None = Query(None, ge=0, le=cenarios.orcamento_maximo(painel)),
        forca: float | None = Query(None, ge=1, le=cenarios.FORCA_MAXIMA),
        sku: str | None = Query(None, max_length=40),
    ):
        """Refaz a conta do plano. Não muda o plano, as decisões nem o registro."""
        try:
            return cenarios.simular(painel, orcamento, forca, sku)
        except ValueError as erro:
            raise HTTPException(422, str(erro)) from erro

    @app.post("/api/decisoes/{id_}/resposta")
    def responder(id_: int, r: Resposta):
        registro = abrir(r.estado) if visitas else None
        try:
            painel.responder(id_, r.aprovar, r.pessoa, r.motivo, registro)
        except ValueError as erro:
            raise HTTPException(409, str(erro)) from erro
        return montar(registro)

    if visitas:
        @app.post("/api/visita")
        def visita(v: Visita):
            """A tela do visitante, depois de recarregar a página ou de a IA terminar um caso."""
            registro = abrir(v.estado)
            trocou = visitas.trocar(registro, v.troca) if v.troca else None
            return montar(registro) | ({"trocou": trocou} if v.troca else {})

    if visitas and ao_vivo:
        @app.post("/api/casos/{sku}/investigar")
        def investigar(sku: str, v: Visita):
            """Uma linha de JSON por novidade, até a IA terminar."""
            registro = abrir(v.estado)
            visitas.selar_troca(sku, [])  # sem o segredo, para antes de gastar a cota
            try:
                novidades = ao_vivo.investigar(painel, registro, sku)
            except NaoPode as erro:
                raise HTTPException(409, str(erro)) from erro

            def linhas():
                for n in novidades:
                    if n.get("fim") == "pronto":
                        n = {"fim": "pronto", "troca": visitas.selar_troca(sku, n["decisoes"])}
                    yield json.dumps(n, ensure_ascii=False) + "\n"

            return StreamingResponse(linhas(), media_type="application/x-ndjson")

    app.mount("/estatico", StaticFiles(directory=ESTATICO), name="estatico")
    return app
