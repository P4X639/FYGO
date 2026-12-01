"""Clés locales de l'adaptateur (`var/chat-adapter-key`, `var/chat-identity-key`) : lecture stricte, refus par défaut.

Absente, vide, trop courte, mal formée, trop répétitive, illisible, lien symbolique, d'un autre compte ou accessible à
d'autres : `CleInvalide`, l'adaptateur et Open WebUI ne démarrent pas. Aucun service ne crée de clé : la première création
et le remplacement sont des commandes explicites (`python3 -m chat.cle`). Aucun message ne contient la valeur."""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
import sys
import time
from pathlib import Path

ADAPTATEUR = re.compile(r"[A-Za-z0-9_-]{43,128}")        # secrets.token_urlsafe(32) : 43 caractères
IDENTITE = re.compile(r"[0-9a-f]{64}")                    # secrets.token_hex(32)
DISTINCTS, MAX_OCTETS = 8, 1024
EX_CONFIG = 78                                            # code de sortie : pas de relance en boucle (unité systemd)


class CleInvalide(RuntimeError):
    """Clé inutilisable : refus de démarrer."""


class CleAbsente(CleInvalide):
    """Le fichier n'existe pas : à créer par `python3 -m chat.cle provisionner`, jamais par un service."""


def conforme(cle, motif: re.Pattern = ADAPTATEUR) -> bool:
    return isinstance(cle, str) and bool(motif.fullmatch(cle)) and len(set(cle)) >= DISTINCTS


def registre() -> Path:
    """Empreintes SHA-256 des clés révoquées : HORS de `var/` et du dépôt, pour survivre à une restauration. Aucune clé."""
    return Path(os.environ.get("FYGO_CLES_REVOQUEES") or "~/.local/share/fygo/cles-revoquees.txt").expanduser()


def empreinte(cle: str) -> str:
    return hashlib.sha256(cle.encode()).hexdigest()


def revoquees() -> frozenset:
    """Empreintes révoquées. Registre douteux : refus. Registre absent : refus si FYGO_CLES_REVOQUEES le déclare (unités
    de production), sinon ensemble vide (tests, première installation)."""
    try:
        fd = os.open(registre(), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        if os.environ.get("FYGO_CLES_REVOQUEES"):
            raise CleInvalide("registre des clés révoquées déclaré mais absent (docs/CLES-LOCALES.md)") from None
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


def revoquer(empreintes) -> int:
    """Ajoute des empreintes au registre (remplacement atomique, 600) ; rend le nombre d'ajouts."""
    reg = registre()
    existe = os.path.lexists(reg)
    ajout = sorted(set(empreintes) - (revoquees() if existe else frozenset()))
    if not ajout:
        return 0
    try:
        reg.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        ancien = reg.read_text(encoding="utf-8") if existe else "# Empreintes SHA-256 des clés révoquées : ne pas supprimer\n"
        tmp = reg.with_name(f".{reg.name}.{secrets.token_hex(8)}")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(ancien.rstrip("\n") + "\n" + "".join(f"{e}  # révoquée le {time.strftime('%Y-%m-%d')}\n" for e in ajout))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, reg)
    except OSError as e:
        raise CleInvalide(f"registre des clés révoquées : écriture impossible ({type(e).__name__})") from None
    return len(ajout)


def lire(path: Path, motif: re.Pattern = ADAPTATEUR) -> str:
    """Clé conforme, ou CleInvalide (CleAbsente si le fichier n'existe pas). Ne crée et ne modifie rien."""
    nom = Path(path).name
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        raise CleAbsente(f"{nom} : clé absente ; la créer explicitement avec `python3 -m chat.cle provisionner` "
                         "(docs/CLES-LOCALES.md)") from None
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


def provisionner(path: Path, creer, motif: re.Pattern = ADAPTATEUR, remplacer: bool = False) -> None:
    """Crée la clé d'un seul coup (jamais de fichier vide visible). Sans `remplacer`, ne touche à AUCUN fichier existant."""
    path = Path(path)
    if not remplacer and os.path.lexists(path):
        raise CleInvalide(f"{path.name} : existe déjà, rien n'a été modifié")
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(8)}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(creer())
            f.flush()
            os.fsync(f.fileno())
        lire(tmp, motif)                                  # contrôlée AVANT d'être mise en place
        if remplacer:
            os.replace(tmp, path)
        else:
            os.link(tmp, path)                            # échoue si un autre processus l'a créée entre-temps
    except FileExistsError:
        raise CleInvalide(f"{path.name} : existe déjà, rien n'a été modifié") from None
    except OSError as e:
        raise CleInvalide(f"{path.name} : création impossible ({type(e).__name__})") from None
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    lire(path, motif)


def conforme_brute(path: Path, motif: re.Pattern) -> bool:
    """Le fichier contient une clé au bon format et non révoquée (sans contrôle des droits) : elle doit alors être révoquée."""
    try:
        k = Path(path).read_text(encoding="ascii").strip()
        return conforme(k, motif) and (not os.path.lexists(registre()) or empreinte(k) not in revoquees())
    except (OSError, UnicodeDecodeError):
        return False


CLES = {"adaptateur": ("chat-adapter-key", ADAPTATEUR, lambda: secrets.token_urlsafe(32)),
        "identite": ("chat-identity-key", IDENTITE, lambda: secrets.token_hex(32))}
USAGE = """Clés locales de FYGO Chat (jamais affichées). Les services ne créent ni ne remplacent jamais une clé.

  python3 -m chat.cle verifier     adaptateur|identite    contrôle la clé, sans rien modifier
  python3 -m chat.cle provisionner adaptateur|identite    première création ; refuse si un fichier existe déjà
  python3 -m chat.cle remplacer    adaptateur|identite --je-confirme
      remplace la clé : arrêter AVANT fygo-chat et fygo-chat-adapter ; les liens signés avec l'ancienne deviennent invalides

Dossier : celui de la configuration (FYGO_CONFIG, sinon fygo.toml). Procédures : docs/CLES-LOCALES.md."""


def main(a: list[str]) -> int:
    if a[:1] in (["-h"], ["--help"]):
        print(USAGE)
        return 0
    ok = len(a) >= 2 and a[1] in CLES and (a[0] in ("verifier", "provisionner") and len(a) == 2
                                           or a[0] == "remplacer" and a[2:] == ["--je-confirme"])
    if not ok:
        print(USAGE, file=sys.stderr)
        return 2
    from fygo.config import Config
    nom, motif, creer = CLES[a[1]]
    path = Config().path("data", "var") / nom
    try:
        if a[0] == "verifier":
            lire(path, motif)
        else:
            if a[0] == "remplacer":
                try:
                    revoquer([empreinte(lire(path, motif))])     # l'ancienne clé est révoquée AVANT d'être remplacée
                except CleInvalide:
                    if conforme_brute(path, motif):              # clé utilisable, mais registre en échec : ne pas continuer
                        raise
            provisionner(path, creer, motif, remplacer=a[0] == "remplacer")
    except CleInvalide as e:
        print(f"REFUS : {e}", file=sys.stderr)
        return EX_CONFIG
    print(f"{nom} : " + {"verifier": "clé conforme", "provisionner": "clé créée", "remplacer": "clé remplacée"}[a[0]])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
