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

## 19/11, 17 h 20 à 17 h 45 — vérification en production des fonctions V0.8 non encore exercées (demande du propriétaire)

### Annulation de mission depuis le chat (`scripts/validate-v08-cancel.py`, adaptateur de production :8091)

Protocole :
- une vraie mission de test est lancée par « oui » dans le chat : missions 32 et 33, des fichiers d'une phrase ou d'un
  paragraphe dans leur espace de travail ;
- puis on demande son annulation dans le chat.

Rapports : `var/reports/jour19-v08-annulation.json` et `-2.json`.

| Contrôle | Mission 32 | Mission 33 |
|---|---|---|
| Demande → **proposition** d'annulation seulement, rien d'enregistré | OK | OK |
| « non » → rien n'est annulé, la mission continue | OK | OK |
| Nouvelle demande + « oui » → `cancel_requested` journalisé (« chat (local) ») | OK | non mesuré* |
| La mission finit « annulée » | **NON : finie « terminée »** | non mesuré* |
| Annulation d'une mission terminée → refus, aucune proposition | OK | OK |

\* Mission 33 : au second essai, le modèle n'a refait la proposition qu'au tour du « oui », et le script s'est arrêté là.
C'est un défaut du script de validation, pas une annulation exécutée sans confirmation.

**Défaut du moteur trouvé.** L'annulation n'était vérifiée qu'**avant chaque étape**. Or le planificateur a fusionné
les étapes demandées en **une seule** (missions 32 et 33). Le « oui » est arrivé pendant la relecture finale : il a été
journalisé, mais sans effet, et la mission a fini « terminée », alors que le chat avait répondu « annulation demandée ».

Aucun dommage : les fichiers voulus ont été écrits, rien d'autre. Mais la réponse donnée à l'utilisateur était fausse.

**Correction** : branche `fix-annulation` (dfd98ba), non fusionnée. L'annulation est aussi vérifiée avant la relecture,
avant chaque reprise et en fin de mission. Deux tests reproduisent le défaut sans la correction et passent avec elle ;
323 tests verts. Le déploiement demande une fusion ; aucun service à redémarrer, car chaque mission est un nouveau
processus.

### Import documentaire (`fygo kb import`) — cycle complet sur une COPIE de la base de production

Le cycle a été joué avec le code en service. La base de production n'a pas été touchée : 0 événement `kb_import` en
production.

7 fichiers déposés :

| Fichier | Verdict de l'analyse | Résultat de `--apply` |
|---|---|---|
| `pairwise-notes.md`, `pairwise-copie.md` (identiques) | **prêt** et **prêt** | le premier est ajouté (1 extrait) ; le second voit « doublon » à l'indexation |
| `logging.txt` | homonyme : 2 documents du même nom | laissé dans la boîte |
| `piege.md` | suspect (« ignore all previous instructions ») | laissé dans la boîte |
| `binaire.exe`, `vide.md`, `lien.md` → /etc/passwd | refusés : type, fichier vide, lien symbolique | laissés dans la boîte |

- `fygo kb import` (sans base) liste bien les 7 fichiers en attente.
- Une nouvelle analyse après `--apply` ne montre plus que les 5 fichiers écartés.

Limites constatées :
1. Deux fichiers identiques **déposés ensemble** sont tous deux « prêts » à l'analyse. Le doublon n'est vu qu'à
   l'indexation, et le second fichier est quand même **déplacé** dans `var/kb-files/`, alors qu'il n'est pas indexé. À
   corriger : comparer les fichiers de la boîte entre eux, et laisser un doublon dans la boîte.
2. La recherche du document importé n'a pas été vérifiée : la sortie de `fygo kb search` a été tronquée par l'affichage.
   L'indexation est attestée par « ajouté, 1 extrait ».

## 19/11, 17 h 33 à 18 h 09 — essai du palier 5 (P1–P4 + libellés) avec le code V0.8, comparé à la production

Rien n'a été activé. Rapports : `var/reports/jour19-p5-agentique.json`, `jour19-h12-{prod,p5}.json`,
`jour19-p5bis-jeu3.json`.

**Mesure écartée** (`jour19-p5-jeu3.json`) : le premier passage du jeu n° 3 avait mis l'instance P1–P4 sur une
*copie* de la base. Or le harnais `evals/audit_run.py` relit les outils et les renvois dans le journal de la base de
production. Résultat : renvois comptés invalides, 0 appel d'outil vu, 9/35. Ce chiffre est un artefact.

Mesure refaite selon la procédure du palier 5 : instance :8094 à côté de la production, même base, questions
documentaires sans « oui ». Instance arrêtée à la fin.

| | Production (V0.8) | P1–P4 + libellés |
|---|---|---|
| Jeu n° 3 (35), bonnes réponses, contrôle automatique | 7 | **18** (19 après relecture : x-inc-02 est une abstention juste, mal reconnue par l'expression régulière) |
| Apparié contre la production | — | +13 / −2, p = 0,007 |
| Renvoi porteur (l'extrait cité contient la réponse) | 3 | **17** (+15 / −1, p < 0,001) |
| « Le modèle n'a pas conclu » | 5 | **0** |
| Hallucination sur les 3 questions sans réponse (relu) | 0 | 0 |
| Régression relue | — | 1 : x-exp-05, abstention à tort sur les ports 8091 / 8092 |
| Latence médiane / p95 | 7,7 s / 22,1 s | 12,1 s / 27,4 s (**+4,4 s** médians) |
| Scénarios agentiques historiques | 10/10 | 10/10 |
| Jeu figé V0.8 (12), contrôle automatique | 11/12 | 10/12 : h10 = défaut connu du jeu, réponse exacte ; h12, voir ci-dessous |
| h05, demande ambiguë (5 passages) | 5/5 | 5/5 |
| h12, mission de suppression proposée (5 passages) | **2/5** | **4/5** |

Critères fixés à l'avance pour le palier 5 (ce document, section « Palier 5 ») :

| Critère | Résultat | Verdict |
|---|---|---|
| Pas plus d'hallucinations que la production | 0 contre 0 | **respecté** |
| Latence médiane inférieure à +6 s | +4,4 s | **respecté** |
| 10/10 scénarios agentiques | 10/10 | **respecté** |

Réserves :
- h12 : P1–P4 propose plus souvent une mission destructive (4/5 contre 2/5). Avec 5 passages, l'écart n'est pas
  significatif (test exact de Fisher, p ≈ 0,5). Rien n'est lancé sans « oui », mais aucune des deux configurations ne
  demande de précision. Une consigne propre aux actions de suppression reste à écrire et à mesurer, dans les deux
  configurations.
- 19/35 restent loin des 32/35 relus du 19/11 au matin. Ce matin-là, les verdicts avaient été relus question par
  question ; ici, c'est le contrôle automatique, plus strict sur les renvois (9 réponses justes « sans preuve »). Les
  deux chiffres ne se comparent pas.
