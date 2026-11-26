"""Orchestrateur unifié, volet décision : pour une demande, quelles ressources FYGO OS retiendrait, et pourquoi (ADR-056).

Rien n'est exécuté : aucune génération, seulement des lectures (registre, scores mesurés, plan de calcul, budgets,
catalogues, ressources) et une recherche dans les bases pour savoir si elles couvrent la demande.
Les règles réelles restent celles du code qui agit : `Brain.pick` (modèle), `Brain.remote_allowed` et `Budget` (distant),
`Skills.select` (skills), `Pipelines.auto` (pipeline), `Guardian` (outils par rôle). Ce module les appelle, il ne les recopie pas.
"""
from __future__ import annotations

import re

from . import checks

# Indices lexicaux de la nature d'une demande → catégorie de Brain (celles des évaluations : agent, code, extraction, reasoning).
HINTS = [("code", r"\b(code|fonction|python|script|bug|test unitaire|programme|dépôt)\b"),
         ("extraction", r"\b(extrai[st]|json|champs?|tableau|structur|anonymis|résume|résumé)\b"),
         ("agent", r"\b(rapport|mission|écris|rédige|livrable|fichier|plusieurs étapes)\b")]
NEEDS = {"web": r"\b(web|internet|en ligne|actualité|récent|aujourd'hui)\b", "image": r"\b(image|illustration|dessin|photo|visuel)\b",
         "heure": r"\b(heure|date du jour|fuseau)\b", "confidentiel": r"\b(confidentiel|personnel|courriel|téléphone|iban|nom propre)\b"}


def explain(system, request: str, confidential: bool | None = None, max_tokens: int = 1500, journal: bool = True) -> dict:
    s, low = system, request.lower()
    category = next((c for c, rx in HINTS if re.search(rx, low)), "reasoning")
    needs = {k: bool(re.search(rx, low)) for k, rx in NEEDS.items()}
    if confidential is None:
        confidential = needs["confidentiel"]
    req = checks.requirements(request)

    # bases : couvrent-elles la demande ? (recherche hybride réelle, sans génération)
    kb = {"bases": [], "pertinentes": []}
    allowed = s.guardian.kb_allowed("librarian") if s.knowledge is not None else []
    if allowed:
        try:
            hits = s.knowledge.search(request[:500], allowed, k=6)["hits"]
        except Exception as e:                                      # pas de modèle d'embedding : la décision le dit
            hits, kb["erreur"] = [], str(e)[:200]
        per = {}
        for h in hits:
            per[h["kb"]] = per.get(h["kb"], 0) + 1
        kb = {"bases": allowed, "pertinentes": sorted(per, key=lambda k: -per[k]), "extraits": [h["cite"] for h in hits[:4]],
              "rerank": [round(h["rerank"], 3) for h in hits[:4] if h.get("rerank") is not None]}
    needs["documents"] = bool(kb.get("rerank") and max(kb["rerank"]) >= 0.5) or bool(req["kbs"])

    # modèles locaux : qualité mesurée (ou a priori), coût, choix de Brain pour chaque préférence
    cap = "tools" if req["files"] or needs["web"] or needs["heure"] else "chat"
    local = []
    for m in s.brain.available(cap):
        q, measured = s.brain.quality(m, category)
        local.append({"modele": m.name, "qualite": round(q, 2), "mesuree": measured, "cout": round(s.brain.cost(m), 2), "ctx": m.ctx})
    try:
        best, fast = s.brain.pick(category, "quality", cap).name, s.brain.pick(category, "speed", cap).name
    except Exception as e:
        best = fast = None
        local.append({"erreur": str(e)})

    # distant : autorisé par le mode ? et par le budget ? (estimation, aucune réservation)
    remote = []
    ok, why = s.brain.remote_allowed("expert", escalate=True, confidential=confidential)
    for m in s.brain.remote_models(cap):
        est, tokens = s.brain.budget.estimate(m, [{"role": "user", "content": request}], max_tokens)
        refused = s.brain.budget._check(est, tokens, s.brain.provider(m), m.name, "expert", None) if ok else None
        remote.append({"modele": m.name, "fournisseur": s.brain.provider(m), "simule": s.brain.simulated(m), "estimation_eur": round(est, 6),
                       "autorise_par_le_mode": ok, "raison_mode": why, "refus_budget": refused})

    # forme d'exécution
    if req["files"] or needs["image"]:
        form, how = "mission", "livrable(s) " + ", ".join(req["files"] or ["image"]) + " : mission multi-agents, contrôles indépendants à la fin"
    elif confidential:
        form, how = "pipeline", "données personnelles : pipeline « confidentiel » (anonymisation avant inférence, restitution locale)"
    elif needs["web"]:
        form, how = "recherche", ("recherche Web par l'agent chercheur (métamoteur local, termes généraux seulement)"
                                  + (f", complétée par les bases {', '.join(kb['pertinentes'][:2])}" if needs["documents"] else ""))
    elif needs["documents"]:
        form, how = "rag", f"question documentaire : RAG sur {', '.join(kb['pertinentes'][:2]) or 'les bases'} (renvois vérifiables)"
    else:
        form, how = "conversation", "réponse directe d'un modèle local"
    pipeline = "confidentiel" if form == "pipeline" else None
    auto = s.pipelines.auto(request)
    skills = [{"skill": x["name"], "score": round(x.get("score", 0), 3)} for x in s.skills.select(request, k=3)]
    roles = ["librarian"] * needs["documents"] + ["researcher"] * (needs["web"] or needs["heure"]) + ["creator"] * needs["image"] + ["developer"] * bool(req["files"])
    tools = {r: sorted(t["function"]["name"] for t in s.guardian.tools_for(r)) for r in dict.fromkeys(roles)}

    from .dashboard import resources
    res = resources(s.cfg)
    model = best if form == "mission" else fast
    decision = (f"{how}. Modèle : {model or 'aucun disponible'} (local, {'qualité' if form == 'mission' else 'vitesse à qualité proche'}, "
                f"catégorie « {category} »). Distant : " + ("non — " + why if not ok else
                ("non — aucun fournisseur déclaré" if not remote else "refusé par le budget" if all(r["refus_budget"] for r in remote) else "possible en escalade")) + ".")
    out = {"demande": request[:300], "categorie": category, "besoins": needs, "confidentiel": confidential, "exigences": req, "forme": form,
           "decision": decision, "modele_retenu": model, "modeles_locaux": local, "choix_qualite": best, "choix_vitesse": fast, "distant": remote,
           "mode": s.brain.mode, "bases": kb, "pipeline": pipeline, "pipeline_auto": {k: [x["skill"] for x in auto.get(k, [])] for k in ("pre", "post", "validate")},
           "skills": skills, "roles": roles, "outils_par_role": tools,
           "ressources": {"ram_disponible_gio": res.get("ram_available_gib"), "gpu": res.get("gpu"), "charge": res.get("load")}}
    if journal:                                       # V0.22 : la commande `fygo plan` (consultation) ne journalise pas
        s.store.event("plan_explain", {"forme": form, "categorie": category, "modele": model, "distant_autorise": ok}, actor="orchestrator")
    return out
