"""Analyse complète et TRAÇABLE d'un fichier de données (V0.10, `fygo data analyse`, outil du chat `data_analyse`).

Une mesure (colonne numérique, ou colonne calculée « ca = quantite * prix * (1 - remise) »), des dimensions (ex. région),
une période (colonne de date → mois) ; le module enchaîne des opérations déclaratives de `fygo.dataset` sur UNE lecture du
fichier et écrit :

- `journal.json` — journal de calcul : chaque chiffre du rapport porte un identifiant (C01, C02…) relié à son opération
  exacte (formule, filtres, colonnes, règle des manquants et des doublons), aux lignes sources (retenues / exclues et
  pourquoi, empreinte de la liste), à l'empreinte SHA-256 du fichier et à celle du résultat. Le résultat complet de chaque
  calcul y figure : `python3 -m fygo data verify journal.json` relit le fichier et recalcule tout ;
- `rapport.md` et `rapport.html` (autonome : SVG en ligne, aucun script, CSP stricte) : chiffres suivis de leur identifiant ;
- `graphique_*.svg` (accessibles, déterministes) et `Cxx.csv` (tableaux neutralisés contre l'injection de formules).

Aucun code fourni n'est exécuté (expressions analysées par `fygo.dataexpr`), rien n'est écrit hors du dossier de sortie.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
from pathlib import Path

from . import dataset as D
from .guardian import Denied

VERSION = "fygo.dataanalyse 0.1"


def fr(v, nd: int = 2) -> str:
    """Nombre au format français (espace fine insécable pour les milliers, virgule décimale)."""
    if v is None:
        return "—"
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)
    s = f"{v:,.{nd}f}" if isinstance(v, float) else f"{v:,d}"
    return s.replace(",", " ").replace(".", ",")


def _mesure(mesure: str, columns: list[str]) -> tuple[str, list[str]]:
    """(nom de la mesure, colonnes calculées à ajouter)."""
    m = (mesure or "").strip()
    if not m:
        raise D.DataError("analyse : --mesure requise (colonne numérique ou « nom = expression »)")
    if "=" in m:
        return m.partition("=")[0].strip(), [m]
    if m not in columns:
        raise D.DataError(f"analyse : colonne de mesure inconnue « {m} »")
    return m, []


def _lines(r: dict, mesure: str | None = None) -> dict:
    """Lignes sources d'un calcul : total, retenues, exclues (filtre, doublons), mesure manquante (par cause)."""
    p, res = r["provenance"], r["resultat"]
    used = r["enregistrements_utilises"]["compte"]
    dd = res.get("dedoublonnage", {}).get("retirees_de_la_selection", 0)
    d = {"fichier": p["total_enregistrements"], "retenues": used, "exclues_doublons": dd,
         "exclues_filtres": p["total_enregistrements"] - used - dd, "empreinte_liste": r["enregistrements_utilises"]["empreinte"]}
    cc = res.get("colonnes_calculees", {}).get(mesure or "", {})
    if cc:
        d["mesure_manquante"] = cc["manquantes_dans_selection"]
        d["mesure_calculee_sur"] = used - sum(cc["manquantes_dans_selection"].values())
    return d


def analyse(fichier, out_dir, roots: list[Path], limits: D.Limits | None = None, *, mesure: str, dimensions=None,
            periode: str | None = None, feuille: str | None = None, filtres=None, manquants=None, dedoublonner: bool = True,
            seuil_z: float = 3.0, calculs=None, ecrire: bool = True) -> dict:
    from . import datachart as C
    limits = limits or D.Limits()
    dims = [d for d in (dimensions or []) if d][:4]
    out = Path(os.path.expanduser(str(out_dir))) if ecrire else None
    if out is not None:
        if out.is_symlink() or (out.exists() and not out.is_dir()):
            raise Denied(f"dossier de sortie refusé (lien symbolique ou fichier) : {out}")
    # première lecture : seulement pour connaître les colonnes (les noms de calculs ne doivent pas les masquer)
    head = D.load(fichier, roots, limits, feuille, D.Clock(limits.delai_s))
    name, mcalc = _mesure(mesure, head.columns)
    calcs = list(calculs or []) + mcalc
    mois = None
    if periode:
        if periode not in head.columns:
            raise D.DataError(f"analyse : colonne de période inconnue « {periode} »")
        taken = set(head.columns) | {c.partition("=")[0].strip() for c in calcs}
        mois = next(n for n in ("mois", "mois_calc", "mois_periode") if n not in taken)
        calcs.append(f"{mois} = mois([{periode}])")
    base = {"fichier": fichier, "feuille": feuille, "filtres": list(filtres or []), "manquants": D.parse_missing(manquants),
            "calculs": calcs}
    if dedoublonner:
        base["dedoublonner"] = True
    prep = D.prepare(base, roots, limits, D.Clock(limits.delai_s))
    t, types = prep[0], prep[1]
    if name not in t.columns or types[name][0] not in ("entier", "decimal"):
        raise D.DataError(f"analyse : la mesure « {name} » n'est pas numérique ({types.get(name, ('absente',))[0]})")
    for d in dims:
        if d not in t.columns:
            raise D.DataError(f"analyse : dimension inconnue « {d} »")
    entries: list[dict] = []

    def calc(libelle: str, formule: str, op: dict, cles=None) -> dict:
        r = D.run(dict(base, **op), roots, limits, prep)
        cid = f"C{len(entries) + 1:02d}"
        e = {"id": cid, "libelle": libelle, "formule": formule, "operation": D.describe_op(r["operation"]),
             "colonnes": sorted({c for c in [name] + dims + ([periode] if periode else []) if c}),
             "filtres": r["operation"]["filtres"], "lignes": _lines(r, name), "fichier": r["provenance"]["fichier"],
             "sha256_fichier": r["provenance"]["sha256"], "empreinte_resultat": r["empreinte_resultat"], "resultat": r}
        if cles:
            e["valeurs_cles"] = cles(r["resultat"])
        entries.append(e)
        return e

    expr = next((c.partition("=")[2].strip() for c in mcalc), None)
    mdef = f"{name} = {expr}" if expr else name
    q = calc("Qualité des données (profil de toutes les colonnes)", "profil : compte, manquants, distincts, statistiques",
             {"type": "profil"})
    an = calc(f"Valeurs aberrantes de {name}", f"IQR 1,5 et |z| > {seuil_z:g} sur {mdef}",
              {"type": "anomalies", "colonnes": [name], "seuil_z": seuil_z})
    tot = calc(f"Total de {name}", f"somme({name}) sur toutes les lignes retenues ; {mdef}",
               {"type": "groupby", "by": [], "agg": [f"somme:{name}", f"compte:{name}", f"moyenne:{name}", "compte"]},
               lambda res: dict(zip(res["colonnes"], res["lignes"][0])))
    total = tot["valeurs_cles"][f"somme({name})"]
    by_dim = []
    for d in dims:
        e = calc(f"{name} par {d} (classement)", f"somme({name}) par {d}, tri décroissant ; {mdef}",
                 {"type": "groupby", "by": [d], "agg": [f"somme:{name}", f"compte:{name}", f"moyenne:{name}"],
                  "tri": [f"somme({name}):desc"]},
                 lambda res: [{"rang": k + 1, "valeur": row[0], "somme": row[1], "lignes": row[2],
                               "part": (row[1] / total if total and row[1] is not None else None)}
                              for k, row in enumerate(res["lignes"])])
        by_dim.append((d, e))
    month = pivot = None
    if mois:
        month = calc(f"{name} mensuel", f"somme({name}) par mois({periode}) ; {mdef}",
                     {"type": "groupby", "by": [mois], "agg": [f"somme:{name}", f"compte:{name}"]},
                     lambda res: [{"mois": row[0], "somme": row[1], "lignes": row[2]} for row in res["lignes"]])
        if dims:
            pivot = calc(f"{name} par {dims[0]} et par mois", f"somme({name}) : {dims[0]} × mois({periode}) ; {mdef}",
                         {"type": "pivot", "lignes": dims[0], "colonnes_pivot": mois, "agg": f"somme:{name}"})
    alerts = _outlier_impact(t, an, name, by_dim, month, mois)
    used = set(next((c["variables"] for c in t.meta.get("calculs", []) if c["nom"] == name), [name]))
    calc_names = {c["nom"] for c in t.meta.get("calculs", [])}
    unused = [c for c in t.columns if c not in used and c not in calc_names and c not in dims and c != periode
              and types[c][0] in ("entier", "decimal")]
    if unused:
        alerts.append({"colonnes": unused, "calculs": [q["id"]],
                       "texte": f"Colonnes numériques du fichier NON utilisées par la mesure « {mdef} » : {', '.join(unused)}. "
                                "Si elles entrent dans la définition attendue (remise, coût, taxe…), la mesure est à redéfinir."})
    # graphiques : rendus des résultats ci-dessus (rattachés à leur calcul)
    charts = []
    p = q["resultat"]["provenance"]
    src = f"Source : {p['fichier']} (SHA-256 {p['sha256'][:16]}…)"
    for d, e in by_dim:
        rows = [x for x in e["valeurs_cles"] if x["somme"] is not None][:30]
        title = f"{name} par {d} [{e['id']}]"
        svg = C.bar(title, [x["valeur"] for x in rows], [x["somme"] for x in rows], value_label=f"somme({name})",
                    category_label=d, desc=f"Barres : somme de {name} pour {len(rows)} valeurs de {d}, calcul {e['id']}. {src}.")
        charts.append((f"graphique_{e['id']}.svg", title, svg, e["id"]))
    if month:
        pts = [[x["mois"] + "-01", x["somme"]] for x in month["valeurs_cles"] if x["mois"] != "(vide)"]
        title = f"{name} mensuel [{month['id']}]"
        svg = C.line(title, pts, x_label=f"mois ({periode})", y_label=f"somme({name})",
                     desc=f"Courbe : somme de {name} par mois, {len(pts)} mois, calcul {month['id']} (point au 1er du mois). {src}.")
        charts.append((f"graphique_{month['id']}.svg", title, svg, month["id"]))
    journal = {"module": VERSION, "fichier": p["chemin"], "sha256": p["sha256"], "mesure": mdef, "dimensions": dims,
               "periode": periode,
               "regles": {"mesure": mdef,
                          "manquants": "cellules vides + marqueurs " + ", ".join(base["manquants"]) + " ; une variable manquante "
                                       "rend la mesure manquante pour la ligne (exclue des sommes, comptée par cause)",
                          "doublons": ("lignes exactement identiques retirées, première occurrence gardée" if dedoublonner
                                       else "conservés"),
                          "mois": f"mois({periode}) = AAAA-MM de la date ; date manquante → mois « (vide) »" if periode else None,
                          "arrondis": "valeurs exactes ici ; le rapport arrondit à 2 décimales"},
               "alertes": alerts,
               "calculs": entries,
               "graphiques": [{"fichier": n, "titre": ttl, "calcul": cid, "sha256": hashlib.sha256(svg.encode()).hexdigest()}
                              for n, ttl, svg, cid in charts],
               "verification": "python3 -m fygo data verify journal.json"}
    summary = {"journal": journal, "rapport_md": render_md(journal), "fichiers": []}
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        files = {"journal.json": json.dumps(journal, ensure_ascii=False, indent=1, default=str) + "\n",
                 "rapport.md": summary["rapport_md"], "rapport.html": render_html(journal, charts)}
        for n, _, svg, _ in charts:
            files[n] = svg
        for e in entries:
            if e["resultat"]["operation"]["type"] in ("groupby", "pivot", "anomalies"):
                files[f"{e['id']}.csv"] = D.export(e["resultat"], "csv")
        for n, txt in files.items():
            D._safe_write(out / n, txt)
        summary["fichiers"] = sorted(files)
        summary["dossier"] = str(out.resolve())
    return summary


def _outlier_impact(t, an: dict, name: str, by_dim: list, month: dict | None, mois: str | None) -> list[dict]:
    """Poids de chaque valeur aberrante (z-score) dans son groupe de chaque dimension et dans son mois : un classement ou un pic
    mensuel porté par une seule ligne doit être signalé, pas présenté comme une tendance. Tout vient des calculs Cxx."""
    d = an["resultat"]["resultat"]["colonnes"].get(name, {})
    out = []
    for v in d.get("zscore", {}).get("valeurs", [])[:5]:
        row = t.rows[v["enregistrement"] - 1]
        parts, ids = [], [an["id"]]
        for dim, e in by_dim:
            key = row[t.columns.index(dim)].strip() or "(vide)"
            g = next((x for x in e["valeurs_cles"] if str(x["valeur"]) == key), None)
            if g and g["somme"]:
                parts.append(f"{fr(100 * v['valeur'] / g['somme'], 1)} % de {name} de {dim} = {key} (rang {g['rang']})")
                ids.append(e["id"])
        if month and mois:
            key = row[t.columns.index(mois)].strip() or "(vide)"
            g = next((x for x in month["valeurs_cles"] if x["mois"] == key), None)
            if g and g["somme"]:
                parts.append(f"{fr(100 * v['valeur'] / g['somme'], 1)} % de {name} du mois {key}")
                ids.append(month["id"])
        out.append({"enregistrement": v["enregistrement"], "valeur": v["valeur"], "z": v["z"], "calculs": ids,
                    "texte": f"Valeur aberrante : enregistrement n° {v['enregistrement']}, {name} = {fr(v['valeur'])} (z = {fr(v['z'])}) ; "
                             + ("elle représente " + " ; ".join(parts) if parts else "aucun groupe concerné")
                             + ". À vérifier avant toute conclusion."})
    return out


def _pct(x) -> str:
    return "—" if x is None else fr(100 * x, 1) + " %"


def key_figures(j: dict) -> list[tuple[str, str, str]]:
    """(libellé, valeur formatée, identifiant de calcul) des chiffres clés."""
    c = {e["id"]: e for e in j["calculs"]}
    name = j["mesure"].partition("=")[0].strip()
    tot = next(e for e in j["calculs"] if e["libelle"].startswith("Total de"))
    v = tot["valeurs_cles"]
    out = [(f"{name} total", fr(v[f"somme({name})"]), tot["id"]),
           ("lignes retenues", fr(tot["lignes"]["retenues"]), tot["id"]),
           (f"lignes où {name} est calculé", fr(v[f"compte({name})"]), tot["id"])]
    for e in j["calculs"]:
        if e["libelle"].endswith("(classement)") and e["valeurs_cles"]:
            best = e["valeurs_cles"][0]
            out.append((f"1re valeur de {e['libelle'].split(' par ')[1].split(' (')[0]}", f"{best['valeur']} : {fr(best['somme'])} "
                        f"({_pct(best['part'])})", e["id"]))
    del c
    return out


def render_md(j: dict) -> str:
    md = D.md_cell
    name = j["mesure"].partition("=")[0].strip()
    L = [f"# Rapport d'analyse — {md(Path(j['fichier']).name)}", "",
         f"Produit par `fygo data analyse` ({VERSION}). Chaque chiffre est suivi de l'identifiant du calcul qui le produit "
         "(`[C03]`) ; le détail (formule, filtres, lignes retenues et exclues, empreintes) est dans `journal.json`, recalculable "
         "par `python3 -m fygo data verify journal.json`.", "",
         f"Fichier : `{md(j['fichier'])}` — SHA-256 `{j['sha256']}`", "", "## Chiffres clés", ""]
    L += [f"- {md(lab)} : **{md(val)}** [{cid}]" for lab, val, cid in key_figures(j)]
    if j.get("alertes"):
        L += ["", "## Points d'attention", ""] + [f"- {md(a['texte'])} [{', '.join(a['calculs'])}]" for a in j["alertes"]]
    L += ["", "## Règles de calcul", ""] + [f"- {k} : {md(v)}" for k, v in j["regles"].items() if v]
    for e in j["calculs"]:
        r = e["resultat"]
        kind = r["operation"]["type"]
        L += ["", f"## [{e['id']}] {md(e['libelle'])}", "", f"Formule : `{md(e['formule'])}`", ""]
        ln = e["lignes"]
        L.append(f"Lignes : {fr(ln['fichier'])} dans le fichier, {fr(ln['retenues'])} retenues, {fr(ln['exclues_doublons'])} doublon(s) "
                 f"retiré(s), {fr(ln['exclues_filtres'])} exclue(s) par filtre"
                 + (f", {name} manquant(e) sur {fr(sum(ln['mesure_manquante'].values()))} ligne(s) "
                    f"({md(', '.join(f'{k} : {n}' for k, n in ln['mesure_manquante'].items()))})" if ln.get("mesure_manquante") else "")
                 + ".")
        L.append("")
        if kind == "profil":
            cols = r["resultat"]["colonnes"]
            L.append(D.md_table(["Colonne", "Type", "Renseignées", "Manquantes", "Distinctes", "Min", "Max"],
                                [[c["nom"], c["type"], c["compte"], c["manquants"], c["distincts"], c.get("min"), c.get("max")]
                                 for c in cols]))
            dd = r["resultat"]["anomalies"]["doublons"]
            L += ["", f"Doublons exacts restant après dédoublonnage : {dd['lignes_en_trop']}."]
        elif kind == "anomalies":
            for col, d in r["resultat"]["colonnes"].items():
                iq, z = d.get("iqr"), d.get("zscore")
                if iq:
                    L.append(f"- IQR : bornes [{fr(iq['borne_basse'])} ; {fr(iq['borne_haute'])}], {iq['compte']} valeur(s) hors bornes"
                             + (" — enregistrements " + ", ".join(str(v["enregistrement"]) for v in iq["valeurs"][:15]) if iq["compte"] else ""))
                if z:
                    L.append(f"- z-score > {z['seuil']:g} : {z['compte']} valeur(s)"
                             + (" — " + ", ".join(f"n° {v['enregistrement']} ({fr(v['valeur'])}, z = {fr(v['z'])})"
                                                  for v in z["valeurs"][:10]) if z["compte"] else ""))
        elif e.get("valeurs_cles") and isinstance(e["valeurs_cles"], list) and "rang" in e["valeurs_cles"][0]:
            L.append(D.md_table(["Rang", "Valeur", f"Somme de {name}", "Lignes", "Part"],
                                [[x["rang"], x["valeur"], fr(x["somme"]), x["lignes"], _pct(x["part"])] for x in e["valeurs_cles"]]))
        elif e.get("valeurs_cles") and isinstance(e["valeurs_cles"], list):
            L.append(D.md_table(["Mois", f"Somme de {name}", "Lignes"],
                                [[x["mois"], fr(x["somme"]), x["lignes"]] for x in e["valeurs_cles"]]))
        else:
            hd, rows = D.result_table(r)
            L.append(D.md_table(hd, [[fr(v) if isinstance(v, float) else v for v in row] for row in rows]))
        L += ["", f"Empreinte du résultat : `{e['empreinte_resultat']}`"]
    if j["graphiques"]:
        L += ["", "## Graphiques", ""] + [f"![{md(g['titre'])}]({g['fichier']}) — calcul [{g['calcul']}]" for g in j["graphiques"]]
    return "\n".join(L) + "\n"


def render_html(j: dict, charts: list) -> str:
    """HTML autonome : le Markdown n'est pas interprété ; on reconstruit les blocs échappés + SVG en ligne."""
    esc = html.escape
    blocks = [f"<p>Fichier : <code>{esc(j['fichier'])}</code> — SHA-256 <code>{esc(j['sha256'])}</code></p>",
              "<h2>Chiffres clés</h2><ul>" + "".join(f"<li>{esc(lab)} : <strong>{esc(val)}</strong> [{cid}]</li>"
                                                    for lab, val, cid in key_figures(j)) + "</ul>",
              ("<h2>Points d'attention</h2><ul>" + "".join(f"<li>{esc(a['texte'])} [{', '.join(a['calculs'])}]</li>"
                                                          for a in j.get("alertes", [])) + "</ul>" if j.get("alertes") else ""),
              "<h2>Règles de calcul</h2><ul>" + "".join(f"<li>{esc(k)} : {esc(str(v))}</li>" for k, v in j["regles"].items() if v) + "</ul>"]
    for e in j["calculs"]:
        hd, rows = D.result_table(e["resultat"])
        ln = e["lignes"]
        blocks.append(f"<h2>[{e['id']}] {esc(e['libelle'])}</h2><p>Formule : <code>{esc(e['formule'])}</code><br>"
                      f"Lignes : {ln['fichier']} dans le fichier, {ln['retenues']} retenues, {ln['exclues_doublons']} doublon(s) retiré(s), "
                      f"{ln['exclues_filtres']} exclue(s) par filtre"
                      + (f", mesure manquante : {esc(json.dumps(ln['mesure_manquante'], ensure_ascii=False))}" if ln.get("mesure_manquante") else "")
                      + "</p>" + D.html_table(hd, rows[:200])
                      + f"<p class=\"src\">Empreinte du résultat : {e['empreinte_resultat']}</p>")
    for n, ttl, svg, cid in charts:
        blocks.append(f"<h2>{esc(ttl)}</h2><figure>{svg}</figure>")
    return D.html_page(f"Rapport d'analyse — {Path(j['fichier']).name}", blocks, "Journal de calcul : journal.json — "
                       "vérification : python3 -m fygo data verify journal.json")
