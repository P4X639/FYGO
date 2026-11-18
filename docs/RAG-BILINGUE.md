# Requête bilingue du RAG — option expérimentale (désactivée)

**Statut : expérimental, intégré, DÉSACTIVÉ.** Rien ne change en production tant que `[knowledge.bilingual] enabled`
reste `false`. Décision d'activation : propriétaire (ADR-067). Mesures : docs/BENCHMARKS.md, sections « Requête
bilingue ».

## Principe

Une question détectée en français est traduite en anglais par le modèle local gpt-oss-20b. Ce modèle est celui du chat :
aucun modèle n'est ajouté. La recherche de production est faite sur les deux formulations. Les deux classements sont
fusionnés par rangs réciproques (RRF), puis les 24 premiers sont reclassés avec la question d'origine.

- **Question en anglais** : recherche de production, sans traduction.
- **Échec quelconque** : recherche de production à l'identique.

Code : `fygo/bilingual.py` ; branchement : `knowledge.search(..., bilingual=None|True|False)` et
`knowledge.answer(..., bilingual=…)`. Avec `None` (le défaut, ce que font le chat, `kb_search`, MCP et la CLI), c'est
la configuration qui décide.

## Garanties (vérifiées par tests)

| Garantie | Mécanisme | Vérification |
|---|---|---|
| Option désactivée : aucun changement | le chemin désactivé est le code d'avant (une lecture de configuration en plus) | test unitaire (mêmes ids et scores RRF, aucun appel, aucun journal) ; v1/v2 réels : 159/160 listes top 10 identiques à l'avant-intégration, la 160e identique sur le top 6 (variation déjà observée d'un passage à l'autre) |
| Délai de 2 s sur l'opération complète | une seule échéance pour l'état du modèle, l'emplacement et la génération en flux | test (serveur lent : repli < 2,1 s) ; réel : `trad_ms` max 2 005 ms |
| Modèle occupé | `GET /slots?model=` avant d'envoyer | réel : 10/10 replis en 4 ms au plus |
| Modèle déchargé, en veille ou en chargement | `GET /models` : rien n'est chargé pour traduire | réel : 5/5 replis en 1 à 2 ms ; modèle toujours déchargé 3 s après |
| Traductions concurrentes | une seule à la fois par processus ; les autres repartent tout de suite (« traduction en cours ») | test (jamais deux générations simultanées) ; réel : 8 recherches simultanées, 1 traduite, 7 replis immédiats, aucune erreur |
| Traduction abandonnée : plus de calcul | génération en flux, connexion fermée à l'échéance | test (le faux serveur voit la fermeture) ; réel, délai forcé à 0,3 s : emplacement libre 150 ms après (5/5), requête suivante en 120 à 190 ms |
| Traduction seulement en français | `detect()` sans dépendance ; le doute vaut français | 160/160 sur les jeux ; 35 cas difficiles : aucune question française prise pour de l'anglais |
| Cache persistant, versionné, invalidable | SQLite `var/bilingual-cache.sqlite` (0600) ; clé = empreinte de la version, du prompt, du modèle, de l'effort et de la question | test (version 2 → nouvelle entrée ; `purge` et `clear`) |
| Journal sans contenu | événements `kb_bilingual` : activation, résultat, motif, durée, empreinte courte, longueur | test (aucun mot de la question ni de la traduction) ; réel : 32 événements, aucun texte |

## Exploitation

```sh
python3 -m fygo kb bilingual stats            # état, cache, synthèse du journal sur 7 jours (part de repli, motifs, durées)
python3 -m fygo kb bilingual purge            # supprime les entrées d'une autre version / d'un autre modèle ou effort
python3 -m fygo kb bilingual clear            # vide le cache
python3 -m fygo kb search all "question" --bilingual on    # essai ponctuel, sans activer l'option
python3 -m fygo kb ask all "question" --bilingual on
```

- **Configuration** (`fygo.toml`, `[knowledge.bilingual]`) :
  - `enabled` (false) ;
  - `model` (gpt-oss-20b) ;
  - `effort` (low) ;
  - `timeout_s` (2.0) ;
  - `cache_version` (1) : l'incrémenter invalide tout le cache ;
  - `max_tokens` (512) ;
  - `endpoint` (local).
- **Contenu stocké** : le cache garde l'empreinte de la question et sa traduction anglaise, pas la question. Il n'est pas
  copié par la sauvegarde quotidienne, qui ne copie que `fygo.db` ; il se reconstruit à l'usage. Le journal, lui, est
  dans `fygo.db`, sans contenu.
- **Motifs de repli** :
  - `modèle occupé` ;
  - `modèle unloaded`, `sleeping` ou `loading` (état brut du routeur) ;
  - `traduction en cours` ;
  - `délai dépassé` ;
  - `HTTP n` ;
  - `indisponible (…)` ;
  - `traduction invalide`.
- **Journal de test** : les événements `kb_bilingual` du 18/11 dans `fygo.db` viennent des essais et des bancs de ce jour.

## Activation (décision du propriétaire) et retour arrière

1. Mettre `enabled = true` dans `fygo.toml`.
2. Redémarrer les services qui interrogent le RAG : `systemctl --user restart fygo-ui fygo-chat-adapter`. Le moteur
   `fygo-llm` n'est pas concerné.
3. Retour arrière : remettre `enabled = false` et redémarrer les mêmes services ; facultatif : `fygo kb bilingual clear`.

Conditions proposées avant et après activation : docs/BENCHMARKS.md, « Conditions d'activation ».
