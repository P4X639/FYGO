#!/usr/bin/env python3
"""Compare, chiffre par chiffre, le journal de calcul de `fygo data analyse` à l'oracle indépendant. N'importe pas `fygo`.

Usage : python3 demo-v010/comparer.py attendu.json journal.json [étiquette]   → tableau Markdown ; code 0 si 0 écart
Tolérance : égalité exacte pour les entiers et listes, 1e-9 relatif pour les montants (sommes de flottants).
"""
import json
import math
import sys


def close(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9)
    return a == b


def rows(att: dict, j: dict) -> list[tuple]:
    by_lib = {e["libelle"]: e for e in j["calculs"]}
    prof = next(e for e in j["calculs"] if e["libelle"].startswith("Qualité"))
    an = next(e for e in j["calculs"] if e["libelle"].startswith("Valeurs aberrantes"))
    tot = next(e for e in j["calculs"] if e["libelle"].startswith("Total de"))
    reg = next(e for e in j["calculs"] if e["libelle"].endswith("(classement)"))
    mon = next(e for e in j["calculs"] if e["libelle"].endswith("mensuel"))
    del by_lib
    out = [("lignes dans le fichier", att["lignes_fichier"], prof["lignes"]["fichier"], prof["id"]),
           ("doublons retirés", att["doublons_retires"], prof["lignes"]["exclues_doublons"], prof["id"]),
           ("enregistrements doublons", att["doublons_enregistrements"],
            prof["resultat"]["resultat"]["dedoublonnage"]["enregistrements_retires"], prof["id"]),
           ("lignes retenues", att["lignes_retenues"], prof["lignes"]["retenues"], prof["id"]),
           ("CA manquant par cause", att["ca_manquant_par_cause"], tot["lignes"].get("mesure_manquante"), tot["id"]),
           ("lignes avec CA", att["lignes_avec_ca"], tot["valeurs_cles"]["compte(ca)"], tot["id"]),
           ("CA total", att["ca_total"], tot["valeurs_cles"]["somme(ca)"], tot["id"]),
           ("CA moyen par ligne", att["ca_moyen_par_ligne"], tot["valeurs_cles"]["moyenne(ca)"], tot["id"])]
    fy = {x["valeur"]: x for x in reg["valeurs_cles"]}
    out.append(("classement des régions", [r["region"] for r in att["ca_par_region"]], [x["valeur"] for x in reg["valeurs_cles"]], reg["id"]))
    for r in att["ca_par_region"]:
        f = fy.get(r["region"], {})
        out += [(f"CA {r['region']}", r["ca"], f.get("somme"), reg["id"]), (f"lignes {r['region']}", r["lignes"], f.get("lignes"), reg["id"]),
                (f"part {r['region']}", r["part"], f.get("part"), reg["id"])]
    fm = {x["mois"]: x for x in mon["valeurs_cles"]}
    for m in att["ca_mensuel"]:
        out.append((f"CA {m['mois']}", m["ca"], fm.get(m["mois"], {}).get("somme"), mon["id"]))
    out.append(("mois distincts", len(att["ca_mensuel"]), len(mon["valeurs_cles"]), mon["id"]))
    d = an["resultat"]["resultat"]["colonnes"]["ca"]
    out += [("IQR borne basse", att["iqr"]["borne_basse"], d["iqr"]["borne_basse"], an["id"]),
            ("IQR borne haute", att["iqr"]["borne_haute"], d["iqr"]["borne_haute"], an["id"]),
            ("aberrantes IQR (enregistrements)", att["iqr"]["aberrantes"], [v["enregistrement"] for v in d["iqr"]["valeurs"]], an["id"]),
            ("écart-type du CA", att["zscore"]["ecart_type"], d["zscore"]["ecart_type"], an["id"]),
            ("aberrantes z > 3 (enregistrements)", att["zscore"]["aberrantes"], [v["enregistrement"] for v in d["zscore"]["valeurs"]], an["id"])]
    return out


def main(argv) -> int:
    att, j = json.load(open(argv[0])), json.load(open(argv[1]))
    label = argv[2] if len(argv) > 2 else argv[1]
    lines = [f"### {label}", "", "| Chiffre | Oracle | FYGO | Calcul | Accord |", "|---|---|---|---|---|"]
    bad = 0
    for name, a, f, cid in rows(att, j):
        ok = close(a, f) if not isinstance(a, (list, dict)) else (
            a == f if not isinstance(a, dict) else (f is not None and all(close(a[k], f.get(k)) for k in a) and set(a) == set(f)))
        bad += not ok
        fmt = lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else (f"{v:.6f}" if isinstance(v, float) else str(v))  # noqa: E731
        if isinstance(a, list) and len(a) > 8:
            fa, ff = f"{len(a)} valeurs", (f"{len(f)} valeurs" if isinstance(f, list) else str(f))
        else:
            fa, ff = fmt(a), fmt(f)
        lines.append(f"| {name} | {fa} | {ff} | {cid} | {'oui' if ok else '**NON**'} |")
    lines += ["", f"{len(lines) - 4} comparaisons, {bad} écart(s)."]
    print("\n".join(lines))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
