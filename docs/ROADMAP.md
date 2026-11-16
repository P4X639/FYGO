# ROADMAP

Statuts : ✅ fait et vérifié en réel · 🧪 fait, couvert par des tests seulement · ⏳ à faire.
Mise à jour : 2026-11-16 (session 4).

## Jalon 0 — Socle
✅ Noyau sans dépendance, routeur mesuré, agents, mémoire, Guardian, Evolution, interface, tests, sauvegarde.

## Jalon 1 — GPU et services permanents
✅ Vulkan validé et mesuré (contexte court et long), ROCm 10.0 comparé.
✅ Services systemd utilisateur (inférence, interface, recherche) ; relecture indépendante.
✅ Modèle de 120 milliards de paramètres en service ; `models_max = 2` (ADR-032).
⏳ Lancement automatique après redémarrage de la machine : jamais observé.

## Jalon 2 — Mesure digne de ce nom
✅ Suite agentique à 23 tâches (réglage / contrôle), répétitions ; elle plafonne vers 90 %.
✅ Suite agentique longue (7 tâches multi-fichiers, ADR-034) ; ⏳ premières passes complètes en cours.
✅ Métrique d'Evolution = score de la suite (`evals/metric.py`). ⏳ Première expérience jugée ainsi.
⏳ 50 tâches et plus ; tâches de recherche web ; trois répétitions.

## Jalon 3 — Agents plus capables
✅ Recherche web (SearXNG local), filtre des données sortantes (ADR-033), extraction trafilatura (ADR-035).
✅ Serveur MCP, vérifié avec le client officiel.
✅ Missions : routage par difficulté, reprise après refus, repli de modèle, espace de travail par mission.
🧪 Agent développeur sur un dépôt Git cloné, tests comme critère d'arrêt (ADR-038) ; ⏳ première mission réelle.
🧪 Reprise d'une mission interrompue (`--resume`). ⏳ Étapes indépendantes en parallèle.

## Jalon 4 — Mémoire et connaissance
✅ Ingestion de documents (PDF, XLSX, PPTX, texte), découpage, source citée (ADR-036). 🧪 DOCX.
✅ PDF à tableaux par Docling (`--quality`, ADR-040). ⏳ PDF numérisés ; consolidation périodique des leçons.
⏳ Index vectoriel (sqlite-vec) si le balayage dépasse 100 ms.

## Jalon 5 — Auto-amélioration encadrée
✅ Veille planifiée quotidienne et sauvegarde quotidienne avec rotation (ADR-037).
🧪 Une expérience Evolution peut être développée par une mission (`evolve develop`, ADR-039) ; ⏳ premier essai réel.
⏳ Agent qui lit le journal, repère les échecs récurrents et propose lui-même l'expérience — la promotion restant humaine.
⏳ Nouvelle version de llama.cpp ou nouveau modèle mesurés automatiquement à l'écart, rapport au propriétaire.

## Jalon 6 — Cluster
⏳ Plusieurs machines comme points d'accès ; routage selon charge et latence ; `ggml-rpc-server` à évaluer.

## Dernière phase — dashboard architectural (directive V1.2)
⏳ À réaliser quand les fondations seront validées : cartographie dynamique de l'architecture réelle,
inventaire des composants, versions et licences, flux entre modules, état des services / agents /
modèles, ressources, performances et jetons, historique des décisions, incidents et expériences,
maturité des composants — uniquement à partir des données réelles du système.
