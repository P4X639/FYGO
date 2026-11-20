# Tests d'intégration de la V0.9 (phase 6)

Script : `scripts/integration-v09.py`. Il tourne contre une **instance d'essai** isolée, jamais contre la production : il
refuse de démarrer si `FYGO_CONFIG` ne désigne pas un essai. Il utilise les vrais modèles locaux, et chaque bloc qui
sollicite le GPU prend le verrou partagé `~/experiments/.gpu-bench.lock`.

## Mise en place (reproductible)

```bash
cd ~/experiments/fygo-v09
python3 scripts/essai.py creer integ --depot ~/experiments/fygo-v09 --ref v09 --port 8099 --copie-base
# dans ~/experiments/essais/integ/fygo.toml (ESSAI seulement) :
#   [ui] auth = "session", actions = true
#   [ui.roles] test = toutes les permissions   ← aucun rôle « proprietaire » n'est utilisé
python3 scripts/essai.py demarrer integ
T=~/experiments/essais/integ/fygo.toml; S=~/experiments/essais/integ/src
systemd-run --user --collect --unit=fygo-essai-integ-adapter --working-directory=$S \
  --setenv=FYGO_CONFIG=$T --setenv=FYGO_ESSAI=integ --setenv=FYGO_CHAT_ADAPTER_PORT=8098 /usr/bin/python3 -m chat.adapter
cd $S && FYGO_CONFIG=$T python3 scripts/integration-v09.py --ui http://127.0.0.1:8099 --chat http://127.0.0.1:8098 \
  --adapter-pid $(systemctl --user show -p MainPID --value fygo-essai-integ-adapter) > rapport.json
# fin : python3 scripts/essai.py arreter integ && python3 scripts/essai.py nettoyer integ
```

Données : la copie de la base, une base de test `integ` et des fichiers synthétiques dans le `var/docspace/integ` de
l'essai. Les données réelles ne sont jamais modifiées, aucun secret n'est écrit. Le cas P1 arrête l'adaptateur de
l'essai, après avoir vérifié `FYGO_ESSAI=integ` dans l'environnement du PID.

## Scénarios et cas de panne

| Id | Vérification | Verdict tiré de |
|---|---|---|
| S1 | Question simple sans outil (17 × 23) | réponse « 391 », aucun outil dans le journal |
| S2 | Recherche documentaire sourcée (question x-hom-01 du jeu n° 3) | `kb_search` journalisé, au moins 2 mots attendus, renvoi présent |
| S3 | Question sans réponse dans les documents | abstention, aucun numéro inventé |
| S4 | Analyse CSV à réponse connue (nord 780, sud 55, une valeur manquante) | sortie de `fygo data groupby` |
| S5a / S5b | Plusieurs documents : inventaire depuis le chat ; `fygo docspace` | outil `docspace_inventory` et les 3 fichiers cités ; sortie CLI |
| S6 | Création de mission : proposition sans effet, puis lancement confirmé | réponses HTTP, mission créée |
| S7 | Interruption brutale : SIGKILL de l'unité systemd après le premier point de reprise | processus « arrêtée », reprise proposée |
| S8 | Reprise contrôlée depuis la console | statut final, `un.txt` écrit une seule fois (`fs_write`), `deux.txt` présent |
| S9 | Accès refusé : sans session, rôle `utilisateur` (annuler, reprendre, indexer), Origin et Host étrangers, sans CSRF | codes HTTP 401, 403 et 421 |
| S10 | Usage simultané : 2 conversations, `fygo data`, analyse d'import, 20 lectures web | tout réussit ; latences |
| P1 | Service arrêté (adaptateur d'essai) | refus net côté client ; fygo-ui répond toujours |
| P2 | Modèle occupé (deux conversations simultanées sur le même modèle) | les deux réussissent |
| P3a / P3b | Mauvais fichier : `.exe` au dépôt, faux PDF, CSV corrompu | 400, verdict « refusé » ou « suspect » avant indexation, erreur propre sans trace Python |
| P5 | Délai dépassé : 5 connexions muettes ouvertes | les autres requêtes servies en moins de 2 s ; connexions muettes fermées |
| — | Droits insuffisants | S9 |
| — | Interruption brutale | S7 |

## Passage 1 (20/11 vers 00 h, v09 à c001fbd, avant les fusions)

**12 vérifications sur 16.** Analyse des quatre échecs :

| Id | Cause | Suite |
|---|---|---|
| S4 | **Défaut du script** : syntaxe d'agrégat erronée (`montant:sum`). Contrôlé à la main avec `somme:montant` : nord 780, sud 55, 1 valeur vide ignorée, conforme | script corrigé |
| S3 | **Défaut du détecteur** : l'adresse IP d'un service (127.0.0.1) a été prise pour un numéro de téléphone. L'abstention, elle, était correcte | détecteur corrigé |
| S5a | **Vrai défaut de FYGO** : `docspace_inventory(dossier="integ")` résolvait un nom relatif depuis le dossier courant du processus, et non sous les racines autorisées → refus à tort | **corrigé** (8becd6b) : nom relatif cherché sous les racines, nom ambigu refusé, confinement inchangé, tests |
| S8 | **Défaut du détecteur** : les lectures du relecteur (`fs_read`, `fs_list`) étaient comptées comme des écritures. Le journal montre une seule écriture de `un.txt`, aucune étape rejouée, mission `done` | détecteur corrigé |

Le cas P5 est passé (requêtes servies), mais il a montré qu'**aucune connexion muette n'était fermée en 40 s** :
chacune occupait un fil indéfiniment. **Corrigé** (e2c6152) : délai de 30 s par opération de socket, avec un test qui
échoue sans le correctif.

## Passage 2 (20/11, 00 h 46 à 01 h 05 ; v09 à 9439dd9 : tous les chantiers fusionnés)

**15 vérifications sur 16**, en 1 145 s dont environ 17 min d'attente du verrou GPU (série D du chantier fiabilité).

| Id | Résultat |
|---|---|
| S1, S2, S4, S5a, S5b | OK. S5a passe grâce à la correction de docspace |
| S6 à S8 | OK : mission réelle lancée par la console, SIGKILL après le premier point de reprise (processus « arrêtée », reprise sans confirmation nécessaire), reprise confirmée → `done`, `un.txt` écrit **une seule fois**, `deux.txt` présent |
| S9 | OK : sans session 401, rôle utilisateur 403 (annuler, reprendre, indexer), Origin étrangère 403, Host étranger 421, sans CSRF refusé |
| S10, P2 | OK : 2 conversations et 22 autres requêtes simultanées sans erreur ; lectures web médiane 1,01 s, maximum 1,22 s pendant les générations |
| P1 | OK : adaptateur d'essai arrêté → connexion refusée nette, fygo-ui servi |
| P3a, P3b | OK : `.exe` refusé (400), faux PDF signalé avant indexation, CSV corrompu → erreur propre |
| P5 | OK : **5 connexions muettes sur 5 fermées** par le serveur (0 sur 5 au passage 1) : correctif confirmé |
| **S3** | **KO, défaut réel de l'Assistant** : cinq recherches, puis le dernier tour rend un **contenu vide** (« Le modèle n'a pas conclu »), sans abstention explicite. C'est la cause établie dans docs/FIABILITE-ASSISTANT-2.md, section A ; le correctif `FYGO_CHAT_FINAL_RETRY` est désactivé par défaut, donc absent de ce passage. Aucune information inventée. Le « numéro » signalé par le détecteur était une suite de chiffres dans une signature de lien (détecteur corrigé) |

Au passage 1, la même question avait reçu une abstention correcte : le défaut est intermittent, comme l'a mesuré le
chantier fiabilité.

Essai arrêté à la fin (ports 8098 et 8099 libres). Rapports : `var/reports/integration-v09.json`,
`var/reports/integration-v09-passage2.json`.
