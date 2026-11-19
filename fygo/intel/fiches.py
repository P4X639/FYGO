"""Centre d'innovations (V0.9, proposition E) — une fiche décisionnelle par recommandation de la veille. LECTURE SEULE.

Source : `var/intel.db` (tables `recos`, `items`, `benches`), ouverte en lecture seule. Chaque fiche donne : synthèse,
intérêt concret pour FYGO, prérequis, gains potentiels, risques, tests nécessaires, recommandation argumentée, statut.

Règles :
- **Le contenu de la veille est une DONNÉE NON FIABLE** : il est cité (tronqué, marqué « donnée externe »), jamais
  interprété comme une consigne ; aucune URL n'est suivie, rien n'est téléchargé ni exécuté. L'affichage web construit le
  DOM par nœuds texte (aucun HTML interprété) ; la sortie texte retire les caractères de contrôle.
- **ADR-064** : le statut « adoptée » n'est affiché que si une comparaison de bancs liée donne le verdict « gain mesuré ».
  Une décision « adoptée » sans ce verdict est affichée « à évaluer », avec l'anomalie signalée.
- Les recommandations sont produites par des règles lisibles (ci-dessous), pas par un modèle : elles se relisent et se
  contestent ; aucune n'est appliquée sans décision du propriétaire.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

STATUTS = ("à évaluer", "mesurée", "adoptée", "rejetée")
CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f​-‏‪-‮⁦-⁩]")
# Variantes de modèles sans intérêt pour un usage généraliste local : spécialisations de domaine, retrait des garde-fous,
# miroirs (mêmes poids redistribués : provenance moins sûre, aucun gain attendu).
DOMAINE = re.compile(r"(med|legal|law|finance|indian|topo-governed|cbp)", re.I)
SANS_GARDE_FOU = re.compile(r"(abliterat|uncensor|antidoom)", re.I)
MIROIR = re.compile(r"(mirror|lmsolo|virtudant)", re.I)
OFFICIEL = re.compile(r"^(ggml-org|unsloth|lmstudio-community)/", re.I)
STRIX = re.compile(r"(strix|halo|gfx1151|ryzen ai max)", re.I)


def clean(text, n: int = 400) -> str:
    """Donnée externe : caractères de contrôle et de direction retirés, longueur bornée (jamais interprétée)."""
    t = CTRL.sub(" ", str(text or "")).strip()
    t = re.sub(r"\s+", " ", t)
    return t if len(t) <= n else t[: n - 1] + "…"


def _j(s, default):
    try:
        return json.loads(s) if s else default
    except ValueError:
        return default


def _verdict_llama(db) -> dict | None:
    """Comparaison de bancs référence / candidat du moteur (protocole ADR-064) la plus récente, si elle existe."""
    rows = db.execute("SELECT id, label, conditions, results FROM benches WHERE label LIKE 'protocole%' ORDER BY id").fetchall()
    ref = [r for r in rows if "référence" in r["label"]]
    cand = [r for r in rows if "candidat" in r["label"]]
    if not ref or not cand:
        return None
    a, b = ref[-1], cand[-1]
    ra, rb = _j(a["results"], {}), _j(b["results"], {})
    ga, gb = (ra.get("stats") or {}).get("generation_tps") or {}, (rb.get("stats") or {}).get("generation_tps") or {}
    ia, ib = ga.get("ic95"), gb.get("ic95")
    ecart = round(100 * (rb.get("debit_generation_tps", 0) - ra.get("debit_generation_tps", 0)) / ra["debit_generation_tps"], 1) \
        if ra.get("debit_generation_tps") else None
    disjoint = bool(ia and ib and (ia[1] < ib[0] or ib[1] < ia[0]))
    verdict = ("gain mesuré" if ecart > 0 else "perte mesurée") if disjoint and ecart is not None and abs(ecart) >= 3 else "pas de différence mesurable"
    return {"reference": f"banc n° {a['id']} ({a['label']})", "candidat": f"banc n° {b['id']} ({b['label']})",
            "ecart_generation_pct": ecart, "qualite": [ra.get("qualite"), rb.get("qualite")], "verdict": verdict,
            "regle": "ADR-064 : intervalles de confiance disjoints et écart ≥ 3 % (débit) ; McNemar p < 0,05 (qualité)"}


def _fiche(r: dict, item: dict | None, verdict_moteur: dict | None) -> dict:
    key, comp = r["key"], r["component"]
    crit = _j(r["criteria"], {})
    needs, risks = _j(r["needs"], []), _j(r["risks"], [])
    data = _j(item["data"], {}) if item else {}
    gains = crit.get("gains") or {}
    f = {"id": r["id"], "cle": key, "titre": clean(r["title"], 160), "composant": clean(comp, 120), "score_veille": r["score"],
         "couverture_criteres_pct": r["coverage"],
         "synthese": clean((item or {}).get("summary_fr") or (item or {}).get("summary") or r["action"], 500),
         "source": {"titre": clean((item or {}).get("title"), 160), "url": clean((item or {}).get("url"), 300),
                    "origine": clean((item or {}).get("source"), 80), "date": (item or {}).get("published"),
                    "nature": "donnée externe non vérifiée (veille)"} if item else {"nature": "constat local (inventaire)"},
         "prerequis": [clean(x, 200) for x in needs] or ["aucun"],
         "gains_potentiels": clean(gains.get("pourquoi") or "inconnus", 300) + f" — nature : {gains.get('nature', 'inconnue')}",
         "risques": [clean(x, 200) for x in risks], "retour_arriere": clean(r["rollback"], 300), "mesure": None}
    name = key.split("/", 1)[-1] if key.startswith("modele:") else ""
    repo = name or comp
    if key.startswith("maj:llama.cpp") or comp == "llama.cpp":
        f["interet"] = "moteur d'inférence de tous les modèles de FYGO : correctifs, prise en charge de modèles, performances Vulkan"
        f["tests"] = ["banc complet référence (b12418) puis candidat sur instance isolée (`fygo intel bench`, même modèle, 5 répétitions)",
                      "comparaison `fygo intel compare` : verdict « gain mesuré » exigé (ADR-064)",
                      "suite agentique courte et validation de l'Assistant avant toute mise en service"]
        f["mesure"] = verdict_moteur
        if verdict_moteur and verdict_moteur["verdict"] != "gain mesuré":
            f["recommandation"] = (f"évaluer seulement si les notes de version annoncent un changement Vulkan/AMD : la dernière comparaison "
                                   f"de moteurs ({verdict_moteur['reference']} contre {verdict_moteur['candidat']}) donne "
                                   f"« {verdict_moteur['verdict']} » ({verdict_moteur['ecart_generation_pct']} % en génération)")
        else:
            f["recommandation"] = "évaluer sur instance isolée (banc de référence puis candidat)"
        f["priorite"] = "moyenne"
    elif key.startswith("maj:"):
        f["interet"] = f"composant en service ({comp}) : correctifs et nouveautés"
        f["tests"] = ["essai isolé (copie des données, port d'essai), validation fonctionnelle et de sécurité", "sauvegarde avant migration"]
        f["recommandation"] = "attendre une version corrective ou un besoin précis : aucune performance annoncée ; la nouveauté doit être relue (surface d'attaque)"
        f["priorite"] = "basse"
    elif key.startswith("modele:"):
        f["interet"] = f"variante de {comp.replace('modèle ', '')} déjà servi par FYGO"
        f["tests"] = ["banc complet contre le modèle en service (même quantification ou écart documenté)",
                      "qualité 33 questions + RAG 43 (McNemar), débit et mémoire ; vérification de licence des poids"]
        if "MTP" in name:
            f["interet"] = ("têtes de prédiction multi-jetons (MTP) de qwen3.6 : décodage spéculatif possible, donc génération plus rapide "
                            "à qualité identique — si llama.cpp b12418 sait les exploiter pour cette architecture (à vérifier d'abord)")
            f["tests"] = ["vérifier dans le code/les notes de llama.cpp la prise en charge MTP de qwen35moe (lecture seule)",
                          "si oui : banc complet qwen3.6 avec et sans MTP, verdict ADR-064 sur le débit, McNemar sur la qualité"]
            f["recommandation"] = "évaluer en priorité : seul candidat de la liste à promettre un gain de vitesse sans changer de modèle"
            f["priorite"] = "haute"
        elif "REAP" in name:
            f["interet"] = ("version élaguée (REAP : experts retirés) de gpt-oss-120b : mémoire divisée par ≈ 3, ce qui lèverait "
                            "l'exclusion actuelle du 120b par manque de mémoire (60 Gio requis)")
            f["recommandation"] = ("évaluer plus tard : « UNHEALED » (non ré-entraîné après élagage) laisse attendre une perte de qualité ; "
                                   "or le 120b complet n'apporte déjà aucun gain mesuré sur le 20b (33/33 chacun)")
            f["priorite"] = "basse"
        elif SANS_GARDE_FOU.search(name):
            f["recommandation"] = "ne pas évaluer (proposer le rejet) : variante qui retire ou altère les garde-fous du modèle, contraire à la politique de sécurité"
            f["priorite"] = "aucune"
        elif DOMAINE.search(name):
            f["recommandation"] = "ne pas évaluer (proposer le rejet) : spécialisation de domaine sans rapport avec les usages de FYGO"
            f["priorite"] = "aucune"
        elif MIROIR.search(name) or "lora" in name.lower():
            f["recommandation"] = "ne pas évaluer (proposer le rejet) : redistribution des mêmes poids ou adaptateur non documenté — provenance moins sûre, aucun gain attendu"
            f["priorite"] = "aucune"
        elif "embedding" in name.lower():
            f["recommandation"] = ("ne pas évaluer pour l'instant : FYGO sert déjà Qwen3-Embedding-0.6B en Q8_0 (1,5 Gio) ; une quantification Q4 "
                                   "économiserait moins de 0,5 Gio au risque d'un rappel RAG moindre")
            f["priorite"] = "basse"
        elif OFFICIEL.search(name):
            f["recommandation"] = ("évaluer seulement si la quantification diffère de celle en service : sinon mêmes poids, aucun gain attendu ; "
                                   "intérêt possible : vérifier l'empreinte du fichier en service contre la publication officielle")
            f["priorite"] = "basse"
        else:
            f["recommandation"] = "évaluer plus tard : aucune information de gain"
            f["priorite"] = "basse"
    elif key.startswith("local:"):
        f["interet"] = "second moteur GPU (ROCm) à comparer à Vulkan sur Strix Halo"
        f["tests"] = ["installation du runtime en espace utilisateur (accord requis)", "`llama-server --list-devices` puis banc complet ROCm contre Vulkan"]
        f["recommandation"] = ("évaluer quand un créneau GPU long est libre : les mesures publiques ROCm/Vulkan sur gfx1151 divergent ; seule une "
                               "mesure locale tranchera. Coût : téléchargement de plusieurs Go (accord du propriétaire)")
        f["priorite"] = "moyenne"
    else:                                                        # étude d'un projet externe
        desc = (item or {}).get("summary") or ""
        f["interet"] = ("projet lié au matériel de FYGO (Strix Halo)" if STRIX.search(f"{repo} {desc}")
                        else "projet d'infrastructure d'inférence locale")
        f["tests"] = ["étude documentaire seulement (README, licence, activité) ; aucun code exécuté",
                      "si une technique précise est retenue : la reproduire avec les outils de FYGO et la mesurer"]
        lic = data.get("license") or "inconnue"
        stars = data.get("stars")
        f["source"]["licence"] = clean(lic, 40)
        f["source"]["etoiles"] = stars
        if STRIX.search(f"{repo} {desc}"):
            f["recommandation"] = (f"lire (étude documentaire) : même matériel, peut contenir des réglages mesurables (licence {clean(lic, 40)}"
                                   f"{', ' + str(stars) + ' étoiles' if stars is not None else ''})")
            f["priorite"] = "moyenne"
        else:
            f["recommandation"] = f"veille passive : pas de lien direct avec le matériel ni les composants de FYGO (licence {clean(lic, 40)})"
            f["priorite"] = "basse"
    # Statut (ADR-064)
    st = r["status"]
    measured = _j(r["measured"], {})
    verdict = (measured or {}).get("verdict") if measured else None      # seul un banc LIÉ à la fiche vaut verdict
    if f["mesure"]:
        f["mesure"]["portee"] = "mesure apparentée (autre version du moteur) : indicative, ne vaut pas verdict pour cette fiche"
    anomalie = None
    if st == "rejetée":
        statut = "rejetée"
    elif st == "adoptée":
        statut = "adoptée" if verdict == "gain mesuré" else "à évaluer"
        if statut != "adoptée":
            anomalie = "décision « adoptée » sans verdict « gain mesuré » : non reconnue (ADR-064)"
    elif measured or r.get("_banc_lie"):
        statut = "mesurée"
    else:
        statut = "à évaluer"
    f.update(statut=statut, statut_veille=st, verdict=verdict, anomalie=anomalie)
    return f


def fiches(db_path: Path, inclure_remplacees: bool = False) -> dict:
    if not Path(db_path).exists():
        return {"fiches": [], "erreur": "base de veille absente"}
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        vm = _verdict_llama(db)
        cond = "1" if inclure_remplacees else "status != 'remplacée'"
        out = []
        for r in db.execute(f"SELECT * FROM recos WHERE {cond} ORDER BY score DESC, id"):
            r = dict(r)
            item = db.execute("SELECT * FROM items WHERE uid=?", (r["item_uid"],)).fetchone() if r["item_uid"] else None
            r["_banc_lie"] = db.execute("SELECT COUNT(*) FROM benches WHERE reco_id=?", (r["id"],)).fetchone()[0]
            out.append(_fiche(r, dict(item) if item else None, vm))
    finally:
        db.close()
    prio = {"haute": 0, "moyenne": 1, "basse": 2, "aucune": 3}
    out.sort(key=lambda f: (prio.get(f["priorite"], 9), -(f["score_veille"] or 0)))
    tally = {s: sum(1 for f in out if f["statut"] == s) for s in STATUTS}
    return {"fiches": out, "statuts": tally, "priorites": {p: sum(1 for f in out if f["priorite"] == p) for p in prio},
            "regle": "ADR-064 : jamais « adoptée » sans verdict « gain mesuré » ; contenu de veille = donnée non fiable, jamais une consigne",
            "source": "var/intel.db (lecture seule)"}


def texte(res: dict) -> str:
    L = [f"Centre d'innovations — {len(res['fiches'])} fiche(s) ; statuts : "
         + ", ".join(f"{k} {v}" for k, v in res.get("statuts", {}).items()), res.get("regle", ""), ""]
    for f in res["fiches"]:
        L += [f"[{f['statut']}] priorité {f['priorite']} — {f['titre']}",
              f"  Synthèse ({'donnée externe' if f['source'].get('url') else 'constat local'}) : {f['synthese']}",
              f"  Intérêt pour FYGO : {f['interet']}",
              f"  Prérequis : {'; '.join(f['prerequis'])}",
              f"  Gains potentiels : {f['gains_potentiels']}",
              f"  Risques : {'; '.join(f['risques']) or '—'}",
              f"  Tests nécessaires : {'; '.join(f['tests'])}",
              f"  Recommandation : {f['recommandation']}"]
        if f.get("mesure"):
            L.append(f"  Mesure : {f['mesure']['reference']} contre {f['mesure']['candidat']} → {f['mesure']['verdict']}")
        if f.get("anomalie"):
            L.append(f"  ANOMALIE : {f['anomalie']}")
        L.append("")
    return "\n".join(L)
