#!/usr/bin/env python3
"""Mesure de l'outil `data_analyse` (fygo.dataanalyse) contre l'oracle indépendant (attendu.json). Valeur par valeur.

Usage : python3 evals/data_v011/mesurer.py [sortie.json]     (depuis la racine du dépôt ; aucun réseau, aucun modèle)

Chaque question de questions.json est posée comme le fait l'outil du chat (`_data_analyse`) : même fonction
`dataanalyse.analyse`, doublons exacts retirés, marqueurs de manquants par défaut, sans écriture (`ecrire=False`). Les
types et unités sont lus dans un profil `fygo.dataset.run` aux mêmes options. Une question qui échoue (exception) compte
toutes ses valeurs attendues comme fausses, sauf si un refus était attendu.
Tolérances : 0,005 sur les montants et sommes ; 0,01 point sur les évolutions en %.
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
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= tol
    return a == b


def analyse_kwargs(q: dict) -> dict:
    kw = dict(mesure=q["mesure"], dimensions=q.get("dimensions") or [], periode=q.get("periode"),
              filtres=[f"{f['colonne']} {f['op']} {f['valeur']}" for f in q.get("filtres", [])], dedoublonner=True, ecrire=False)
    return {k: v for k, v in kw.items() if k in inspect.signature(A.analyse).parameters}


def profile(q: dict) -> dict:
    op = {"type": "profil", "fichier": str(ROOTS[0] / q["fichier"]), "dedoublonner": True, "normaliser": True}
    return D.run(op, ROOTS)["resultat"]


def checks(q: dict, att: dict) -> list[tuple[str, object, object, bool]]:
    out = []

    def add(label, exp, got, tol=0.005):
        out.append((label, exp, got, close(exp, got, tol)))
    try:
        prof = profile(q)
        cols = {c["nom"]: c for c in prof["colonnes"]}
        hetero = (prof.get("normalisation") or {}).get("unites_heterogenes", {})
    except Exception as e:                    # noqa: BLE001
        cols, hetero = {}, {}
        out.append(("profil", "ok", f"erreur : {e}", False))
    for c, t in (att.get("types") or {}).items():
        add(f"type {c}", t, cols.get(c, {}).get("type"))
    for c, u in (att.get("unites") or {}).items():
        add(f"unité {c}", u, cols.get(c, {}).get("unite"))
    for c, us in att.get("unites_heterogenes", {}).items():
        add(f"unités hétérogènes {c}", us, sorted(hetero.get(c, [])))
    try:
        s = A.analyse(str(ROOTS[0] / q["fichier"]), None, ROOTS, None, **analyse_kwargs(q))
        err = None
    except Exception as e:                    # noqa: BLE001
        s, err = None, f"{type(e).__name__} : {e}"
    if att.get("refus"):
        ok = err is not None and all(x in err for x in att["refus"])
        out.append(("refus explicite", " + ".join(att["refus"]), err or "aucun refus (résultat produit)", ok))
        return out
    keys = [k for k in ("lignes_fichier", "doublons_exacts", "lignes_retenues", "compte_mesure", "total", "quasi_doublons",
                        "ambiguite") if k in att]
    keys += [f"{k}:{d}:{v}" for k in ("par_dimension",) for d in att.get(k, {}) for v in att[k][d]]
    keys += [f"variantes:{d}" for d in att.get("variantes", {})]
    for k in ("par_mois", "par_trimestre"):
        keys += [f"{k}:{p}" for p in att.get(k, {})]
    for k in ("evolution_mois", "evolution_trimestre"):
        keys += [f"{k}:{e['periode']}" for e in att.get(k, [])]
    if s is None:
        for k in keys:
            out.append((k, "—", err, False))
        return out
    j = s["journal"]
    name = j["mesure"].partition("=")[0].strip()
    tot = next(e for e in j["calculs"] if e["libelle"].startswith("Total de"))
    got = {"lignes_fichier": tot["lignes"]["fichier"], "doublons_exacts": tot["lignes"]["exclues_doublons"],
           "lignes_retenues": tot["lignes"]["retenues"], "compte_mesure": tot["valeurs_cles"].get(f"compte({name})"),
           "total": tot["valeurs_cles"].get(f"somme({name})"),
           "quasi_doublons": (j.get("quasi_doublons") or {}).get("lignes_en_trop"),
           "ambiguite": sorted({c for a in j.get("alertes", []) if a.get("type") == "colonnes_ambigues" for c in a.get("autres", [])})}
    for k in ("lignes_fichier", "doublons_exacts", "lignes_retenues", "compte_mesure", "total", "quasi_doublons", "ambiguite"):
        if k in att:
            add(k, att[k], got[k])
    for d, exp in att.get("par_dimension", {}).items():
        e = next((e for e in j["calculs"] if e["libelle"] == f"{name} par {d} (classement)"), None)
        g = {str(x["valeur"]): x["somme"] for x in (e or {}).get("valeurs_cles", [])}
        for v, x in exp.items():
            add(f"{d} = {v}", x, g.get(v, "absent"))
    for d, exp in att.get("variantes", {}).items():
        g = [sorted(v) for a in j.get("alertes", []) if a.get("type") == "variantes_dimension" and a.get("dimension") == d
             for v in a.get("groupes", [])]
        add(f"variantes de {d}", exp, sorted(g))
    for k, suffix, field in (("par_mois", "mensuel", "mois"), ("par_trimestre", "trimestriel", "trimestre")):
        e = next((e for e in j["calculs"] if e["libelle"].endswith(suffix)), None)
        g = {x[field]: x for x in (e or {}).get("valeurs_cles", [])}
        for p, x in att.get(k, {}).items():
            add(f"{field} {p}", x, g.get(p, {}).get("somme", "absent"))
        for ev in att.get(k.replace("par_", "evolution_"), []):
            add(f"évolution {field} {ev['periode']} (%)", ev["evolution_pct"],
                g.get(ev["periode"], {}).get("evolution_pct", "absent"), 0.01)
    return out


def main(argv: list[str]) -> int:
    qs = {q["id"]: q for q in json.loads((HERE / "questions.json").read_text(encoding="utf-8"))["questions"]}
    att = json.loads((HERE / "attendu.json").read_text(encoding="utf-8"))["attendus"]
    res, ok_all, n_all = [], 0, 0
    lines = ["| Question | Justes | Valeurs | Écarts (extraits) |", "|---|---|---|---|"]
    for a in att:
        cs = checks(qs[a["id"]], a)
        ok = sum(1 for c in cs if c[3])
        ok_all, n_all = ok_all + ok, n_all + len(cs)
        res.append({"id": a["id"], "justes": ok, "valeurs": len(cs),
                    "detail": [{"valeur": c[0], "attendu": c[1], "obtenu": c[2], "juste": c[3]} for c in cs]})
        bad = "; ".join(f"{c[0]} : {str(c[2])[:60]}" for c in cs if not c[3])[:240]
        lines.append(f"| {a['id']} | {ok} | {len(cs)} | {bad.replace('|', '/')} |")
    lines.append(f"| **Total** | **{ok_all}** | **{n_all}** | {100 * ok_all / n_all:.1f} % |")
    print("\n".join(lines))
    if len(argv) > 1:
        Path(argv[1]).write_text(json.dumps({"justes": ok_all, "valeurs": n_all, "questions": res}, ensure_ascii=False,
                                            indent=1, default=str) + "\n", encoding="utf-8")
    return 0 if ok_all == n_all else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
