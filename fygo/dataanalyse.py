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
import re
import unicodedata
from pathlib import Path

from . import dataset as D
from .guardian import Denied

VERSION = "fygo.dataanalyse 0.2"


def fr(v, nd: int = 2) -> str:
    """Nombre au format français (espace fine insécable pour les milliers, virgule décimale)."""
    if v is None:
        return "—"
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)
    s = f"{v:,.{nd}f}" if isinstance(v, float) else f"{v:,d}"
    return s.replace(",", " ").replace(".", ",")


def _words(name: str) -> list[str]:
    """Mots d'un nom de colonne : minuscules, sans accents, séparés par tout caractère non alphanumérique."""
    s = "".join(ch for ch in unicodedata.normalize("NFD", str(name).lower()) if unicodedata.category(ch) != "Mn")
    return [w for w in re.split(r"[^a-z0-9]+", s) if w]


def _stem(name: str) -> str:
    w = _words(name)
    return w[0] if w and len(w[0]) >= 3 else ""


_RENAMED = re.compile(r"nom de colonne en double renommé : (.+) → (.+)")


def repeated_headers(meta: dict) -> dict:
    """{en-tête : [colonnes]} pour un en-tête présent plusieurs fois dans le fichier (renommé nom_2, nom_3… à la lecture)."""
    out: dict = {}
    for n in meta.get("notes", []):
        m = _RENAMED.fullmatch(n)
        if m:
            out.setdefault(m[1], [m[1]]).append(m[2])
    return out


def _quote(cols) -> str:
    return ", ".join(f"« {c} »" for c in cols)


def resolve_column(name: str, columns: list[str], repeated: dict, role: str) -> str:
    """Nom donné → colonne du fichier, SANS deviner (V0.11) : nom exact, ou unique colonne de même nom à la casse et aux
    accents près. Un en-tête répété, ou un nom qui désigne plusieurs colonnes (« montant » → « Montant HT », « Montant TTC »),
    est REFUSÉ en nommant les candidates ; un nom inconnu est refusé en proposant la colonne proche s'il y en a une."""
    n = str(name or "").strip()
    if n in repeated:
        raise D.DataError(f"analyse : {role} « {n} » ambiguë : l'en-tête « {n} » apparaît {len(repeated[n])} fois dans le fichier "
                          f"(colonnes {_quote(repeated[n])}) ; aucune n'est choisie par défaut : préciser laquelle")
    if n in columns:
        return n
    w = _words(n)
    same = [c for c in columns if w and _words(c) == w]
    if len(same) == 1:
        return same[0]
    cands = same or [c for c in columns if w and set(w) <= set(_words(c))]
    if len(cands) > 1:
        raise D.DataError(f"analyse : {role} « {n} » ambiguë : plusieurs colonnes correspondent ({_quote(cands)}) ; "
                          "aucune n'est choisie par défaut : préciser laquelle (nom exact)")
    if cands:
        raise D.DataError(f"analyse : {role} inconnue « {n} » ; colonne proche : « {cands[0]} » (donner le nom exact)")
    raise D.DataError(f"analyse : {role} inconnue « {n} » (colonnes : {', '.join(columns[:30])})")


def _mesure(mesure: str, columns: list[str], repeated: dict | None = None) -> tuple[str, list[str]]:
    """(nom de la mesure, colonnes calculées à ajouter)."""
    m = (mesure or "").strip()
    if not m:
        raise D.DataError("analyse : --mesure requise (colonne numérique ou « nom = expression »)")
    if "=" in m:
        from . import dataexpr as X
        name, _, expr = m.partition("=")
        try:
            used = X.parse_calc(m, columns)["variables"]
        except X.ExprError:
            used = []                               # l'erreur précise sera levée par la préparation
        for v in used:
            if v in (repeated or {}):
                resolve_column(v, columns, repeated, "colonne de l'expression")
        return name.strip(), [m]
    return resolve_column(m, columns, repeated or {}, "colonne de mesure"), []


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


# --- valeurs dérivées d'un résultat (parts, évolutions) : fonctions PURES, recalculées par `verify` ----------------------
def _prev_period(key: str, kind: str, n1: bool = False) -> str | None:
    """Période calendaire immédiatement précédente ; avec `n1` (V0.12), même période de l'année précédente."""
    try:
        if kind == "annee":
            return str(int(key) - 1)
        y, n = key.split("-")
        y = int(y)
        if n1:
            return f"{y - 1}-{n}" if (kind == "mois" and 1 <= int(n) <= 12) or (kind == "trimestre" and n in
                                                                                     ("T1", "T2", "T3", "T4")) else None
        if kind == "mois":
            m = int(n)
            return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
        q = int(n[1:]) if n[:1] == "T" else 0
        return (f"{y - 1}-T4" if q == 1 else f"{y}-T{q - 1}") if 1 <= q <= 4 else None
    except (ValueError, IndexError):
        return None


def derive(spec: dict, res: dict):
    """valeurs_cles d'un calcul à partir de son résultat (groupby) : classement (rang, part du total) ou série temporelle
    (somme, lignes, évolution en % par rapport à la période calendaire IMMÉDIATEMENT précédente ; nulle pour la première
    période, si la précédente est absente du fichier — trou de calendrier — ou nulle)."""
    rows = res["lignes"]
    if spec["fonction"] == "total":
        return dict(zip(res["colonnes"], rows[0]))
    if spec["fonction"] == "classement":
        total = spec.get("total")
        return [{"rang": k + 1, "valeur": row[0], "somme": row[1], "lignes": row[2],
                 "part": (row[1] / total if total and row[1] is not None else None)} for k, row in enumerate(rows)]
    kind = spec["periode"]
    n1 = spec.get("n1") is True                 # V0.12 : comparaison à la même période de l'année précédente (N / N−1)
    keyed = [(str(row[0]) if kind == "annee" and row[0] != "(vide)" else row[0], row) for row in rows]
    sums = {k: row[1] for k, row in keyed}

    def evo(cur, ref):
        return (cur - ref) / ref * 100 if ref and cur is not None else None
    out = []
    for k, row in keyed:
        d = {kind: k, "somme": row[1], "lignes": row[2]}
        if k != "(vide)":
            if kind != "annee":
                p = _prev_period(k, kind)
                d["precedent"] = p if p in sums else None
                d["evolution_pct"] = evo(row[1], sums.get(p) if p else None)
            if n1:
                p = _prev_period(k, kind, True)
                d["precedent_n1"] = p if p in sums else None
                d["evolution_n1_pct"] = evo(row[1], sums.get(p) if p else None)
        out.append(d)
    return out


def analyse(fichier, out_dir, roots: list[Path], limits: D.Limits | None = None, *, mesure: str, dimensions=None,
            periode: str | None = None, feuille: str | None = None, filtres=None, manquants=None, dedoublonner: bool = True,
            seuil_z: float = 3.0, calculs=None, ecrire: bool = True, normaliser: bool = True, livrables: bool = True) -> dict:
    from . import datachart as C
    limits = limits or D.Limits()
    out = Path(os.path.expanduser(str(out_dir))) if ecrire else None
    if out is not None:
        if out.is_symlink() or (out.exists() and not out.is_dir()):
            raise Denied(f"dossier de sortie refusé (lien symbolique ou fichier) : {out}")
    # première lecture : seulement pour connaître les colonnes (les noms de calculs ne doivent pas les masquer)
    head = D.load(fichier, roots, limits, feuille, D.Clock(limits.delai_s))
    rep = repeated_headers(head.meta)
    name, mcalc = _mesure(mesure, head.columns, rep)
    dims = [resolve_column(d, head.columns, rep, "dimension") for d in (dimensions or []) if d][:4]
    if periode:
        periode = resolve_column(periode, head.columns, rep, "colonne de période")
    calcs = list(calculs or []) + mcalc
    mois = trim = an_col = None
    if periode:
        taken = set(head.columns) | {c.partition("=")[0].strip() for c in calcs}
        mois = next(n for n in ("mois", "mois_calc", "mois_periode") if n not in taken)
        calcs.append(f"{mois} = mois([{periode}])")
        if normaliser:
            trim = next(n for n in ("trimestre", "trimestre_calc", "trimestre_periode") if n not in taken)
            calcs.append(f"{trim} = trimestre([{periode}])")
            an_col = next(n for n in ("annee", "annee_calc", "annee_periode") if n not in taken)   # V0.12 : N / N−1
            calcs.append(f"{an_col} = annee([{periode}])")
    base = {"fichier": fichier, "feuille": feuille, "filtres": list(filtres or []), "manquants": D.parse_missing(manquants),
            "calculs": calcs}
    if dedoublonner:
        base["dedoublonner"] = True
    if normaliser:
        base["normaliser"] = True
    prep = D.prepare(base, roots, limits, D.Clock(limits.delai_s), table=head)    # V0.12 : le fichier n'est lu qu'une fois
    t, types = prep[0], prep[1]
    norm = t.meta.get("normalisation") or {}
    used_cols = next((c["variables"] for c in t.meta.get("calculs", []) if c["nom"] == name), [name])
    for v in used_cols:
        if v in norm.get("unites_heterogenes", {}):
            raise D.DataError(f"analyse : la colonne « {v} » mélange des unités ({', '.join(norm['unites_heterogenes'][v])}) : "
                              "aucune conversion implicite ; convertir dans le fichier, ou filtrer une seule unité")
        if v in norm.get("presque_numeriques", {}):
            x = norm["presque_numeriques"][v]
            raise D.DataError(f"analyse : la colonne « {v} » est presque numérique : {x['non_numeriques']} valeur(s) non "
                              f"numérique(s) (ex. {_quote(x['exemples'])}) ; corriger ou déclarer ces valeurs manquantes (manquants)")
    if name not in t.columns or types[name][0] not in ("entier", "decimal"):
        raise D.DataError(f"analyse : la mesure « {name} » n'est pas numérique ({types.get(name, ('absente',))[0]})")
    entries: list[dict] = []

    def calc(libelle: str, formule: str, op: dict, derivation: dict | None = None) -> dict:
        r = D.run(dict(base, **op), roots, limits, prep)
        cid = f"C{len(entries) + 1:02d}"
        e = {"id": cid, "libelle": libelle, "formule": formule, "operation": D.describe_op(r["operation"]),
             "colonnes": sorted({c for c in [name] + dims + ([periode] if periode else []) if c}),
             "filtres": r["operation"]["filtres"], "lignes": _lines(r, name), "fichier": r["provenance"]["fichier"],
             "sha256_fichier": r["provenance"]["sha256"], "empreinte_resultat": r["empreinte_resultat"], "resultat": r}
        if derivation:
            e["derivation"] = derivation
            e["valeurs_cles"] = derive(derivation, r["resultat"])
        entries.append(e)
        return e

    expr = next((c.partition("=")[2].strip() for c in mcalc), None)
    mdef = f"{name} = {expr}" if expr else name
    q = calc("Qualité des données (profil de toutes les colonnes)", "profil : compte, manquants, distincts, statistiques",
             {"type": "profil"})
    aop = {"type": "anomalies", "colonnes": [name], "seuil_z": seuil_z}
    if normaliser:                              # V0.12 : valeurs du z-score listées de la plus forte à la plus faible
        aop["ordre"] = "ecart"
    an = calc(f"Valeurs aberrantes de {name}", f"IQR 1,5 et |z| > {seuil_z:g} sur {mdef}"
              + (" ; z-score listé par |z| décroissant" if normaliser else ""), aop)
    tot = calc(f"Total de {name}", f"somme({name}) sur toutes les lignes retenues ; {mdef}",
               {"type": "groupby", "by": [], "agg": [f"somme:{name}", f"compte:{name}", f"moyenne:{name}", "compte"]},
               {"fonction": "total"})
    total = tot["valeurs_cles"][f"somme({name})"]
    by_dim = []
    for d in dims:
        e = calc(f"{name} par {d} (classement)", f"somme({name}) par {d}, tri décroissant ; {mdef}",
                 {"type": "groupby", "by": [d], "agg": [f"somme:{name}", f"compte:{name}", f"moyenne:{name}"],
                  "tri": [f"somme({name}):desc"]}, {"fonction": "classement", "total": total})
        by_dim.append((d, e))
    month = quarter = year = pivot = None
    n1 = {"n1": True} if an_col else {}         # V0.12 : évolution sur un an (N / N−1) en plus de la période précédente
    n1txt = " et à la même période de l'année précédente (N−1)" if an_col else ""
    if mois:
        month = calc(f"{name} mensuel", f"somme({name}) par mois({periode}) ; évolution en % par rapport au mois précédent"
                                        f"{n1txt} ; {mdef}",
                     {"type": "groupby", "by": [mois], "agg": [f"somme:{name}", f"compte:{name}"]},
                     dict({"fonction": "serie", "periode": "mois"}, **n1))
        if trim:
            quarter = calc(f"{name} trimestriel", f"somme({name}) par trimestre({periode}) ; évolution en % par rapport au "
                                                  f"trimestre précédent{n1txt} ; {mdef}",
                           {"type": "groupby", "by": [trim], "agg": [f"somme:{name}", f"compte:{name}"]},
                           dict({"fonction": "serie", "periode": "trimestre"}, **n1))
        if an_col:
            year = calc(f"{name} annuel", f"somme({name}) par annee({periode}) ; évolution en % par rapport à l'année "
                                          f"précédente (N / N−1) ; {mdef}",
                        {"type": "groupby", "by": [an_col], "agg": [f"somme:{name}", f"compte:{name}"]},
                        {"fonction": "serie", "periode": "annee", "n1": True})
        if dims:
            pivot = calc(f"{name} par {dims[0]} et par mois", f"somme({name}) : {dims[0]} × mois({periode}) ; {mdef}",
                         {"type": "pivot", "lignes": dims[0], "colonnes_pivot": mois, "agg": f"somme:{name}"})
    alerts = _outlier_impact(t, an, name, by_dim, month, mois)
    used = set(used_cols)
    calc_names = {c["nom"] for c in t.meta.get("calculs", [])}
    file_cols = [c for c in t.columns if c not in calc_names]
    unused = [c for c in file_cols if c not in used and c not in dims and c != periode and types[c][0] in ("entier", "decimal")]
    if unused:
        alerts.append({"colonnes": unused, "calculs": [q["id"]],
                       "texte": f"Colonnes numériques du fichier NON utilisées par la mesure « {mdef} » : {', '.join(unused)}. "
                                "Si elles entrent dans la définition attendue (remise, coût, taxe…), la mesure est à redéfinir."})
    alerts += _v011_alerts(t, types, q, by_dim, used, file_cols, periode, mdef)
    # graphiques : rendus des résultats ci-dessus (rattachés à leur calcul)
    charts = []
    p = q["resultat"]["provenance"]
    src = f"Source : {p['fichier']} (SHA-256 {p['sha256'][:16]}…)"
    for d, e in by_dim:
        allrows = [x for x in e["valeurs_cles"] if x["somme"] is not None]
        rows = allrows[:30]
        more = f" — {len(rows)} premières valeurs sur {len(allrows)}" if len(allrows) > len(rows) else ""
        title = f"{name} par {d}{more} [{e['id']}]"
        svg = C.bar(title, [x["valeur"] for x in rows], [x["somme"] for x in rows], value_label=f"somme({name})",
                    category_label=d, desc=f"Barres : somme de {name} pour {len(rows)} valeurs de {d}{more}, calcul {e['id']}. {src}.")
        charts.append((f"graphique_{e['id']}.svg", title, svg, e["id"]))
    for e, kind, lab in ((month, "mois", "mensuel"), (quarter, "trimestre", "trimestriel"), (year, "annee", "annuel")):
        if not e or (kind == "annee" and len([x for x in e["valeurs_cles"] if x["annee"] != "(vide)"]) < 2):
            continue
        pts = [x for x in e["valeurs_cles"] if x[kind] != "(vide)" and x["somme"] is not None]
        title = f"{name} {lab} [{e['id']}]"
        if kind == "mois" and len(pts) >= 3:
            svg = C.line(title, [[x["mois"] + "-01", x["somme"]] for x in pts], x_label=f"mois ({periode})", y_label=f"somme({name})",
                         desc=f"Courbe : somme de {name} par mois, {len(pts)} mois, calcul {e['id']} (point au 1er du mois). {src}.")
        else:                                   # peu de points, ou trimestres : barres (une courbe à 2 points ne dit rien)
            svg = C.bar(title, [x[kind] for x in pts], [x["somme"] for x in pts], value_label=f"somme({name})",
                        category_label=f"{kind} ({periode})",
                        desc=f"Barres : somme de {name} par {kind}, {len(pts)} période(s), ordre chronologique, calcul {e['id']}. {src}.")
        charts.append((f"graphique_{e['id']}.svg", title, svg, e["id"]))
    cmp_chart = _n1_chart(C, month, name, periode, src)
    if cmp_chart:
        charts.append(cmp_chart)
    regles = {"mesure": mdef,
              "manquants": "cellules vides + marqueurs " + ", ".join(base["manquants"]) + " ; une variable manquante "
                           "rend la mesure manquante pour la ligne (exclue des sommes, comptée par cause)",
              "doublons": ("lignes exactement identiques (texte d'origine) retirées, première occurrence gardée" if dedoublonner
                           else "conservés"),
              "mois": f"mois({periode}) = AAAA-MM de la date ; date manquante → mois « (vide) »" if periode else None}
    if normaliser:
        regles["nombres_et_dates"] = norm.get("regle")
        regles["quasi_doublons"] = "signalés (identiques après normalisation : nombre et unité, date, casse, espaces), non retirés"
        if periode:
            regles["evolution"] = ("(période − période calendaire précédente) / période précédente × 100 ; non calculée pour la "
                                   "première période, si la précédente est absente du fichier ou nulle")
            regles["evolution_n1"] = ("(période − même période de l'année précédente) / celle-ci × 100 (mois M de N−1, "
                                      "trimestre Tn de N−1, année N−1) ; non calculée si elle est absente du fichier ou nulle")
    regles["arrondis"] = "valeurs exactes ici ; le rapport arrondit à 2 décimales"
    journal = {"module": VERSION, "fichier": p["chemin"], "sha256": p["sha256"], "mesure": mdef, "dimensions": dims,
               "periode": periode, "regles": regles, "alertes": alerts, "calculs": entries,
               "graphiques": [{"fichier": n, "titre": ttl, "calcul": cid, "sha256": hashlib.sha256(svg.encode()).hexdigest()}
                              for n, ttl, svg, cid in charts],
               "verification": "python3 -m fygo data verify journal.json"}
    if normaliser:
        journal["normalisation"] = {"colonnes": norm.get("colonnes", {}), "calcul": q["id"]}
        journal["quasi_doublons"] = dict(q["resultat"]["resultat"].get("quasi_doublons") or {}, calcul=q["id"])
    summary = {"journal": journal, "rapport_md": render_md(journal), "fichiers": []}
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        jtext = json.dumps(journal, ensure_ascii=False, indent=1, default=str) + "\n"
        files = {"journal.json": jtext, "rapport.md": summary["rapport_md"], "rapport.html": render_html(journal, charts)}
        for n, _, svg, _ in charts:
            files[n] = svg
        for e in entries:
            if e["resultat"]["operation"]["type"] in ("groupby", "pivot", "anomalies"):
                files[f"{e['id']}.csv"] = D.export(e["resultat"], "csv")
                files[f"{e['id']}.fr.csv"] = D.export(e["resultat"], "csv-fr")
        blobs = {n: txt.encode("utf-8") for n, txt in files.items()}
        if livrables:                           # V0.12 : classeur XLSX, rapport PDF, traçabilité CSV, manifeste
            from . import datalivrable as L
            extra, _ = L.build(journal, jtext)
            blobs.update(extra)
            man = L.manifest(journal, jtext, {n: b for n, b in blobs.items() if n != "journal.json"})
            blobs[L.MANIFESTE] = (json.dumps(man, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
        for n, b in blobs.items():
            D._safe_write_bytes(out / n, b)
        summary["fichiers"] = sorted(blobs)
        summary["dossier"] = str(out.resolve())
    return summary


def _n1_chart(C, month: dict | None, name: str, periode, src: str):
    """V0.12 : barres groupées N−1 / N par mois de l'année, pour la dernière année qui a une année précédente dans le
    fichier. Rendu du calcul mensuel (aucune valeur nouvelle)."""
    if not month:
        return None
    vals = {x["mois"]: x["somme"] for x in month["valeurs_cles"] if x["mois"] != "(vide)"}
    years = sorted({k[:4] for k in vals})
    pairs = [y for y in years if str(int(y) - 1) in years]
    if not pairs:
        return None
    n = pairs[-1]
    p = str(int(n) - 1)
    months = [f"{m:02d}" for m in range(1, 13) if f"{n}-{m:02d}" in vals or f"{p}-{m:02d}" in vals]
    title = f"{name} par mois : {n} comparé à {p} [{month['id']}]"
    svg = C.compare_bars(title, months, [(p, [vals.get(f"{p}-{m}") for m in months]), (n, [vals.get(f"{n}-{m}") for m in months])],
                         value_label=f"somme({name})", category_label=f"mois ({periode})",
                         desc=f"Barres groupées : somme de {name} par mois, {p} et {n}, calcul {month['id']}. {src}.")
    return (f"graphique_{month['id']}_n1.svg", title, svg, month["id"])


def _v011_alerts(t, types: dict, q: dict, by_dim: list, used: set, file_cols: list, periode, mdef: str) -> list[dict]:
    """Points d'attention V0.11, tous rattachés au calcul de qualité ou de classement : colonnes ambiguës (même premier mot
    que la mesure), autres colonnes de dates, unités mélangées, colonnes presque numériques, quasi-doublons, variantes
    d'écriture d'une même valeur de dimension. Signaler, ne jamais choisir à la place de l'utilisateur."""
    out = []
    res = q["resultat"]["resultat"]
    norm = res.get("normalisation")
    num = {c for c in file_cols if types[c][0] in ("entier", "decimal")}
    for u in sorted(used):
        st = _stem(u)
        others = [c for c in file_cols if c in num and c not in used and st and _stem(c) == st]
        if others:
            out.append({"type": "colonnes_ambigues", "colonnes": [u], "autres": others, "calculs": [q["id"]],
                        "texte": (f"La mesure « {mdef} » utilise « {u} »" if mdef != u else f"Mesure « {u} »")
                                 + f" ; le fichier contient aussi {_quote(others)} (même premier "
                                 "mot) : vérifier que c'est bien la colonne voulue (ex. HT / TTC)."})
    if periode:
        other_dates = [c for c in file_cols if c != periode and types[c][0] == "date"]
        if other_dates:
            out.append({"type": "periode_ambigue", "colonnes": [periode], "autres": other_dates, "calculs": [q["id"]],
                        "texte": f"Évolution calculée sur « {periode} » ; autres colonnes de dates : {_quote(other_dates)}."})
        nc = (norm or {}).get("colonnes", {}).get(periode, {})
        if nc.get("ordre_suppose"):
            out.append({"type": "ordre_jour_mois", "colonnes": [periode], "calculs": [q["id"]],
                        "texte": f"Dates de « {periode} » : ordre jour/mois SUPPOSÉ (aucun jour > 12 ne le prouve)."})
    if norm:
        for c, us in norm.get("unites_heterogenes", {}).items():
            out.append({"type": "unites_heterogenes", "colonnes": [c], "unites": us, "calculs": [q["id"]],
                        "texte": f"« {c} » mélange des unités ({', '.join(us)}) : colonne laissée en texte, aucune conversion."})
        for c, x in norm.get("presque_numeriques", {}).items():
            out.append({"type": "presque_numerique", "colonnes": [c], "calculs": [q["id"]],
                        "texte": f"« {c} » est presque numérique : {x['non_numeriques']} valeur(s) non numérique(s) "
                                 f"(ex. {_quote(x['exemples'])}) ; colonne laissée en texte."})
        qd = res.get("quasi_doublons") or {}
        if qd.get("lignes_en_trop"):
            ex = "; ".join("n° " + ", ".join(map(str, g)) for g in qd["exemples"][:5])
            out.append({"type": "quasi_doublons", "colonnes": [], "calculs": [q["id"]],
                        "texte": f"{qd['lignes_en_trop']} quasi-doublon(s) dans {qd['groupes']} groupe(s) (même contenu, écriture "
                                 f"différente : {ex}) : conservés dans les calculs ; à vérifier (saisie en double ?)."})
    for d, e in by_dim:
        groups: dict = {}
        for x in e["valeurs_cles"]:
            if x["valeur"] != "(vide)":
                groups.setdefault(" ".join(str(x["valeur"]).split()).casefold(), []).append(str(x["valeur"]))
        var = sorted(sorted(g) for g in groups.values() if len(g) > 1)
        if var:
            out.append({"type": "variantes_dimension", "dimension": d, "groupes": var, "colonnes": [d], "calculs": [e["id"]],
                        "texte": f"Valeurs de « {d} » écrites de plusieurs façons (casse, espaces) : "
                                 + " ; ".join(" / ".join(g) for g in var) + " — comptées comme groupes distincts."})
    return out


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


def _evo(x: dict, n1: bool = False) -> str:
    k, pk = ("evolution_n1_pct", "precedent_n1") if n1 else ("evolution_pct", "precedent")
    if k not in x:
        return "—"
    if x[k] is None:
        return "— (" + (("N−1 absente" if n1 else "période précédente absente") if x.get(pk) is None else
                        ("N−1 nulle" if n1 else "précédente nulle")) + ")"
    v = x[k]                      # flèche en tête : un « - » / « + » initial serait neutralisé (anti-formule)
    return ("↗ +" if v > 0 else "↘ −" if v < 0 else "= ") + fr(abs(v), 1) + " %"


def _pct(x) -> str:
    return "—" if x is None else fr(100 * x, 1) + " %"


def _series_kind(vc: list) -> str | None:
    return next((k for k in ("trimestre", "mois", "annee") if vc and isinstance(vc[0], dict) and k in vc[0]), None)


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
    for e in j["calculs"]:
        vc = e.get("valeurs_cles")
        if isinstance(vc, list) and vc and _series_kind(vc):
            kind = _series_kind(vc)
            last = [x for x in vc if x[kind] != "(vide)"]
            if len(last) >= 2 and kind != "annee":
                out.append((f"dernier {kind} ({last[-1][kind]}) vs {last[-1].get('precedent') or 'précédent absent'}",
                            f"{fr(last[-1]['somme'])} ({_evo(last[-1])})", e["id"]))
            if last and last[-1].get("precedent_n1"):
                out.append((f"{'année' if kind == 'annee' else 'dernier ' + kind} ({last[-1][kind]}) vs N−1 "
                            f"({last[-1]['precedent_n1']})", f"{fr(last[-1]['somme'])} ({_evo(last[-1], True)})", e["id"]))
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
            vc = e["valeurs_cles"]
            kind = _series_kind(vc)
            has_n1 = any("evolution_n1_pct" in x for x in vc)
            hd = [{"annee": "Année"}.get(kind, kind.capitalize()), f"Somme de {name}", "Lignes"] + \
                (["Évolution"] if kind != "annee" else []) + (["Évolution N−1"] if has_n1 else [])
            L.append(D.md_table(hd, [[x[kind], fr(x["somme"]), x["lignes"]] + ([_evo(x)] if kind != "annee" else [])
                                     + ([_evo(x, True)] if has_n1 else []) for x in vc]))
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
