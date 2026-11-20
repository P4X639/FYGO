#!/usr/bin/env python3
"""Essai RÉEL de FYGO Assistant sur le cas pratique « ventes » (V0.10), contre l'adaptateur d'une instance d'ESSAI.

Refuse de tourner si FYGO_CONFIG ne désigne pas un essai (~/experiments/essais/…). Chaque question prend le verrou GPU
partagé ~/experiments/.gpu-bench.lock (un seul banc à la fois). La clé de l'adaptateur de l'essai est lue en mémoire,
jamais affichée ni écrite.

Usage (hors bac à sable : service local) :
  FYGO_CONFIG=~/experiments/essais/data/fygo.toml python3 demo-v010/essai_assistant.py --chat http://127.0.0.1:8093 \
      --attendu ~/experiments/essais/data/attendu.json --n 3 > resultats.json

Vérification des chiffres (tirée de l'oracle, pas du texte du modèle seul) : pour chaque chiffre attendu (CA total, CA de
chaque région, CA de chaque mois), présent = le texte contient ce montant arrondi à l'euro ou au centime (formats 142 923,79 /
142923.79 / 142 924). Les montants du texte (≥ 1 000) qui ne correspondent à AUCUN chiffre de l'oracle ni à une somme de
plusieurs mois / régions sont listés comme « non retrouvés » (candidats à une invention), à relire.
"""
import argparse
import fcntl
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.system import System  # noqa: E402

LOCK = Path.home() / "experiments" / ".gpu-bench.lock"
QUESTION = ("Analyse les ventes, identifie les régions les plus performantes, calcule les chiffres d'affaires mensuels, "
            "crée un graphique et rédige un rapport.")
NUM = re.compile(r"(?<![\w.,])(\d{1,3}(?:[   ]\d{3})+|\d+)(?:[.,](\d+))?(?![\d])")


def numbers(text: str) -> list[float]:
    out = []
    for m in NUM.finditer(text):
        whole = re.sub(r"[   ]", "", m.group(1))
        frac = m.group(2)
        # « 142,9 » ambigu en anglais : on lit la virgule et le point comme séparateurs décimaux (texte en français)
        out.append(float(f"{whole}.{frac}") if frac else float(whole))
    return out


def present(value: float, nums: list[float]) -> bool:
    return any(abs(n - value) <= 0.006 or abs(n - round(value)) < 1e-9 for n in nums)


def check(text: str, att: dict) -> dict:
    """Exactitude contre l'oracle (CA net de remise) ; et, si le modèle a choisi le CA BRUT (sans remise), fidélité à cette
    variante calculée par l'oracle — un choix de définition n'est pas une invention, mais doit être signalé."""
    nums = numbers(text)
    v = att.get("variante_brute")
    out = _check(nums, att)
    if v:
        brut = {"ca_total": v["ca_total"], "ca_moyen_par_ligne": v["ca_total"] / v["lignes_avec_ca"],
                "ca_par_region": [{"region": k, "ca": x} for k, x in v["ca_par_region"].items()],
                "ca_mensuel": [{"mois": k, "ca": x} for k, x in v["ca_mensuel"].items()]}
        b = _check(nums, brut)
        out["variante_brute"] = {"retrouves": b["retrouves"], "chiffres_attendus": b["chiffres_attendus"]}
        known_b = {round(x, 2) for x in [brut["ca_total"]] + list(v["ca_par_region"].values()) + list(v["ca_mensuel"].values())}
        out["montants_non_retrouves"] = [n for n in out["montants_non_retrouves"]
                                         if not any(abs(n - k) <= 0.006 or abs(n - round(k)) < 1e-9 for k in known_b)]
    order = [r["region"] for r in att["ca_par_region"] if r["region"] != "(vide)"]
    pos = {r: text.find(r) for r in order}
    out["regions_dans_le_texte"] = [r for r in order if pos[r] >= 0]
    out["meilleure_region_citee_en_premier"] = bool(order) and pos.get(order[0], -1) >= 0 and all(pos[order[0]] <= p for p in pos.values() if p >= 0)
    out["point_d_attention_309"] = "309" in text
    return out


def _check(nums: list[float], att: dict) -> dict:
    want = {"CA total": att["ca_total"]}
    want.update({f"CA région {r['region']}": r["ca"] for r in att["ca_par_region"]})
    want.update({f"CA mois {m['mois']}": m["ca"] for m in att["ca_mensuel"]})
    found = {k: present(v, nums) for k, v in want.items()}
    known = list(want.values()) + [att["ca_moyen_par_ligne"]]
    unknown = sorted({n for n in nums if n >= 1000 and n not in (2025, 2026) and not any(
        abs(n - k) <= 0.006 or abs(n - round(k)) < 1e-9 or abs(n - round(k, 1)) < 1e-9 for k in known)})
    return {"chiffres_attendus": len(want), "retrouves": sum(found.values()), "detail": found, "montants_non_retrouves": unknown[:30]}


def body(text: str) -> str:
    """Corps de la réponse du modèle : sans les lignes d'actions en cours (« _⚙ … _ ») ni les blocs ajoutés par l'adaptateur
    (Sources, Actions, proposition) qui contiennent des numéros d'extraits, pas des chiffres du modèle."""
    t = re.split(r"\n\n---\n\*\*(?:Sources|Actions)|\n\n\*\*Proposition de mission `", text)[0]
    return "\n".join(x for x in t.splitlines() if not x.startswith("_⚙"))


def ask(url: str, key: str, q: str) -> tuple[str, float]:
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions",
                                 json.dumps({"model": "fygo-assistant", "messages": [{"role": "user", "content": q}]}).encode(),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=1200) as r:
        return json.load(r)["choices"][0]["message"]["content"], time.time() - t0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chat", required=True)
    ap.add_argument("--attendu", required=True)
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--question", default=QUESTION)
    a = ap.parse_args()
    cfgp = os.environ.get("FYGO_CONFIG", "")
    if "/experiments/essais/" not in cfgp:
        sys.exit("refusé : FYGO_CONFIG doit désigner une instance d'essai (~/experiments/essais/…)")
    s = System()
    key = (s.cfg.path("data", "var") / "chat-adapter-key").read_text().strip()
    att = json.loads(Path(a.attendu).read_text())
    runs = []
    for k in range(a.n):
        since = s.store.rows("SELECT COALESCE(MAX(id), 0) AS n FROM events")[0]["n"]
        with open(LOCK, "w") as f:
            t_wait = time.time()
            fcntl.flock(f, fcntl.LOCK_EX)
            wait = time.time() - t_wait
            try:
                text, sec = ask(a.chat, key, a.question)
            except Exception as e:                       # noqa: BLE001
                text, sec = f"ERREUR {type(e).__name__}: {e}", -1
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
        ev = [json.loads(r["data"]) for r in s.store.rows("SELECT data FROM events WHERE id > ? AND kind='tool' AND actor='chat'", (since,))]
        llm = s.store.rows("SELECT COUNT(*) AS n FROM events WHERE id > ? AND kind='llm'", (since,))[0]["n"]
        r = {"essai": k + 1, "secondes": round(sec, 1), "attente_verrou_s": round(wait, 1),
             "outils": [{"outil": e.get("tool"), "verdict": e.get("verdict"), "args": e.get("args")} for e in ev],
             "appels_llm": llm, "verification": check(body(text), att), "reponse": text, "corps": body(text)}
        runs.append(r)
        v = r["verification"]
        print(f"[{k + 1}] {sec:6.1f} s  outils={[o['outil'] + ':' + str(o['verdict']) for o in r['outils']]}  "
              f"chiffres {v['retrouves']}/{v['chiffres_attendus']}  non retrouvés={v['montants_non_retrouves'][:6]}", file=sys.stderr, flush=True)
    print(json.dumps({"date": time.strftime("%Y-%m-%d %H:%M"), "question": a.question, "essais": runs}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
