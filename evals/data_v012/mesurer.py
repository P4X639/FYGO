#!/usr/bin/env python3
"""Mesure de `data_analyse` (fygo.dataanalyse) contre l'oracle indépendant V0.12 (attendu.json), valeur par valeur.

Usage : python3 evals/data_v012/mesurer.py [sortie.json]       (depuis la racine du dépôt ; aucun réseau, aucun modèle)

Chaque question est posée comme le fait l'outil du chat (`_data_analyse`) : `dataanalyse.analyse`, doublons exacts
retirés, marqueurs de manquants par défaut, sans écriture. Une question qui échoue compte toutes ses valeurs comme fausses.
Tolérances : 0,005 sur les montants et statistiques ; 0,01 point sur les évolutions en %.
"""
from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from fygo import dataanalyse as A          # noqa: E402
from fygo import dataset as D              # noqa: E402

ROOTS = [HERE / "jeux"]


def close(a, b, tol=0.005) -> bool:
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(a - b) <= tol
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))
    return a == b


def analyse(q: dict):
    kw = dict(mesure=q["mesure"], dimensions=q.get("dimensions") or [], periode=q.get("periode"),
              filtres=[f"{f['colonne']} {f['op']} {f['valeur']}" for f in q.get("filtres", [])], dedoublonner=True, ecrire=False)
    kw = {k: v for k, v in kw.items() if k in inspect.signature(A.analyse).parameters}
    return A.analyse(str(ROOTS[0] / q["fichier"]), None, ROOTS, None, **kw)


def checks(q: dict, att: dict) -> list[tuple]:
    out = []

    def add(label, exp, got, tol=0.005):
        out.append((label, exp, got, close(exp, got, tol)))
    prof = D.run({"type": "profil", "fichier": str(ROOTS[0] / q["fichier"]), "dedoublonner": True, "normaliser": True}, ROOTS)
    cols = {c["nom"]: c for c in prof["resultat"]["colonnes"]}
    add("encodage", att["encodage"], (prof["provenance"].get("encodage") or "").split(" (supposé")[0])
    for c, t in (att.get("types") or {}).items():
        add(f"type {c}", t, cols.get(c, {}).get("type"))
    for c, u in (att.get("unites") or {}).items():
        add(f"unité {c}", u, cols.get(c, {}).get("unite"))
    try:
        j, err = analyse(q)["journal"], None
    except Exception as e:                    # noqa: BLE001
        j, err = None, f"{type(e).__name__} : {e}"
    if j is None:
        out.append(("analyse", "résultat", err, False))
        return out
    name = j["mesure"].partition("=")[0].strip()
    tot = next(e for e in j["calculs"] if e["libelle"].startswith("Total de"))
    qual = j["calculs"][0]["resultat"]["resultat"]
    add("lignes du fichier", att["lignes_fichier"], tot["lignes"]["fichier"])
    add("doublons exacts (fichier)", att["doublons_exacts"], (qual.get("dedoublonnage") or {}).get("retirees_du_fichier"))
    add("lignes retenues", att["lignes_retenues"], tot["lignes"]["retenues"])
    add("lignes où la mesure est calculée", att["compte_mesure"], tot["valeurs_cles"].get(f"compte({name})"))
    add("total", att["total"], tot["valeurs_cles"].get(f"somme({name})"))
    if "mesure_manquante" in att:
        add("mesure manquante par cause", att["mesure_manquante"], tot["lignes"].get("mesure_manquante", {}))
    add("quasi-doublons", att["quasi_doublons"], (j.get("quasi_doublons") or {}).get("lignes_en_trop", 0))
    pc = {c["nom"]: c for c in qual["colonnes"]}
    for c, st in att.get("statistiques", {}).items():
        for k, v in st.items():
            add(f"statistique {c} {k}", v, pc.get(c, {}).get(k, "absent"))
    for d, exp in att.get("par_dimension", {}).items():
        e = next((e for e in j["calculs"] if e["libelle"] == f"{name} par {d} (classement)"), None)
        g = {str(x["valeur"]): x["somme"] for x in (e or {}).get("valeurs_cles", [])}
        for v, x in exp.items():
            add(f"{d} = {v}", x, g.get(v, "absent"))
    for d in q.get("dimensions", []):
        g = [sorted(v) for a in j.get("alertes", []) if a.get("type") == "variantes_dimension" and a.get("dimension") == d
             for v in a.get("groupes", [])]
        add(f"variantes de {d}", att["variantes"].get(d, []), sorted(g))
    for kd, suffix in (("mois", "mensuel"), ("trimestre", "trimestriel"), ("annee", "annuel")):
        if f"par_{kd}" not in att:
            continue
        e = next((e for e in j["calculs"] if e["libelle"].endswith(suffix)), None)
        g = {x[kd]: x for x in (e or {}).get("valeurs_cles", [])}
        for p, x in att[f"par_{kd}"].items():
            add(f"{kd} {p}", x, g.get(p, {}).get("somme", "absent"))
        for p, x in att.get(f"evolution_{kd}", {}).items():
            add(f"évolution {kd} {p} (%)", x, g.get(p, {}).get("evolution_pct", "absent"), 0.01)
        for p, x in att.get(f"evolution_n1_{kd}", {}).items():
            add(f"évolution N−1 {kd} {p} (%)", x, g.get(p, {}).get("evolution_n1_pct", "absent"), 0.01)
    an = next(e for e in j["calculs"] if e["libelle"].startswith("Valeurs aberrantes"))
    d = an["resultat"]["resultat"]["colonnes"][name]
    a = att["anomalies"]
    add("anomalies : nombre |z| > 3", a["z_compte"], d.get("zscore", {}).get("compte"))
    add("anomalies : bornes IQR", a["iqr_bornes"], [d.get("iqr", {}).get("borne_basse"), d.get("iqr", {}).get("borne_haute")])
    add("anomalies : nombre hors IQR", a["iqr_compte"], d.get("iqr", {}).get("compte"))
    shown = [x["enregistrement"] for x in j.get("alertes", []) if "enregistrement" in x]
    add("anomalies : les plus fortes signalées (par |z|)", a["z_plus_fortes"], shown)
    return out


def main(argv: list[str]) -> int:
    qs = {q["id"]: q for q in json.loads((HERE / "questions.json").read_text(encoding="utf-8"))["questions"]}
    att = json.loads((HERE / "attendu.json").read_text(encoding="utf-8"))["attendus"]
    res, ok_all, n_all = [], 0, 0
    cats: dict = {}
    lines = ["| Question | Justes | Valeurs | Écarts (extraits) |", "|---|---|---|---|"]
    for a in att:
        cs = checks(qs[a["id"]], a)
        ok = sum(1 for c in cs if c[3])
        ok_all, n_all = ok_all + ok, n_all + len(cs)
        for c in cs:
            cat = "évolution N−1" if c[0].startswith("évolution N−1") else c[0].split(" ")[0].rstrip(":")
            cats.setdefault(cat, [0, 0])
            cats[cat][0] += c[3]
            cats[cat][1] += 1
        res.append({"id": a["id"], "justes": ok, "valeurs": len(cs),
                    "detail": [{"valeur": c[0], "attendu": c[1], "obtenu": c[2], "juste": c[3]} for c in cs]})
        bad = "; ".join(f"{c[0]} : {str(c[2])[:40]}" for c in cs if not c[3])[:240]
        lines.append(f"| {a['id']} | {ok} | {len(cs)} | {bad.replace('|', '/')} |")
    lines.append(f"| **Total** | **{ok_all}** | **{n_all}** | {100 * ok_all / n_all:.1f} % |")
    print("\n".join(lines))
    print("\nPar catégorie : " + " ; ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(cats.items())))
    if len(argv) > 1:
        Path(argv[1]).write_text(json.dumps({"justes": ok_all, "valeurs": n_all, "categories": cats, "questions": res},
                                            ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    return 0 if ok_all == n_all else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
