#!/usr/bin/env python3
"""Étalonnage du vérificateur de citations (evals/citation_check.py) sur un petit échantillon relu à la main.

Échantillon : paires (affirmation citée, extrait cité) tirées au hasard (graine 11) des réponses du 19/11 (rapports
~/experiments/fygo-fiab-data/reports/{flat-p1p4,ctrl,p3,labels,flat}-jeu3.json), relues une à une (S / P / N / X).
Les vrais négatifs étant rares, on ajoute deux familles de négatifs construits, connus par construction :
  « croisé »   : la même affirmation face à l'extrait cité par une AUTRE affirmation de l'échantillon, d'un autre document ;
  « altéré »   : un nombre de l'affirmation remplacé (n → n + 3) ou, à défaut, l'affirmation niée — extrait inchangé.
Pour chaque méthode (ancres seules, recouvrement ≥ 0,5, juge seul, ancres + juge = verdict du vérificateur) : accord avec
les étiquettes, rappel des positifs (S), taux de faux « soutenue » sur les négatifs (N, croisé, altéré).
Usage : FYGO_CONFIG=… python3 evals/citation_calibrate.py ECHANTILLON.json ETIQUETTES.json > calibrage.json  (sous verrou GPU)
"""
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
from citation_check import Checker  # noqa: E402


def alter(claim: str) -> str | None:
    m = re.search(r"(?<![\w.])(\d+)(?:[.,](\d+))?(?![\w])", claim)
    if m:
        n = int(m.group(1)) + 3
        return claim[:m.start(1)] + str(n) + claim[m.end(1):]
    return None


def main(sample_path: str, labels_path: str) -> dict:
    sample = json.load(open(sample_path))
    labels = json.load(open(labels_path))["labels"]
    rnd = random.Random(5)
    items = []
    for x in sample:
        lab = labels.get(str(x["n"]))
        if lab in ("S", "P", "N"):
            items.append({"famille": "relue", "etiquette": lab, "affirmation": x["affirmation"], "extraits": x["extraits"], "q": x["id"]})
    pos = [x for x in sample if labels.get(str(x["n"])) == "S"]
    for x in rnd.sample(pos, min(15, len(pos))):
        others = [y for y in sample if set(y["extraits"]).isdisjoint(x["extraits"]) and y["id"] != x["id"]]
        if others:
            y = rnd.choice(others)
            items.append({"famille": "croisé", "etiquette": "N", "affirmation": x["affirmation"], "extraits": y["extraits"], "q": x["id"]})
    for x in pos:
        a = alter(x["affirmation"])
        if a and a != x["affirmation"]:
            items.append({"famille": "altéré", "etiquette": "N", "affirmation": a, "extraits": x["extraits"], "q": x["id"]})
    ck = Checker(judge=True)
    for it in items:
        r = ck.pair(it["affirmation"], it["extraits"])
        it.update(r)
    ck.save()

    def rate(pred, fam=None, lab=None):
        sel = [i for i in items if (fam is None or i["famille"] == fam) and (lab is None or i["etiquette"] == lab)]
        return {"n": len(sel), "dit_soutenue": sum(pred(i) for i in sel)}
    methods = {
        "ancres_seules": lambda i: not i["ancres_absentes"],
        "recouvrement_0.5": lambda i: (i["recouvrement"] or 0) >= 0.5,
        "juge_seul": lambda i: i["juge"] == "SOUTENUE",
        "verificateur": lambda i: i["verdict"] == "soutenue",
    }
    res = {}
    for name, f in methods.items():
        res[name] = {"positifs_S": rate(f, lab="S"), "partiels_P": rate(f, lab="P"), "negatifs_releus_N": rate(f, "relue", "N"),
                     "negatifs_croises": rate(f, "croisé"), "negatifs_alteres": rate(f, "altéré")}
        s = res[name]
        tp = s["positifs_S"]["dit_soutenue"]
        fp = s["negatifs_releus_N"]["dit_soutenue"] + s["negatifs_croises"]["dit_soutenue"] + s["negatifs_alteres"]["dit_soutenue"]
        nn = s["negatifs_releus_N"]["n"] + s["negatifs_croises"]["n"] + s["negatifs_alteres"]["n"]
        s["rappel_S"] = round(tp / max(1, s["positifs_S"]["n"]), 3)
        s["faux_soutenue_sur_negatifs"] = round(fp / max(1, nn), 3)
        print(name, s["rappel_S"], s["faux_soutenue_sur_negatifs"], file=sys.stderr)
    return {"items": items, "methodes": res, "appels_juge": ck.calls}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2]), ensure_ascii=False, indent=1))
