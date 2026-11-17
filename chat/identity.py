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
import time
from dataclasses import dataclass
from pathlib import Path

HEADER = "X-OpenWebUI-User-Jwt"
CHAT_RISKS = {"kb", "mcp", "media", "missions"}
OWNER_ROLE = "chat"            # rôle historique : l'unique utilisateur quand l'identité est désactivée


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
    pass


def _b64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def verify(token: str, secret: str, now: float | None = None, leeway: int = 30) -> dict:
    """Vérifie un jeton HS256 (signature, algorithme, émetteur, expiration). Lève IdentityError sinon."""
    try:
        head, body, sig = token.split(".")
        h = json.loads(_b64(head))
        p = json.loads(_b64(body))
        given = _b64(sig)
    except (ValueError, json.JSONDecodeError):
        raise IdentityError("identité illisible")
    if h.get("alg") != "HS256":
        raise IdentityError("algorithme d'identité refusé")
    good = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(good, given):
        raise IdentityError("signature d'identité invalide")
    t = time.time() if now is None else now
    if p.get("iss") != "open-webui" or not p.get("sub") or not isinstance(p.get("exp"), (int, float)) or p["exp"] + leeway < t:
        raise IdentityError("identité expirée ou incomplète")
    return p


def load_secret(data_dir: Path) -> str:
    """Secret partagé avec Open WebUI : var/chat-identity-key (600), créé au premier besoin, jamais journalisé."""
    import secrets
    p = data_dir / "chat-identity-key"
    if not p.exists():
        p.write_text(secrets.token_hex(32))
        p.chmod(0o600)
    return p.read_text().strip()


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
    token = (headers.get(HEADER) or "").strip()
    if not token or not secret:
        raise IdentityError("identité de l'utilisateur absente (Open WebUI doit transmettre un jeton signé)")
    p = verify(token, secret)
    email = str(p.get("email") or "").strip().lower()
    users = {str(k).lower(): v for k, v in (cfg.get("chat.users", {}) or {}).items()}
    role = users.get(email) or str(cfg.get("chat.default_role", "") or "")
    if not role:
        raise IdentityError("compte sans accès à FYGO (absent de [chat.users])")
    check_role(cfg, role)
    return Principal(role=role, user=str(p["sub"]), email=email, owui_role=str(p.get("role") or ""))
