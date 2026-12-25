"""O aplicativo web: entrega a tela, os dados e recebe as respostas."""

import json
import mimetypes
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agente.registro import Registro
from assistente.capitulos import pagina
from assistente.consultas import Consultas
from assistente.conversa import TAMANHO_DA_PERGUNTA, Assistente
from assistente.manual import POR_ID, TOPICOS
from assistente.redator import TAMANHO_DA_MENSAGEM, Redator, limpar
from web import cenarios, planilha
from web.ao_vivo import POR_VISITA, AoVivo
from web.cota import NaoPode
from web.painel import Painel
from web.visitas import TAMANHO_MAXIMO, SemSegredo, Visitas

ESTATICO = Path(__file__).parent / "estatico"
# No Windows, o registro do sistema pode dizer que .js é texto, e o navegador recusaria a tela.
for tipo, final in (("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg")):
    mimetypes.add_type(tipo, final)
LOCAIS = ("127.0.0.1", "localhost")
PAISES_COM_IA = ("BR",)  # o plano gratuito do Gemini não pode atender a União Europeia, o Reino Unido e a Suíça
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


class Pergunta(BaseModel):
    """Uma pergunta pronta, pelo id, ou uma escrita pela pessoa."""

    topico: str | None = Field(default=None, max_length=40)
    pergunta: str = Field(default="", max_length=TAMANHO_DA_PERGUNTA)
    secao: str = Field(default="", max_length=20)
    estado: str | None = Field(default=None, max_length=TAMANHO_MAXIMO)


class Pedido(BaseModel):
    """O que vai no arquivo. Os dados saem do servidor: o navegador só diz qual lista está aberta."""

    lista: Literal["plano", "fora"] = "plano"
    chaves: list[Annotated[str, Field(max_length=80)]] | None = Field(default=None, max_length=2000)  # as investigações da tela
    fuso: int = Field(default=0, ge=-840, le=840)  # minutos a somar à hora universal
    estado: str | None = Field(default=None, max_length=TAMANHO_MAXIMO)


class Resposta(BaseModel):
    aprovar: bool
    pessoa: str = Field(min_length=1, max_length=80)
    motivo: str = Field(default="", max_length=500)
    mensagem: str | None = Field(default=None, max_length=TAMANHO_DA_MENSAGEM)  # só ao aprovar um aviso ao fornecedor
    estado: str | None = Field(default=None, max_length=TAMANHO_MAXIMO)


def criar_app(painel: Painel, enderecos=LOCAIS, visitas: Visitas | None = None, ao_vivo: AoVivo | None = None, assistente: Assistente | None = None, redator: Redator | None = None) -> FastAPI:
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

    @app.post("/api/baixar/{tela}.{formato}")
    def baixar(tela: Literal["plano", "log"], formato: Literal["xlsx", "csv"], p: Pedido):
        """O plano ou o log, com as respostas de agora. No link público, as do visitante chegam no pedido."""
        dados = painel.dados(abrir(p.estado) if visitas else None)
        em_excel = formato == planilha.EXCEL
        if tela == "log":
            abas, leia = [planilha.log(dados, p.chaves, p.fuso)], planilha.LEIA_O_LOG
        elif em_excel:
            abas, leia = [planilha.plano(dados), planilha.fora(dados)], planilha.LEIA_O_PLANO
        else:  # o CSV não tem abas: vai a lista aberta na tela
            abas, leia = [planilha.plano(dados) if p.lista == "plano" else planilha.fora(dados)], ""
        conteudo = planilha.em_excel(abas, dados, leia) if em_excel else planilha.em_csv(abas[0])
        return Response(conteudo, media_type=planilha.TIPOS[formato])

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

    assistente, redator = assistente or Assistente(), redator or Redator()

    def pode_usar(ia: Assistente | Redator, pedido: Request) -> bool:
        """Só com a loja inventada, para nenhum dado de empresa sair daqui, e só de onde o plano gratuito do provedor pode ser usado."""
        pais = pedido.headers.get("x-vercel-ip-country")  # o Vercel escreve por cima do que o visitante mandar
        return ia.tem_ia and painel.loja is not None and (visitas is None or pais in (None, *PAISES_COM_IA))

    def uso_do_assistente(pedido: Request) -> dict:
        return {"restam": assistente.cota.restam() if pode_usar(assistente, pedido) else None, "quem": assistente.quem}

    @app.get("/api/assistente")
    def perguntas_prontas(pedido: Request):
        return {
            "topicos": [{"id": t.id, "pergunta": t.pergunta, "secoes": t.secoes} for t in TOPICOS],
        } | uso_do_assistente(pedido)

    @app.get("/api/manual")
    def manual():
        return {"capitulos": pagina()}

    @app.post("/api/assistente")
    def perguntar(p: Pergunta, pedido: Request):
        """Só lê. Nada do que a pessoa perguntar muda o plano, as decisões ou o registro."""
        registro = abrir(p.estado) if visitas else None
        consultas = Consultas(painel, lambda: painel.dados(registro))
        if p.topico is not None:
            if p.topico not in POR_ID:
                raise HTTPException(404, "Pergunta desconhecida")
            r = assistente.do_manual(POR_ID[p.topico], consultas)
        elif p.pergunta.strip():
            r = assistente.responder(p.pergunta.strip(), p.secao, consultas, pode_usar(assistente, pedido))
        else:
            raise HTTPException(422, "Escreva a pergunta")
        return r | uso_do_assistente(pedido)

    @app.post("/api/decisoes/{id_}/resposta")
    def responder(id_: int, r: Resposta):
        registro = abrir(r.estado) if visitas else None
        mensagem = ""
        if r.aprovar and (aviso := painel.aviso_pendente(id_, registro)):
            mensagem = limpar(painel.rascunho(aviso)[0] if r.mensagem is None else r.mensagem)
            if not mensagem:
                raise HTTPException(422, "Escreva a mensagem ao fornecedor")
        try:
            painel.responder(id_, r.aprovar, r.pessoa, r.motivo, registro, mensagem)
        except ValueError as erro:
            raise HTTPException(409, str(erro)) from erro
        return montar(registro)

    @app.get("/api/redator")
    def uso_do_redator(pedido: Request):
        return {"restam": redator.cota.restam() if pode_usar(redator, pedido) else None, "quem": redator.quem}

    @app.post("/api/decisoes/{id_}/mensagem")
    def redigir(id_: int, v: Visita, pedido: Request):
        """Um rascunho para a pessoa revisar. Não grava, não aprova e não envia."""
        aviso = painel.aviso_pendente(id_, abrir(v.estado) if visitas else None)
        ocorrencia = painel.ocorrencia(aviso["sku"]) if aviso else None
        if ocorrencia is None:
            raise HTTPException(409, "Este aviso não está mais esperando uma mensagem")
        if not pode_usar(redator, pedido):
            raise HTTPException(409, "A IA não está disponível aqui. O texto padrão continua valendo.")
        return redator.redigir(ocorrencia, painel.produto(aviso["sku"])["fornecedor"], painel.loja["nome"]) | uso_do_redator(pedido)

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
