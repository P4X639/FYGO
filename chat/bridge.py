"""Pont de connexion chat → portail (V0.23, chantier D — DÉVELOPPÉ, NON ACTIVÉ en production).

Le compte qui écrit `/portail` dans FYGO Chat reçoit un lien de connexion au portail (http://127.0.0.1:8090) :
- l'identité vient UNIQUEMENT du jeton signé d'Open WebUI, vérifié par l'adaptateur (chat/identity.py) ; rien de ce que
  le navigateur écrit (texte, en-têtes libres, paramètres) n'est cru ;
- le lien porte un code à usage unique (fygo/webauth.py : empreinte seule en base, 120 s, supprimé dès le premier
  essai), dans le fragment `#code=` (jamais envoyé au serveur ni aux journaux d'accès) ;
- la session obtenue est étiquetée `compte:<sub>@<rôle de chat>` (identifiant Open WebUI, jamais le courriel) et reçoit un rôle de
  portail déduit du rôle de chat : le rôle du propriétaire (`chat`) → `proprietaire` ; tout autre rôle → `utilisateur`,
  sauf correspondance explicite dans `[chat.portail_roles]` (jamais `proprietaire` pour un autre compte que le
  propriétaire, même par configuration) ;
- une mission lancée depuis le chat par ce compte (`chat:<sub>`) est visible dans le portail par sa session
  (fygo/webmissions.py), et seulement elle (hors `missions.tout_lire`).

Prérequis : `[chat] identity = "jwt"` ET `[ui] auth = "session"`. Sinon, la commande explique pourquoi et ne crée rien.
"""
from __future__ import annotations

import re

COMMAND = re.compile(r"^\s*/portail\s*$", re.I)
LABEL_PREFIX = "compte:"
OWNER_PORTAL_ROLE = "proprietaire"
DEFAULT_PORTAL_ROLE = "utilisateur"


def wanted(text: str) -> bool:
    return bool(COMMAND.match(text or ""))


def portal_role(cfg, chat_role: str) -> str:
    """Rôle de portail d'un rôle de chat. Le rôle propriétaire du portail est réservé au rôle propriétaire du chat."""
    from chat.identity import OWNER_ROLE
    if chat_role == OWNER_ROLE:
        return OWNER_PORTAL_ROLE
    mapped = str((cfg.get("chat.portail_roles", {}) or {}).get(chat_role) or DEFAULT_PORTAL_ROLE)
    return DEFAULT_PORTAL_ROLE if mapped == OWNER_PORTAL_ROLE else mapped


def label_of(user: str, chat_role: str) -> str:
    """Étiquette de session « compte:<sub>@<rôle de chat> » (fygo/webauth.py, bridged) ; jamais le courriel."""
    return LABEL_PREFIX + re.sub(r"[^A-Za-z0-9._-]", "", user)[:36] + "@" + re.sub(r"[^A-Za-z0-9._-]", "", chat_role)[:16]


def answer(adapter, text: str) -> str:
    """Réponse à `/portail` (le texte complet de la réponse du chat)."""
    from fygo.webauth import WebAuth
    s, who = adapter.system, adapter.who()
    cfg = s.cfg
    port = int(cfg.get("ui.port", 8090) or 8090)
    if str(cfg.get("chat.identity", "off")) != "jwt" or not who.user:
        return (f"Le portail FYGO est à l'adresse http://127.0.0.1:{port}. L'identité par compte n'est pas activée : "
                "aucun lien de connexion personnel n'est produit.")
    auth = WebAuth(cfg, s.store, port)
    if auth.mode != "session":
        return (f"Le portail FYGO est à l'adresse http://127.0.0.1:{port}, sans connexion (`[ui] auth = \"off\"`) : "
                "aucun lien de connexion personnel n'est nécessaire.")
    role = portal_role(cfg, who.role)
    if role not in auth.roles:
        s.store.event("pont_portail", {"by": who.tag, "refus": f"rôle de portail inconnu : {role}"}, actor="chat")
        return "Aucun rôle de portail ne correspond à votre compte : demandez au propriétaire de FYGO."
    code = auth.new_code(role, label_of(who.user, who.role), ttl=int(cfg.get("chat.portail_session_s", 4 * 3600) or 4 * 3600))
    s.store.event("pont_portail", {"by": who.tag, "role_chat": who.role, "role_portail": role}, actor="chat")
    return (f"Lien de connexion au portail, **valable 2 minutes et une seule fois** :\n\n"
            f"http://127.0.0.1:{port}/connexion#code={code}\n\n"
            f"Rôle dans le portail : `{role}`. Ne transmettez pas ce lien.")
