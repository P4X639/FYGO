"""Identité et droits de l'interface web fygo-ui (V0.9) — voir docs/SECURITE-WEB.md.

Trois défenses toujours actives, quel que soit le mode : en-tête Host de boucle locale (rebinding DNS), en-tête Origin des
écritures, JSON obligatoire. En mode `[ui] auth = "session"` : session obtenue par un code à usage unique produit en ligne
de commande, cookie HttpOnly SameSite=Strict, jeton anti-falsification, rôle → permissions, expiration, révocation.
Les actions sensibles exigent en plus `[ui] actions = true` (désactivées par défaut) et une confirmation propre à l'action.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

PERMISSIONS = {"missions.lire", "missions.tout_lire", "missions.proposer", "missions.annuler", "missions.reprendre", "missions.suspendre", "missions.approuver",
               "import.lire", "import.deposer",
               "import.indexer", "veille.ecrire", "supervision.lire", "signalement.ecrire"}   # V0.28 : signaler une anomalie
DEFAULT_ROLES = {
    "proprietaire": sorted(PERMISSIONS),
    "utilisateur": ["missions.lire", "missions.proposer", "import.lire", "import.deposer", "signalement.ecrire"],
    "test": ["missions.lire", "missions.tout_lire", "import.lire", "supervision.lire"],
}
CODE_TTL = 120
COOKIE = "fygo_session"          # préfixe : le nom réel porte le port de l'instance (les cookies ne sont pas isolés par port)
# en-têtes dont une seconde occurrence rendrait la décision ambiguë (le premier contrôlé, un autre utilisé ailleurs)
UNIQUE_HEADERS = ("Host", "Origin", "Referer", "Cookie", "X-FYGO-CSRF", "Content-Type", "Content-Length", "Authorization")
SCHEMA = """
CREATE TABLE IF NOT EXISTS web_codes(hash TEXT PRIMARY KEY, role TEXT NOT NULL, label TEXT NOT NULL, ttl INTEGER NOT NULL,
  expires REAL NOT NULL);
CREATE TABLE IF NOT EXISTS web_sessions(id INTEGER PRIMARY KEY, hash TEXT UNIQUE NOT NULL, role TEXT NOT NULL, label TEXT NOT NULL,
  created REAL NOT NULL, expires REAL NOT NULL, revoked REAL);
"""


class AuthError(Exception):
    def __init__(self, code: int, reason: str):
        super().__init__(reason)
        self.code, self.reason = code, reason


@dataclass(frozen=True)
class Session:
    id: int
    role: str
    label: str
    expires: float
    perms: frozenset = field(default_factory=frozenset)
    csrf: str = ""

    def can(self, perm: str) -> bool:
        return perm in self.perms


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class WebAuth:
    def __init__(self, cfg, store, port: int):
        self.store, self.port = store, port
        self.mode = str(cfg.get("ui.auth", "off") or "off")
        if self.mode not in ("off", "session"):
            raise ValueError(f"[ui] auth : valeur inconnue {self.mode!r} (off | session)")
        self.actions = bool(cfg.get("ui.actions", False))
        self.ttl = int(cfg.get("ui.session_ttl_s", 8 * 3600))
        roles = cfg.get("ui.roles", None) or DEFAULT_ROLES
        bad = {r: sorted(set(p) - PERMISSIONS) for r, p in roles.items() if set(p) - PERMISSIONS}
        if bad or set(roles) - set(DEFAULT_ROLES):
            raise ValueError(f"[ui.roles] invalide : rôles connus {sorted(DEFAULT_ROLES)}, permissions inconnues {bad}")
        self.roles = {r: frozenset(p) for r, p in roles.items()}
        with store.lock:
            store.db.executescript(SCHEMA)
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
        self.origins = {f"http://{h}" for h in self.hosts}
        self.cookie_name = f"{COOKIE}_{port}"
        self.cfg = cfg

    def set_cookie(self, token: str, ttl: int) -> str:
        return set_cookie(token, ttl, self.cookie_name)

    # --- défenses permanentes -------------------------------------------------------------
    def check_host(self, headers) -> None:
        if (headers.get("Host") or "").lower() not in self.hosts:
            raise AuthError(421, "en-tête Host hors de la boucle locale")

    def check_unique(self, headers) -> None:
        get_all = getattr(headers, "get_all", None)
        for h in UNIQUE_HEADERS if get_all else ():
            if len(get_all(h) or []) > 1:
                raise AuthError(400, f"en-tête {h} répété")

    def check_origin(self, headers) -> None:
        o = headers.get("Origin")
        if o is not None and o.lower() not in self.origins:
            raise AuthError(403, "origine étrangère")
        ref = headers.get("Referer")
        if o is None and ref is not None:            # navigateur ancien ou requête sans Origin : la page d'origine fait foi
            try:
                u = urlsplit(ref)
                origin = f"{u.scheme}://{u.netloc}".lower()
            except ValueError:
                origin = ""
            if origin not in self.origins:
                raise AuthError(403, "page d'origine étrangère (Referer)")

    # --- codes et sessions ---------------------------------------------------------------
    def new_code(self, role: str, label: str = "", ttl: int | None = None) -> str:
        """Code à usage unique (ligne de commande du compte FYGO). Seule son empreinte est stockée."""
        if role not in self.roles:
            raise ValueError(f"rôle inconnu : {role} (connus : {', '.join(sorted(self.roles))})")
        code = secrets.token_urlsafe(24)
        now = time.time()
        self.store.execute("DELETE FROM web_codes WHERE expires<?", (now,))
        self.store.execute("INSERT INTO web_codes VALUES(?,?,?,?,?)", (_h(code), role, label[:60] or role, int(ttl or self.ttl), now + CODE_TTL))
        self.store.event("ui_code", {"role": role, "label": label[:60]}, actor="webauth")
        return code

    def redeem(self, code: str) -> tuple[str, Session]:
        """Échange un code contre une session. Le code est supprimé avant toute vérification : un seul essai par code."""
        if not isinstance(code, str) or not 10 <= len(code) <= 100:
            raise AuthError(400, "code mal formé")
        h, now = _h(code), time.time()
        with self.store.lock:
            row = self.store.rows("SELECT * FROM web_codes WHERE hash=?", (h,))
            self.store.execute("DELETE FROM web_codes WHERE hash=?", (h,))
        if not row or row[0]["expires"] < now:
            raise AuthError(401, "code inconnu, déjà utilisé ou expiré")
        r = row[0]
        token = secrets.token_urlsafe(32)
        cur = self.store.execute("INSERT INTO web_sessions(hash, role, label, created, expires) VALUES(?,?,?,?,?)",
                                 (_h(token), r["role"], r["label"], now, now + r["ttl"]))
        self.store.event("ui_login", {"session": cur.lastrowid, "role": r["role"], "label": r["label"]}, actor="webauth")
        return token, self._session(cur.lastrowid, r["role"], r["label"], now + r["ttl"], token)

    def _session(self, sid, role, label, expires, token) -> Session:
        return Session(sid, role, label, expires, self.roles.get(role, frozenset()),
                       hmac.new(token.encode(), b"fygo-csrf", hashlib.sha256).hexdigest())

    def session(self, headers) -> Session | None:
        token = cookie(headers.get("Cookie") or "", self.cookie_name)
        if not token or len(token) > 100:
            return None
        r = self.store.rows("SELECT * FROM web_sessions WHERE hash=?", (_h(token),))
        if not r or r[0]["revoked"] or r[0]["expires"] < time.time() or r[0]["role"] not in self.roles:
            return None
        r = r[0]
        if not self._bridge_valid(r["label"]):
            return None
        return self._session(r["id"], r["role"], r["label"], r["expires"], token)

    def _bridge_valid(self, label: str) -> bool:
        """V0.24 : une session ouverte par le pont du chat ne vaut que tant que l'identité par compte est active et que son rôle
        de chat existe encore (rôle retiré de la configuration → session sans effet, dès le redémarrage du portail)."""
        b = _parse_bridged(label)
        if b is None:
            return True
        cfg = self.cfg
        if str(cfg.get("chat.identity", "off") or "off") != "jwt":
            return False
        role = b[1]                 # propriétaire « chat », ou rôle « chat… » de [guardian.roles] explicite dans [knowledge.access]
        if cfg.get(f"guardian.roles.{role}") is None:
            return False
        return role == "chat" or (role.startswith("chat") and role in (cfg.get("knowledge.access", {}) or {}))

    def revoke_account(self, sub: str) -> int:
        return revoke_account(self.store, sub)

    def revoke(self, sid: int | None = None) -> int:
        now = time.time()
        if sid is None:
            n = self.store.execute("UPDATE web_sessions SET revoked=? WHERE revoked IS NULL", (now,)).rowcount
        else:
            n = self.store.execute("UPDATE web_sessions SET revoked=? WHERE id=? AND revoked IS NULL", (now, sid)).rowcount
        self.store.event("ui_logout", {"session": sid if sid is not None else "toutes", "revoquees": n}, actor="webauth")
        return n

    def sessions(self) -> list[dict]:
        now = time.time()
        return [{"id": r["id"], "role": r["role"], "label": r["label"], "creee": time.strftime("%Y-%m-%d %H:%M", time.localtime(r["created"])),
                 "etat": "révoquée" if r["revoked"] else "expirée" if r["expires"] < now else "active",
                 "expire": time.strftime("%Y-%m-%d %H:%M", time.localtime(r["expires"]))}
                for r in self.store.rows("SELECT * FROM web_sessions ORDER BY id DESC LIMIT 50")]

    # --- décisions ------------------------------------------------------------------------
    def read(self, headers, perm: str) -> Session | None:
        """Lecture : libre en mode « off » (comportement existant), session + permission en mode « session »."""
        if self.mode == "off":
            return None
        s = self.session(headers)
        if s is None:
            raise AuthError(401, "session requise")
        if not s.can(perm):
            raise AuthError(403, f"permission « {perm} » absente du rôle {s.role}")
        return s

    def write(self, headers, perm: str, actions_required: bool = True) -> Session:
        """Action sensible : actions activées, session, permission, jeton anti-falsification (en plus de Host, Origin, JSON).
        `actions_required=False` : écriture qui existait avant l'identité web (veille), soumise aux mêmes contrôles de session
        mais pas à `[ui] actions`."""
        if self.mode != "session" or (actions_required and not self.actions):
            raise AuthError(403, "actions web désactivées : identité par session non activée (docs/SECURITE-WEB.md)")
        s = self.session(headers)
        if s is None:
            raise AuthError(401, "session requise")
        if not s.can(perm):
            raise AuthError(403, f"permission « {perm} » absente du rôle {s.role}")
        if not hmac.compare_digest(headers.get("X-FYGO-CSRF") or "", s.csrf):
            raise AuthError(403, "jeton anti-falsification absent ou faux")
        return s

    def refused(self, path: str, err: AuthError, session: Session | None = None) -> None:
        # chemin sans la chaîne de requête : un secret glissé dans l'URL ne doit jamais atteindre le journal
        self.store.event("ui_refused", {"chemin": path.split("?", 1)[0].split("#", 1)[0][:120], "code": err.code, "raison": err.reason[:160],
                                        "role": session.role if session else None}, actor="webauth")

    def describe(self, headers) -> dict:
        s = self.session(headers) if self.mode == "session" else None
        return {"mode": self.mode, "actions": self.actions and self.mode == "session", "connecte": s is not None,
                "role": s.role if s else None, "label": s.label if s else None, "permissions": sorted(s.perms) if s else [],
                "csrf": s.csrf if s else None, "expire": s.expires if s else None}


def _parse_bridged(lab: str) -> tuple[str, str] | None:
    if not lab.startswith("compte:") or "@" not in lab:
        return None
    sub, _, role = lab[len("compte:"):].partition("@")
    return (sub, role) if sub and role else None


def bridged(session) -> tuple[str, str] | None:
    """V0.23 : (identifiant Open WebUI, rôle de chat) d'une session ouverte par le pont du chat (chat/bridge.py), étiquette
    « compte:<sub>@<rôle> » posée par l'adaptateur après vérification du jeton d'Open WebUI. None sinon."""
    return _parse_bridged(getattr(session, "label", "") or "")


def revoke_account(store, sub: str) -> int:
    """V0.24 : révoque toutes les sessions de portail ouvertes par le pont pour ce compte Open WebUI (identifiant `sub`,
    jamais le courriel). Appelé par `fygo ui-logout --compte SUB` et par l'adaptateur quand un compte perd son accès."""
    import re
    sub = re.sub(r"[^A-Za-z0-9._-]", "", sub or "")[:36]
    if not sub:
        return 0
    with store.lock:
        rows = store.rows("SELECT id, label FROM web_sessions WHERE revoked IS NULL") if _has_sessions(store) else []
        ids = [r["id"] for r in rows if (_parse_bridged(r["label"]) or ("", ""))[0] == sub]
        for i in ids:
            store.execute("UPDATE web_sessions SET revoked=? WHERE id=?", (time.time(), i))
    if ids:
        store.event("ui_logout", {"compte": sub, "revoquees": len(ids)}, actor="webauth")
    return len(ids)


def _has_sessions(store) -> bool:
    return bool(store.rows("SELECT name FROM sqlite_master WHERE type='table' AND name='web_sessions'"))


def bases_of(cfg, session) -> set | None:
    """Bases lisibles ou alimentables dans le portail par cette session : None = toutes (identité désactivée, propriétaire,
    session de la ligne de commande) ; sinon celles du rôle de chat ([knowledge.access], explicite par construction)."""
    if session is None or session.can("missions.tout_lire"):
        return None
    b = bridged(session)
    if b is None:
        return None
    return set((cfg.get("knowledge.access", {}) or {}).get(b[1], []) or [])


def check_base(cfg, session, base: str) -> None:
    allowed = bases_of(cfg, session)
    if allowed is not None and "*" not in allowed and base not in allowed:
        raise AuthError(403, f"base « {base} » hors des droits de ce compte")


def cookie(header: str, name: str) -> str | None:
    """Valeur du cookie `name` ; None s'il est absent ou présent plusieurs fois (cookie injecté depuis un autre port)."""
    found = [v for k, _, v in (part.strip().partition("=") for part in header.split(";")) if k == name]
    return found[0] if len(found) == 1 else None


def is_json(ctype: str | None) -> bool:
    """Type exact `application/json` (paramètres admis) : « text/plain; application/json » échappe à la pré-vérification CORS."""
    return (ctype or "").split(";", 1)[0].strip().lower() == "application/json"


def set_cookie(token: str, ttl: int, name: str = COOKIE) -> str:
    return f"{name}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max(0, int(ttl))}"
