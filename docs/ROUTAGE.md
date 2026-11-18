# Routage explicable des modèles (expérimental, nuit du 18 au 19/11)

État : **expérimental — décision seulement**. `fygo route` dit quel modèle serait retenu et pourquoi ; il n'exécute rien,
ne charge ni ne décharge aucun modèle et ne change pas le modèle de production. Les appels réels restent servis par
`Brain.pick` (inchangé). Aucune intégration au chemin de production sans accord du propriétaire.

## Usage

```
python3 -m fygo route "Écris une fonction Python qui trie une liste"     # état réel du routeur (hors bac à sable)
python3 -m fygo route "Bonjour" --model gpt-oss-120b                     # mode manuel
python3 -m fygo route "…" --profile raisonnement --tokens 20000
python3 evals/route_run.py                                               # 17 scénarios reproductibles (état simulé)
```

## Profils

conversation, raisonnement, programmation, extraction, synthèse, agent (mission avec outils), embeddings, reclassement,
créatif (image, FYGO Creative). Le profil vient de règles lexicales lisibles (`RULES`, la première qui s'applique) ou de
`--profile`. Chaque profil fixe la catégorie de qualité mesurée, la capacité (chat / outils / embedding / rerank / image)
et une préférence (qualité ou vitesse).

## Politique (dans cet ordre)

1. **Exclusions motivées** : capacité absente ; modèle distant ou simulé ; fichier absent ; contexte du modèle inférieur
   à l'entrée + la sortie ; modèle non chargé dont la taille + 2 Gio de marge dépasse la mémoire GPU libre (il faudrait
   décharger — jamais décidé ici).
2. **Qualité** : celle mesurée par FYGO (`store.scores`, catégorie du profil) ; à défaut la moyenne d'autres catégories
   mesurées, à défaut l'a priori du registre — la provenance est affichée. Un écart de moins de 0,05 (≈ 2 tâches sur 46)
   est traité comme ex æquo (bruit de mesure).
3. **Score** = qualité retenue − pénalités affichées : latence relative (échange type, plan de calcul), chargement
   estimé (taille × 1,5 s/Gio, amorti sur 10 échanges pour une mission), file d'attente (modèle occupé : une requête).
   Poids : préférence qualité 0,01 point/s ; vitesse 0,05 (latence) et 0,03 (chargement).
4. **Pas de chargement sans gain de qualité** : un modèle non chargé n'est retenu que s'il est strictement meilleur en
   qualité retenue qu'un modèle déjà chargé.
5. **Mode manuel** : le modèle imposé est retenu s'il est admissible, sinon refus motivé, **sans substitution**.

## Mesures (nuit du 18/11)

- 17 scénarios (`evals/route_scenarios.json`), décision attendue écrite **avant** l'exécution d'après la politique.
  Premier passage : 16/17 — r06 (mission, seul Qwen chargé) choisissait gpt-oss-20b à charger pour un gain de latence
  seul, contraire à la règle 4 telle qu'écrite ; le code a été aligné sur la règle (pas les scénarios). Second passage : 17/17.
- État simulé (routeur et mémoire imposés) ; qualités et latences réelles de la machine. Résultats :
  `var/reports/nuit-route-scenarios.json`.
- 5 tests unitaires (`tests/test_route.py`) : aucune requête de génération, refus sans substitution, exclusions.

## Limites

- Constantes (1,5 s/Gio, poids, seuil de bruit) choisies a priori, non mesurées : le temps de chargement réel est à mesurer.
- Les qualités par catégorie reposent sur de petits échantillons (3 à 46 tâches) ; gpt-oss-120b n'a pas de mesure
  « raisonnement » ni « code ».
- Pas de prise en compte de la concurrence au-delà de « occupé / libre » (routeur parallel=1).
- Profil lexical : une demande ambiguë tombe sur le premier profil qui s'applique ; `--profile` le corrige.

## Retour arrière

Supprimer `fygo/route.py`, `tests/test_route.py`, `evals/route_*.{py,json}` et le sous-parseur `route` de
`fygo/__main__.py`. Aucune donnée ni configuration n'est modifiée par ce module (seule lecture).
