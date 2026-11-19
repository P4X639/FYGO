# NIGHT_REPORT — mission nocturne du 18 au 19 novembre 2026

Mission : « fiabilité, nouvelles capacités et autonomie », plus « corrige entre temps les défauts ».
Rédigé le 19/11 vers 0 h 30 par l'agent de développement (Claude Opus 5.5).
Le rapport précédent (16/11) reste dans l'historique Git (`git show 25c6004:NIGHT_REPORT.md`).

Convention : **[T]** exécuté en réel sur cette machine · **[S]** simulé · **[E]** étudié, non exécuté.
**Production V0.7 non modifiée, aucun service redémarré, rien déployé, rien publié, rien téléchargé ni installé.**

## 1. Résumé

- **Les corrections P1 à P4 ont été mesurées séparément** sur un jeu indépendant, figé avant toute correction. 245 réponses ont été relues à la main.
  - Seule la combinaison complète améliore l'Assistant de façon significative : de 9 à 22 bonnes réponses sur 35, p = 0,002. Ce gain est confirmé sur deux jeux indépendants.
  - P1 seul, P2 seul et P1 + P2 ne donnent pas de gain significatif. Ma recommandation précédente (« P1 + P2 d'abord ») est donc abandonnée (ADR-071).
  - **Les hallucinations ne baissent pas** : 3 avant, 3 après.
  - Pour le RAG expérimental, l'écart n'est pas significatif (26 → 27) et il y a une hallucination de plus. Je ne le propose pas.
- **Missions persistantes, en extension du moteur existant** :
  - états, points de reprise, garde contre la réexécution d'une action déjà faite, annulation et historique ;
  - prouvées par 7 tests (dont 3 d'interruption brutale) et par une **démonstration réelle avec SIGKILL** sur un vrai modèle.
- **Trois capacités nouvelles, testées en réel** :
  - routage explicable des modèles, qui décide sans rien charger ;
  - espace documentaire contrôlé avec analyse Python isolée ;
  - section « Exploitation » du tableau de bord.
- **Cinq fiches d'expérimentation** tirées de la veille. Rien n'a été installé.
- **Défauts trouvés en vérifiant mon propre travail, puis corrigés** :
  - le reclassement permettait de « terminer » une mission suspendue ;
  - un arrêt au milieu d'un groupe d'étapes parallèles échappait à la garde de reprise ;
  - la conversion de documents s'affichait « isolée » alors qu'elle ne l'était pas dans le bac à sable ;
  - le routage contredisait sa propre règle (16/17 au premier passage).
- **Défaut trouvé, non corrigé** : des renvois ambigus entre fichiers homonymes (SKILL.md), qui privent 11 réponses justes de leur preuve.

## 2. Fonctionnalités livrées

| Fonction | État | Preuve |
|---|---|---|
| Corrections P1–P4 : 4 défauts corrigés, activables une à une | expérimental, désactivé | 5 tests de régression ; mesure finale § 3 [T] |
| Missions persistantes : en attente, en cours, suspendue, terminée, échouée, annulée ; `step_begin` ; garde de reprise ; `--cancel` ; `--history` ; `--confirm` | sur `main`, actif au prochain redémarrage | 7 tests (dont 3 d'interruption brutale) ; démonstration SIGKILL [T] |
| Routage explicable (`fygo route`) : 9 profils, exclusions motivées, score décomposé, mode manuel sans substitution | expérimental, décision seulement | 17/17 scénarios [S, état imposé] ; état réel lu [T] ; 5 tests |
| Espace documentaire (`fygo docspace`) : périmètre par racines, inventaire multi-format, manifeste SHA-256, analyse isolée | expérimental | démonstration bwrap [T] ; 4 tests |
| Tableau de bord, section Exploitation | sur `main`, visible au prochain redémarrage de fygo-ui | Firefox sans tête 7/7 sur une instance d'essai :8099 (fermée) [T] ; capture `var/reports/captures/dashboard-exploitation.png` |
| Fiches veille → expérimentations | [E] | docs/VEILLE-EXPERIMENTATIONS.md |

Pour chaque amélioration, le détail se trouve dans un document dédié : problème, modification, tests, avant / après, limites, retour arrière.

- docs/CORRECTIONS-P1-P4.md § 8 ;
- docs/ROUTAGE.md ;
- docs/DOCSPACE.md ;
- ADR-069 à ADR-072.

## 3. Résultats

### Assistant et RAG, jeu indépendant n° 2

Verdicts relus à la main, grille inchangée.

| Condition | Bonnes / 35 | p (McNemar) | Non conclues | Sans preuve | Hallucinations | Latence médiane / p95 |
|---|---|---|---|---|---|---|
| Assistant production | 9 | — | 11 | 11 | 3 | 9,8 / 29,4 s |
| P1 seul | 11 | 0,77 | 0 | 17 | 2 | 8,6 / 20,8 s |
| P2 seul | 15 | 0,11 | 4 | 11 | 3 | 7,8 / 18,6 s |
| P1 + P2 | 14 | 0,23 | 0 | 15 | 4 | 7,4 / 23,0 s |
| **P1–P4** | **22** | **0,002** | **0** | 7 | 3 | 15,4 / 28,8 s |
| RAG production | 26 | — | 0 | 3 | 1 | 5,9 / 9,1 s |
| RAG P3–P4 | 27 | 1,0 | 0 | 0 | 2 | 7,2 / 19,5 s |

- **Gains significatifs** :
  - Assistant complet, bonnes réponses : +15 / −2 ;
  - non-conclusions supprimées : 11 → 0, p = 0,001, avec P1 ou toute combinaison qui l'inclut.
- **Régressions** :
  - w-prem-01 : l'Assistant complet laisse passer une fausse prémisse ;
  - w-prem-02 : la correction est juste, mais le renvoi est mal résolu ;
  - RAG : w-fren-01 devient une hallucination, et w-amb-02 une lecture unique.
- **Échecs persistants** :
  - w-fren-06 : confusion d'URL dans les 5 variantes de l'Assistant ;
  - w-prem-04 : prémisse sur `communicate()` acceptée par 6 conditions sur 7 ;
  - recherche limitée à fygo-docs sur des questions anglaises.
- **Agentique** (vérification de développement) : 10/10 scénarios, en 82,8 s cumulées. C'était 130 s avant la correction et c'est 52 s en production.

### Missions persistantes, démonstration réelle

Vrai processus, vrai modèle gpt-oss-20b, SIGKILL réel. Sortie complète : `var/reports/nuit-demo-mission-kill.txt`.

- **Cas A, mission 24** : arrêt juste après le point de reprise de l'étape 1.
  - Transitions : en attente → en cours → en cours (reprise) → terminée.
  - Écritures : alpha.txt une seule fois, puis beta.txt. L'étape 1 n'a pas été rejouée.
- **Cas B, mission 25** : arrêt après l'écriture de beta.txt, avant son point de reprise.
  - Transitions : en attente → en cours → **suspendue** → en cours → terminée.
  - La reprise automatique a refusé de continuer. Après `--confirm`, l'étape a été rejouée une seule fois.
- **Données réelles antérieures** : la mission 15, échouée, a 3 actions réseau (2 recherches web, 1 lecture de page) après son dernier point de reprise. Sa reprise serait désormais suspendue jusqu'à confirmation.

### Routage

Scénarios en état simulé, avec les qualités et latences réelles de la machine.

- 17 scénarios, dont la décision attendue a été écrite avant l'exécution.
- Premier passage : 16/17. Le code chargeait un modèle pour un simple gain de latence, ce que sa propre règle interdit. Le code a été aligné sur la règle, pas les scénarios : 17/17.
- Sur l'état réel, la commande voit le modèle « occupé » pendant les évaluations.

### Espace documentaire

Démonstration réelle sur 5 fichiers synthétiques (CSV, XLSX, PDF, Markdown, Python destructeur). Durée : 0,02 s.

- Chiffres vérifiés à la main : Nord 6 200, Sud 4 027,5, 840 unités.
- Isolation vérifiée :
  - réseau refusé ;
  - disque de l'hôte invisible ;
  - le fichier Python destructeur n'a jamais été exécuté.

### Tests

Suite complète finale : **272 tests OK** (1 ignoré).

## 4. Défauts non résolus

1. **Renvois ambigus entre fichiers homonymes** (plusieurs SKILL.md dans fygo-docs) : 11 réponses justes perdent leur preuve. C'est la correction la plus rentable à faire ensuite.
2. **Hallucinations non réduites par P1–P4.** Les fausses prémisses portant sur des comportements voisins (`run()` / `communicate()`) passent.
3. **Confusion d'entités** (w-fren-06) et **recherche cantonnée à fygo-docs** pour les documents anglais.
4. **Latence** : l'Assistant complet ajoute 5,6 s en médiane, et le p95 du RAG expérimental double.
5. **Garde de reprise** : une action interrompue avant d'être journalisée reste invisible. La fenêtre est de quelques millisecondes entre l'exécution d'un outil et l'écriture de son événement.
   - Les actions réseau en lecture seule (web_search, web_fetch) sont traitées comme des effets de bord. C'est prudent, mais cela peut gêner ; à décider.
6. **Routage** : ses constantes (1,5 s/Gio pour le chargement, poids, seuil de bruit) n'ont pas été mesurées. gpt-oss-120b n'a aucune mesure de qualité en raisonnement ni en code.
7. **Espace documentaire** :
   - pas de limite mémoire dans `run_python` ;
   - le Python isolé n'a pas pandas ;
   - dans le bac à sable de Claude Code, la conversion n'est pas isolée (bwrap imbriqué indisponible). L'affichage le dit désormais.
8. **Non mesuré** : P1 + P2 + P3 sans P4.

## 5. Commits de la nuit

Tous locaux, depuis l'étiquette `ref-nuit-2026-11-18` (830f0f7).

| Commit | Objet |
|---|---|
| ac19d8b | second jeu de validation indépendant, figé avant les corrections |
| bf1d0b8 | correction des défauts de P1–P4, corrections activables séparément |
| f797ef4 | missions persistantes : états, garde de reprise, annulation, historique |
| 92e2c69 | routage explicable, 17 scénarios, ADR-069 et ADR-070 |
| 282028f | tableau de bord, section Exploitation |
| 713ccad | espace documentaire contrôlé |
| f0a6bab | fiches veille → expérimentations |
| 05e9404 | comparaisons appariées par condition étiquetée |
| 9c1471f | garde de reprise des groupes parallèles |
| 8bc5c61 | Assistant : message pour une mission suspendue |
| cc6e028 | mesure finale sur le jeu n° 2, verdicts relus, démonstration SIGKILL |
| (dernier) | documentation de fin de nuit : NIGHT_REPORT, HANDOVER, NEXT_STEPS, BENCHMARKS, ADR-071 et ADR-072, journal |

## 6. État Git

- Branche `main`, sans dépôt distant, aucun push.
- Arbre propre après le dernier commit.
- V0.7.0 reste la version stable ; V0.8 en développement, non publiée.
- Sauvegarde de début de nuit : `~/backups/fygo-20261118-230456.db` (intégrité vérifiée).

## 7. État des services

| Service | État | Démarré | Redémarrages |
|---|---|---|---|
| fygo-llm (:8080) | actif | 18/11 12:02 | 0 |
| fygo-ui (:8090) | actif | 18/11 11:49 | 0 |
| fygo-chat-adapter (:8091) | actif | 18/11 11:49 | 0 |
| fygo-search / SearXNG (:8888) | actif | 18/11 11:49 | 0 |
| fygo-openwebui (:8092) | actif, depuis 13 h | — | — |

- Instances d'essai 8094 à 8097 (adaptateurs expérimentaux) et :8099 (tableau de bord) : **arrêtées**.
- Minuteries du 19/11 programmées : sauvegarde, collecte de veille à 6 h 15, synthèse à 7 h.

**Attention** : les services tournent sur le code d'avant la nuit. Mais les **nouveaux processus** (minuteries, CLI) utilisent déjà le code de `main`.

- Le code de la nuit est additif et les 272 tests passent.
- La collecte de 6 h 15 sera le premier passage d'une minuterie sur ce code.

## 8. Propositions soumises à l'accord du propriétaire

Rien n'est activé tant que le propriétaire ne l'a pas décidé.

1. **Assistant P1–P4 complet**, en expérimentation surveillée.
   - Recommandé d'abord : corriger la collision de renvois.
   - Activation : `FYGO_CHAT_EXPERIMENTAL=1` sur fygo-chat-adapter, puis redémarrage.
   - Retour arrière : retirer la variable et redémarrer.
2. **Redémarrer fygo-ui et fygo-chat-adapter** pour activer la section Exploitation, les nouveaux statuts de mission et le message « suspendue ».
3. **Routage en mode conseil** (fiche E4) : journaliser la décision de `route()` à côté de celle de `Brain.pick`, sans effet sur le choix.
4. **Expérimentations qui demandent un téléchargement** (docs/VEILLE-EXPERIMENTATIONS.md) : llama.cpp b12511, Open WebUI v0.13.4, ROCm en espace utilisateur.
5. **À ne pas déployer** : le RAG expérimental (P3 et P4 sur le chemin RAG).

## 9. Feuille de route

1. Rendre les renvois uniques (chemin relatif ou identifiant d'extrait), puis mesurer une seule fois sur un **jeu indépendant n° 3**.
2. Recherche multi-bases pour les questions sur des documents anglais ; consigne contre la confusion d'entités ; prémisses portant sur des fonctions voisines.
3. Mesurer P1 + P2 + P3 sans P4, pour réduire la latence.
4. Missions : limite mémoire de `run_python` ; décider du statut des lectures réseau ; outil Assistant `docspace_inventory` en lecture seule.
5. Routage : mesurer le temps de chargement réel ; puis mode conseil, si le propriétaire l'accepte.
6. Observer les minuteries du 19/11. Puis les chantiers hérités : RAG bilingue (ADR-067), banc qwen3.6, utilité de la veille.
