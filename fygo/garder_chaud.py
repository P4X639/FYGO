"""Garder un modèle chargé aux heures d'usage (V0.20, jalon J2) — DÉSACTIVÉ par défaut, minuteur NON installé.

Constat : le routeur met les modèles en veille après `[llm_server] sleep_idle_seconds` (900 s) ; la première question
qui suit paie le réveil (gpt-oss-20b : ≈ 4 s mesurées). llama-server n'a qu'un délai de veille global. Plutôt que de
supprimer la veille (VRAM occupée la nuit), un minuteur envoie toutes les 10 min, pendant la plage d'usage, une requête
minimale (1 jeton) au modèle choisi : il reste chargé de jour et se met en veille la nuit.

Réglage (fygo.toml) :
  [llm_server.garder_charge]
  modele = "gpt-oss-20b"
  heures = "08-22"           # plage locale [début, fin[
  actif = false              # interrupteur du propriétaire

Garde-fous : rien si `actif` n'est pas vrai, hors plage, ou si un banc GPU tient ~/experiments/.gpu-bench.lock (la requête
ne doit pas perturber une mesure) ; aucune donnée envoyée hors de la machine (127.0.0.1) ; une seule requête par passage.
  python3 -m fygo.garder_chaud [--forcer]   → code 0 (fait ou rien à faire), 1 (échec de la requête)
"""
from __future__ import annotations
import fcntl
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

VERROU = Path.home() / "experiments" / ".gpu-bench.lock"


def dans_plage(heures: str, h: int) -> bool:
    a, b = (int(x) for x in heures.split("-", 1))
    return a <= h < b if a <= b else (h >= a or h < b)


def banc_en_cours(verrou: Path = VERROU) -> bool:
    if not verrou.exists():
        return False
    with open(verrou) as f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
    return False


def decision(cfg_get, heure: int, banc: bool, forcer: bool = False) -> tuple[bool, str]:
    reg = cfg_get("llm_server.garder_charge", {}) or {}
    if not forcer and reg.get("actif") is not True:
        return False, "désactivé ([llm_server.garder_charge] actif = false)"
    if not forcer and not dans_plage(str(reg.get("heures", "08-22")), heure):
        return False, "hors plage d'usage"
    if banc:
        return False, "banc GPU en cours : rien envoyé"
    return True, str(reg.get("modele", "gpt-oss-20b"))


def ping(base_url: str, key: str, modele: str, timeout: float = 60) -> float:
    body = json.dumps({"model": modele, "messages": [{"role": "user", "content": "ok"}], "max_tokens": 1}).encode()
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", body,
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    t0 = time.time()
    urllib.request.urlopen(req, timeout=timeout).read()
    return round(time.time() - t0, 2)


def main(argv=None) -> int:
    from fygo.config import Config
    cfg = Config()
    forcer = "--forcer" in (argv if argv is not None else sys.argv[1:])
    ok, quoi = decision(cfg.get, time.localtime().tm_hour, banc_en_cours(), forcer)
    if not ok:
        print(f"garder chaud : {quoi}")
        return 0
    kf = Path(os.path.expanduser(str(cfg.get("endpoints.local.api_key_file", "var/llm-api-key"))))
    key = (kf if kf.is_absolute() else cfg.base / kf).read_text().strip()
    try:
        s = ping(cfg.get("endpoints.local.base_url", "http://127.0.0.1:8080/v1"), key, quoi)
    except Exception as e:      # noqa: BLE001
        print(f"garder chaud : échec de la requête vers {quoi} : {str(e)[:160]}", file=sys.stderr)
        return 1
    print(f"garder chaud : {quoi} sollicité ({s} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
