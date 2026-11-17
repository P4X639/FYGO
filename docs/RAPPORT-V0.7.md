# Rapport — mission V0.7 : intégration, orchestration et expérience utilisateur

17/11/2026, 11 h 35 à 12 h 40, Claude Opus 5.5. Point de départ : `3634613` (V0.6 et RAG visible dans le dashboard).
Rien n'a été recommencé ni retiré ; `fygo release-check` reste vert ; 120 tests unitaires verts (103 au départ).
Légende : **[T]** exécuté et mesuré sur cette machine · **[E]** expérimental (fonctionne, peu éprouvé) · **[S]** simulé · **[P]** planifié.

## Critères de réussite du propriétaire

| Critère | État | Preuve reproductible |
|---|---|---|
| Ouvrir une interface web locale | [T] | http://127.0.0.1:8092 (Open WebUI) ; supervision http://127.0.0.1:8090/dashboard |
| Choisir un modèle IA local | [T] | sélecteur : « Sans documents · x », « FYGO RAG · x », « FYGO Assistant · x » ; `chat/validate.py` (choix 3/3) |
| Interroger les bases avec des sources vérifiables | [T] | 27/28 réponses exactes, 40/40 liens fidèles, 0 fuite entre bases (`chat/validate.py`) |
| Consulter l'historique des conversations | [T] | fonction d'Open WebUI, capture `07-historique-sombre.png` ; sauvegarde nocturne `chat/backup.py` |
| Voir agents, skills et outils MCP réellement disponibles | [T] | assistant, outil `fygo_catalogue` (scénario « catalogue ») ; dashboard, sections Skills, MCP, Agents |
| Lancer au moins un pipeline de bout en bout | [T] | depuis le chat : scénario « pipeline » (`extraction-json`) ; CLI `fygo pipeline run` |
| Superviser ressources et opérations | [T] | dashboard : ressources, services, missions et leurs contrôles, chat, RAG, budgets |
| Distinguer opérationnel / expérimental | [T] | docs/V0.2.md (tableau tenu à jour), dashboard « Fonctions » ; ce rapport |

## Livré

1. **Contrôles indépendants des livrables** [T] (chantier 4, ADR-054) — `fygo/checks.py`, branché dans l'orchestrateur
   avant le relecteur ; un échec bloquant interdit `done`. Vérifie : livrable sous le nom demandé, longueur, rubriques,
   nombre d'éléments, renvois qui existent dans la base et qui ont été fournis pendant la mission, bases demandées,
   renvois exigés (pas d'adresse Web à la place), chiffres sourcés ; chaque phrase citée est confrontée à son extrait
   par un modèle qui n'a rien écrit. `fygo mission --verify ID` a posteriori.
   Tests : 13 cas de non-régression tirés des missions 13, 18 et 19 (`tests/test_checks.py`). Réel : mission n°20
   contrôlée en direct (`done`, conforme) ; 12 missions passées revérifiées : 3 `done` d'origine échouent (n°14, 19, 21).
2. **FYGO Assistant** [E] (chantiers 1 et 3, ADR-055) — `chat/assistant.py`, modèle « FYGO Assistant » dans Open WebUI.
   Le chat demande en langage courant : catalogue, recherche documentaire, skill (exécuter, tester), pipeline, journal
   d'exécution, routage expliqué, outils MCP, mission (proposée puis lancée sur « oui »). Droits : rôle Guardian `chat`
   (`kb`, `mcp`) ; aucun outil de fichier, d'exécution ni de Web. Tests : 6 tests unitaires ; **10/10 scénarios réels**
   sur deux passages (`python3 -m chat.validate_assistant`) ; mission n°21 lancée depuis le chat sur confirmation.
   Captures `docs/img/chat/09-assistant-actions.png`, `10-assistant-proposition.png`.
3. **Routage expliqué** [E] (chantier 2, ADR-056) — `fygo plan "demande"` et outil `fygo_plan` : forme d'exécution,
   modèle retenu et pourquoi (qualité mesurée, latence), bases pertinentes, skills, rôles et outils, ressources, et pour
   chaque modèle distant : permis par le mode ? refusé par le budget ? Rien n'est exécuté. Les plafonds, quotas par
   fournisseur / modèle / agent / mission, l'estimation et le refus automatique existaient déjà (`fygo/budget.py`) :
   réutilisés, pas réécrits. Tests : 2 tests unitaires (dont refus par budget à 0 €) ; 5 demandes réelles.
4. **Supervision** [T] (chantier 5) — dashboard : section « Chat » (usage, actions par outil, dernière validation),
   colonne « Contrôles des livrables » et « Relecteur » des missions, mission lancée depuis le chat signalée ; section
   « RAG » (ADR-053, livrée juste avant). Vérifié par captures Firefox.
5. **Documentation** — `docs/ARCHITECTURE.md` réécrite (elle décrivait la V0.1) ; CHAT (section 8), DECISIONS (ADR-054 à
   056), SECURITY, BENCHMARKS, V0.2, NEXT_STEPS, ACTIVITY_LOG, CHANGELOG, `HANDOVER.md` (à la racine, pas dans `docs/`).

## Défauts trouvés en chemin (et corrigés)

- Les contrôles ne reconnaissaient pas « Créer un fichier cache.md » : la mission n°21 a été déclarée conforme sans
  vérification réelle. Corrigé (formes infinitives, « un fichier », textes produits contrôlés à défaut de nom) ; la
  validation n'accepte plus un contrôle vide ; revérifiée : 1 phrase sur 2 non étayée.
- Juge des contrôles muet avec Qwen3.6 (plafond de 1 500 jetons consommé par la réflexion) : relevé à 4 096 ; un verdict
  illisible compte « non vérifié », jamais « étayé ».
- Renvois vers des documents de la mémoire (`[doc · …]`) pris pour des renvois inventés : résolus dans la mémoire.
- L'assistant cherchait parfois lui-même au lieu de proposer la mission demandée (1 sur 10) : consigne précisée, 10/10 deux fois.

## Limites

- Contrôles : lecture heuristique des consignes ; juge local (16,8 s par phrase, 8 phrases au plus) ; consigne impossible
  signalée comme échec (mission n°14).
- Assistant : le choix d'outil dépend du modèle ; une mission à la fois ; elle tourne dans le processus de l'adaptateur
  (un redémarrage l'interrompt ; `--resume` la reprend) ; ni recherche Web ni image en direct depuis le chat.
- Routage : forme d'exécution déduite d'indices lexicaux ; il conseille, ne lance rien.
- Distant : aucun fournisseur réel ; tout ce qui est distant reste **simulé**. Budget réel : 0 €.
- FYGO Creative (chantier 6, secondaire) : **rien de nouveau** cette session, pour ne pas prendre le GPU pendant les
  missions et validations ; l'état et l'architecture d'accueil sont dans docs/CREATIVE.md ; suite en NEXT_STEPS (point 5).

## Ressources consommées (mesurées)

- Inférence : 100 appels de l'assistant (199 867 jetons d'entrée, 14 406 générés, 2,4 s en moyenne, gpt-oss-20b) ;
  12 appels du juge des contrôles (5 667 + 11 685 jetons) ; missions n°20 (19 appels, 40 964 + 17 116 jetons, 336 s) et
  n°21 (11 appels, 17 587 + 5 192 jetons). Tout en local ; aucune dépense, aucun appel distant.
- Mémoire : adaptateur 313 Mio (assistant compris) ; mémoire GPU 37,6 Gio sur 96 hors pointe ; RAM disponible 17 Gio.
- Aucun téléchargement, aucune installation, aucun nouveau service ni port.

## Décisions à prendre (propriétaire)

1. Missions n°14, 19 et 21 : laisser `done` (historique) ou repasser en `needs_review`.
2. Ouvrir au chat la recherche Web et la génération d'image en direct (droits `net` / `media` au rôle `chat`), ou les
   garder derrière une mission confirmée (recommandé pour l'instant).
3. Fournisseurs distants réels : rien n'est branché ; c'est une dépense.
4. Promotions en attente (`discovery-score`, `tools-by-role`) et suite de FYGO Creative.
5. Se connecter à FYGO Chat, changer le mot de passe, supprimer `var/openwebui/admin-credentials`.
