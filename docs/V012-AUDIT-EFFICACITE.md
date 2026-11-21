# Audit d'efficacité de la mission V0.12 et de la consommation de Claude Code (21/11)

## Sources et limites

Les chiffres viennent des journaux de Claude Code :

- la transcription de la session principale ;
- les 5 transcriptions des sous-agents.

Chaque réponse d'un modèle y porte ses compteurs de jetons (`usage`), dédoublonnés par identifiant de message. Les scripts
d'analyse sont dans le dossier de travail de la session et n'ont pas été versionnés.

**Non disponible :**

- le coût en euros ;
- la part du quota d'abonnement réellement consommée ;
- la pondération appliquée par Anthropic aux jetons lus en cache. Ces jetons sont facturés différemment des jetons
  produits, mais le barème du quota n'apparaît dans aucune donnée locale.

Aucun de ces chiffres n'est estimé ici. Les durées « actives » additionnent les intervalles de moins de 5 minutes entre
deux messages. C'est une **borne basse** : une commande longue (suite de tests, passage GPU) compte au plus 5 minutes.

## 1. Chronologie réelle (heure de Paris)

| Période | Ce qui s'est passé |
|---|---|
| 20/11 21 h 27 | Réception de la mission ; sécurisation et sauvegarde ; lancement de 5 sous-agents en parallèle (21 h 28-21 h 29) |
| 21 h 29 - 21 h 49 | Coordinateur et sous-agents actifs ; premières séries GPU mises en file (validation du palier 5, jeu 6) |
| **21 h 49 → 2 h 20** | **Limite d'utilisation de Claude Code atteinte** (messages de limite à 21 h 49 et 0 h 52). La session et les 5 sous-agents sont bloqués. Le GPU continue seul la file déjà lancée : rapports produits de 21 h 38 à 1 h 51 |
| 2 h 20 - 2 h 58 | Reprise : les 5 sous-agents sont relancés par message et terminent entre 2 h 21 et 2 h 58 ; fusions, notation des mesures |
| 2 h 58 - 3 h 50 | Coordinateur : remesures du correctif des messages système, essais réels des données dans le chat (3 itérations), rapports, suite complète, étiquette |
| **3 h 50 → 7 h 51** | **Attente stérile de 4 h.** La dernière boucle d'attente ne pouvait pas se terminer (défaut au § 2, point 1) ; la mission n'a repris que sur votre message « continue » |
| 7 h 51 - 7 h 53 | Clôture : vérification de la production, inventaire, notification |

**Durées.**

- Durée totale : 10 h 25.
- Activité mesurable du coordinateur : environ 48 min (borne basse).
- Activité des sous-agents :

  | Sous-agent | Activité (borne basse) |
  |---|---|
  | Import documentaire | 52 min |
  | Missions | 37 min |
  | Données | 32 min |
  | Portail | 23 min |
  | GPU | 20 min |

- Environ 8 h sur 10 h 25 sont des attentes : 4 h 30 de limite d'utilisation et 4 h de boucle bloquée.

**Charge locale (aucun jeton Claude).**

- 45 rapports d'évaluation GPU produits par llama.cpp.
- Suites complètes de tests : 5 lancées par le coordinateur et 10 par les sous-agents. Chacune dure environ 400 s, soit
  près de 100 min de processeur.

## 2. Gaspillages identifiés

1. **Boucle d'attente impossible à terminer.**
   - La condition `! pgrep -f "audit_run.py …"` trouvait sa propre ligne de commande, donc elle était toujours vraie.
   - Conséquence : 4 h de retard sur la clôture, mais aucun jeton.
   - Le même défaut a fait échouer un `pkill -f` (code 144).
   - Une attente de la mission V0.11 tournait encore à la clôture et a été arrêtée.
2. **Interrogations de progression.**
   - 49 des 232 appels du coordinateur (21 %) servaient seulement à vérifier un état : 36 lectures de fichiers
     d'avancement, 13 attentes.
   - Chacun de ces appels relit tout le contexte. La médiane est de 223 000 jetons par appel, le maximum de 365 000.
   - Estimation : environ 11 millions de jetons lus en cache pour ces seules vérifications.
3. **Contexte trop lourd.**
   - Cette session tourne depuis le 15/11 et enchaîne 7 missions, avec 29 résumés automatiques.
   - Même juste après un résumé, chaque appel relit plus de 200 000 jetons.
   - C'est le premier facteur de consommation du coordinateur.
4. **Sous-agents.**
   - Ils représentent **78 % des jetons produits** (572 000 sur 732 000) et **66 % des jetons lus en cache** (104 millions
     sur 158 millions).
   - Chacun a reconstruit son propre contexte (430 000 à 770 000 jetons écrits en cache) en relisant les règles, la reprise
     et le code.
   - Bénéfice par chantier :

     | Sous-agent | Résultat | Bénéfice |
     |---|---|---|
     | Missions et sécurité | 7 défauts corrigés | élevé |
     | Import documentaire | 18/18 verdicts | élevé |
     | Données | 880/880 | élevé |
     | GPU | cause des modèles éveillés trouvée | élevé, pour le moins cher en sortie (98 000 jetons produits) |
     | Portail | surtout de la présentation et de la documentation | **faible**, pour 69 000 jetons produits et 13 millions lus en cache |
5. **Suites complètes répétées.**
   - 15 suites complètes au total ; les sous-agents en lancent 1 à 3 chacun en plus de leurs tests ciblés.
   - Le coût est surtout local, mais chaque lancement et chaque lecture de résultat est un appel avec tout le contexte.
   - Deux suites ont tourné en même temps ; l'une a été arrêtée parce que son code n'était plus à jour.
6. **Itérations GPU lancées avant un diagnostic local.**
   - Les essais de données dans le chat ont demandé 3 séries de 3 passages, soit 9 passages GPU.
   - La cause finale des chiffres faux (2 364 remises manquantes, règle différente de l'oracle) se voyait en une commande
     sur le fichier.
   - Ce diagnostic aurait dû précéder les passages GPU.
7. **Erreurs de pilotage.**
   - Arguments de `run.sh` dans le mauvais ordre : un relancement.
   - Rapport final réécrit par plusieurs remplacements successifs au lieu d'une rédaction unique à partir des résultats
     finaux.

## 3. Ce qui consomme quoi

| Catégorie | Consommation Claude | Constat V0.12 |
|---|---|---|
| Tests Python locaux | aucune pour l'exécution ; un appel pour lancer et un pour lire | 15 suites complètes et environ 70 lancements ciblés |
| Inférence GPU locale (llama.cpp) | aucune pour l'exécution ; appels de surveillance | 45 rapports ; la file a avancé même pendant la limite d'utilisation |
| Coordinateur (Opus 5.5) | 232 appels ; 160 000 jetons produits ; 53,3 millions lus en cache ; 1,2 million écrits en cache | 21 % des appels servent à surveiller |
| Sous-agents (Opus 5.5) | 544 appels ; 572 000 jetons produits ; 104,3 millions lus en cache ; 2,8 millions écrits en cache | 2/3 de la consommation |
| **Total** | **776 appels ; 732 000 jetons produits ; 157,6 millions lus en cache ; 4,0 millions écrits en cache** | coût et part du quota : non disponibles |

## 4. Stratégie de réduction, sans perte de qualité

1. **Une session neuve par mission.**
   - Reprendre depuis HANDOVER.md et NEXT_STEPS.md, sans prolonger la session du 15/11.
   - C'est le levier le plus fort : le contexte de départ passe de plus de 200 000 jetons à quelques dizaines de milliers.
2. **Au plus 2 sous-agents, et seulement pour du développement lourd et indépendant** (en V0.12 : missions et sécurité,
   import).
   - Brief court.
   - Budget d'appels imposé.
   - Interdiction de lancer la suite complète : le coordinateur la lance une fois par fusion.
   - Rapport final de 30 lignes maximum, plus un commit.
   - Le portail et la documentation reviennent au coordinateur, ou sont reportés.
3. **Plus d'interrogation de progression.**
   - Une seule attente par série, avec une condition de fin fiable : fichier `fin` écrit par le script, ou `flock -n` sur
     le verrou GPU.
   - Jamais de `pgrep -f`. Toujours un délai maximal.
   - Pour les séries longues, l'outil Monitor.
4. **Un orchestrateur local par série d'évaluations.**
   - Il lance les passages, les note et écrit un résumé de 10 lignes, dans le style de `evals/v012_score.py`.
   - Claude ne lit que ce résumé, jamais les sorties brutes.
5. **Diagnostic local avant tout passage GPU.** Oracle, lecture du fichier, test unitaire reproduisant l'échec : une
   commande Python coûte un appel, une série GPU en coûte 5 à 10.
6. **Tests.** Tests ciblés pendant le développement ; suite complète une fois par fusion et une fois avant l'étiquette.
7. **Rédaction unique.** Les rapports sont écrits une fois, à la fin, à partir des résumés chiffrés, sans relecture par un
   sous-agent.
8. **Option à votre décision : un modèle plus léger pour les sous-agents purement mécaniques** (vérifications au
   navigateur, exécution de bancs). L'effet sur la qualité n'a pas été mesuré.

## 5. Budget d'exécution par chantier (à appliquer dès la prochaine mission)

Unités mesurables :

- appels Claude, comptés dans la transcription ;
- passages GPU ;
- suites complètes.

Les plafonds se fondent sur la V0.12 : de 88 à 152 appels par sous-agent.

| Chantier type | Appels Claude max | Sous-agent | Passages GPU max | Arrêt |
|---|---|---|---|---|
| Validation d'une configuration de l'Assistant | 25 | non | 2 passages × 2 configurations sur un jeu gelé ; 3ᵉ passage seulement si l'écart est d'au moins 3 questions | IC 95 % contenant 0 et écart inférieur à 2 questions après 2 passages → « non significatif », on arrête |
| Candidat d'amélioration | 15 | non | 2 passages | aucun gain après 2 passages → rejeté, sans nouvelle variante dans la même mission |
| Correctif d'un défaut trouvé à l'essai | 20 | non | 1 passage de vérification après diagnostic local | 2 itérations sans progrès → documenter et reporter |
| Développement lourd (missions, import) | 80 | oui, au plus 2 en tout | selon le besoin, sous verrou | budget atteint → le sous-agent commite et rend son état, sans prolongation implicite |
| Portail, documentation | 20 | non | 0 | — |
| Clôture (rapports, étiquette, contrôles) | 25 | non | 0 | — |

**Plafond de mission :** environ 300 appels au total, contre 776 en V0.12. Au-delà, on ne lance plus de nouveau chantier :
le travail fini est clôturé et le reste est reporté.

## 6. Clôture de la V0.12 (fait)

- Livrée : étiquette `v012-rc1`, branche `v012`, rapatriées sans fusion ; 855 tests OK.
- Production intacte : santé VERTE, aucun redémarrage.
- Les deux boucles d'attente restées actives ont été arrêtées.
- Aucun processus expérimental ne tourne.
- Décisions en attente : NIGHT_REPORT_V012.md § 5.
