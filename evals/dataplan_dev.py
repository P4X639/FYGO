#!/usr/bin/env python3
"""V0.22 chantier C — banc de DÉVELOPPEMENT hors modèle du planificateur déterministe (chat/dataplan.py), sur des jeux
CONSOMMÉS seulement (outils_v021.json, j3) : la question → plan → outil réel (chat.tools, racines remplacées) → réponse
composée → valeur attendue présente ? Aucun appel au modèle. Usage : python3 evals/dataplan_dev.py [v021|j3]"""
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H.parent))
sys.path.insert(0, str(H))
from chat import dataplan as P, tools as T  # noqa: E402
import j3_e2e as j3  # noqa: E402

ROOTS = [(H / "data_v012" / "jeux").resolve()]
T._data_roots = lambda a: ROOTS


def run_plan(q):
    names = P.FICHIER.findall(q)
    if not names:
        return None, "pas de fichier", ""
    path = T._data_file(None, names[0])
    sch = P.schema_de(path, ROOTS, T._data_limits())
    p = P.plan(q, path, sch)
    if isinstance(p, P.Refus):
        return p, p.motif, ""
    fn = {"data_query": T._data_query, "data_profile": T._data_profile, "data_analyse": T._data_analyse}[p.outil]
    out = fn(None, p.args, "")
    unit = None
    return p, P.compose(p, out, unit), out


sys.path.insert(0, str(H))
import oracle_v022 as O  # noqa: E402

# questions de DÉVELOPPEMENT écrites pour des formes absentes de outils_v021 (classement, lignes, distincts, seuils, dates) ;
# fichiers de data_v012 seulement (stocks.csv et interventions.csv du jeu gelé ne sont jamais utilisés ici)
DEV = [
    ("X1", "Dans ventes.csv, quelle région a la plus grande quantité vendue hors retours (Retour = non), et combien ?",
     dict(fichier="ventes.csv", filtres=[["Retour", "=", "non"]], agg="somme", mesure="Quantité", par="Région", top=1)),
    ("X2", "releves_magasins.csv : quel magasin a le Montant TTC moyen le plus faible ?",
     dict(fichier="releves_magasins.csv", agg="moyenne", mesure="Montant TTC", par="Magasin", top=1, ordre="asc")),
    ("X3", "Liste les 4 tickets les plus chers de releves_magasins.csv (Montant TTC).",
     dict(fichier="releves_magasins.csv", lignes="Ticket", mesure="Montant TTC", top=4, agg="max")),
    ("X4", "Combien de produits différents sont vendus dans ventes.csv ?", dict(fichier="ventes.csv", distincts="Produit")),
    ("X5", "Combien de tickets comptent plus de 25 articles (Articles > 25) dans releves_magasins.csv ?",
     dict(fichier="releves_magasins.csv", filtres=[["Articles", ">", 25]], agg="compte")),
    ("X6", "Quel est le Montant TTC maximal d'un ticket du rayon Frais en juin 2024 dans releves_magasins.csv ?",
     dict(fichier="releves_magasins.csv", filtres=[["Rayon", "=", "Frais"], ["Horodatage", "mois", "2024-06"]], agg="max", mesure="Montant TTC")),
    ("X7", "ventes.csv : nombre de commandes du canal Web au troisième trimestre 2025 ?",
     dict(fichier="ventes.csv", filtres=[["Canal", "=", "Web"], ["Date", "trimestre", "2025-T3"]], agg="compte")),
    ("X8", "Dans releves_magasins.csv, quel est le Montant TTC total du 01/02/2024 au 29/02/2024 ?",
     dict(fichier="releves_magasins.csv", filtres=[["Horodatage", "date>=", "2024-02-01"], ["Horodatage", "date<", "2024-03-01"]], agg="somme", mesure="Montant TTC")),
    ("X9", "Quelle est la quantité médiane par ligne dans la catégorie Textile de ventes.csv ?",
     dict(fichier="ventes.csv", filtres=[["Catégorie", "=", "Textile"]], agg="mediane", mesure="Quantité")),
    ("X10", "Combien de valeurs manquantes contient la colonne Remise de ventes.csv ?",
     dict(fichier="ventes.csv", manquants_de="Remise", brut=True)),
    ("X11", "releves_magasins.csv : quels sont les 2 rayons qui ont le plus de tickets ?",
     dict(fichier="releves_magasins.csv", agg="compte", par="Rayon", top=2)),
    ("X12", "Dans ventes.csv, quelle est la moyenne du prix unitaire pour le canal Marketplace ?",
     dict(fichier="ventes.csv", filtres=[["Canal", "=", "Marketplace"]], agg="moyenne", mesure="Prix unitaire")),
]


def judge(txt, want):
    if isinstance(want, list) and want and isinstance(want[0], tuple):
        ok = all(k in txt for k, _ in want) and all(j3.judge_data(txt, v) in ("juste", "arrondi") for _, v in want)
        return "juste" if ok else "faux"
    if isinstance(want, list):
        return "juste" if all(w in txt for w in want) else "faux"
    return j3.judge_data(txt, want)


def main(argv):
    if argv and argv[0] == "x":
        ok = 0
        for i, q, spec in DEV:
            want = O.compute(spec)
            try:
                p, txt, out = run_plan(q)
            except Exception as e:  # noqa: BLE001
                p, txt, out = None, f"EXC {type(e).__name__}: {e}", ""
            v = judge(txt, want) if p is not None and not isinstance(p, P.Refus) else "refus"
            ok += v == "juste" or v == "arrondi"
            print(f"{i:<4} {v:<7} {str(want)[:60]} | {getattr(p, 'args', getattr(p, 'motif', ''))}")
            if v not in ("juste", "arrondi"):
                print("     ", txt[:400].replace("\n", " "))
        print("justes", ok, "/", len(DEV))
        return
    J = json.loads((H / "outils_v021.json").read_text())
    ok = 0
    for x in J["donnees"]:
        try:
            p, txt, out = run_plan(x["question"])
        except Exception as e:  # noqa: BLE001
            p, txt, out = None, f"EXC {type(e).__name__}: {e}", ""
        v = j3.judge_data(txt, x["attendu"]) if p is not None and not isinstance(p, P.Refus) else "refus"
        inv = P.inventes(txt, [out], x["question"]) if out else []
        ok += v in ("juste", "arrondi")
        print(f"{x['id']:<4} {v:<8} attendu {x['attendu']:<14} inv={inv} | {getattr(p, 'args', getattr(p, 'motif', ''))}")
        if v not in ("juste", "arrondi"):
            print("     ", txt[:300].replace("\n", " "))
    print("justes", ok, "/", len(J["donnees"]))
    for x in J["sans_outil"]:
        print(x["id"], "données ?", P.FICHIER.findall(x["question"]))


if __name__ == "__main__":
    main(sys.argv[1:])
