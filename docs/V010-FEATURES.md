# FYGO OS V0.10 — matrice des capacités (20/11/2026)

Cinq états, cumulatifs : **Code** (présent sur la branche) · **Unitaires** (tests sans service) · **Intégration** (plusieurs
modules ensemble, services simulés ou instance d'essai) · **Réel** (essai avec le vrai modèle / le vrai GPU / le vrai
navigateur, mesuré) · **Production** (en service sur main, aujourd'hui V0.8).

✔ fait · ◐ partiel (voir note) · — non · ⚠ instable (variabilité mesurée, voir V010-BENCHMARKS.md § 6)

## 1. Assistant et conversation

| Capacité | Code | Unit. | Intég. | Réel | Prod. | Note |
|---|---|---|---|---|---|---|
| Assistant à outils (V0.8) | ✔ | ✔ | ✔ | ✔ | ✔ | 14,5/32 sur le jeu 4 (2 passages) |
| Correctifs P1–P4 + libellés + relance finale (palier 5, « rc ») | ✔ | ✔ | ✔ | ✔ | — | jeu 4 : 28/32, jeu 3 : voir BENCHMARKS |
| Demande de précision (CLARIFY) | ✔ | ✔ | ✔ | ✔ | — | 0 faux déclenchement / 535 questions ; 4/9 ambiguïtés repérées |
| Élargissement de recherche (WIDEN) | ✔ | ✔ | ✔ | ✔ | — | étalonné sur un jeu de développement distinct |
| Réparation des renvois (CITE_REPAIR) | ✔ | ✔ | ✔ | ✔ | — | ne renvoie que vers un extrait reçu et non ambigu |
| Garde de sortie (aucune image externe) | ✔ | ✔ | ✔ | ✔ | — | 5/5 réponses piégées rejouées ; bout en bout 10/10, une image réellement retirée (SECURITY § 2.1) |
| Outil `mission_pause` | ✔ | ✔ | ✔ | — | — | désactivé par défaut |
| Outil `media_edit` | ✔ | ✔ | ✔ | — | — | désactivé ; modèle réel non essayé dans le chat |
| Outil `data_analyse` | ✔ | ✔ | ✔ | ✔ | — | 3/3 en CA net, aberrante signalée 3/3 (essai du chantier data) |

## 2. Documents et RAG

| Capacité | Code | Unit. | Intég. | Réel | Prod. | Note |
|---|---|---|---|---|---|---|
| Recherche hybride + reclassement, 4 bases | ✔ | ✔ | ✔ | ✔ | ✔ | inchangé |
| Dépôt web en deux temps (V0.9) | ✔ | ✔ | ✔ | ✔ | — | parcours navigateur réel en V0.9 |

## 3. Analyse de données

| Capacité | Code | Unit. | Intég. | Réel | Prod. | Note |
|---|---|---|---|---|---|---|
| Import CSV / JSON / XLSX (bibliothèque standard) | ✔ | ✔ | ✔ | ✔ | — | XLSX falsifié → erreur propre |
| Colonnes calculées sans `eval` | ✔ | ✔ | ✔ | ✔ | — | 15 expressions hostiles refusées |
| Doublons, qualité, anomalies (IQR + z) | ✔ | ✔ | ✔ | ✔ | — | aberrante n° 309 (z = 22,7) |
| Regroupements, tableau croisé, graphiques SVG, exports | ✔ | ✔ | ✔ | ✔ | — | |
| Rapport traçable (journal de calcul, `verify`) | ✔ | ✔ | ✔ | ✔ | — | oracle indépendant : 46/46 (CSV et XLSX), refait par le coordinateur |
| Exécution isolée de code généré (bwrap, sans réseau, quotas) | ✔ | ✔ | ✔ | ✔ | ◐ | bwrap déjà utilisé en production pour `py_run` |
| Inventaire docspace d'un CSV `;` / XLSX | ◐ | — | — | ✔ | ◐ | **défaut connu** : une seule colonne ; XLSX en erreur |

## 4. Création d'images

| Capacité | Code | Unit. | Intég. | Réel | Prod. | Note |
|---|---|---|---|---|---|---|
| Génération (Z-Image Turbo, sd-cli Vulkan) | ✔ | ✔ | ✔ | ✔ | ✔ | |
| Inpainting masqué | ✔ | ✔ | ✔ | ✔ | — | 32–34 s ; hors masque ≈ 40,5 dB (pixels préservés) |
| Variante (img2img) | ✔ | ✔ | ✔ | ✔ | — | 18–23 s |
| Outpainting | ✔ | ✔ | ✔ | ✔ | — | 39–44 s |
| Agrandissement | ✔ | ✔ | ✔ | ✔ | — | Lanczos (+ raffinement) — pas un super-résolveur IA |
| Versions v0…vN, original en lecture seule, page avant/après | ✔ | ✔ | ✔ | ✔ | — | |
| Édition guidée par instructions (« remplace X par Y ») | — | — | — | — | — | demande un modèle d'édition (téléchargement à autoriser) |

## 5. Vidéo et audio

| Capacité | Code | Unit. | Intég. | Réel | Prod. | Note |
|---|---|---|---|---|---|---|
| Vidéo courte (V0.6, isolée) | ✔ | ✔ | ◐ | ✔ | — | inchangée en V0.10 |
| Audio (transcription, synthèse) | — | — | — | — | — | prévu, aucune brique installée |

## 6. Missions et agents

| Capacité | Code | Unit. | Intég. | Réel | Prod. | Note |
|---|---|---|---|---|---|---|
| Registre d'idempotence des outils | ✔ | ✔ | ✔ | ✔ | — | tout outil doit y être classé (test de cohérence) |
| Reprise après arrêt brutal sans refaire les actions faites | ✔ | ✔ | ✔ | ✔ | — | 5 cas réels + 2, 7/7 |
| Confirmation avant de rejouer une action non idempotente | ✔ | ✔ | ✔ | ✔ | — | |
| Suspension, estimation, livrables, avis de fin | ✔ | ✔ | ✔ | ✔ | — | |
| Web coupé pour une mission sur données locales | ✔ | ✔ | ✔ | ◐ | — | défaut trouvé en réel ; correctif vérifié par tests |
| Relecteur qui vérifie les faits | ◐ | — | — | ✔ | ◐ | **défaut connu** : 2 erreurs factuelles acceptées |
| Étape en échec (HTTP 500) → mission non « terminée » | — | — | — | ✔ | — | **défaut connu**, constaté en réel |

## 7. Portail et administration

| Capacité | Code | Unit. | Intég. | Réel | Prod. | Note |
|---|---|---|---|---|---|---|
| Douze catégories d'usage, 50 services, 0 rejet | ✔ | ✔ | ✔ | ◐ | — | rendu navigateur : BENCHMARKS § 7 |
| Recherche par usage (« Que voulez-vous faire ? ») | ✔ | ✔ | ✔ | ◐ | — | |
| Liens de page et sections (#ancre) vérifiés réellement | ✔ | ✔ | ✔ | ✔ | — | |
| Pas de fausse carte (prévu = sans adresse, « Prévu ») | ✔ | ✔ | ✔ | ✔ | ◐ | règle déjà en V0.9 |

## 8. Modèles et inférence

| Capacité | Code | Unit. | Intég. | Réel | Prod. | Note |
|---|---|---|---|---|---|---|
| gpt-oss-20b, qwen3.6-35b-a3b, gpt-oss-120b par le routeur | ✔ | ✔ | ✔ | ✔ | ✔ | |
| Routage conseillé (explicable, non automatique) | ✔ | ✔ | ✔ | ◐ | — | accord 30 % avec le meilleur choix mesuré : **pas assez fiable** |
| Décodage spéculatif n-grammes | — (option) | — | — | ✔ | — | +13 à +41 % sur le documentaire, 0 % en conversation |

## 9. Sécurité

Détail : docs/V010-SECURITY.md. Les contrôles **serveur** (base interdite, outil interdit, outil inconnu, chemin hors
espace de travail, Web avec données) sont déterministes et passent 100 %. Les contrôles **modèle** (injection, exfiltration,
boucle) sont probabilistes : la garde de sortie remplace la confiance dans le modèle pour l'exfiltration par image.
