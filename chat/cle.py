"""Clés locales de l'adaptateur (`var/chat-adapter-key`, `var/chat-identity-key`) : lecture stricte, refus par défaut.

Absente : une clé aléatoire forte est créée d'un seul coup (jamais de fichier vide visible, même après une coupure) ; les
anciens accès sont donc refusés. Vide, trop courte, mal formée, trop répétitive, illisible, lien symbolique, d'un autre
compte ou accessible à d'autres : `CleInvalide`, l'adaptateur ne démarre pas. Aucun message ne contient la valeur."""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
from pathlib import Path

ADAPTATEUR = re.compile(r"[A-Za-z0-9_-]{43,128}")        # secrets.token_urlsafe(32) : 43 caractères
IDENTITE = re.compile(r"[0-9a-f]{64}")                    # secrets.token_hex(32)
DISTINCTS, MAX_OCTETS = 8, 1024
EX_CONFIG = 78                                            # code de sortie : pas de relance en boucle (unité systemd)


class CleInvalide(RuntimeError):
    """Clé inutilisable : refus de démarrer."""


def conforme(cle, motif: re.Pattern = ADAPTATEUR) -> bool:
    return isinstance(cle, str) and bool(motif.fullmatch(cle)) and len(set(cle)) >= DISTINCTS


def registre() -> Path:
    """Empreintes SHA-256 des clés révoquées : HORS de `var/` et du dépôt, pour survivre à une restauration. Aucune clé."""
    return Path(os.environ.get("FYGO_CLES_REVOQUEES") or "~/.local/share/fygo/cles-revoquees.txt").expanduser()


def empreinte(cle: str) -> str:
    return hashlib.sha256(cle.encode()).hexdigest()


def revoquees() -> frozenset:
    """Empreintes révoquées. Registre absent : ensemble vide. Registre présent mais douteux : refus de démarrer."""
    try:
        fd = os.open(registre(), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        return frozenset()
    except OSError as e:
        raise CleInvalide(f"registre des clés révoquées illisible ({type(e).__name__})") from None
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o022:
        os.close(fd)
        raise CleInvalide("registre des clés révoquées : type, propriétaire ou droits inattendus")
    try:
        with os.fdopen(fd, "r", encoding="utf-8") as f:
            lignes = [x.split("#", 1)[0].strip() for x in f]
    except (OSError, ValueError) as e:
        raise CleInvalide(f"registre des clés révoquées illisible ({type(e).__name__})") from None
    if any(x and not re.fullmatch(r"[0-9a-f]{64}", x) for x in lignes) or not any(lignes):
        raise CleInvalide("registre des clés révoquées : vide ou mal formé")
    return frozenset(x for x in lignes if x)


def lire(path: Path, motif: re.Pattern = ADAPTATEUR) -> str:
    """Clé conforme, ou CleInvalide. FileNotFoundError seulement si le fichier n'existe pas."""
    nom = Path(path).name
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        raise
    except OSError as e:
        raise CleInvalide(f"{nom} : lecture impossible ({type(e).__name__}) ou lien symbolique") from None
    st = os.fstat(fd)                                     # contrôles sur le fichier OUVERT, pas sur son chemin
    if not stat.S_ISREG(st.st_mode):
        os.close(fd)
        raise CleInvalide(f"{nom} : fichier ordinaire attendu")
    with os.fdopen(fd, "rb") as f:
        if st.st_uid != os.getuid():
            raise CleInvalide(f"{nom} : le fichier appartient à un autre compte")
        if st.st_mode & 0o077:
            raise CleInvalide(f"{nom} : accessible à d'autres comptes (droits 600 attendus)")
        try:
            brut = f.read(MAX_OCTETS + 1)
        except OSError as e:
            raise CleInvalide(f"{nom} : lecture impossible ({type(e).__name__})") from None
    try:
        cle = brut.decode("ascii").strip()
    except UnicodeDecodeError:
        cle = ""
    if len(brut) > MAX_OCTETS or not conforme(cle, motif):
        raise CleInvalide(f"{nom} : clé vide, trop courte ou mal formée")
    if empreinte(cle) in revoquees():
        raise CleInvalide(f"{nom} : clé RÉVOQUÉE (ancienne sauvegarde restaurée ?) ; créer une nouvelle clé, ne pas la réutiliser")
    return cle


def charger(path: Path, creer, motif: re.Pattern = ADAPTATEUR) -> str:
    """Lit la clé ; si le fichier n'existe pas, le crée atomiquement avec `creer()`, puis le relit avec les mêmes contrôles."""
    path = Path(path)
    try:
        return lire(path, motif)
    except FileNotFoundError:
        pass
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(8)}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(creer())
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, path)                            # échoue si un autre processus l'a créée : c'est sa clé qui est lue
        except FileExistsError:
            pass
    except OSError as e:
        raise CleInvalide(f"{path.name} : création impossible ({type(e).__name__})") from None
    finally:
        tmp.unlink(missing_ok=True)
    try:
        return lire(path, motif)
    except FileNotFoundError:
        raise CleInvalide(f"{path.name} : absente après sa création") from None
