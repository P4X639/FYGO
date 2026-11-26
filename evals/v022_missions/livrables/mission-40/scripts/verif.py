#!/usr/bin/env python3
"""Script de vérification d’une sauvegarde FYGO OS.

Usage :
    python3 scripts/verif.py <chemin-de-la-sauvegarde>

Le script vérifie d’abord que le chemin fourni existe.  Si c’est le cas, il
exécute la commande de vérification fournie par FYGO OS :

    python3 -I scripts/fygo-snapshot.py --verify <chemin>

Cette commande est la même que celle décrite dans la procédure de
sauvegarde (voir sauvegarde.md).  Le script capture la sortie et l’affiche.

Si le script ``fygo-snapshot.py`` n’est pas présent dans le répertoire
``scripts`` (ce qui peut arriver dans l’environnement d’exécution de
l’outil), un message d’erreur explicite est affiché.
"""

import argparse
import os
import subprocess
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="Vérifier une sauvegarde FYGO OS.")
    parser.add_argument("path", help="Chemin vers le répertoire de sauvegarde")
    args = parser.parse_args()

    backup_path = os.path.expanduser(args.path)

    if not os.path.exists(backup_path):
        print(f"❌ Le chemin '{backup_path}' n’existe pas.")
        sys.exit(1)
    else:
        print(f"✅ Le chemin '{backup_path}' existe.")

    # Vérification via fygo-snapshot.py
    snapshot_script = os.path.join(os.path.dirname(__file__), "fygo-snapshot.py")
    if not os.path.isfile(snapshot_script):
        print("⚠️  Le script 'fygo-snapshot.py' n’est pas présent dans le répertoire 'scripts'.")
        sys.exit(1)

    cmd = ["python3", "-I", snapshot_script, "--verify", backup_path]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        print("--- Sortie de la vérification ---")
        print(result.stdout)
        if result.stderr:
            print("--- Erreurs éventuelles ---")
            print(result.stderr, file=sys.stderr)
    except subprocess.CalledProcessError as exc:
        print("❌ La vérification a échoué.")
        print(exc.stdout)
        print(exc.stderr, file=sys.stderr)
        sys.exit(exc.returncode)
    except FileNotFoundError:
        print("❌ La commande 'python3' n’a pas pu être exécutée.")
        sys.exit(1)


if __name__ == "__main__":
    main()
