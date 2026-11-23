"""V0.19 — Audit chiffré de la qualité des données de l'Observatoire IA (lecture seule, sans réseau).

Par rubrique (GitHub, évolutions des IA, classements, tarifs) : nombre d'entrées et de versions, fraîcheur par source,
champs manquants, dates invalides ou futures, sources en échec et motif, doublons, prix non vérifiés. Le même audit sert
de mesure « avant » et « après » (docs/V019-OBSERVATOIRE.md) : il n'utilise que la base et les méthodes publiques de
lecture de l'Observatoire ; un indicateur absent d'une version antérieure du code est compté « non calculé ».

Usage : `python3 -m fygo intel observatoire --audit` (base de l'instance) ou
`python3 -m fygo.intel.obs_audit chemin/vers/intel.db` (copie ; ouverte en lecture seule).
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import time
from collections import Counter

DAY = 86400.0
ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
MANQUANTS = {   # champs attendus par rubrique (None, vide ou « inconnue » = manquant)
    "github": ["description", "etoiles", "forks", "licence", "langage", "cree", "dernier_push", "contributeurs", "commits_30j",
               "releases", "dates_releases"],
    "modeles": ["fournisseur", "titre", "type"],
    "benchmarks": ["score", "unite", "date", "systeme"],
    "tarifs": ["entree", "sortie", "cache_lecture", "contexte", "modalites", "ajout_catalogue"],
}


def _vide(v) -> bool:
    return v is None or v == "" or v == [] or (isinstance(v, str) and v.lower() in ("inconnue", "unknown"))


def _sources(db, sec: str, now: float) -> dict:
    rows = db.execute("SELECT name, last_ok, last_error, last_error_ts FROM sources WHERE name LIKE ? ORDER BY name",
                      (f"obs:{sec}:%",)).fetchall()
    out, echecs = [], []
    for name, ok, err, ets in rows:
        etat = ("jamais réussie" if not ok else "en échec" if (ets or 0) > (ok or 0) else "ok")
        out.append({"source": name, "etat": etat, "age_h": round((now - ok) / 3600, 1) if ok else None})
        if etat != "ok":
            echecs.append({"source": name, "etat": etat, "motif": (err or "")[:160]})
    ages = [x["age_h"] for x in out if x["age_h"] is not None]
    return {"interrogees": len(out), "ok": sum(1 for x in out if x["etat"] == "ok"), "en_echec": echecs,
            "age_min_h": min(ages) if ages else None, "age_max_h": max(ages) if ages else None}


def audit_db(db: sqlite3.Connection, now: float | None = None, obs=None) -> dict:
    """`db` : connexion sqlite3 (lecture seule suffit). `obs` : Observatoire optionnel pour les indicateurs dérivés."""
    now = now or time.time()
    demain = time.strftime("%Y-%m-%d", time.gmtime(now + DAY))
    out = {"date": time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), "rubriques": {}}
    for sec in ("github", "modeles", "benchmarks", "tarifs"):
        rows = db.execute("SELECT key, published, source, url, data, validity, first_seen, verified FROM obs_records r WHERE section=? AND "
                          "id=(SELECT MAX(id) FROM obs_records WHERE section=r.section AND key=r.key)", (sec,)).fetchall()
        versions = db.execute("SELECT COUNT(*) FROM obs_records WHERE section=?", (sec,)).fetchone()[0]
        miss, dates_inv, futures, sans_src = Counter(), 0, 0, 0
        datas = []
        for key, pub, src, url, data, val, fs, ver in rows:
            d = json.loads(data)
            datas.append((key, d, val, pub, ver))
            if sec == "benchmarks" and key.startswith("methodo:"):
                continue
            for f in MANQUANTS[sec]:
                if _vide(d.get(f)):
                    miss[f] += 1
            if not src or not str(url).startswith("https://"):
                sans_src += 1
            for v in (pub, d.get("date")):
                v = str(v or "")[:10]
                if v and not ISO.fullmatch(v):
                    dates_inv += 1
                elif v and v > demain:
                    futures += 1
        consec = db.execute("SELECT COUNT(*) FROM obs_records a JOIN obs_records b ON a.section=b.section AND a.key=b.key AND "
                            "b.id=(SELECT MIN(id) FROM obs_records c WHERE c.section=a.section AND c.key=a.key AND c.id>a.id) "
                            "WHERE a.section=? AND a.sha=b.sha", (sec,)).fetchone()[0]
        verif = [r[7] for r in rows]
        rub = {"entrees": len(rows), "versions": versions, "valides": sum(1 for r in rows if r[5] == "valide"),
               "derniere_verification_age_h": round((now - max(verif)) / 3600, 1) if verif else None,
               "sources": _sources(db, sec, now), "champs_manquants": dict(sorted(miss.items())),
               "dates_invalides": dates_inv, "dates_futures": futures, "sans_source_ou_lien_https": sans_src,
               "doublons_versions_consecutives": consec}
        if sec == "github":
            courts = Counter(k.split("/")[-1].lower() for k, *_ in datas)
            rub["doublons_nom_court"] = sum(n - 1 for n in courts.values() if n > 1)
            snaps = Counter(r[0] for r in db.execute("SELECT COUNT(*) FROM obs_records WHERE section='github' GROUP BY key"))
            rub["instantanes_par_depot"] = {str(k): v for k, v in sorted(snaps.items())}
        elif sec == "modeles":
            emp = Counter(d.get("empreinte") for k, d, *_ in datas if k.startswith("annonce:") and d.get("empreinte"))
            rub["doublons_annonces_meme_titre"] = sum(n - 1 for n in emp.values() if n > 1)
            rub["sans_date_de_publication"] = sum(1 for k, d, v, p, _ in datas if not p)
            rub["par_origine"] = dict(Counter("annonce (flux officiel)" if k.startswith("annonce:") else "poids Hugging Face"
                                              for k, *_ in datas))
        elif sec == "benchmarks":
            tab = Counter((d.get("benchmark"), d.get("tableau")) for k, d, *_ in datas if not k.startswith("methodo:"))
            rub["tableaux"] = len(tab)
            from .observatoire import Observatoire
            norm = Counter((d.get("benchmark"), d.get("tableau"), d.get("date") if d.get("benchmark") == "lmarena" else "",
                            Observatoire.nom_normalise(d.get("systeme") or k)) for k, d, *_ in datas if not k.startswith("methodo:"))
            rub["doublons_meme_systeme_meme_tableau"] = sum(n - 1 for n in norm.values() if n > 1)
        elif sec == "tarifs":
            hist = Counter(r[0] for r in db.execute("SELECT key FROM obs_records WHERE section='tarifs'"))
            rub["modeles_avec_historique"] = sum(1 for n in hist.values() if n > 1)
            rub["prix_non_verifies_aupres_du_fournisseur"] = sum(1 for k, d, *_ in datas if "intermédiaire" in str(d.get("nature") or ""))
            rub["prix_non_publies"] = sum(1 for k, d, *_ in datas if d.get("entree") is None or d.get("sortie") is None)
            canon = Counter(d.get("canonique") for k, d, *_ in datas if d.get("canonique") and not k.endswith((":free", ":batch")))
            rub["doublons_meme_identifiant_canonique"] = sum(n - 1 for n in canon.values() if n > 1)
            rub["evenements_tarifaires"] = db.execute("SELECT COUNT(*) FROM obs_events WHERE section='tarifs'").fetchone()[0]
        out["rubriques"][sec] = rub
    coll = db.execute("SELECT status, COUNT(*) FROM obs_collects GROUP BY status").fetchall()
    out["collectes"] = {r[0]: r[1] for r in coll}
    if obs is not None:
        out["derives"] = derives(obs)
    return out


def derives(o) -> dict:
    """Indicateurs calculés par le code de l'Observatoire (ce que la page affiche). Absent d'une version = « non calculé »."""
    NC = "non calculé (indicateur absent de cette version)"
    gh = o.github()
    leg = Counter(v["legitimite"]["verdict"] for v in gh)
    tend = Counter(v["tendance"]["etat"] for v in gh)
    em = Counter((v.get("emergence") or {}).get("etat", NC) for v in gh)
    util = sum(1 for v in gh if (v.get("utile_fygo") or {}).get("utile")) if gh and "utile_fygo" in gh[0] else NC
    m = o.models()
    statuts = Counter(x["statut"] for x in m["entrees"])
    cats = Counter(c for x in m["entrees"] for c in (NC,) if "categories" not in x) + \
        Counter(c for x in m["entrees"] if "categories" in x for c in (x["categories"] or ["aucune catégorie citée par la source"]))
    couv = {p["produit"]: {"entrees": p["entrees"], "officielles": p.get("entrees_officielles"),
                           "etat": p.get("etat_couverture", NC)} for p in m["produits"]}
    mx = o.matrix()
    tabs = [t for dmn in mx["dimensions"] for t in dmn["tableaux"]]
    pr = o.prices()
    var_cache = sum(1 for v in pr if (v.get("variation_precedent") or {}).get("cache_lecture") is not None)
    return {
        "github": {"depots": len(gh), "legitimite": dict(leg), "tendance": dict(tend), "emergence": dict(em),
                   "potentiellement_utiles_fygo": util,
                   "avec_signal_a_verifier": sum(1 for v in gh if v["anomalies"])},
        "modeles": {"entrees_affichees": m["total"], "hors_sujet_masques": m["hors_sujet_masques"], "statuts": dict(statuts),
                    "categories": dict(cats), "couverture_assistants": couv,
                    "assistants_sans_source_officielle": sorted(p["produit"] for p in m["produits"] if not p.get("sources_officielles_lues"))},
        "benchmarks": {"tableaux_affiches": len(tabs), "sans_donnees": sum(1 for t in tabs if not t["resultats"]),
                       "sans_date": sum(1 for t in tabs if t["resultats"] and not t["publication"]),
                       "sans_lien": sum(1 for t in tabs if t["resultats"] and not t.get("lien")),
                       "sans_lien_direct_classement": sum(1 for t in tabs if t["resultats"] and not t.get("lien_classement")) if tabs and "lien_classement" in tabs[0] else NC,
                       "sans_resume_methodologie": sum(1 for t in tabs if t["resultats"] and not t.get("methodologie_resume")) if tabs and "methodologie_resume" in tabs[0] else NC,
                       "anciens": sum(1 for t in tabs if t.get("ancien"))},
        "tarifs": {"modeles": len(pr), "categories": dict(Counter(v["categorie_offre"] for v in pr)),
                   "variations_entree_sortie_calculees": sum(1 for v in pr if any(x is not None for x in (v.get("variation_precedent") or {}).values())),
                   "variations_cache_calculees": var_cache,
                   "origine_prix": dict(Counter(v.get("origine_prix", NC) for v in pr)),
                   "changements_de_conditions": sum(1 for v in pr if v.get("changements_conditions")) if pr and "origine_prix" in pr[0] else NC},
        "fraicheur_par_source_exposee": "sources" in next(iter(o.freshness().values())),
    }


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    path = argv[1]
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    out = audit_db(db)
    if "--derives" in argv:            # instancie l'Observatoire sur la base : à n'utiliser que sur une COPIE (schéma vérifié)
        from .db import IntelDB
        from .observatoire import Observatoire
        out["derives"] = derives(Observatoire(IntelDB(path)))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
