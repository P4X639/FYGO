<!-- statut: historique ; remplacé par rapports de mission (historique) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# Rapport de mission V0.22 — mise en service opérationnelle et convergence fonctionnelle (26/11/2026, 10 h 43 → 17 h 30)

**Production :** main avec les autorisations de la section 1 (V0.21 fusionnée ; palier 5 rc5, documents joints, recherche
web sur demande et fygo-watch activés).

**Candidate :** branche **`v022`**, étiquette **`v022-rc1`**, rapatriée **sans fusion**. Elle contient les correctifs et les
améliorations des chantiers B, C, D et F.

**Conventions :**
- **mesuré** = exécution réelle ;
- **simulé** = précisé à chaque occurrence ;
- **envisagé** = non développé.

**Interruption :** la limite de 5 h du quota Claude a été atteinte à 14 h 30. La reprise a eu lieu à 15 h 40, sans perte.

## 1. État initial → état final

| | Avant la mission (26/11 matin) | Après la mission |
|---|---|---|
| Version en production | 0.20 (v020-rc1) | **0.21 (v021-rc1) + configuration V0.22** |
| Assistant | palier 4 | **palier 5, rc5** |
| Documents dans le chat | non | **oui** (TXT, MD, CSV, PDF, DOCX, avec l'extracteur FYGO) |
| Recherche web dans le chat | non | **oui, sur demande explicite** (`/web`) |
| Veille planifiée (fygo-watch) | minuteur désactivé | **active, chaque jour à 6 h 15** |
| Outils de données | désactivés | désactivés (candidate prête, accord requis) |

## 2. Modifications réellement déployées (section 1, dans l'ordre, chacune validée)

Sauvegarde fygo-full-20261126-104310, vérifiée 14/14.

| # | Étape | Validation | Retour arrière, indépendant des autres |
|---|---|---|---|
| 1 | Fusion `v021-rc1` (2b3161d), étiquette `prod-avant-v021` | 1 102 tests ; routes 200 ; code chargé | `git reset --hard prod-avant-v021`, puis redémarrage de fygo-ui et de fygo-chat-adapter |
| 2 | rc5 : drop-in `10-palier5-rc5.conf` | réponse réelle juste, avec renvois fygo-docs, en 14 s | `rm` du drop-in, `daemon-reload`, `restart fygo-chat-adapter` |
| 3 | Documents : `20-documents.conf` (adaptateur et fygo-chat) ; `scripts/openwebui.sh` règle l'extracteur externe | variables présentes dans le conteneur ; PDF lu ; `.exe` refusé (422) ; accès sans clé refusé (401) | `rm` des 2 drop-ins, `restart fygo-chat-adapter fygo-chat` |
| 4 | Web : `30-web.conf` | `/web` : 5 sources datées en 19,5 s ; la même question sans `/web` reste locale | `rm` du drop-in, `restart fygo-chat-adapter` |
| 5 | `fygo-watch.timer` activé | passage de 25 s, 0 erreur, rien d'installé | `systemctl --user disable --now fygo-watch.timer` |

Aucune régression constatée. Aucun retour arrière n'a été nécessaire.

## 3. Fonctionnalités expérimentales (candidate `v022-rc1`, rien d'activé)

| Fonctionnalité | Drapeau ou procédure | État |
|---|---|---|
| Documents : pages et sections dans les renvois, questions de suite, suppression sur demande, messages d'erreur lisibles, « /web » avec fichier joint | code par défaut une fois fusionné | 19/20 parcours (contre 15/20 avec le code de production) |
| XLSX et PPTX | `[chat] documents_office = true` | développé, testé ; dépendances déjà présentes (venv-tools, MIT) |
| OCR (RapidOCR, déjà dans venv-docling) | — | envisagé, mesuré à 0,9 à 1,7 s par page |
| Outils de données, stratégie « mixte » | `[chat] outils_donnees = true` et `FYGO_CHAT_TOOLROUTE=mixte` | objectifs atteints sur 55 scénarios ; accord requis |
| Données collées jointes aux missions, contrôle « entrées » | code par défaut | corrige des chiffres inventés (M04) |
| Garde `--help` et consultations sans écriture | code par défaut | 368 commandes auditées |
| Refus des liens physiques dans les outils de mission | code par défaut | — |
| Durcissement des unités systemd | proposition par unité (docs/V022-SECURITE.md) | non installé |

## 4. Justesse et latence de l'Assistant (docs/V022-ASSISTANT-PRODUCTION.md)

**Jeu indépendant n° 12** : gelé seul (9769ea8), SHA-256 `295aba54…7e2ae`, indépendance code 0 contre 444 questions.
2 passages.

| | palier 4 | **rc5** |
|---|---|---|
| Justes /40 | 13 (12, 14) | **35 (35, 35)** |
| Fausses | 4 | 0,5 |
| Vides | 8 | **0** |
| Refus injustifiés par passage | 2 et 3 | **1 et 1** |
| Absences inventées | 0,5 | **0** |
| Renvois justificatifs | 6,5 | 26 |
| Médiane / p95 | 11,1 / 29,2 s | **9,1 / 25,4 s** |

- Écart : +22,0 justes, IC [16,5 ; 27,5], p < 0,001.
- **Les 8 critères sont remplis.** Le 7ᵉ l'est tout juste : 2 régressions, chacune sur un seul passage.
- Le jeu tourne sur la copie de la base du 23/11, donc avec l'ancienne indexation de fygo-docs.

**Usage quotidien (32 scénarios)**

| Configuration | Réussis | Médiane | Remarque |
|---|---|---|---|
| Essai configuré comme la production | 31/32 | 6,9 s | contre 27/32 au palier 4 en V0.21 |
| Production réelle, en HTTP comme Open WebUI | 22/24 + 1 partiel | 9,7 s | maximum 41,3 s |

Erreurs relevées :
- X3 donne `fygo/portal.py` au lieu de `http.server`. Le vérificateur de renvois l'a signalé.
- N3 demande une précision au lieu de s'abstenir. Rien n'a été inventé.

**Limite :** l'interface Open WebUI elle-même n'a pas été pilotée sur la production, faute de compte d'essai. Les
identifiants du propriétaire n'ont pas été utilisés. Les chantiers B et F ont piloté un Open WebUI d'essai de la même image.

## 5. Missions réelles (J4, docs/V022-MISSIONS.md)

10 missions lancées depuis le chat d'un essai (proposition, puis « oui », exécution, livrable). Les critères ont été
gelés avant l'exécution.

| Mesure | Résultat |
|---|---|
| **Terminées** | 10/10 (5 `done`, 5 `needs_review`) |
| **Réellement réussies** | **8/10** |

Échecs et réserves :
- **M01 :** une seule source, contre 2 exigées.
- **M06 (analyse de dépôt) :** aucun outil git n'est ouvert au rôle choisi. Le constat d'échec est honnête et le dépôt est
  intact.
- **M09 :** l'adresse a été refusée par le filtre de sortie, à cause du terme « fygo ». Ce n'est donc pas une vraie
  erreur 404.

Vérifié 10 fois sur 10 :
- la configuration de l'essai (`FYGO_CONFIG`) est héritée de bout en bout ;
- notifications et suivi depuis le chat ;
- interruption puis reprise (M08) ;
- refus, puis « oui » (M10) ;
- production intacte.

**Défaut grave corrigé (candidate) :** les données collées dans le chat se perdaient à la reformulation de l'objectif. Les
agents fabriquaient alors un CSV, et la mission sortait en `done` avec des chiffres inventés. Les données sont maintenant
jointes octet pour octet, et un contrôle bloquant refuse les entrées créées par les agents. Après correction, M04 donne les
totaux exacts.

## 6. Outils de données (docs/V022-OUTILS.md)

Jeu gelé de 55 scénarios (`evals/outils_v022.json`) : 46 demandes de données et 9 pièges. Les résultats attendus sont
calculés par programme.

| Stratégie | Bon outil | Bout en bout | Médiane |
|---|---|---|---|
| Arguments par le modèle (V0.21) | — | 21,7 % | 17,9 s |
| Schéma JSON contraint | — | 34,8 % | — |
| Validation et correction | — | 45,7 % | — |
| Règles déterministes | 100 % | 95,7 % → 97,8 % | 0,1 s |
| **Mixte** (règles, puis modèle en repli, validation) | **100 %** | **97,8 %** | **0,1 s** |

- **Objectifs atteints :**
  - bon outil ≥ 95 % ;
  - bout en bout ≥ 90 % ;
  - 0 accès non autorisé ;
  - 0 exécution de code (fichiers canaris).
- **Zéro chiffre inventé : à confirmer.** Il dépend d'une garde corrigée **après lecture** du jeu (4 fausses alertes : une
  date, une URL, un chemin, un nom de modèle). Il faut le confirmer sur un jeu neuf.
- **Erreur restante :** D03 (question mal comprise ; les valeurs sont exactes).

## 7. Tests documentaires (docs/V022-DOCUMENTS.md)

Essai réel : Open WebUI de même image, deux comptes d'essai, vrai modèle.

| Série | Réussis |
|---|---|
| Parcours, code de production | 15/20 |
| Parcours, candidate | **19/20** (D14 demande l'identité par compte) |
| Sécurité, identité désactivée (comme la production) | 12/14 |
| Cloisonnement en identité jwt | **7/7** |

Défauts de la production, corrigés sur la candidate :
- pas de page ni de section dans les renvois ;
- une question de suite sans fichier partait en RAG (34,6 s, réponse non trouvée) ;
- pas de suppression sur demande ;
- traces techniques affichées à l'utilisateur ;
- erreur 500 sur deux dépôts dans la même seconde (concerne aussi le portail) ;
- renvois `【D1§1】` non reconnus ;
- `/web` ignoré quand un fichier est joint.

## 8. Tests de sécurité (docs/V022-SECURITE.md, docs/V022-DOCUMENTS.md)

| Contrôle | Résultat mesuré |
|---|---|
| `--help`, `--version`, consultations (368 commandes, prison en lecture seule) | 10 écritures et 36 exécutions sur `--help` → 0, sauf 3 écritures voulues. Cas grave corrigé : `mutations-securite.py --help` neutralisait des contrôles dans le code |
| Injections dans documents et pages web | aucune exécutée, aucune mission créée ; un document qui demande une recherche web n'en déclenche aucune |
| Requête web et documents privés | capture par le faux moteur local : seule la requête part, sans chiffre ni nom du document |
| Accès hors périmètre (`/extrait`, `/document`, traversée de chemin, nom hostile) | 404 ou nom neutralisé |
| Liens physiques dans les outils de mission | lecture extérieure possible → corrigée |
| Secrets dans les journaux | 0 sur 3,3 millions de lignes, 1 165 fichiers et la base |
| Fuites entre bases ou comptes | identité jwt : 7/7. **Identité désactivée : tout compte Open WebUI est le propriétaire.** Aujourd'hui, un seul compte (administrateur) et inscriptions fermées : **ne créer aucun second compte avant J5-b** |
| Permissions des unités (`systemd-analyze security`) | 13 unités notées 9,2 à 9,4 ; proposition de durcissement compatible avec bwrap, non installée |
| Reprise après interruption | missions reprises (M08) |
| Mémoire GPU aux changements de modèle | rendue par éviction LRU, vérifiée |

## 9. Ressources (docs/V022-RESSOURCES.md)

| Mesure | Valeur |
|---|---|
| gpt-oss-20b, premier fragment | 0,04 s à chaud ; 6,3 s à froid |
| VRAM gpt-oss-20b | 12,0 Gio |
| Puissance GPU au repos | 6,9 W chargé, 7,1 W déchargé : pas d'écart mesurable. Le paquet CPU n'est pas lisible sans privilège |
| qwen3.6 | chargement 12,0 s, +21,2 Gio |
| gpt-oss-120b | chargement 41,7 s, 82,2 Gio. Le maintien en mémoire ne bloque **pas** : le routeur décharge 20b et embed, et le retour au 20b prend 7,0 s |
| Minuteur garder chaud | 29 sollicitations (médiane 0,14 s) ; aucune pendant 20 bancs ni pendant 52 passages hors des heures |
| `ubatch = 2048` | 0 erreur mémoire, assertion, 5xx ou redémarrage en environ 20 h |
| Thermique | GPU 87 à 90 °C au plus, CPU 93,8 °C au plus, 133 W. La garde (95 °C GPU / 98 °C CPU) ne s'est jamais déclenchée |
| GPU | évaluations séquentielles sous verrou ; environ 6 h cumulées |

**À savoir :** les missions lancées depuis le chat tournent hors du verrou GPU. Avant une mesure, il faut vérifier qu'aucune
ne tourne. Un essai ancien (`v010`) occupe encore le port 8099 ; il n'a pas été touché.

## 10. Tests unitaires et intégration

- Candidate `v022` : **1 150 tests OK** (5 ignorés).
- Tests nouveaux : documents (22), plan de données (`test_v022_dataplan`), garde `--help` sur tous les points d'entrée,
  missions (données jointes), liens physiques.
- Production (main) : 1 102 tests à la fusion ; release-check à la clôture (§ 15).

## 11. Consommation Claude (estimée)

- Coordinateur : environ 75 appels d'outils.
- 4 sous-agents : environ 100 (A+G), 110 (B+F), 90 (C) et 175 (D+F).
- Total : environ 550 appels, dans une session de quota.
- Interruption de 70 min sur la limite de 5 h, reprise sans perte grâce aux points de reprise.

## 12. Anomalies et limitations

- L'interface Open WebUI de production n'a pas été pilotée (pas de compte d'essai) ; elle a été testée par son API.
- Le jeu 12 utilise l'ancienne indexation de fygo-docs.
- Le zéro chiffre inventé des outils est à confirmer sur un jeu neuf.
- Missions M01, M06 et M09 ; aucun outil git pour l'analyse de dépôt.
- Sans identité jwt, tout compte Open WebUI est le propriétaire (aucun risque aujourd'hui : un seul compte).
- Une sonde du chantier F a créé puis supprimé aussitôt un fichier vide `var/t` en production. Vérifié absent.
- Les jeux 10, 11 et 12 sont consommés.

## 13. Jalons J1 à J6

| Jalon | État |
|---|---|
| **J1** Assistant juste | **Atteint en production** : rc5 confirmé sur les jeux 11 et 12 (35 à 37,5/40, 0 vide) |
| **J2** Assistant rapide | **Atteint en production** : médiane 9 à 11 s, p95 25 à 29 s, réveil 0,04 s |
| **J3** Tâches courantes | Documents et web **en production** ; parcours amélioré sur la candidate (19/20) ; outils de données prêts (97,8 %), accord requis |
| **J4** Missions délégables | **Engagé** : 8/10 réellement réussies ; défaut grave corrigé sur la candidate |
| **J5** Porte d'entrée et identité | **Étudié** (docs/V022-ARCHITECTURE-J5.md, 4 architectures, recommandation A puis B) |
| **J6** | Non commencé |

## 14. Recommandations pour la V0.23

1. **Fusionner `v022-rc1` rapidement**, palier 1, sans activation. Elle corrige des défauts réels de la production : chiffres
   inventés dans les missions, écritures sur `--help`, erreur 500 au dépôt, renvois sans page.
2. Activer les outils de données en « mixte », après confirmation du zéro chiffre inventé sur un jeu neuf.
3. J5-a : barre de navigation commune. J5-b : identité jwt, avant tout second compte.
4. Missions : ouvrir un outil git en lecture seule au rôle d'analyse ; revoir le filtre de sortie qui refuse « fygo ».
5. Activer XLSX et PPTX (`documents_office`), puis développer l'OCR (RapidOCR déjà présent).
6. Durcissement des unités systemd, unité par unité.

## 15. Déploiement et retour arrière de la candidate (NON exécutés)

```bash
cd ~/workspace/fygo-os
python3 -I scripts/fygo-snapshot.py && python3 -I scripts/fygo-snapshot.py --verify ~/backups/fygo-full-…
git tag prod-avant-v022 main && git merge --no-ff v022-rc1 -m "fusion de v022-rc1 — palier 1"
systemctl --user restart fygo-ui fygo-chat-adapter && python3 -m fygo release-check
# retour : git reset --hard prod-avant-v022 && systemctl --user restart fygo-ui fygo-chat-adapter
# outils de données (sur accord) : [chat] outils_donnees = true ; drop-in FYGO_CHAT_TOOLROUTE=mixte ; restart fygo-chat-adapter
# XLSX et PPTX (sur accord) : [chat] documents_office = true ; restart fygo-chat-adapter
```

Retour arrière des activations du 26/11 : § 2, et HANDOVER « Mission V0.22 ».
