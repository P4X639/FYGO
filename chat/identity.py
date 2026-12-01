"""Identité de l'utilisateur de FYGO Chat (lot G, V0.8 — préparé, **désactivé par défaut**).

Open WebUI 0.13 peut transmettre à l'adaptateur l'utilisateur qui pose la question dans un jeton signé
(`ENABLE_FORWARD_USER_INFO_HEADERS=true` + `FORWARD_USER_INFO_HEADER_JWT_SECRET` → en-tête `X-OpenWebUI-User-Jwt`, HS256,
valable 300 s). L'adaptateur le vérifie ici (bibliothèque standard seulement) et associe le compte à un **rôle Guardian**
de chat, qui fixe ses bases (`[knowledge.access]`) et ses outils (`[guardian.roles]`).

Configuration (`fygo.toml`) :
    [chat]
    identity = "off"          # "jwt" : identité signée exigée sur chaque requête de conversation
    default_role = ""         # rôle d'un compte non listé ; vide = compte non listé refusé
    [chat.users]              # identifiant Open WebUI (courriel, en minuscules) → rôle
    "personne@exemple.org" = "chat-lecteur"

Règles de sûreté : un rôle de compte commence par « chat », n'a que des risques de chat (`kb`, `mcp`, `media`,
`missions`), et figure **explicitement** dans `[knowledge.access]` (sans quoi Guardian lui ouvrirait toutes les bases).
Sinon : refusé. Sans identité (`identity = "off"`), tout se passe comme avant : un seul utilisateur, rôle `chat`.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path

HEADER = "X-OpenWebUI-User-Jwt"
CHAT_RISKS = {"kb", "mcp", "media", "missions"}
OWNER_ROLE = "chat"            # rôle historique : l'unique utilisateur quand l'identité est désactivée
OWUI_ISSUER = "open-webui"
LOCAL_ISSUER = "fygo-local"    # scripts locaux de validation (19/11) : émetteur qu'Open WebUI ne produit jamais
LOCAL_SUB = "fygo-local"
LOCAL_EMAIL = "fygo-local@fygo.local"
LOCAL_TTL = 120
MAX_LIFETIME = 3600            # durée de vie maximale admise d'un jeton (Open WebUI : 300 s) : au-delà, rejeu trop long


@dataclass(frozen=True)
class Principal:
    role: str
    user: str = ""              # identifiant Open WebUI (stable, non personnel) ; vide sans identité
    email: str = ""
    owui_role: str = ""

    @property
    def tag(self) -> str:
        """Marque enregistrée dans le journal : identifiant interne, jamais le courriel."""
        return self.user or "local"


ANONYMOUS = Principal(OWNER_ROLE)


class IdentityError(PermissionError):
    """`sub` : identifiant Open WebUI quand le jeton est AUTHENTIQUE mais le compte refusé (compte retiré, rôle invalide) —
    l'adaptateur révoque alors les sessions de portail de ce compte (V0.24). Vide si le jeton lui-même est refusé."""
    def __init__(self, msg: str, sub: str = ""):
        super().__init__(msg)
        self.sub = sub


def _b64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def verify(token: str, secret: str, now: float | None = None, leeway: int = 30, issuers: tuple = (OWUI_ISSUER,)) -> dict:
    """Vérifie un jeton HS256 (signature, algorithme, émetteur, expiration, date d'effet, durée de vie). Lève IdentityError sinon."""
    try:
        head, body, sig = token.split(".")
        h = json.loads(_b64(head))
        p = json.loads(_b64(body))
        given = _b64(sig)
    except (ValueError, json.JSONDecodeError, RecursionError):
        raise IdentityError("identité illisible")
    if not isinstance(h, dict) or not isinstance(p, dict):
        raise IdentityError("identité illisible")
    if h.get("alg") != "HS256":
        raise IdentityError("algorithme d'identité refusé")
    good = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(good, given):
        raise IdentityError("signature d'identité invalide")
    t = time.time() if now is None else now
    if p.get("iss") not in issuers or not p.get("sub") or not _num(p.get("exp")) or p["exp"] + leeway < t:
        raise IdentityError("identité expirée ou incomplète")
    for claim in ("iat", "nbf"):                   # facultatifs, mais vérifiés s'ils sont présents
        if claim in p and (not _num(p[claim]) or p[claim] - leeway > t):
            raise IdentityError("identité pas encore valable")
    if p["exp"] - t > MAX_LIFETIME + leeway or (_num(p.get("iat")) and p["exp"] - p["iat"] > MAX_LIFETIME):
        raise IdentityError("durée de vie de l'identité excessive")
    return p


def load_secret(data_dir: Path) -> str:
    """Secret partagé avec Open WebUI : var/chat-identity-key (600), créé au premier besoin, jamais journalisé."""
    import secrets
    from chat import cle
    return cle.charger(data_dir / "chat-identity-key", lambda: secrets.token_hex(32), cle.IDENTITE)


def check_role(cfg, role: str) -> None:
    """Un rôle de compte ne peut pas devenir une porte vers les droits des agents."""
    risks = set(cfg.get(f"guardian.roles.{role}", []) or [])
    if not role.startswith("chat") or cfg.get(f"guardian.roles.{role}") is None:
        raise IdentityError(f"rôle de chat inconnu : {role}")
    if risks - CHAT_RISKS:
        raise IdentityError(f"le rôle {role} porte des droits hors du chat : {', '.join(sorted(risks - CHAT_RISKS))}")
    if role != OWNER_ROLE and role not in (cfg.get("knowledge.access", {}) or {}):
        raise IdentityError(f"le rôle {role} doit figurer explicitement dans [knowledge.access]")


def principal(cfg, headers, secret: str | None) -> Principal:
    """Utilisateur de la requête. Sans identité configurée : l'utilisateur unique historique."""
    if str(cfg.get("chat.identity", "off")) != "jwt":
        return ANONYMOUS
    get_all = getattr(headers, "get_all", None)
    if get_all and len(get_all(HEADER) or []) > 1:
        raise IdentityError("identité transmise plusieurs fois")
    token = (headers.get(HEADER) or "").strip()
    if not token or not secret:
        raise IdentityError("identité de l'utilisateur absente (Open WebUI doit transmettre un jeton signé)")
    p = verify(token, secret, issuers=(OWUI_ISSUER, LOCAL_ISSUER))
    email = str(p.get("email") or "").strip().lower()
    if p["iss"] == LOCAL_ISSUER:                    # script local : seule identité possible, rôle du propriétaire
        if p.get("sub") != LOCAL_SUB or email != LOCAL_EMAIL:
            raise IdentityError("identité locale invalide")
        return Principal(role=OWNER_ROLE, user=LOCAL_SUB, email=LOCAL_EMAIL, owui_role="local")
    if email == LOCAL_EMAIL or p.get("sub") == LOCAL_SUB:   # un compte Open WebUI ne peut pas se faire passer pour un script local
        raise IdentityError("identité réservée aux scripts locaux")
    users = {str(k).lower(): v for k, v in (cfg.get("chat.users", {}) or {}).items()}
    role = users.get(email) or str(cfg.get("chat.default_role", "") or "")
    if not role:
        raise IdentityError("compte sans accès à FYGO (absent de [chat.users])", sub=str(p["sub"]))
    try:
        check_role(cfg, role)
    except IdentityError as e:
        raise IdentityError(str(e), sub=str(p["sub"]))
    return Principal(role=role, user=str(p["sub"]), email=email, owui_role=str(p.get("role") or ""))


def local_headers(cfg=None, now: float | None = None) -> dict:
    """En-tête d'identité des scripts LOCAUX qui appellent l'adaptateur directement (validations, audits), quand
    `[chat] identity = "jwt"` ; vide sinon (production actuelle : rien ne change). Jeton HS256 de 120 s, émetteur
    `fygo-local` (jamais produit par Open WebUI), signé avec var/chat-identity-key — le même niveau de confiance que la
    clé de l'adaptateur (fichiers 600 du compte compte-dev). Le secret n'est jamais créé ici : absent → erreur claire.
    À appeler à CHAQUE requête (le jeton expire)."""
    if cfg is None:
        from fygo.config import Config
        cfg = Config()
    if str(cfg.get("chat.identity", "off")) != "jwt":
        return {}
    f = cfg.path("data", "var") / "chat-identity-key"
    from chat import cle
    try:
        secret = cle.lire(f, cle.IDENTITE)
    except FileNotFoundError:
        raise IdentityError("var/chat-identity-key absent : l'adaptateur doit d'abord démarrer avec [chat] identity = \"jwt\"") from None
    except cle.CleInvalide as e:
        raise IdentityError(str(e)) from None
    t = int(time.time() if now is None else now)
    enc = lambda d: base64.urlsafe_b64encode(json.dumps(d, separators=(",", ":")).encode()).rstrip(b"=").decode()
    head = enc({"alg": "HS256", "typ": "JWT"})
    body = enc({"iss": LOCAL_ISSUER, "sub": LOCAL_SUB, "email": LOCAL_EMAIL, "iat": t, "exp": t + LOCAL_TTL})
    sig = base64.urlsafe_b64encode(hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
    return {HEADER: f"{head}.{body}.{sig}"}
