# V0.28 — préparation de l'activation (27/11/2026)

Demandé par le propriétaire après la clôture de V0.28. **Rien n'est fusionné ni redémarré ; M1-C n'est pas lancée.**
Aucune suite complète n'a été relancée (aucune modification de code depuis le passage final).

## 1. Chaîne ntfy (vérifiée le 27/11)

| Maillon | Constat |
|---|---|
| Outil | `~/.local/bin/claude-ntfy` identique à `outils/dev/claude-ntfy` (version 2) ; lit le canal dans le fichier de configuration |
| Configuration externalisée | `~/.local/share/claude-ntfy/config`, droits 600, une seule variable `NTFY_TOPIC` ; canal **identique** à celui d'avant L0 (même empreinte SHA-256 que `~/backups/outils-avant-l0/claude-ntfy`) |
| Journal d'envoi | `~/.local/state/claude-ntfy/envois.log` : `17:34:00 fin ENVOI HTTP 200` ; état de mission `fin_envoyee=1` |
| Serveur | lecture du canal sur ntfy.sh : le message de fin de 17:34:00 **est présent** (priorité 3) |
| Test identifiable | **un** envoi « TEST ntfy FYGO 27/11 17:36 », priorité haute, HTTP 200, présent sur le serveur à 17:36:59 |

**Conclusion.** La chaîne fonctionne jusqu'au serveur. La perte se situe entre ntfy.sh et le téléphone : abonnement,
économie de batterie, ou regroupement des notifications. Ce côté n'est pas observable depuis la machine. Le test
identifiable permet de le trancher : s'il est arrivé, la cause est l'indiscernabilité.

**Cause probable.** Le canal a reçu **14 messages de fin au texte strictement identique** le 27/11 (« Claude Code a
terminé la mission. », priorité par défaut). Une fin de plus est indiscernable des précédentes, et Android peut les
regrouper.

**Proposition, non appliquée.** Ajouter au message de fin l'identifiant aléatoire de mission, qui ne contient rien de
sensible, et l'heure, par exemple « Mission 4c94… terminée à 17:34 ». Cela modifie une règle de l'outil (« jamais
d'identifiant ») : décision du propriétaire.

## 2. Dépassement du délai en mode approfondi

**Mécanisme.** Avec `FYGO_CHAT_DEADLINE=1`, rc5 accorde un budget **en secondes** au parcours d'outils
(`chat/experimental.py:474` : 18 s si la question a un volet, 26 s si elle en a plusieurs) et **20 s** à la revérification
(`RECHECK_BUDGET_S`). Passé ce budget, aucune nouvelle recherche n'est lancée et la réponse est conclue directement.
Ces valeurs ont été calibrées pour gpt-oss-20b (tour d'outil de 2 à 7 s).

**Constat sur l'essai (U2).** Avec qwen3.6-35b-a3b, le **premier tour d'outil prend à lui seul 20,0 s** (évènement
`llm` 34788). Le budget de 18 s est donc épuisé dès la première étape : `chat_deadline` (34790), puis conclusion directe
(22,3 s) et un dernier appel de 6,0 s ; 49,1 s en tout.

**Conséquence.** Le mode approfondi fait **au plus une recherche** et saute la revérification. Il cherche donc *moins*
que le mode rapide. La réponse est complète et citée, mais l'esprit d'un mode approfondi n'est pas tenu.

**Options :**
- **A, recommandée.** Budget proportionnel au modèle : multiplier les trois délais (par exemple par 2,5, soit 45, 65 et
  50 s) quand le modèle servi est celui de `FYGO_CHAT_APPROFONDI`. Le mode rapide reste strictement inchangé.
- **B.** Désactiver le délai pour le modèle approfondi. C'est plus simple, mais la latence n'est plus bornée : des tours
  de 45 à 61 s ont déjà été observés.

Mesure nécessaire avant décision, sur l'essai seulement : U2 et les 24 scénarios en mode approfondi, avant et après.
Il faut vérifier que la latence maximale reste acceptable et compter les recherches. C'est une modification de code :
elle justifierait des tests ciblés, pas une nouvelle suite complète.

## 3. Validation visuelle réelle dans Open WebUI (préparée, non lancée)

**Contrôle hors ligne fait.** Le script génère les 5 suggestions et le bandeau en JSON valide. Avec `FYGO_UI_PORT=8096`,
les liens du bandeau pointent vers le portail d'essai : `/`, `/import`, `/missions`, `/surveillance`, `/aide`.

Procédure sur instances d'essai seulement (aucun port ni conteneur de production) :

```bash
cd ~/experiments/fygo-v028
python3 scripts/essai.py demarrer v028                       # portail d'essai :8096
# adaptateur d'essai :8097, mêmes réglages que la production + sélecteur simplifié (commande du rapport, § E7)
FYGO_OPENWEBUI_NAME=fygo-openwebui-essai FYGO_OPENWEBUI_PORT=8098 FYGO_CHAT_ADAPTER_PORT=8097 \
FYGO_OPENWEBUI_DATA=$HOME/experiments/essais/owui-v028/data FYGO_UI_PORT=8096 FYGO_CHAT_NAV=1 \
  scripts/openwebui.sh start                                  # conteneur distinct (--replace ne touche que ce nom)
FYGO_OPENWEBUI_PORT=8098 scripts/openwebui.sh admin           # compte d'essai ; identifiants dans var/openwebui/ du clone
```

- **Prérequis.** Le script lit `var/chat-adapter-key` dans le clone : y copier la clé de l'adaptateur d'essai
  (`~/experiments/essais/v028/var/chat-adapter-key`), jamais celle de la production. Prévoir 3 Gio de mémoire.
- **À voir dans Firefox, sur http://127.0.0.1:8098, à 1280 et 390 px :**
  - bandeau : 5 liens et la mention `/signaler`, chaque lien ouvrant le bon écran du portail ;
  - sélecteur : 3 entrées, avec leur description ;
  - les 5 suggestions d'accueil ;
  - mentions et logo Open WebUI intacts (D5) ;
  - U10, puis le retour au chat en un clic depuis l'accueil du portail.
- **Captures.** Par `capture.py` (WebDriver) pour les pages sans connexion. L'écran du chat exige une connexion :
  captures prises par le propriétaire, ou WebDriver avec le compte d'essai.
- **Nettoyage.** `scripts/openwebui.sh stop` avec les mêmes variables, puis suppression de
  `~/experiments/essais/owui-v028`, `python3 scripts/essai.py nettoyer v028`, arrêt de l'adaptateur :8097.

## 4. Critères : avant fusion ou après activation contrôlée

| Validables **avant fusion**, sur les instances d'essai | Exigent une **activation contrôlée** en production |
|---|---|
| A2, A5, A6 (déjà faits) | `release-check` 11/11 et `health-check` VERT sur la production fusionnée |
| A3 sur les messages réécrits (fait) | U1, U2, U11 joués dans l'Open WebUI de production |
| A4 et la correction du délai approfondi (§ 2) | Suggestions visibles en production (s'appliquent au premier redémarrage de `fygo-chat`) |
| A1 chat → portail, sélecteur, suggestions (§ 3) | A1 sur les ports de production (8092 → 8090) |
| A7 : les 8 scénarios restants (base `essai-j3` sur l'essai) | C4 : ouverture d'un fichier dans un vrai tableur |
| M2-R2 (fait) ; U3, U4, U7, U8, U13 sur l'essai | U14 (le lendemain), U16 (humain) |

## 5. Déploiement et retour arrière, en préservant les modifications locales et les données

**État constaté.**
- `main` = 996bed8, en avance d'un commit sur la base de `v028` (mise à jour d'ETAT.md).
- Fusion à blanc (`git merge-tree`) : **0 conflit**, 33 fichiers, dont 1,1 Mio de captures.
- Données locales non versionnées : `var/` (base, clés, données d'Open WebUI) et les drop-ins de
  `~/.config/systemd/user`. Aucune n'est touchée par la fusion.
- Aucune migration de schéma : les signalements sont des évènements ordinaires.

**Déploiement, après accord seulement :**
1. `git -C ~/workspace/fygo-os status --porcelain` doit être **vide**. Sinon, s'arrêter : jamais de `stash` ni de
   `reset` sur des modifications inconnues.
2. Sauvegarde : `python3 -m fygo backup`, intégrité vérifiée, puis `git bundle create ~/backups/fygo-os-avant-v028.bundle --all`.
3. Copier les drop-ins : `cp -a ~/.config/systemd/user/fygo-chat*.service.d ~/backups/units-avant-v028/`.
4. `git tag prod-avant-v028`, puis `git fetch ~/experiments/fygo-v028 v028` et `git merge --no-ff FETCH_HEAD`.
   Une fusion, jamais un `reset` : les commits locaux de `main` sont conservés.
5. Redémarrer `fygo-ui`, puis `fygo-chat-adapter`. La liste des modèles ne change pas tant que `40-modeles.conf` est absent.
6. Contrôles : `health-check`, `fygo doctor`, `release-check` (un passage), U1, U2, U11.
7. Séparément, chacun sur accord :
   - `fygo-chat-adapter.service.d/40-modeles.conf`, puis redémarrage de l'adaptateur ;
   - `fygo-chat.service.d/30-nav.conf`, puis redémarrage de `fygo-chat`, ce qui applique aussi les suggestions.
   Ces noms ne recouvrent aucun drop-in existant (`10-`, `20-`, `25-`, `30-web` de l'adaptateur).

**Retour arrière, sans perte :**
- **Fonctions :** supprimer `40-modeles.conf` ou `30-nav.conf`, `systemctl --user daemon-reload`, redémarrer le seul service concerné.
- **Code :** `git revert -m 1 <commit de fusion>`, puis redémarrer `fygo-ui`, `fygo-chat-adapter` et `fygo-chat`. Le
  `revert` conserve l'historique et les commits locaux postérieurs. `reset --hard prod-avant-v028` reste le dernier
  recours, uniquement si aucun commit n'a suivi.
- **Données :** rien à restaurer. Les évènements `signalement` restent lisibles et sont ignorés par l'ancienne version.
  Restauration complète si nécessaire : `docs/V024-SECURITE-RESILIENCE.md` § 3, avec la sauvegarde de l'étape 2.
