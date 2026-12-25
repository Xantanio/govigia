"""Tira dados pessoais do texto antes de ele sair para a IA.

Nome e endereço só saem quando há uma pista clara, como "me chamo" ou "Rua ..., 120". Esconder toda palavra com
maiúscula levaria junto produto, marca e defeito, que é o que o leitor procura. Por isso ainda passam: nome solto na
frase, sobrenome em minúsculas, endereço sem o tipo da rua, cidade, RG e números escritos por extenso.
"""

import re

SEPARADOR = "\x1e"  # entre duas mensagens do cliente: o nome no fim de uma não se junta ao começo da outra

_NOME = r"[A-ZÀ-Ý][a-zà-ÿ']+(?: (?:d[aeo]s? )?[A-ZÀ-Ý][a-zà-ÿ']+){0,4}"
_RUA = r"(?:rua|r\.|avenida|av\b\.?|alameda|travessa|rodovia|estrada|praça)"
# Palavras que mostram que a frase seguiu: "jogaram na rua e o frasco quebrou, 3 cacos" não é endereço.
_NAO_E_RUA = r"(?:e|o|a|os|as|que|por|com|sem|em|no|na|um|uma|mas|porque|durante|há|faz|meu|minha|não|para|pra|veio|chegou)\b"
_MEDIDA = r"(?! ?(?:dias?|horas?|h|min\w*|semanas?|m[eê]s(?:es)?|anos?|vezes|ml|l|litros?|g|kg|cm|mm|reais|unidades?|pessoas?|peças?|%)(?!\w))"
_COMPLEMENTO = r"(?:,? (?:apto\.?|apartamento|ap\.?|bloco|bl\.?|casa|sala) ?\w{1,4}\b)*"

# A ordem importa: do formato mais específico para o mais geral.
REGRAS = [
    (re.compile(r"\S+@\S+\.\w+"), "[EMAIL]"),
    (re.compile(r"\bG[BC]\d{7}\b"), "[PEDIDO]"),
    (re.compile(r"(?<!\d)\d{4}[\s.-]?\d{4}[\s.-]?\d{4}[\s.-]?\d{4}(?!\d)"), "[CARTAO]"),
    (re.compile(r"(?<!\d)\d{3}[\s.-]{0,3}\d{3}[\s.-]{0,3}\d{3}[\s./-]{1,3}\d{2}(?!\d)"), "[CPF]"),
    (re.compile(r"(?:\+?55\s*)?(?:\(\d{2}\)|(?<!\d)\d{2})\s*9?\d{4}[\s.-]?\d{4}(?!\d)"), "[TELEFONE]"),
    (re.compile(r"(?<!\d)\d{2}\.?\d{3}-\d{3}(?!\d)"), "[CEP]"),
    (re.compile(r"(?<!\d)\d{2}/\d{2}(?:/\d{2,4})?(?!\d)"), "[DATA]"),
    (re.compile(r"\d{8,}"), "[NUMERO]"),
    # Com número, o endereço pode estar em minúsculas. Sem número, só com o nome da rua em maiúscula.
    (re.compile(rf"\b{_RUA}(?: (?!{_NAO_E_RUA})[^\W\d][\w'.]*){{1,6}},? (?:n[º°o.]{{0,2}} ?|número )?\d{{1,5}}\b{_MEDIDA}{_COMPLEMENTO}", re.I), "[ENDERECO]"),
    (re.compile(rf"\b(?i:{_RUA}) (?:(?:d[aeo]s?) )?{_NOME}"), "[ENDERECO]"),
    (re.compile(r"\b(?:quadra|qd\.?) ?\w{1,4},? (?:lote|lt\.?) ?\w{1,4}\b", re.I), "[ENDERECO]"),  # "lote" sozinho é o do produto
    (re.compile(r"\b(?:apto\.?|apartamento) ?\d{1,5}\b", re.I), "[ENDERECO]"),
    (re.compile(rf"\b((?i:bairro)(?: d[aeo]s?)?:? ){_NOME}"), r"\1[ENDERECO]"),
    # Quem diz o próprio nome pode escrever em minúsculas: aí sai só a primeira palavra.
    (re.compile(rf"\b((?i:me chamo|meu nome(?: completo)? (?:é|eh)|(?:meu )?nome(?: completo)?:) (?:[ao] )?)(?:{_NOME}|[^\W\d]+)"), r"\1[NOME]"),
    (re.compile(rf"\b((?i:sou|aqui é|quem fala é|em nome d[eoa]|no nome d[eoa]) (?:[ao] )?)(?!Al[ée]rgic|Client|Consumidor){_NOME}"), r"\1[NOME]"),
    (re.compile(rf"\b((?i:sra?\.|senhora?|dona|atendente|(?:minha|meu) (?:m[ãa]e|pai|filh[ao]|irmã|irmão|espos[ao]|marido|namorad[ao]|amig[ao]|vizinh[ao])),? (?:[ao] )?){_NOME}"), r"\1[NOME]"),
    # Assinatura no fim da mensagem.
    (re.compile(rf"\b((?i:obrigad[ao]|grat[ao]|att\.?|atenciosamente|abraços?)(?:,| -)? ?\n? ?){_NOME}(?=[ .!]*(?:{SEPARADOR}|\n|$))"), r"\1[NOME]"),
]


def mascarar(texto: str) -> str:
    for formato, marca in REGRAS:
        texto = formato.sub(marca, texto)
    return texto
