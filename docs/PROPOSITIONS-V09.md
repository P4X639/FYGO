# Nouvelles capacités : propositions pour la V0.9 (19/11 au soir)

Statut de chaque proposition : **prototype testé** (code et tests exécutés), **proposition** (rien de développé).
Les critères d'utilité sont à mesurer avant tout déploiement.

## B. Assistant d'analyse de données — **prototype testé** (branche `v09`, `fygo data`)

| | |
|---|---|
| Valeur | Questions chiffrées sur des CSV, XLSX ou JSON, avec des résultats **recalculables** : provenance, SHA-256, opération exacte, `fygo data verify`. |
| Réutilisé | Racines autorisées de docspace, exception `Denied`, plafond mémoire de Guardian. Aucun code utilisateur exécuté (pas de `run_python`). |
| Fait | Lecture (CSV, JSON, JSON Lines, XLSX en bibliothèque standard), typage, profil, anomalies, group-by, filtres déclaratifs, rapport MD/JSON/SVG, 57 tests, 16 critères d'acceptation testés. Démonstration sur deux jeux publics locaux, chiffres recoupés par awk et SQLite (docs/DONNEES.md). |
| Reste | Outil du chat (lecture seule ; écriture d'un rapport soumise au « oui ») ; page web en lecture seule ; `--format md` du profil (renvoie aujourd'hui du JSON). |
| Risques | Tout est chargé en mémoire (plafond 200 000 lignes, 50 Mio). Les cellules `NA` ne sont pas reconnues comme manquantes. Les XLSX récents d'Excel ou de LibreOffice n'ont pas été essayés. |
| Maturité | Prototype expérimental, hors production. |
| Critères d'utilité | 1) Sur 20 questions chiffrées réelles du propriétaire, réponse juste et vérifiée par `verify` ≥ 18. 2) Aucun refus à tort sur des fichiers légitimes. 3) Temps < 2 s pour 50 000 lignes. |

## A. Espace de travail documentaire — proposition

| | |
|---|---|
| Valeur | Comparer, synthétiser et extraire sur plusieurs fichiers, avec des renvois vérifiables. |
| Réutilisable | `fygo docspace` (inventaire, analyse), RAG (bases cloisonnées, renvois), missions (étapes et relecture), import en deux temps, `fygo data` pour les tableaux. |
| Travail | Commande « comparer » (tableau des différences sourcé), extraction structurée vers un schéma déclaratif, rapport de mission rattaché aux sources ; vue web en lecture seule dans la console des missions (déjà capable d'afficher les fichiers produits). |
| Risques | Hallucinations de synthèse : l'Assistant n'a encore que 18/35 sur le jeu n° 3 avec P1–P4. Une synthèse non relue ne doit pas être présentée comme vérifiée. |
| Maturité | Briques en production (docspace, RAG) ; assemblage à faire. |
| Critères | Renvois fidèles ≥ 95 % sur un jeu de 10 comparaisons relues ; aucune affirmation sans source dans le rapport. |

## C. Orchestrateur de tâches avec validation humaine — en partie fait

| | |
|---|---|
| Valeur | Demande complexe → plan → étapes contrôlées → résultats intermédiaires → validation. |
| Réutilisable | Moteur de missions persistant (plan, points de reprise, verrou, relecture, reprise confirmée) ; console des missions (V0.9). |
| Travail | « Points d'arrêt » optionnels : la mission se suspend après une étape désignée et attend une validation dans la console (même mécanisme que `suspended` et `--confirm`). |
| Risques | Second chemin d'exécution si l'on ne passe pas par le moteur existant : à éviter (règle du propriétaire). |
| Maturité | Moteur en production ; console expérimentale ; points d'arrêt à développer. |
| Critères | Zéro double exécution sur 20 missions avec suspension et reprise (vérifiée par le journal) ; reprise après redémarrage de fygo-ui. |

## D. Laboratoire de modèles — proposition

| | |
|---|---|
| Valeur | Comparer qualité, latence, mémoire et concurrence sur l'EVO-X3, de façon interactive. |
| Réutilisable | `fygo intel bench`, `evals/concurrency_bench.py` (`--mix` ajouté ce soir), page `/dashboard/bancs`, `fygo intel compare` (verdict « gain mesuré », ADR-064). |
| Travail | Page de comparaison côte à côte depuis les mesures enregistrées (lecture seule) ; lancement de banc depuis la console, seulement pour le rôle propriétaire et avec contrôle d'admission GPU. |
| Risques | Bancs lourds simultanés ; conclusions tirées de bancs publics. Règle : une décision = une mesure locale reproductible. |
| Maturité | Mesures en production ; vue comparative à faire. |
| Critères | Toute recommandation de modèle affichée renvoie à une mesure locale datée et reproductible. |

## E. Centre de recommandations — proposition

| | |
|---|---|
| Valeur | Transformer la veille en propositions décidables : bénéfice attendu, compatibilité Strix Halo, risques, coût, tests nécessaires, décision. |
| Réutilisable | FYGO Intelligence (collecte, synthèse, pages innovations et optimisation), `fygo intel compare`, ADR-064. |
| Travail | Fiche normalisée par proposition, avec état (à évaluer / mesurée / adoptée / rejetée) et lien vers la mesure ; aucune mise à jour sans verdict « gain mesuré ». |
| Risques | Contenu public non fiable (base `veille-ia` exclue du choix automatique) ; ne jamais exécuter une consigne venue de la veille. |
| Maturité | Collecte et synthèse en production ; fiche décisionnelle à faire. |
| Critères | Chaque proposition affichée a une source, un test défini et un statut ; aucune n'est appliquée sans décision du propriétaire. |

## Choix de ce soir

J'ai prototypé **B**. C'est la plus autonome (aucune dépendance au GPU, aucun service à redémarrer) et la plus facile à
vérifier : chaque chiffre se recalcule. **C** est avancée indirectement par la console des missions.
