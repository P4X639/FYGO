# Feuille de route — vers une FYGO OS exploitable au quotidien (V1.0 « quotidienne »)

Rédigée le 24/11/2026 après la fusion de la V0.19, à partir de l'audit global (docs/AUDIT-GLOBAL-V019.md) et des mesures
du jour (NIGHT_REPORT_12H.md, docs/V020-*.md). Elle remplace, pour les priorités, la partie « à venir » de docs/ROADMAP.md.

## Constat qui fixe les priorités

Le socle est solide et tourne seul : services, sauvegardes, veille, Observatoire, Surveillance, release-check 11/11. Mais
l'usage humain s'est arrêté le 21/11. Les fonctions d'usage sont restées en retrait pendant que la supervision avançait
(V0.13 → V0.19). Trois causes dominent :

1. l'Assistant de production répond juste 12 fois sur 40 ;
2. il est lent (médiane 17,6 s, p95 35,9 s, plus le réveil des modèles) ;
3. le chat ne fait pas les tâches courantes (Web, documents, données, images), et les missions ne sont pas assez sûres
   pour qu'on leur délègue.

Règle : **aucune nouvelle fonction de supervision tant que les jalons J1 à J3 ne sont pas atteints.** Chaque jalon a des
critères mesurables, vérifiés par un script reproductible ; un critère non mesuré compte comme non atteint.

Définition de « exploitable au quotidien » (critère final, J6) : **14 jours consécutifs d'usage réel** par le propriétaire,
avec au moins 5 conversations et 1 mission par semaine, **sans intervention technique** de l'agent, et un taux de
satisfaction déclaré (pouce haut / bas dans Open WebUI) ≥ 80 %.

## État au 26/11/2026, fin de la mission V0.22 (mesuré)

| Jalon | État mesuré | Atteint ? |
|---|---|---|
| J1 Assistant juste | rc5 en production ; jeu 12 : 35/40, 0 vide, 0 absence inventée, 8 critères | **oui, en production** |
| J2 Assistant rapide | médiane 9,1 s, p95 25,4 s (jeu 12) ; réveil 0,04 s | **oui, en production** |
| J3 Tâches courantes | documents et web en production ; parcours 19/20 sur la candidate ; outils de données 97,8 % (désactivés) | partiel (accord pour les outils) |
| J4 Missions délégables | 8/10 réellement réussies ; défaut de données inventées corrigé sur la candidate | engagé |
| J5 Porte d'entrée et identité | étude : 4 architectures, recommandation A puis B | étudié |
| J6 | — | non commencé |

## État au 26/11/2026, fin de la mission V0.21 (mesuré ; candidate `v021-rc1` non fusionnée)

| Jalon | Critère | État mesuré | Atteint ? |
|---|---|---|---|
| J1 | ≥ 35/40, ≤ 2 refus, 0 vide, 0 absence inventée, 8 critères | rc5, jeu 11 : 37,5/40, 0 et 0 refus, 0 vide, 0 absence inventée, 8 critères | **oui, sur la candidate** (activation : décision) |
| J1 | fygo-docs à jour | basculé en production le 25/11 (517/517 vecteurs) | **oui** |
| J2 | Réveil ≤ 1 s aux heures d'usage | garder chaud installé : 0,05 s | **oui** |
| J2 | Médiane ≤ 12 s, p95 ≤ 30 s | rc5 : 11,0 / 28,6 s | **oui, sur la candidate** |
| J3 | Documents depuis le chat | 32/32 scénarios réels (essai) | prêt, non activé |
| J3 | Recherche web dans le chat | 6/6 réels et 5/5 faux moteur (essai) | prêt, non activé |
| J3 | Outils de données | 9/20 au mieux (règles) | non |
| J4 à J6 | — | non commencés | non |

## État au 25/11/2026, fin de la mission V0.20 (mesuré)

| Jalon | Critère | État mesuré | Atteint ? |
|---|---|---|---|
| J1 | Assistant ≥ 30/40 justes, ≤ 2 refus injustifiés, 0 vide, 0 absence inventée, p95 ≤ prod + 5 s (jeu gelé) | rc4 sur le jeu 10 : 35/40, refus 2 et 1, 0 vide, 0 absence inventée ; **p95 +13 s** | non (critère 6) |
| J1 | fygo-docs : ≥ 16/20 justes avec renvoi | nouvelle indexation (base parallèle) : 16/20 avec renvoi pertinent, 9/20 en notation stricte ; ancienne : 1/20 | partiel, bascule non faite |
| J1 | Réindexation de fygo-docs à chaque fusion | outil incrémental et réversible prêt (`fygo/kbswap.py`) ; non automatisé | non |
| J2 | Premier jeton ≤ 2,3 s sur une invite RAG de 5 000 jetons | `ubatch = 2048` en production : 2 329 ms pour 5 493 jetons (≈ 2,1 s pour 5 000) | **oui** (7 jours d'observation à faire) |
| J2 | Réveil ≤ 1 s aux heures d'usage | `fygo.garder_chaud` prêt, non installé | non |
| J2 | n-grammes : +10 % de débit, justesse inchangée | voir docs/V020-ASSISTANT-JEU10.md § 7 | voir le rapport |
| J2 | Médiane ≤ 12 s, p95 ≤ 30 s | rc3 : 12,0 / 37,2 s ; rc4 : 13,2 / 44,7 s ; prod : 14,2 / 31,7 s | non |
| J3 | Documents depuis le chat | 5 types, 10/10 justes en essai ; le dépôt reste dans le portail | préparé |
| J3 | Outils de données dans le chat | 4/10 en essai réel (le modèle choisit mal l'outil) | non |
| J3 | Recherche web dans le chat | absente (missions seulement) | non |
| J4 à J6 | — | non commencés | non |

## J1 — Un Assistant juste (P0)

| Travail | Critère d'acceptation mesurable |
|---|---|
| Trancher le palier 5 : validation de rc2 / rc3 sur le jeu n° 9 (fait le 24/11, branche `v020-lat` : 31 et 33,5/40, mais critère 5 non rempli, 3 à 4 refus injustifiés) ; reste à corriger les refus et à valider sur un jeu n° 10 | Sur un jeu indépendant gelé : ≥ 30/40 justes, ≤ 2 refus injustifiés, 0 vide, 0 absence inventée, p95 ≤ prod + 5 s, les 8 critères de docs/V013-PALIER5-PROTOCOLE.md |
| Activation en production (palier 2, sur accord) puis observation | 7 jours sans régression : taux de réponses vides ≤ 1 %, renvois invalides ≤ 5 % (contrôle `rag:renvois_invalides`), 0 erreur de l'adaptateur |
| Réindexer `fygo-docs` et mettre à jour GUIDE, FAQ, ADMINISTRATION (V0.13 à V0.19 absentes) | Jeu de 20 questions sur les fonctions récentes (Surveillance, Observatoire, missions) : ≥ 16/20 justes avec renvoi |
| Réindexation automatique de `fygo-docs` à chaque fusion | Âge de l'index ≤ 24 h après une fusion (contrôle de surveillance) |

## J2 — Un Assistant rapide (P0)

| Travail | Critère d'acceptation mesurable |
|---|---|
| `ubatch = 2048` (mémoire mesurée le 24/11, § « Mesures » de NIGHT_REPORT_12H / docs/V020-UBATCH-MEMOIRE.md) | Premier jeton sur invite RAG de 5 000 jetons ≤ 2,3 s ; VRAM supplémentaire ≤ 1 Gio par modèle ; aucun refus d'admission nouveau en 7 jours |
| Garder `gpt-oss-20b` chargé aux heures d'usage (aujourd'hui : veille après 900 s, réveil 4 s) | Réveil observé ≤ 1 s pour 95 % des premières questions entre 8 h et 22 h |
| Décodage spéculatif n-grammes (mesuré +13 à +41 % sur le documentaire, non activé) | Débit de génération +10 % minimum sur le jeu 9, justesse inchangée (écart ≤ 1 question) |
| Réduction du p95 de l'Assistant (pistes du chantier rc3) | Médiane de bout en bout ≤ 12 s, p95 ≤ 30 s sur le jeu de validation courant |

## J3 — Le chat fait les tâches courantes (P1)

| Travail | Critère d'acceptation mesurable |
|---|---|
| Recherche web dans le chat (réutiliser SearXNG local, filtre de fuite et lecture contrôlée déjà utilisés par les missions) | 20 questions d'actualité : ≥ 15 justes avec lien source ; 0 donnée personnelle dans les requêtes sortantes (journal vérifié) |
| Dépôt de documents depuis le chat vers une base personnelle cloisonnée | PDF, DOCX, XLSX : 10 documents déposés, 10 questions par type, ≥ 80 % justes avec renvoi ; aucune fuite vers les autres bases (test de cloisonnement existant) |
| Activer `[chat] outils_donnees` (oracle 46/46 déjà validé) | 10 analyses réelles depuis le chat, résultats identiques à l'oracle |
| Activer l'édition d'image dans le chat (`[creative.edit] chat`) | 10 éditions réelles sur confirmation, temps médian ≤ 40 s, 0 refus d'admission injustifié |

## J4 — Des missions auxquelles on peut déléguer (P1)

| Travail | Critère d'acceptation mesurable |
|---|---|
| Exercer la porte de sortie V0.19 sur des missions réelles | 10 missions réelles de 4 types (simple, web, dépôt Git, document cité) : ≥ 8 « terminées » confirmées par vérification indépendante (`fygo mission --verify`), 0 « terminée » sans preuve |
| Activer la confirmation du plan et le blocage des chiffres introuvables (`plan_confirmation`, `claims_blocking`) après essai | Sur les 10 missions : 0 chiffre introuvable dans un livrable « terminé » |
| Console web d'action : activer l'identité web (`[ui] auth`) et les actions (annuler, reprendre, déposer) | Protocoles T1–T4 / R1–R5 passés ; 0 action possible sans session |

## J5 — Une seule porte d'entrée, une identité (P2)

| Travail | Critère d'acceptation mesurable |
|---|---|
| Identité par compte Open WebUI (`[chat] identity`), droits par rôle | Tests anti-fuite (11) réussis en production ; 2 comptes réels, 0 accès croisé constaté |
| Page « Fonctions » : tous les interrupteurs (17) avec état, raison et dernière mesure | 17/17 recensés automatiquement depuis le code et la configuration ; aucune valeur saisie à la main |
| Guide unique « Utiliser FYGO au quotidien » | Une personne nouvelle accomplit 5 tâches types (question, document, mission, image, données) avec le seul guide |
| Mémoire conversationnelle (`FYGO_CHAT_MEMORY`) en essai | 20 conversations de suivi : ≥ 15 reprises correctes du contexte, 0 fuite entre comptes |

## J6 — Validation par l'usage (critère final)

| Travail | Critère d'acceptation mesurable |
|---|---|
| Indicateurs d'usage réel dans la Surveillance (compteurs seulement, jamais le contenu) | Conversations, missions, documents déposés par jour, visibles sur 30 jours |
| 14 jours d'usage réel | Définition en tête de document ; incidents critiques : 0 ; interventions techniques : 0 |
| Thermique sous usage soutenu | 1 h de charge GPU continue : température < 90 °C, fréquence GPU sans baisse > 10 % hors palier normal |

## Reporté explicitement après la V1.0 quotidienne

GraphRAG / LightRAG, OCR, audio, ComfyUI et multimédia avancé, LoRA GPU, Evolution automatique, fournisseurs distants
réels (budget zéro maintenu), cluster, nouvelles rubriques de l'Observatoire ou de la Surveillance.

## Ordre conseillé et effort estimé

J1 et J2 en parallèle (une semaine, surtout du temps GPU d'évaluation) → J3 (une à deux semaines) → J4 (une semaine,
usage réel) → J5 → J6 (deux semaines d'usage). Ces durées sont **estimées**, non mesurées.
