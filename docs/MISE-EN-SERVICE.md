# Mise en service progressive du code des 18 et 19/11 — procédure proposée

**Statut (19/11, 10 h 40) : paliers 1 à 3 exécutés sur accord du propriétaire, tous verts — journal d'exécution en fin de
document.** Paliers 4 (préparé, contrôle conforme) et 5 : non exécutés, nouvelle autorisation requise. P1–P4 : désactivées.

## 0. Point de départ (mesuré le 19/11 à 8 h 06, `scripts/health-check.py`)

| Service | Démarré | Code chargé (probable) | Commits `fygo/` + `chat/` non chargés |
|---|---|---|---|
| fygo-ui (:8090, tableau de bord + missions lancées depuis l'interface) | 18/11 11 h 49 | 9f06a89 (v0.7.0-23) | 10 |
| fygo-chat-adapter (:8091, FYGO Assistant / RAG, missions lancées depuis le chat) | 18/11 11 h 49 | 9f06a89 | 10 |
| fygo-llm (:8080), fygo-chat (:8092, Open WebUI), fygo-search (:8888) | inchangés | — | non concernés |

Conséquences à connaître **avant** toute décision :
- Les missions lancées depuis l'**interface web** tournent dans le processus `fygo-ui` : moteur du 18/11 matin jusqu'au
  palier 2. Celles du **chat** tournent dans une unité systemd séparée (`fygo mission …`, code du disque) : elles avaient
  déjà le moteur persistant (rectifié le 19/11, voir docs/AUDIT-CHAT-CLI.md).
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

**Préparation (19/11, 11 h — rien n'est activé)** : `python3 scripts/palier4-check.py` (lecture seule, base ouverte en
`mode=ro` ; rapport `var/reports/jour19-palier4-controle.json`, code 0) :
- option inactive : absente de `fygo.toml`, aucune variable `FYGO_*` dans le service (PID 563987) ;
- 5 noms homonymes : `SKILL.md` × 10 (fygo-docs), `argparse.txt`, `index.txt`, `logging.txt`, `venv.txt` × 2 (python-docs) ;
- 330 extraits concernés : renvoi libellé → **330 / 330** vers l'extrait exact ; renvoi actuel (nom seul) → 310 exacts,
  20 sans lien, **0 vers un autre document** (résolution stricte en service depuis le palier 3) ;
- retour arrière : la résolution ne dépend pas de l'option (les deux formes restent lisibles).

Effet attendu, d'après la mesure déjà faite (jeu n° 3, docs/CORRECTIONS-P1-P4.md § 9 ; aucune mesure nouvelle) : sur la
production **sans** P1–P4, les libellés ne changent pas le nombre de bonnes réponses (10 / 35 dans les deux cas) et une
hallucination est apparue (x-exp-05) ; strate homonyme : renvois valides 0 → 1 / 9, parce que la production cite peu
(2 réponses sur 9 citent). Avec P1–P4 : 6 / 9 renvois valides, 9 / 9 bonnes. **Recommandation** : le palier 4 seul est
sans risque technique mais d'un gain faible ; il prend son intérêt avec le palier 5 (activer les deux ensemble dans
l'instance d'essai, puis en production si l'essai le confirme).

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

## Journal d'exécution (19/11/2026, sur accord du propriétaire pour les paliers 1 à 3)

| Heure | Palier | Action | Contrôle |
|---|---|---|---|
| 10 h 32 | avant | missions actives : aucune ; aucune unité `fygo-mission-*` ; aucun processus d'évaluation ; minuteries : prochaine à 3 h 30 | santé VERT |
| 10 h 32 | 1 | `fygo-snapshot.py` → `~/backups/fygo-full-20261119-103254` (84,8 Mio) | 5 empreintes SHA-256 conformes, colis Git vérifié, `integrity_check` = ok |
| 10 h 33 | 1 | étiquettes locales `prod-2026-11-18` (9f06a89) et `candidat-2026-11-19` (917fea7) ; aucun dépôt distant | santé VERT |
| 10 h 33 | 2 | `systemctl --user restart fygo-ui` (PID 2312 → 562215) | VERT ; code chargé 917fea7 ; `verify-ops-dashboard.py` 7/7, 0 erreur JavaScript ; aucun avertissement journal |
| 10 h 34 | 3 | référence avant redémarrage : `chat.validate_assistant` 9/10 (routage : le modèle n'appelle pas `fygo_plan`) | — |
| 10 h 35 | 3 | `systemctl --user restart fygo-chat-adapter` (PID 2309 → 563987) ; aucune variable `FYGO_CHAT_*`, `cite_labels` absent | VERT ; code chargé 917fea7 |
| 10 h 36 | 3 | `chat.validate_assistant` : **10/10** | — |
| 10 h 38 – 10 h 41 | 3 | `scripts/validate-chat-resume.py` : reprise sécurisée **depuis le chat**, missions réelles 28 et 29 : **3/3** | santé VERT ; aucune mission active |

Non fait : `chat.validate` (via Open WebUI) — il faut un jeton de session ou le compte de test, que seul le propriétaire
peut créer (`scripts/openwebui-test-account.py create`) ; Open WebUI (:8092) répond, il n'a pas été redémarré.
Retour arrière : non nécessaire (aucune anomalie).

### Après le palier 3 (19/11, 11 h, accord du propriétaire ; aucun redémarrage)
- Correctif de journalisation des propositions du chat (docs/AUDIT-CHAT-CLI.md, dernière section) : dans le code et
  testé, **non chargé** par `fygo-chat-adapter` (PID 563987) — chargement = redémarrage, à autoriser (procédure du palier 3).
- Protocole de test par Open WebUI avec compte temporaire : docs/PROTOCOLE-TEST-OPENWEBUI.md (compte non créé).
- Palier 4 préparé (contrôle ci-dessus), non activé. P1–P4 : expérimentation seulement.

### Redémarrage de fygo-chat-adapter pour la journalisation (19/11, 12 h 17, accord du propriétaire)

| Heure | Action | Contrôle |
|---|---|---|
| 12 h 16 | avant : aucune mission active, aucune unité `fygo-mission-*`, aucune évaluation ; prochaine minuterie 3 h 30 ; Git propre, sans dépôt distant ; sauvegarde `fygo-full-20261119-103254` 5/5 empreintes ; base `quick_check` ok ; étiquette locale `chat-avant-journal-2026-11-19` (0b13fd9, même code `chat/` et `fygo/` que celui en service) | — |
| 12 h 17 | `systemctl --user restart fygo-chat-adapter` (PID 563987 → 596564) ; aucune variable `FYGO_*` (P1–P4 et libellés désactivés) | santé VERT ; code chargé 038ee1c ; aucun avertissement |
| 12 h 18 | `chat.validate_assistant` : **10/10** ; 2 propositions → 2 lignes `tool` `outcome = proposed`, même `P-…` que `chat_proposal`, sans objectif ni clé | — |
| 12 h 19 – 12 h 23 | `scripts/validate-chat-resume.py` (missions 30 et 31) : **3/3** — 30 suspendue sans rien rejouer, refus avec renvoi vers `--confirm`, annulée ; 31 reprise jusqu'à « terminée » ; seconde reprise non lancée. Chaque reprise proposée : une ligne `tool` (`mission` = 30 / 31, `mission_id` NULL) ; 0 ligne de proposition dans le journal des missions ; `chat_mission` porte l'identifiant de chaque proposition | santé VERT ; aucune mission active |

Retour : `git switch --detach chat-avant-journal-2026-11-19 && systemctl --user restart fygo-chat-adapter`, puis `git switch main`. Non nécessaire.

## 19/11, 16 h 18 à 16 h 30 — fusion de la V0.8 et redémarrage (accord du propriétaire)

1. Préalables :
   - santé VERT, aucune mission active ;
   - sauvegarde complète `~/backups/fygo-full-20261119-161813`, vérifiée 14/14 ;
   - étiquette de retour : `prod-avant-v08-2026-11-19` (cdfdbda).
2. `git merge --no-ff v08` → b61e11a, sans conflit. 321 tests verts.
3. 16 h 21 : `systemctl --user restart fygo-chat-adapter fygo-ui`. Les deux services chargent b61e11a ; santé VERT.
4. Contrôles réels :
   - `chat.validate_assistant` : **10/10** ;
   - trois questions en lecture : `missions_list`, `mission_history` (mission 31) et `docspace_inventory` exécutés, réponses
     exactes ;
   - tableau de bord : « État général » VERT, aucun point.
   - Non exercés en production, faute de mission à annuler : l'annulation au « oui » (vérifiée sur l'instance d'essai) et
     `fygo kb import` (aucun dépôt).
5. Retour arrière : `git checkout prod-avant-v08-2026-11-19 -- chat fygo` (ou `git revert -m 1 b61e11a`), puis
   `systemctl --user restart fygo-chat-adapter fygo-ui`.
