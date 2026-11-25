"""Attente de la résolution DNS avant une collecte planifiée (V0.20).

Au démarrage de la machine, systemd rattrape les minuteurs manqués (`Persistent=true`) avant que le réseau soit prêt :
le 25/11, la veille de rattrapage a perdu 16 sources sur 56 (« Temporary failure in name resolution »). Les unités
utilisateur ne peuvent pas dépendre de `network-online.target` (unité système) : on attend donc ici, avec un délai
maximal.

  python3 -m fygo.reseau [--delai S] [--pas S] [--hote H]… [-- COMMANDE…]

Avec une COMMANDE, le processus est remplacé par elle (exec) une fois le réseau disponible : elle devient le processus
principal de l'unité, son code de sortie est conservé et `RestartForceExitStatus=75` s'applique (systemd 259 ne relance
pas une unité sur l'échec d'un `ExecStartPre`, vérifié le 25/11).

Code 0 : au moins un hôte résolu (le réseau est là ; une source isolée en panne reste gérée par la collecte).
Code 75 (EX_TEMPFAIL) : rien de résolu avant le délai ; l'unité systemd relance la collecte plus tard
(`RestartForceExitStatus=75`, nombre de relances borné), puis échoue visiblement — la Surveillance le voit.
Aucune donnée n'est envoyée : seule une résolution de nom est faite.
"""
import argparse
import socket
import sys
import time

EX_TEMPFAIL = 75


def resolu(hote: str) -> bool:
    try:
        return bool(socket.getaddrinfo(hote, 443, type=socket.SOCK_STREAM))
    except (socket.gaierror, UnicodeError, OSError):
        return False


def attendre(hotes, delai=300.0, pas=5.0, horloge=time.monotonic, dormir=time.sleep, resoudre=resolu):
    """Retourne (ok, secondes, essais). Essaie tous les hôtes à chaque tour ; s'arrête au premier résolu."""
    t0 = horloge()
    essais = 0
    while True:
        essais += 1
        if any(resoudre(h) for h in hotes):
            return True, round(horloge() - t0, 1), essais
        if horloge() - t0 + pas > delai:
            return False, round(horloge() - t0, 1), essais
        dormir(pas)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m fygo.reseau")
    ap.add_argument("--delai", type=float, default=300.0)
    ap.add_argument("--pas", type=float, default=5.0)
    ap.add_argument("--hote", action="append", dest="hotes")
    ap.add_argument("commande", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    cmd = a.commande[1:] if a.commande[:1] == ["--"] else a.commande
    ok, s, n = attendre(a.hotes or ["github.com", "huggingface.co"], a.delai, a.pas)
    if ok:
        print(f"réseau : résolution DNS disponible après {s} s ({n} essai(s))", flush=True)
        if cmd:
            import os
            os.execvp(cmd[0], cmd)
        return 0
    print(f"réseau : aucune résolution DNS après {s} s ({n} essais) — collecte reportée (code {EX_TEMPFAIL})", file=sys.stderr)
    return EX_TEMPFAIL


if __name__ == "__main__":
    sys.exit(main())
