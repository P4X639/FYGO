"""Expurgation des secrets et données personnelles avant tout stockage, affichage ou export (V0.18).

Appliquée à chaque message de journal retenu par la surveillance, puis une seconde fois à l'export. Un faux positif
(texte masqué à tort) est préféré à une fuite : en cas de doute, la valeur est remplacée par « [masqué] ».
"""
from __future__ import annotations

import re

MASK = "[masqué]"
_PATTERNS = [
    # en-têtes et cookies
    (re.compile(r"(?i)\b(authorization|proxy-authorization)\s*[:=]\s*(bearer|basic|token)?\s*[^\s,;\"']+"), r"\1: " + MASK),
    (re.compile(r"(?i)\b(set-cookie|cookie)\s*[:=]\s*[^\n]+"), r"\1: " + MASK),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"), "Bearer " + MASK),
    # clés nommées : api_key=…, token: …, password=…, secret…, csrf…, session…
    (re.compile(r"(?i)\b([\w-]*(?:api[_-]?key|apikey|token|passwd|password|mot[_ -]de[_ -]passe|secret|csrf|session[_-]?id|"
                r"client[_-]?secret|private[_-]?key)[\w-]*)(\"?\s*[:=]\s*\"?)(?!\d+(?:[\s\"',;&}]|$))([^\s\"',;&}]+)"), r"\1\2" + MASK),
    # formats de jetons connus
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"), MASK),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}"), MASK),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{16,}"), MASK),
    (re.compile(r"\bhf_[A-Za-z0-9]{16,}"), MASK),
    (re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{8,}"), MASK),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), MASK),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), MASK),        # JWT
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)", re.S), MASK),
    # identifiants dans une URL et paramètres sensibles de requête
    (re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@"), r"\1" + MASK + "@"),
    (re.compile(r"(?i)([?&](?:key|token|code|sig|signature|auth|access_token|password)=)[^&\s]+"), r"\1" + MASK),
    # données personnelles : adresses électroniques
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[courriel masqué]"),
    # longues chaînes hexadécimales ou base64 isolées (clés, empreintes de session) : 32 caractères ou plus
    (re.compile(r"\b[A-Fa-f0-9]{32,}\b"), MASK),
    (re.compile(r"(?<![A-Za-z0-9/_.-])[A-Za-z0-9+/]{40,}={0,2}(?![A-Za-z0-9/_.-])"), MASK),
]


def redact(text: str | None, limit: int = 400) -> str:
    """Texte expurgé et borné. Jamais d'exception : une entrée non textuelle est convertie."""
    if text is None:
        return ""
    s = str(text)
    for rx, rep in _PATTERNS:
        s = rx.sub(rep, s)
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", s)
    return s if len(s) <= limit else s[: limit - 1] + "…"


def redact_obj(obj, limit: int = 400):
    """Expurgation récursive (export JSON) : clés sensibles vidées, textes expurgés."""
    if isinstance(obj, dict):
        return {k: (MASK if re.search(r"(?i)key|token|password|secret|cookie|csrf", str(k)) and isinstance(v, str) and v
                    else redact_obj(v, limit)) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact_obj(v, limit) for v in obj]
    if isinstance(obj, str):
        return redact(obj, limit)
    return obj
