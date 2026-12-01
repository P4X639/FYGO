#!/usr/bin/env python3
"""Empêche le retour d'une clé de signature révoquée. N'affiche jamais de clé ; ne modifie jamais une sauvegarde.

  cles-revoquees.py initialiser                nouvelle installation : crée le registre ; refuse s'il existe déjà
  cles-revoquees.py revoquer ARCHIVE...        ajoute au registre l'empreinte de la clé de chaque `var.tar.gz`
  cles-revoquees.py verifier [FICHIER]         code 0 si la clé (défaut : var/chat-adapter-key) est utilisable et non révoquée
  cles-revoquees.py archive ARCHIVE            dit si la clé de l'archive est révoquée (code 1) ou non (code 0)
  cles-revoquees.py extraire ARCHIVE DOSSIER   restaure `var.tar.gz` dans un dossier VIDE, SANS les clés de l'adaptateur

Registre : FYGO_CLES_REVOQUEES, sinon ~/.local/share/fygo/cles-revoquees.txt (empreintes SHA-256 seulement)."""
import os
import secrets
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from chat import cle  # noqa: E402

MEMBRE = "var/chat-adapter-key"
EXCLUS = {"var/chat-adapter-key", "var/chat-identity-key"}


def norme(nom: str) -> str:
    return os.path.normpath(nom).lstrip("/")


def cle_archive(archive: Path) -> str | None:
    with tarfile.open(archive) as t:
        ms = [m for m in t if norme(m.name) == MEMBRE]
        if not ms:
            return None
        if len(ms) > 1 or not ms[0].isreg() or ms[0].size > cle.MAX_OCTETS:
            raise cle.CleInvalide("archive : membre de clé inattendu")
        k = t.extractfile(ms[0]).read().decode("ascii", "replace").strip()
    if not cle.conforme(k):
        raise cle.CleInvalide("archive : clé mal formée")
    return k


def revoquer(archives: list[Path]) -> int:
    nouvelles = {cle.empreinte(k) for k in map(cle_archive, archives) if k}
    actuelle = ROOT / MEMBRE
    # lecture brute : la commande doit aussi pouvoir RECRÉER un registre perdu (cle.lire exigerait alors le registre)
    if os.path.lexists(actuelle) and cle.empreinte(actuelle.read_text(encoding="ascii").strip()) in nouvelles:
        print("REFUS : cette archive contient la clé actuellement en service ; remplacer d'abord la clé", file=sys.stderr)
        return 1
    n = cle.revoquer(nouvelles)
    print(f"{len(archives)} archive(s) lue(s), {len(nouvelles)} clé(s) distincte(s), {n} empreinte(s) ajoutée(s)")
    return 0


def extraire(archive: Path, dest: Path) -> int:
    if dest.exists() and any(dest.iterdir()):
        print("REFUS : le dossier de destination doit être vide", file=sys.stderr)
        return 1
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tarfile.open(archive) as t:
        tous = t.getmembers()
        garde = [m for m in tous if norme(m.name) not in EXCLUS and not ((m.islnk() or m.issym()) and norme(m.linkname) in EXCLUS)]
        t.extractall(dest, members=garde, filter="data")
    if any((dest / x).exists() or (dest / x).is_symlink() for x in EXCLUS):
        print("ÉCHEC : une clé a été extraite, ne pas utiliser ce dossier", file=sys.stderr)
        return 1
    print(f"{len(garde)} élément(s) restauré(s), {len(tous) - len(garde)} clé(s) ou lien(s) exclus ; avant tout démarrage : `python3 -m chat.cle provisionner adaptateur`")
    return 0


def main(a: list[str]) -> int:
    try:
        if a == ["initialiser"]:
            if os.path.lexists(cle.registre()):
                raise cle.CleInvalide("le registre existe déjà, rien n'a été modifié")
            cle.revoquer([cle.empreinte(secrets.token_urlsafe(32))])   # valeur jetée : un registre vide (tronqué) est refusé
            print("registre créé")
            return 0
        if len(a) >= 2 and a[0] == "revoquer":
            return revoquer([Path(x).expanduser() for x in a[1:]])
        if a and a[0] == "verifier" and len(a) <= 2:
            cle.lire(Path(a[1]).expanduser() if len(a) == 2 else ROOT / MEMBRE)
            print("clé utilisable et non révoquée" if cle.revoquees() else "clé utilisable ; ATTENTION : aucun registre de révocation")
            return 0
        if len(a) == 2 and a[0] == "archive":
            k = cle_archive(Path(a[1]).expanduser())
            rev = k is not None and cle.empreinte(k) in cle.revoquees()
            print("aucune clé dans l'archive" if k is None else "clé RÉVOQUÉE" if rev else "clé non révoquée")
            return int(rev)
        if len(a) == 3 and a[0] == "extraire":
            return extraire(Path(a[1]).expanduser(), Path(a[2]).expanduser())
    except (cle.CleInvalide, OSError, UnicodeError, tarfile.TarError) as e:
        print(f"REFUS : {e if isinstance(e, cle.CleInvalide) else type(e).__name__}", file=sys.stderr)
        return 1
    print(__doc__, file=sys.stdout if a[:1] in (["-h"], ["--help"]) else sys.stderr)
    return 0 if a[:1] in (["-h"], ["--help"]) else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
