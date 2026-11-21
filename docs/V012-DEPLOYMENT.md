# FYGO OS V0.12 — plan de déploiement progressif et retour arrière (proposé, NON exécuté)

**Rien n'est fusionné dans main ni déployé.**

- Branche : `v012` (clone `~/experiments/fygo-v012`). Elle contient la V0.11 (`v011-rc1`) et les travaux V0.12.
- Version candidate : étiquette `v012-rc1`.
- La production reste main 62adef3 : V0.10 palier 1, plus les notes de documentation.

Chaque palier demande l'**accord explicite du propriétaire**. On ne passe au suivant que si les critères du précédent sont
tenus pendant la durée indiquée.

## Palier 0 — point de restauration (sans effet sur le service)

Déjà fait au début de la mission, à refaire juste avant le palier 1 :

```
cd ~/workspace/fygo-os
python3 -I scripts/fygo-snapshot.py                    # → ~/backups/fygo-full-AAAAMMJJ-HHMMSS
python3 -I scripts/fygo-snapshot.py --verify DOSSIER   # 14/14 attendu
git tag prod-avant-v012
```

Point du 20/11 à 21 h 28 : `~/backups/fygo-full-20261120-212818`, vérifié 14/14 ; étiquette `avant-v012-2026-11-20`.

## Palier 1 — fusion de v012, nouvelles options désactivées (redémarre fygo-ui et fygo-chat-adapter)

```
cd ~/workspace/fygo-os
git fetch ~/experiments/fygo-v012 v012
git merge --no-ff FETCH_HEAD
python3 -m unittest discover -s tests -t .      # 855 tests attendus (5 ignorés), OK
python3 -m fygo release-check
systemctl --user restart fygo-ui fygo-chat-adapter
```

fygo-llm n'est **pas** redémarré.

Ce qui change **sans activer de fonction nouvelle** :

| Changement | Effet | Pourquoi au palier 1 |
|---|---|---|
| Correctifs de sécurité V0.11 (5 failles serveur, dont l'injection `--resume` depuis le chat) et V0.12 (docs/V012-SECURITY.md) | protections côté serveur | indispensables **avant** toute activation de l'identité web |
| Messages système fusionnés (`fygo/brain.py fold_system`) | le bloc « Documentation FYGO pertinente », ajouté d'office depuis le 17/11, est enfin vu par gpt-oss | défaut de production corrigé ; remesuré (V012-BENCHMARKS § 1 bis) |
| Le portail ne lit plus `/slots` | les modèles inactifs s'endorment de nouveau après 900 s ; mémoire immobilisée ÷ 6,3 (simulation) | cause des refus d'image du 20/11 |
| Gestionnaire de ressources (`fygo resources`, `GET /api/ressources`) | lecture seule, propositions jamais exécutées | |
| Portail V0.12 | 15 sections, états réels, chiffres lus sur le système | |
| Missions V0.11 / V0.12 | écriture atomique, reprises, plan avant action sensible, vue des missions | docs/V012-MISSIONS.md |
| Données V0.11 / V0.12 | formats français, N / N−1, livrables XLSX / PDF | le chat n'y a accès que si `[chat] outils_donnees = true` (désactivé) |
| Import documentaire guidé | docs/V012-DOCUMENTS.md | aucune indexation sans confirmation |

Restent **désactivés** :

- `FYGO_CHAT_*` : palier 4 de l'Assistant inchangé ;
- `FYGO_CHAT_MEMORY` ;
- `[chat] outils_donnees` ;
- `[creative.edit] chat` ;
- `[chat] identity = "off"`.

Critères de passage :

- santé VERTE ;
- suite verte ;
- `release-check` conforme ;
- 24 h sans `ui_error` ni trace d'erreur dans les journaux de fygo-ui et de l'adaptateur ;
- `fygo resources etat` : aucun modèle éveillé au-delà de sa veille ;
- portail : aucune carte « opérationnel » non vérifiée.

## Palier 2 — Assistant au palier 5 (variables d'environnement de l'adaptateur, redémarrage de fygo-chat-adapter)

```
systemctl --user edit fygo-chat-adapter
#   [Service]
#   Environment=FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1
systemctl --user restart fygo-chat-adapter
```

On ajoute **uniquement** ces trois variables. Le second regard, la garde anti-boucle, l'élargissement, la réparation des
renvois et la précision sont **rejetés** : aucun gain sur 63 à 95 questions (V012-BENCHMARKS § 2).

Mesures qui fondent la recommandation : +16,3 questions sur 32 (jeu 6, neuf), +14,0 avec qwen3.6, +47,7 sur 95 questions
cumulées. p < 0,001 partout, 0 réponse vide, 0 absence inventée.

Critères :

- sur 50 vraies questions de la semaine, aucune réponse vide ;
- aucun renvoi invalide non signalé ;
- latence médiane inférieure à 30 s.

## Palier 3 — outils de données dans le chat (`[chat] outils_donnees = true`, redémarrage de l'adaptateur)

D'abord un essai réel sur un fichier du propriétaire : la colonne ambiguë doit être redemandée, et les totaux recoupés avec
un tableur. Essais du 21/11 : V012-BENCHMARKS § 7.

## Palier 4 — mémoire de conversation (`FYGO_CHAT_MEMORY=1`)

Seulement après des conversations réelles mesurées. Rien n'est persistant ; « oublie » efface.

## Palier 5 — exécution réelle des propositions de déchargement de modèles

**Non implémentée.** Une décision du propriétaire est nécessaire avant même le développement.

## Retour arrière

| Palier | Retour |
|---|---|
| 2 à 4 | retirer la variable ou remettre l'option à `false`, puis `systemctl --user restart fygo-chat-adapter` (quelques secondes) |
| 1 | `git checkout prod-avant-v012` ; après accord : `git reset --hard prod-avant-v012` sur main ; puis `systemctl --user restart fygo-ui fygo-chat-adapter` |
| Base | aucune migration de schéma irréversible en V0.11 ni en V0.12 (tables inchangées ; nouveaux événements du journal ignorés par le code antérieur) ; la sauvegarde du palier 0 couvre la base, restauration selon docs/ROLLBACK.md |

Temps de retour mesuré lors de la fusion V0.10 (20/11) : moins d'une minute pour le code. La restauration de la base n'a
pas été nécessaire.
