"""Lanceur d'essai SIGKILL (V0.12) : exécute `python -m fygo …` (code réel) en retenant le processus à un point PRÉCIS,
pour que le SIGKILL tombe exactement dans la fenêtre visée — ce que l'attente par sondage ne garantit pas pour une fenêtre
de quelques microsecondes (après une action, avant son enregistrement).

Aucune modification du code de FYGO : le lanceur enveloppe, dans CE processus seulement, `Store.event` (avant / après
l'écriture d'un événement), une méthode nommée (pendant son exécution) ou une requête SQL (après son exécution, avant la
validation). Au point visé, il écrit le fichier repère puis attend ; l'essai le tue alors.

Variables : FYGO_SIGKILL_MARKER (fichier repère, obligatoire), puis l'une de :
  FYGO_SIGKILL_AVANT=kind[:outil]   avant l'écriture de l'événement `kind` (de l'outil `outil`)
  FYGO_SIGKILL_APRES=kind[:outil]   après l'écriture de l'événement
  FYGO_SIGKILL_DANS=module.Classe.méthode   au début de la méthode
  FYGO_SIGKILL_SQL=préfixe          juste avant une requête SQL commençant par ce préfixe (execute, executemany)
Usage : python tests/sigkill_launch.py mission -- "objectif"   (mêmes arguments que `python -m fygo`)
"""
import importlib
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, os.environ.get("FYGO_CODE_ROOT") or str(ROOT))
MARKER = os.environ.get("FYGO_SIGKILL_MARKER", "")


def hold(tag: str) -> None:
    if MARKER and not Path(MARKER).exists():
        Path(MARKER).write_text(tag)
        time.sleep(300)                                  # l'essai tue le processus ici


def _match(spec: str, kind: str, data: dict) -> bool:
    k, _, tool = spec.partition(":")
    return kind == k and (not tool or (data or {}).get("tool") == tool)


def install() -> None:
    from fygo import store as S
    avant, apres = os.environ.get("FYGO_SIGKILL_AVANT"), os.environ.get("FYGO_SIGKILL_APRES")
    if avant or apres:
        orig = S.Store.event

        def event(self, kind, data, mission_id=None, actor=""):
            if avant and _match(avant, kind, data):
                hold(f"avant {avant}")
            r = orig(self, kind, data, mission_id, actor)
            if apres and _match(apres, kind, data):
                hold(f"après {apres}")
            return r
        S.Store.event = event
    dans = os.environ.get("FYGO_SIGKILL_DANS")
    if dans:
        mod, cls, meth = dans.rsplit(".", 2)
        C = getattr(importlib.import_module(mod), cls)
        f = getattr(C, meth)

        def wrapped(self, *a, **k):
            hold(f"dans {dans}")
            return f(self, *a, **k)
        setattr(C, meth, wrapped)
    sql = os.environ.get("FYGO_SIGKILL_SQL")
    if sql:
        connect = sqlite3.connect

        class Conn:
            """Connexion enveloppée : tout passe à la vraie connexion ; arrêt après la requête visée (non validée)."""
            def __init__(self, c):
                object.__setattr__(self, "_c", c)

            def __getattr__(self, n):
                return getattr(self._c, n)

            def __setattr__(self, n, v):
                setattr(self._c, n, v)

            def execute(self, q, *a):
                if q.lstrip().upper().startswith(sql.upper()):
                    hold(f"avant SQL {sql}")
                return self._c.execute(q, *a)

            def executemany(self, q, *a):
                if q.lstrip().upper().startswith(sql.upper()):
                    hold(f"avant SQL {sql}")
                return self._c.executemany(q, *a)
        sqlite3.connect = lambda *a, **k: Conn(connect(*a, **k))


if __name__ == "__main__":
    if not MARKER:
        raise SystemExit("FYGO_SIGKILL_MARKER requis")
    install()
    from fygo.__main__ import main
    raise SystemExit(main(sys.argv[1:]))
