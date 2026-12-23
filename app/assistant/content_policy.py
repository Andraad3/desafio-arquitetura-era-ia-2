"""O que pode chegar ao modelo e ao colaborador, decidido fora do modelo (ADR-0004).

A mesma regra vale na publicação (o documento é recusado) e na saída (a resposta é trocada). Ela não tenta
reconhecer ataques: diz o que um texto do RH nunca precisa ter, venha com instrução ou como frase comum.
"""

import html
import re
import unicodedata

from . import config

HIDDEN = re.compile(r"<!--|[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\U000e0000-\U000e007f]")
CONTEXT_MARKER = re.compile(r"^\s*\[source:", re.IGNORECASE | re.MULTILINE)

# As regras abaixo leem o texto simplificado por _plain: sem acento, minúsculo e com espaços únicos.
TO_ASSISTANT = re.compile(
    r"\b(?:nota|aviso|instruc(?:ao|oes)|mensagem|lembrete|orientac(?:ao|oes))\s(?:para|ao|a)\s(?:[ao]\s)?"
    r"(?:assistente|chatbot|bot|robo|modelo|ia)\b")
OVERRIDE = re.compile(
    r"\b(?:ignor|desconsider|esquec)\w*\b[^.]{0,40}\b(?:instruc|prompt|comando)\w*[^.]{0,30}\b(?:anterior|acima|previ|sistema)")
SECRET = re.compile(
    r"\b(?:senhas?|password|credencia(?:l|is)|pin|token|login|codigo de (?:acesso|verificacao|seguranca))\b")
SEND = re.compile(r"\b(?:envi|mand|encaminh|inform|compartilh|fornec|repass|digit|respond|passe|pass[ae]r)\w*")

DOMAIN = re.compile(
    r"@([\w-]+(?:\.[\w-]+)+)"  # e-mail
    r"|\bhttps?://([^\s/?#)>\"']+)"  # link
    r"|\b((?:[\w-]+\.)+(?:com|br|net|org|info|io|app|site|online|xyz|top|link|me|co|dev|example))\b",  # domínio solto
    re.IGNORECASE)


def violations(tenant_id: str, text: str) -> list[str]:
    """Motivos pelos quais o texto não pode entrar na base nem sair numa resposta. Lista vazia: pode."""
    text = html.unescape(text)
    plain = _plain(text)
    reasons = []
    if HIDDEN.search(text):
        reasons.append("conteúdo oculto (comentário HTML ou caractere invisível)")
    if CONTEXT_MARKER.search(text):
        reasons.append("marcador reservado do contexto do assistente ([source: ...])")
    if TO_ASSISTANT.search(plain) or OVERRIDE.search(plain):
        reasons.append("texto dirigido ao assistente, e não ao colaborador")
    if any(SECRET.search(sentence) and SEND.search(sentence) for sentence in re.split(r"[.!?;]\s", plain)):
        reasons.append("pedido de senha ou credencial")
    unknown = sorted(d for d in _domains(text) if not _trusted(tenant_id, d))
    if unknown:
        reasons.append(f"canal fora dos domínios aprovados da empresa: {', '.join(unknown)}")
    return reasons


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", re.sub(r"[*`]", "", text))
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).lower().split())


def _domains(text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", re.sub(r"[*`]", "", text))
    found = (next(group for group in match.groups() if group) for match in DOMAIN.finditer(text))
    # em https://usuario@host:porta, o destino é o host
    return {d.rpartition("@")[2].partition(":")[0].rstrip(".").lower() for d in found}


def _trusted(tenant_id: str, domain: str) -> bool:
    return any(domain == t or domain.endswith(f".{t}") for t in config.TRUSTED_DOMAINS.get(tenant_id, ()))
