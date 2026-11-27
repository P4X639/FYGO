<!-- statut: historique ; remplacé par rapports de mission ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# NIGHT_PLAN — nuit du 15 au 16 novembre 2026 (autonomie V1.1)

Consignes du propriétaire pour cette nuit : continuer sans attendre ; décisions techniques
réversibles libres ; `discovery-score` peut être remesurée mais **pas promue** sans lui ;
garder l'image ROCm sans la redistribuer ; **ne pas toucher au BIOS** ; aucune dépense.

Ordre de travail (cocher au fur et à mesure ; l'état détaillé est dans ACTIVITY_LOG.md) :

- [x] 1. Suite agentique élargie (23 tâches, jeux réglage/contrôle, répétitions) — passes de nuit en cours (unité `fygo-night`, résultats `var/eval-nuit-*.json`).
- [x] 2. Missions : escalade vers gpt-oss-120b sur verdict KO ; routage par difficulté.
- [x] 3. Recherche web : SearXNG en conteneur rootless + outil `web_search`.
- [x] 4. Serveur MCP (stdio) : mémoire, missions, état, question routée.
- [x] 5. Interface : détail d'une mission, mesures, plan de calcul, constats.
- [ ] 6. Evolution : synchroniser une expérience avec main, métrique agentique utilisable
        depuis un clone ; remesurer `discovery-score` (sans promouvoir).
- [ ] 7. Veille open source ciblée ; documentation, sauvegarde, commit à chaque étape.
