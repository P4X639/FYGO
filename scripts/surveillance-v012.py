#!/usr/bin/env python3
"""Surveillance légère de la production après la fusion V0.12 (21/11 → 22/11 8 h 20, heure de Paris).

Lancée par un minuteur systemd utilisateur transitoire (`fygo-surv-v012.timer`), indépendant de Claude Code. Chaque
passage ajoute une ligne JSON à ~/logs/surveillance-v012/mesures.jsonl ; il ne redémarre et ne modifie rien. Après
l'échéance, le passage arrête lui-même le minuteur.

    python3 scripts/surveillance-v012.py           # un passage de mesure
    python3 scripts/surveillance-v012.py --bilan   # bilan horodaté (périodes observées et lacunes)

Aucun secret n'est lu : seulement les sorties de health-check, `fygo resources etat`, les journaux et /sys.
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import datetime as dt
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

DEPOT = Path(__file__).resolve().parent.parent
DOSSIER = Path.home() / "logs" / "surveillance-v012"
MESURES = DOSSIER / "mesures.jsonl"
DEBUT = dt.datetime(2026, 11, 21, 8, 20, 57).astimezone()  # redémarrage fygo-ui / fygo-chat-adapter
FIN = dt.datetime(2026, 11, 22, 8, 20).astimezone()
PERIODE_S = 15 * 60
UNITES = ["fygo-ui", "fygo-chat-adapter", "fygo-llm", "fygo-chat", "fygo-search"]
MOTS_ERREUR = ("Traceback", "ERROR", "Exception", "ui_error")


def _cmd(args, delai=120):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=delai, cwd=DEPOT)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:  # noqa: BLE001 — une mesure manquée est notée, jamais fatale
        return -1, "", repr(e)


def _http(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status
    except Exception as e:  # noqa: BLE001
        return getattr(e, "code", None) or repr(e)[:80]


def _dernier_passage():
    if not MESURES.exists():
        return DEBUT
    try:
        derniere = MESURES.read_text().strip().splitlines()[-1]
        return dt.datetime.fromisoformat(json.loads(derniere)["t"])
    except Exception:  # noqa: BLE001
        return DEBUT


def _sysfs(nom):
    for carte in sorted(Path("/sys/class/drm").glob("card*/device")):
        f = carte / nom
        if f.exists():
            try:
                return int(f.read_text().strip())
            except ValueError:
                return None
    return None


def passage():
    maintenant = dt.datetime.now().astimezone()
    if maintenant > FIN:
        _cmd(["systemctl", "--user", "stop", "fygo-surv-v012.timer"])
        return
    depuis = _dernier_passage()
    m = {"t": maintenant.isoformat(timespec="seconds"), "depuis": depuis.isoformat(timespec="seconds")}

    code, out, err = _cmd([sys.executable, "scripts/health-check.py"])
    try:
        sante = json.loads(out)
        m["sante"] = sante.get("verdict", "inconnu")
        m["services"] = {n: {k: s.get(k) for k in ("actif", "http", "demarre")}
                         for n, s in sante.get("services", {}).items()}
    except Exception:  # noqa: BLE001
        m["sante"], m["services"] = f"ÉCHEC ({(err or out).strip()[:120]})", None

    since = depuis.strftime("%Y-%m-%d %H:%M:%S")
    m["journaux"] = {}
    for u in UNITES:
        code, out, _ = _cmd(["journalctl", "--user", "-u", u, "--since", since, "--no-pager", "-o", "cat"])
        lignes = out.splitlines()
        compte = {mot: sum(mot in l for l in lignes) for mot in MOTS_ERREUR}
        # Client parti avant la fin de la réponse (BrokenPipe / ConnectionReset) : bénin, compté à part.
        coupures = sum(l.startswith(("BrokenPipeError", "ConnectionResetError")) for l in lignes)
        if coupures:  # chaque coupure produit 2 Traceback et 1 « Exception occurred » dans le journal
            compte["Traceback"] = max(0, compte["Traceback"] - 2 * coupures)
            compte["Exception"] = max(0, compte["Exception"] - coupures)
        exemples = [l[:200] for l in lignes if any(mot in l for mot in MOTS_ERREUR)
                    or l.startswith(("BrokenPipe", "ConnectionReset")) or "Error:" in l][:4]
        m["journaux"][u] = {"lignes": len(lignes), **compte, "client_deconnecte": coupures, "exemples": exemples}

    code, out, err = _cmd([sys.executable, "-m", "fygo", "resources", "etat", "--json"])
    try:
        etat = json.loads(out)
        m["ressources"] = etat
    except Exception:  # noqa: BLE001
        m["ressources"] = {"erreur": (err or out).strip()[:200]}

    m["vram_utilisee"] = _sysfs("mem_info_vram_used")
    m["gtt_utilisee"] = _sysfs("mem_info_gtt_used")
    try:
        meminfo = dict(l.split(":", 1) for l in Path("/proc/meminfo").read_text().splitlines())
        m["ram_disponible_ko"] = int(meminfo["MemAvailable"].split()[0])
    except Exception:  # noqa: BLE001
        m["ram_disponible_ko"] = None

    m["http"] = {
        "portail /": _http("http://127.0.0.1:8090/"),
        "portail /dashboard": _http("http://127.0.0.1:8090/dashboard"),
        "portail /api/ressources": _http("http://127.0.0.1:8090/api/ressources"),
        "adaptateur /health": _http("http://127.0.0.1:8091/health"),
    }
    anomalies = []
    if m["sante"] != "VERT":
        anomalies.append(f"santé {m['sante']}")
    for u, j in m["journaux"].items():
        n = sum(j[mot] for mot in MOTS_ERREUR)
        if n:
            anomalies.append(f"{u} : {n} ligne(s) d'erreur")
    for nom, statut in m["http"].items():
        if statut != 200:
            anomalies.append(f"{nom} → {statut}")
    m["anomalies"] = anomalies

    DOSSIER.mkdir(parents=True, exist_ok=True)
    with MESURES.open("a") as f:
        f.write(json.dumps(m, ensure_ascii=False) + "\n")


def bilan():
    if not MESURES.exists():
        print("Aucune mesure : la surveillance n'a jamais tourné.")
        return
    ms = [json.loads(l) for l in MESURES.read_text().splitlines() if l.strip()]
    ts = [dt.datetime.fromisoformat(m["t"]) for m in ms]
    print(f"# Bilan de surveillance V0.12 — produit le {dt.datetime.now().astimezone():%d/%m/%Y %H:%M}\n")
    print(f"Fenêtre visée : {DEBUT:%d/%m %H:%M} → {FIN:%d/%m %H:%M}. Passages enregistrés : {len(ms)} "
          f"(période nominale {PERIODE_S // 60} min).\n")
    print("## Périodes observées et lacunes\n")
    lacunes, bornes = [], [DEBUT] + ts + [min(FIN, dt.datetime.now().astimezone())]
    for a, b in zip(bornes, bornes[1:]):
        if (b - a).total_seconds() > 2 * PERIODE_S:
            lacunes.append((a, b))
    if lacunes:
        for a, b in lacunes:
            precision = (" Les journaux de cette période ont été relus au premier passage ; santé, mémoire et "
                         "modèles n'y sont pas mesurés.") if a == DEBUT else " Rien n'est affirmé sur cette période."
            print(f"- **Lacune** {a:%d/%m %H:%M} → {b:%d/%m %H:%M} ({(b - a).total_seconds() / 3600:.1f} h) : "
                  "aucun passage." + precision)
    else:
        print("- Aucune lacune de plus de deux périodes.")
    print(f"- Premier passage {ts[0]:%d/%m %H:%M}, dernier {ts[-1]:%d/%m %H:%M}.\n")
    print("## Synthèse\n")
    nonvert = [m for m in ms if m.get("sante") != "VERT"]
    print(f"- Santé VERTE : {len(ms) - len(nonvert)}/{len(ms)} passages.")
    for u in UNITES:
        tot = {mot: sum(m["journaux"].get(u, {}).get(mot, 0) for m in ms) for mot in MOTS_ERREUR}
        coup = sum(m["journaux"].get(u, {}).get("client_deconnecte", 0) for m in ms)
        print(f"- {u} : " + ", ".join(f"{k} {v}" for k, v in tot.items()) + f" ; clients déconnectés (bénin) {coup}")
    http_ko = [(m["t"], k, v) for m in ms for k, v in m.get("http", {}).items() if v != 200]
    print(f"- Requêtes HTTP non 200 : {len(http_ko)}")
    vram = [m["vram_utilisee"] for m in ms if m.get("vram_utilisee") is not None]
    if vram:
        print(f"- VRAM utilisée : min {min(vram) / 2**30:.1f} Gio, max {max(vram) / 2**30:.1f} Gio")
    gtt = [m["gtt_utilisee"] for m in ms if m.get("gtt_utilisee") is not None]
    if gtt:
        print(f"- GTT utilisée : min {min(gtt) / 2**30:.1f} Gio, max {max(gtt) / 2**30:.1f} Gio")
    charges = {}
    for m in ms:
        for mod in (m.get("ressources") or {}).get("modeles", []) or []:
            if mod.get("etat") == "loaded":
                charges[mod.get("nom")] = charges.get(mod.get("nom"), 0) + 1
    print("- Modèles chargés (passages / total) : "
          + (", ".join(f"{k} {v}/{len(ms)}" for k, v in sorted(charges.items())) or "aucun"))
    print("  (embed et rerank sont petits et attendus chargés ; un gros modèle chargé à chaque passage serait une "
          "régression du correctif /slots)")
    print("\n## Anomalies horodatées\n")
    n = 0
    for m in ms:
        for a in m.get("anomalies", []):
            n += 1
            print(f"- {m['t'][:16]} — {a}")
    if not n:
        print("- Aucune.")


if __name__ == "__main__":
    bilan() if "--bilan" in sys.argv else passage()
