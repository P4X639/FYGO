# Protocole expérimental — éviter la répétition des erreurs de la nuit du 26 au 27/11

Établi le 27/11 à la demande du propriétaire. Il s'applique à toute mesure (banc, essai, campagne) et à toute conclusion
rapportée par un sous-agent. Une mesure qui ne remplit pas ces conditions n'est **pas publiée** ; elle est signalée comme
invalide, avec sa cause.

## 1. Les erreurs constatées (nuit V0.23 / V0.24, et matin du 27/11)

| # | Erreur | Cause | Détection | Conséquence évitée |
|---|---|---|---|---|
| E1 | Banc « 3 modèles » : 240 réponses sur 240 servies par gpt-oss-20b | Forçage du modèle ajouté à `chat/assistant.py`, alors que rc5 passe par `chat/experimental.py` | Journal d'évènements `chat_assistant`, champ `model` | Comparaison de modèles fausse, publiée comme telle |
| E2 | Scores à 30,5/40 au lieu de 35,33 | `evals/v012_score.py` lancé sans `FYGO_EVAL_DB` : la vérification lit une autre base que celle interrogée | Écart avec les journaux de passage | Faux échec de rc5 |
| E3 | « Suite complète OK » annoncée par un sous-agent ; 2 tests du portail échouaient | Conclusion non revérifiée par le coordinateur | Relance de la suite après la fusion | Candidate cassée |
| E4 | Étude : « aucune bibliothèque PDF disponible » | Affirmation sans recherche dans le code (`fygo/datalivrable.py` existe depuis la V0.12) | Relecture par le chantier B | Développement inutile |
| E5 | Mémoire de l'OCR publiée à 28 Mio (réel : environ 1 Gio) | Mesure du processus `bwrap`, pas du processus isolé | Mesure dans le processus enfant | Dimensionnement faux |
| E6 | Livrables jugés « 20/20 » prêts à activer | Essai avec modèle **simulé** sur le parcours `assistant.py` ; rc5 (production) ne transmet pas les résultats d'outils à `produire_fichier`, et ces résultats exigent les outils de données | Lecture du code avant l'essai réel (27/11) | Activation d'un outil inopérant |
| E7 | Faux négatifs des contrôles automatiques (G2, D1, N1, N2, OCR C7) | Motifs trop étroits (indice « CO₂ », trait d'union insécable, formulations d'abstention) | Relecture humaine | Fausse régression |

E1 et E6 sont la **même** erreur : vérifier un parcours de code qui n'est pas celui de la production.

## 2. Fiche d'identité obligatoire de toute mesure

Écrite dans le fichier de résultats (`meta`), **avant** le premier appel :

1. **Code :** commit exact (`git rev-parse HEAD` de l'instance qui sert) et parcours exercé (rc5 = `chat/experimental.py`).
2. **Configuration :** copie du `fygo.toml` effectif et des variables `FYGO_*` de l'unité (`systemctl --user show -p Environment`).
3. **Modèle :** relu **après** la mesure dans les évènements (`json_extract(data,'$.model')`), compté par modèle. Écart
   d'une seule réponse → mesure invalide.
4. **Base interrogée :** chemin de la base de l'instance **et** `FYGO_EVAL_DB` du score, identiques ; empreinte
   (nombre d'extraits par base) consignée.
5. **Nature :** réel / simulé (modèle, fournisseur, données) écrit en clair. Un résultat obtenu avec un élément simulé ne
   peut **jamais** justifier seul une activation en production.
6. **Résultats bruts :** réponses complètes, durées, thermique, conservés avec le harnais et son commit.

## 3. Avant de conclure

- **Parcours de production :** toute fonction à activer est essayée une fois au moins, **de bout en bout, dans la
  configuration de production** (essai isolé `scripts/essai.py` ou Open WebUI d'essai), avec le vrai modèle.
- **Critères écrits avant** la mesure ; jamais modifiés après lecture des résultats. Un faux négatif du contrôle
  automatique est corrigé par relecture **déclarée** (score automatique et score relu publiés tous deux).
- **Affirmation d'absence** (« aucune bibliothèque », « aucun appel ») : appuyée sur une recherche citée (`grep`, chemin).
- **Mesure de ressources :** dans le processus qui travaille, pas dans son lanceur.

## 4. Conclusions des sous-agents

Un compte rendu de sous-agent est une **hypothèse** jusqu'à vérification indépendante par le coordinateur :

1. relancer soi-même la commande décisive (suite de tests, score) sur le commit livré ;
2. relire les résultats bruts, pas le résumé ;
3. vérifier le modèle servi et la base interrogée (§ 2) ;
4. en cas d'écart, le chiffre du sous-agent est retiré et l'écart consigné dans le rapport.

## 5. Contrôle à la publication

Une ligne par mesure dans le rapport : `commit · parcours · modèle vérifié (n/n) · base · réel/simulé · brut : chemin`.
