# Mise en service progressive du code des 18 et 19/11 — procédure proposée

**Statut : proposée au propriétaire, non exécutée.** Aucun service n'a été redémarré par l'agent. Chaque palier
s'exécute seulement sur accord explicite, et l'on ne passe au suivant qu'après des tests de santé verts.

## 0. Point de départ (mesuré le 19/11 à 8 h 06, `scripts/health-check.py`)

| Service | Démarré | Code chargé (probable) | Commits `fygo/` + `chat/` non chargés |
|---|---|---|---|
| fygo-ui (:8090, tableau de bord + missions lancées depuis l'interface) | 18/11 11 h 49 | 9f06a89 (v0.7.0-23) | 10 |
| fygo-chat-adapter (:8091, FYGO Assistant / RAG, missions lancées depuis le chat) | 18/11 11 h 49 | 9f06a89 | 10 |
| fygo-llm (:8080), fygo-chat (:8092, Open WebUI), fygo-search (:8888) | inchangés | — | non concernés |

Conséquences à connaître **avant** toute décision :
- Les missions lancées depuis le chat ou l'interface tournent dans le processus du service : elles utilisent encore le
  moteur du 18/11 matin, **sans** points de reprise, **sans** garde de reprise ni verrou. Seules les missions lancées en
  CLI (`python3 -m fygo mission …`) bénéficient du moteur persistant.
- Tant que le palier 2 n'est pas fait : **reprendre une mission en CLI, pas depuis le chat** (`fygo mission --resume ID`).
- Les processus lancés à la demande (CLI, minuteries 6 h 15 / 7 h, sauvegarde 3 h 30) utilisent déjà le code de `main`.
- Code « chargé » = dernier commit antérieur au démarrage ; des modifications non commitées à 11 h 49 ne sont pas visibles.

## Tests de santé (à chaque palier)

```bash
python3 scripts/health-check.py            # hors bac à sable ; lecture seule ; 0 = VERT, 1 = ROUGE, 2 = mission vivante
python3 -m fygo mission --active           # missions non terminées + état réel du processus (vivante / arrêtée / inconnue)
python3 -m unittest discover -s tests -t . # 281 tests (bac à sable possible)
```

Le contrôle vérifie : 5 services actifs ; points de santé HTTP (8080 `/health`, 8090 `/api/status`, 8091 `/health`,
8092 `/health`, 8888 `/healthz`) ; missions actives ; code chargé par chaque service ; sauvegarde de moins de 30 h ; Git.

**Règle des missions actives** : si une mission est « vivante » (verrou tenu), attendre sa fin ou l'annuler
(`fygo mission --cancel ID --reason "…"`, appliquée avant l'étape suivante). Une mission « en cours » au processus
« inconnu » a été lancée par un code antérieur au 19/11 (pas de verrou) : regarder son journal
(`fygo mission --history ID`, dernier événement) avant de redémarrer le service qui pourrait l'exécuter. Une mission
interrompue par un redémarrage se reprend ensuite en CLI ; si l'étape interrompue avait agi, la reprise est **suspendue**
jusqu'à `--confirm` après vérification des fichiers listés.

## Palier 1 — sauvegarde et repère de retour (sans effet sur les services)

```bash
python3 -I scripts/fygo-snapshot.py                     # sauvegarde complète (base, var, unités, bundle Git)
git tag prod-2026-11-18 9f06a89                         # repère du code actuellement en service (local, jamais publié)
git tag candidat-2026-11-19 HEAD                        # code candidat
python3 scripts/health-check.py                         # doit être VERT
```

## Palier 2 — tableau de bord et moteur de missions (`fygo-ui`)

Apporte : section « Exploitation » (missions, état du processus, actions à confirmer, modèles chargés, latences,
erreurs) ; missions lancées depuis l'interface avec le moteur persistant (points de reprise, garde, verrou).
Risque : faible ; interrompt une mission lancée depuis l'interface (reprise en CLI).

```bash
python3 -m fygo mission --active                        # aucune mission vivante exécutée par fygo-ui
systemctl --user restart fygo-ui
python3 scripts/health-check.py                         # fygo-ui : code_charge = candidat, 0 commit non chargé
~/upstream/venv-tools/bin/python scripts/verify-ops-dashboard.py http://127.0.0.1:8090   # section Exploitation réelle
```
Critères : VERT ; section Exploitation affichée avec les vraies missions ; aucune erreur 24 h nouvelle.
**Retour** : `git switch --detach prod-2026-11-18 && systemctl --user restart fygo-ui`, puis `git switch main`
(le service garde le code chargé au démarrage ; revenir à `main` dans l'arbre ne le change pas). Aucune donnée à restaurer :
le moteur persistant ajoute des événements, ne modifie aucun schéma.

## Palier 3 — adaptateur du chat en configuration de production (`fygo-chat-adapter`)

Apporte : missions du chat sous le moteur persistant ; message « reprise suspendue, vérification requise » ; résolution
stricte des renvois (un nom ambigu n'est plus lié au hasard). **P1–P4 restent désactivées** (pas de `FYGO_CHAT_EXPERIMENTAL`).
Risque : moyen ; interrompt une mission lancée depuis le chat et les conversations en cours (quelques secondes).

```bash
python3 -m fygo mission --active
systemctl --user restart fygo-chat-adapter
python3 scripts/health-check.py
python3 -m chat.validate_assistant                      # 10 scénarios réels sur :8091 (≈ 1 min 30)
OWUI_TOKEN=… python3 -m chat.validate > var/chat-validation.json   # via Open WebUI : quatre bases, renvois, cloisonnement (jeton : docs/CHAT.md § 4)
```
Critères : 10/10 scénarios ; renvois valides ; aucune erreur `chat_error` nouvelle.
**Retour** : comme le palier 2 avec `fygo-chat-adapter`.

## Palier 4 — renvois non ambigus (option `[knowledge] cite_labels`)

Apporte : renvois « [fygo-docs · analyse-csv/SKILL.md #2/2] » au lieu de « SKILL.md » quand plusieurs documents d'une base
portent le même nom (10 `SKILL.md` dans fygo-docs, 4 noms doublés dans python-docs) ; les noms uniques ne changent pas.
Mesure : docs/CORRECTIONS-P1-P4.md, section 9.

```bash
# fygo.toml, section [knowledge] :  cite_labels = true
systemctl --user restart fygo-chat-adapter fygo-ui
python3 scripts/health-check.py && python3 -m chat.validate_assistant
```
**Retour** : `cite_labels = false` puis redémarrage ; les anciens renvois des conversations restent lisibles (la
résolution accepte les deux formes).

## Palier 5 — Assistant P1–P4 en expérimentation surveillée, **à côté** de la production

Proposition : ne pas remplacer FYGO Assistant, mais exposer une seconde instance d'essai (boucle locale) pendant une semaine,
pour comparer sur des questions réelles. Un modèle distinct dans Open WebUI exigerait une configuration d'Open WebUI
(nouvelle connexion) : à décider séparément.

```bash
FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_ADAPTER_PORT=8094 python3 -m chat.adapter   # ou unité utilisateur dédiée
FYGO_CHAT_URL=http://127.0.0.1:8094/v1/chat/completions python3 -m chat.validate_assistant
```
Critères de passage en production (à fixer avec le propriétaire) : aucune hallucination de plus que la production sur les
questions réelles relues ; latence médiane < +6 s ; 10/10 scénarios agentiques.
**Retour** : arrêter l'instance d'essai ; la production n'a pas changé.

## Ce que la procédure ne fait pas

Aucune nouvelle version de llama.cpp, Open WebUI ou ROCm (décision du 19/11) ; aucun changement de `fygo-llm` ; aucune
modification d'Open WebUI ; aucun accès réseau entrant.
