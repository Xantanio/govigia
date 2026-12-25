"""Monta o aplicativo do link público. A chave da IA e o segredo ficam só nas variáveis do servidor."""

import os
import secrets
from collections.abc import Mapping

from fastapi import FastAPI

from agente.registro import Registro
from assistente.conversa import Assistente
from assistente.redator import Redator
from modelos import ErroDoModelo, modelo_do_assistente, modelos_do_ambiente
from web.ao_vivo import AoVivo
from web.cota import MENSAGENS, PERGUNTAS, cota_do_ambiente
from web.painel import Painel
from web.servidor import LOCAIS, criar_app
from web.visitas import Visitas


def criar_publico(painel: Painel, ambiente: Mapping[str, str] = os.environ) -> FastAPI:
    no_vercel = bool(ambiente.get("VERCEL"))
    # No Vercel, um segredo sorteado mudaria de um servidor para o outro, e as respostas se perderiam.
    segredo = ambiente.get("GOVIGIA_SEGREDO") or (None if no_vercel else secrets.token_urlsafe(32))
    if not segredo:
        print("Falta GOVIGIA_SEGREDO: a tela abre, mas ninguém consegue responder.")
    enderecos = [*LOCAIS, *(["*.vercel.app"] if no_vercel else []), *filter(None, [ambiente.get("GOVIGIA_ENDERECO")])]
    return criar_app(painel, enderecos, Visitas(Registro(painel.registro), segredo), _ao_vivo(ambiente), _assistente(ambiente), _redator(ambiente))


def _assistente(ambiente: Mapping[str, str]) -> Assistente:
    """Sem a chave ou sem como contar o uso, ele responde só pelo manual e pelas perguntas prontas."""
    modelos = modelo_do_assistente(ambiente)
    cota = cota_do_ambiente(ambiente, PERGUNTAS) if modelos else None
    if cota is None:
        print("O assistente responde só pelo manual: falta GOVIGIA_ASSISTENTE_* ou o Redis para contar o uso.")
    return Assistente(modelos, cota)


def _redator(ambiente: Mapping[str, str]) -> Redator:
    """A mesma chave do assistente, com a conta do dia separada. Sem ela, vale o texto padrão."""
    modelos = modelo_do_assistente(ambiente)
    return Redator(modelos, cota_do_ambiente(ambiente, MENSAGENS) if modelos else None)


def _ao_vivo(ambiente: Mapping[str, str]) -> AoVivo | None:
    """Sem a chave ou sem como contar o uso, o link funciona com as decisões prontas."""
    try:
        modelos = modelos_do_ambiente(ambiente, do_agente=True)
    except ErroDoModelo:
        print("Sem GOVIGIA_IA_*: a investigação ao vivo fica desligada.")
        return None
    cota = cota_do_ambiente(ambiente)
    if cota is None:
        print("Sem o Redis para contar o uso: a investigação ao vivo fica desligada.")
        return None
    return AoVivo(modelos, cota)
