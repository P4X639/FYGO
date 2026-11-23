"""V0.17 — analyses déterministes et explicables de l'Observatoire IA (fonctions pures, sans réseau ni écriture).

- GitHub : sept signaux séparés (popularité absolue, croissance récente, activité, fréquence des versions, maturité,
  maintenance, pertinence) et un verdict de légitimité qui n'accepte jamais la seule croissance des étoiles.
- Assistants : offre, pays, plateforme, changements de tarifs ou de limites, statut de vérification.
- Tarifs : catégorie d'offre ; comparabilité de deux observations avant tout calcul de variation.
- Recommandations : intérêt, compatibilité, maturité, bénéfice, risque, coût, effort, validation, priorité calculée.

Rien ici ne déclenche d'installation, de mise à jour de modèle ni de changement de service.
"""
from __future__ import annotations

import re
from datetime import datetime

DAY = 86400.0
NA = "non disponible"
TENDANCE_NA = "tendance non disponible"


def _ts(s: str | None) -> float | None:
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp() if s else None
    except ValueError:
        return None


# ---------------------------------------------------------------- GitHub

def release_cadence(m: dict, now: float) -> dict:
    """Fréquence des versions à partir des dates des dernières releases lues (5 au plus)."""
    dates = sorted(t for t in (_ts(d) for d in (m.get("dates_releases") or [])) if t)
    if m.get("releases") is None and not dates:
        return {"valeur": None, "etat": NA, "note": "releases non collectées (enrichissement par rotation)"}
    if not dates and (m.get("releases") or 0) > 0:
        return {"valeur": None, "etat": NA, "note": f"{m['releases']} version(s) comptée(s), dates non disponibles (collecte antérieure à la V0.17 ou date absente)"}
    if not dates:
        return {"valeur": 0, "etat": "aucune version publiée", "note": "aucune release GitHub parmi les 5 dernières lues"}
    last = round((now - dates[-1]) / DAY, 1)
    if len(dates) < 2:
        return {"valeur": None, "etat": "une seule version lue", "derniere_il_y_a_jours": last,
                "note": "intervalle non calculable avec une seule date"}
    gaps = [(b - a) / DAY for a, b in zip(dates, dates[1:])]
    return {"valeur": round(sum(gaps) / len(gaps), 1), "unite": "jours entre deux versions (moyenne)", "etat": "disponible",
            "versions_lues": len(dates), "derniere_il_y_a_jours": last}


def trend(m: dict) -> dict:
    """Croissance récente des étoiles : seulement à partir d'instantanés datés, sinon « tendance non disponible »."""
    g7, g30 = m.get("croissance_7j"), m.get("croissance_30j")
    if not g7 and not g30:
        return {"etat": TENDANCE_NA, "note": m.get("croissance_7j_note") or "aucun instantané de plus de 7 jours"}
    g = g7 or g30
    return {"etat": "disponible", "periode_jours": 7 if g7 else 30, "absolue": g["absolue"], "relative_pct": g["relative_pct"]}


def signals(m: dict, now: float, maturite: float | None, maint: float | None, pert: dict) -> dict:
    """Sept signaux distincts, jamais additionnés ; une mesure absente vaut « non disponible », jamais 0."""
    c, cm = m.get("contributeurs"), m.get("commits_30j")
    return {
        "popularite_absolue": {"etoiles": m.get("etoiles"), "forks": m.get("forks"),
                               "etat": "disponible" if m.get("etoiles") is not None else NA},
        "croissance_recente": trend(m),
        "activite": {"commits_30j": cm, "contributeurs": c,
                     "etat": "disponible" if cm is not None and c is not None else NA},
        "frequence_versions": release_cadence(m, now),
        "maturite": {"score": maturite, "age_jours": m.get("age_jours"), "etat": "disponible" if maturite is not None else NA},
        "maintenance": {"score": maint, "etat": "disponible" if maint is not None else f"{NA} (commits non collectés)"},
        "pertinence": {"score": pert.get("score"), "raisons": pert.get("raisons", [])},
    }


def legitimacy(m: dict, maint: float | None, anomalies: list[str]) -> dict:
    """Émergence « confirmée » seulement si croissance mesurée ET activité, contributeurs, versions et maintenance."""
    t = trend(m)
    cm, c, rel = m.get("commits_30j"), m.get("contributeurs"), m.get("releases")
    missing = [n for n, v in (("croissance datée", None if t["etat"] == TENDANCE_NA else 1), ("commits 30 j", cm),
                              ("contributeurs", c), ("versions", rel), ("maintenance", maint)) if v is None]
    checks = {"croissance positive": t["etat"] != TENDANCE_NA and (t.get("absolue") or 0) > 0,
              "activité (≥ 10 commits en 30 j)": (cm or 0) >= 10, "contributeurs (≥ 5)": (c or 0) >= 5,
              "au moins une version publiée": (rel or 0) >= 1, "maintenance ≥ 50": (maint or 0) >= 50,
              "aucun signal à vérifier": not anomalies}
    failed = [k for k, ok in checks.items() if not ok]
    if not failed:
        verdict = "émergence confirmée"
    elif missing:
        verdict = "données insuffisantes"
    elif checks["croissance positive"] or (m.get("etoiles") or 0) >= 1000:
        verdict = "à confirmer : popularité sans activité suffisante"
    else:
        verdict = "pas d'émergence mesurée"
    return {"verdict": verdict, "criteres_non_remplis": failed, "mesures_manquantes": missing,
            "regle": "la croissance des étoiles seule ne suffit jamais : activité, contributeurs, versions et maintenance exigés"}


# ---------------------------------------------------------------- assistants

_PLAN = r"(?:free|plus|pro|max|team|enterprise|business|edu(?:cation)?|ultra|premium|paid|supergrok)"
OFFRE = re.compile(rf"\b({_PLAN}(?:\s*(?:,|and|&|or|/)\s*{_PLAN})*)\s+"
                   r"(?:users?|subscribers?|plans?|tiers?|customers?|accounts?|members?)\b", re.I)
PAYS = [("Union européenne", r"\b(EU|European Union|Europe|EEA)\b"), ("Royaume-Uni", r"\b(UK|United Kingdom)\b"),
        ("États-Unis", r"\b(US|U\.S\.|United States|America)\b"), ("Inde", r"\bIndia\b"), ("Japon", r"\bJapan\b"),
        ("Chine", r"\bChina\b"), ("France", r"\bFrance\b"), ("mondial", r"\b(worldwide|globally|all countries|every country)\b")]
PLATEFORMES = [("iOS", r"\biOS|iPhone\b"), ("Android", r"\bAndroid\b"), ("web", r"\b(web|browser)\b"),
               ("ordinateur", r"\b(desktop|macOS|Mac app|Windows)\b"), ("API", r"\bAPI\b"), ("CLI", r"\b(CLI|terminal)\b"),
               ("IDE", r"\b(VS ?Code|IDE|JetBrains)\b"), ("Chrome", r"\bChrome\b")]
TARIF_LIMITE = re.compile(r"\b(pric(?:e|es|ing)|cheaper|discount|cost|rate limits?|usage limits?|quotas?|limits?|"
                          r"tarifs?|prix)\b", re.I)
NATURE = {"application": "fonctionnalité d'application (produit grand public)", "API": "capacité de l'API (développeurs)",
          "modèle": "modèle (version ou poids)", "version API": "modèle disponible par API (catalogue)",
          "annonce": "annonce générale"}


def assistant_details(d: dict, ident: str = "") -> dict:
    """Offre, pays, plateforme, changement de tarif ou de limite et statut de vérification, extraits du texte de la source."""
    text = " ".join(str(d.get(k) or "") for k in ("titre", "resume"))
    offres = sorted({p.lower().replace("education", "edu") for g in OFFRE.findall(text) for p in re.findall(_PLAN, g, re.I)})
    pays = [n for n, rx in PAYS if re.search(rx, text)]
    plats = [n for n, rx in PLATEFORMES if re.search(rx, text, 0 if n in ("API", "CLI", "IDE") else re.I)]
    typ = d.get("type") or "annonce"
    if typ == "version API":
        verif = "constaté : présent au catalogue de l'intermédiaire OpenRouter"
    elif str(ident).startswith("hf:"):
        verif = "constaté : poids publiés sur le compte Hugging Face officiel"
    elif d.get("saisie") == "manuelle":
        verif = "saisie manuelle datée, avec lien officiel"
    else:
        verif = "affirmation du fournisseur (non vérifiée indépendamment)"
    return {"offres": offres or ["non précisé"], "pays": pays or ["non précisé"], "plateformes": plats or ["non précisé"],
            "nature_produit": NATURE.get(typ, NATURE["annonce"]), "tarif_ou_limite": bool(TARIF_LIMITE.search(text)),
            "verification": verif}


# ---------------------------------------------------------------- tarifs

def price_category(d: dict, gratuit: bool) -> str:
    if gratuit:
        return "offre gratuite déclarée"
    if d.get("prix_statut"):
        return "non publié en jetons"
    if d.get("entree") is None or d.get("sortie") is None:
        return "prix non publié"
    return "API payante"


def comparable(cur: dict, prev: dict | None, prev_validity: str = "valide", same_source: bool = True) -> str | None:
    """None si deux observations de prix sont comparables, sinon le motif (affiché à la place de la variation)."""
    if prev is None:
        return "aucune observation antérieure"
    if prev_validity != "valide":
        return f"observation antérieure non valide ({prev_validity})"
    if not same_source:
        return "sources différentes"
    if cur.get("prix_statut") or prev.get("prix_statut"):
        return "prix non publié en jetons"
    if (cur.get("devise") or "USD") != (prev.get("devise") or "USD"):
        return "devises différentes"
    if (cur.get("unite") or "") != (prev.get("unite") or ""):
        return "unités différentes"
    return None


# ---------------------------------------------------------------- recommandations

BENEFICE = {"inférence": "débit, latence ou mémoire du serveur de modèles local", "quantification": "modèles plus grands dans la même mémoire",
            "RAG": "qualité et traçabilité de la recherche documentaire", "agents": "missions, délégation et orchestration",
            "MCP": "intégration d'outils externes par un protocole standard", "LLM": "capacités générales du cerveau local",
            "optimisation GPU": "exploitation du GPU Strix Halo (ROCm / Vulkan)", "multimodal": "compréhension d'images et de documents",
            "vision": "OCR et analyse d'images", "audio": "voix : transcription et synthèse", "vidéo": "module Creative (vidéo)",
            "sécurité": "Guardian : défense contre les injections et contrôles", "évaluation": "mesure objective de la qualité des réponses",
            "outils développeurs": "productivité du développement de FYGO"}
VALIDATION = {"inférence": "fygo intel candidate (clone isolé, licence, tests), puis un passage de fygo intel bench sous verrou GPU",
              "quantification": "convertir un modèle déjà installé en environnement isolé, puis comparer qualité et débit par fygo intel bench",
              "RAG": "prototype isolé sur la base de démonstration ; comparaison avec et sans, sur le jeu de validation RAG",
              "agents": "mission de démonstration en bac à sable, comparée à la même mission FYGO actuelle",
              "MCP": "serveur lancé en bac à sable derrière le registre MCP et Guardian ; contrôle des permissions",
              "sécurité": "rejouer le jeu d'attaques par injection existant, avec et sans",
              "évaluation": "appliquer l'outil au jeu de validation existant et comparer avec les mesures actuelles"}
HW_OK = re.compile(r"(?i)\b(vulkan|rocm|amd|hip|llama\.cpp|gguf|cpu|apple silicon|metal|onnx|cross-platform|strix)\b")
CUDA = re.compile(r"(?i)\b(cuda|nvidia|tensorrt|cutlass)\b")


def recommendation(v: dict) -> dict:
    """Fiche explicable pour un projet GitHub déjà évalué par Observatoire.github()."""
    text = f"{v.get('nom', '')} {v.get('description', '')} {' '.join(v.get('topics') or [])}"
    hw = sorted({x.lower() for x in HW_OK.findall(text)})
    cuda = bool(CUDA.search(text))
    if hw:
        mat = f"favorable a priori (mentions : {', '.join(hw[:4])}) — à vérifier sur Strix Halo"
    elif cuda:
        mat = "risque : seule une cible CUDA / NVIDIA est mentionnée (Strix Halo = ROCm / Vulkan)"
    else:
        mat = "non déterminée (aucune cible matérielle citée)"
    lang = (v.get("langage") or "").strip() or "inconnu"
    lic = str(v.get("licence") or "inconnue")
    from .observatoire import PERMISSIVE
    permissive = lic.lower() in PERMISSIVE
    log = f"langage {lang} ; licence {lic}" + (" (permissive)" if permissive else " (à examiner)")
    doms = v.get("domaines") or []
    from .observatoire import FYGO_INTERESTS
    dom = max(doms, key=lambda d: FYGO_INTERESTS.get(d, 0), default="")
    leg = v.get("legitimite") or {}
    risques = list(v.get("anomalies") or [])
    if not permissive:
        risques.append(f"licence {lic} : compatibilité à examiner")
    if cuda and not hw:
        risques.append("dépendance CUDA probable")
    if (v.get("maintenance") or 0) < 50:
        risques.append("maintenance faible ou non mesurée")
    if leg.get("verdict") != "émergence confirmée":
        risques.append(f"émergence : {leg.get('verdict', 'non évaluée')}")
    effort = ("faible à moyen : bibliothèque Python, environnement virtuel isolé" if lang == "Python" else
              "moyen : compilation native en espace utilisateur" if lang in ("C++", "C", "Rust", "Go", "Zig") else
              "moyen : écosystème JavaScript / TypeScript" if lang in ("TypeScript", "JavaScript") else "à estimer")
    pert, maint, mat_s = v["pertinence"].get("score") or 0, v.get("maintenance"), v.get("maturite") or 0
    leg_pts = {"émergence confirmée": 100, "données insuffisantes": 50}.get(leg.get("verdict"), 0)
    pen = min(40, 10 * len(risques))
    prio = round(0.4 * pert + 0.2 * (maint or 0) + 0.2 * mat_s + 0.2 * leg_pts - pen, 1)
    return {"titre": v["nom"], "url": v.get("url"), "type": "projet open source", "domaine": dom or None,
            "interet": {"score": pert, "raisons": v["pertinence"].get("raisons", [])},
            "compatibilite": {"materielle": mat, "logicielle": log},
            "maturite": {"score": mat_s, "age_jours": v.get("age_jours"), "categorie": v.get("categorie")},
            "benefice": BENEFICE.get(dom, "à préciser par une évaluation"),
            "risques": risques or ["aucun signal relevé"],
            "cout": "0 € (open source) ; temps machine de l'évaluation" if permissive else "0 € de licence a priori ; conditions à lire",
            "effort": effort,
            "validation": VALIDATION.get(dom, "fygo intel candidate : clone isolé, licence, tests, sans installation en production"),
            "priorite": {"score": prio, "calcul": f"0,4 × intérêt {pert:.0f} + 0,2 × maintenance {maint or 0:.0f} + 0,2 × maturité "
                                                  f"{mat_s:.0f} + 0,2 × légitimité {leg_pts} − {pen} (risques)"},
            "action": "aucune : proposition à valider par le propriétaire"}
