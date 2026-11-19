# Audit : fonctions utilisables depuis FYGO Chat ou seulement en CLI (19/11)

Méthode reproductible : `python3 evals/chat_cli_audit.py` (rapport `var/reports/jour19-chat-cli-audit.json`). Preuves :
option présente dans l'analyseur de `python3 -m fygo` ; outil réellement proposé au modèle par FYGO Assistant pour le
compte propriétaire (`Assistant.tools()`, code actuel) ; service démarré après le commit qui introduit la fonction.
Les services de production `fygo-ui` et `fygo-chat-adapter` tournaient depuis le 18/11 à 11 h 49 (code ≈ 9f06a89) ; ils ont
été **redémarrés le 19/11 (10 h 33 et 10 h 35, paliers 2 et 3 validés par le propriétaire)** et chargent désormais 917fea7.

> **Rectification (19/11, palier 3)** : l'audit initial surestimait le risque côté chat. L'adaptateur, même ancien, ne
> reprend pas une mission dans son propre processus : après « oui », il lance `python3 -m fygo mission --resume N` dans
> une unité systemd séparée, qui charge le code présent sur le disque — la garde de reprise s'appliquait donc déjà. Seul
> manquait le message explicite « suspendue, vérification requise » (l'ancien code répondait « rien à reprendre »).
> Le risque réel concernait les missions lancées **depuis l'interface web** (exécutées dans le processus `fygo-ui`) :
> levé par le palier 2.

| Fonction | Chat (outil) | CLI | Actif en production aujourd'hui |
|---|---|---|---|
| Lancer une mission | `mission_propose` (lancée après « oui ») | `fygo mission "…"` | oui (unité systemd séparée, code du disque) |
| Suivre une mission | `mission_status` | `fygo mission --history ID` | chat : statut et progression ; pas l'historique détaillé |
| Reprendre une mission arrêtée | `mission_resume` (après « oui ») | `fygo mission --resume ID` | oui, **vérifié en réel le 19/11** (var/reports/jour19-palier3-reprise-chat.json) |
| Reprise confirmée (actions déjà faites) | non | `--resume ID --confirm` | CLI seulement, volontairement (vérification humaine hors chat) |
| Message « reprise suspendue, vérification requise » | `mission_resume` | — | oui depuis le palier 3 (vérifié : refus avec renvoi vers `--confirm`) |
| Annuler une mission | non | `--cancel ID --reason …` | CLI seulement |
| Missions actives et état du processus | non | `--active` | CLI seulement (nouveau) |
| Jeu de données d'entrée d'une mission | non | `--data DOSSIER` | CLI seulement (nouveau) |
| Garde de reprise : intentions, verrou | hérité par `mission_resume` | `--resume` | oui |
| Routage explicable (profils, chargement, file) | non (le chat a `fygo_plan`, l'ancien routage expliqué) | `fygo route` | CLI seulement |
| Espace documentaire (inventaire, analyse isolée) | non | `fygo docspace` | CLI seulement |
| Tableau de bord, section Exploitation | lien de suivi seulement | — | oui depuis le palier 2 |
| Corrections P1–P4 | non (instance d'essai seulement) | — | non, désactivées |
| Renvois non ambigus (libellés) | via `kb_search`, si l'option est active | `fygo kb search` | non, option désactivée |
| Recherche documentaire, skills, pipelines | `kb_search`, `skill_run`, `skill_test`, `pipeline_run` | `fygo kb`, `fygo skills`, `fygo pipeline` | oui |

## Constats

1. ~~Risque : reprise depuis le chat sans garde~~ — rectifié (voir l'encadré) et vérifié en réel après le palier 3 :
   arrêt brutal après une écriture → reprise demandée dans le chat → « oui » → **suspendue, rien rejoué** → seconde demande
   refusée avec renvoi vers `--confirm` ; arrêt avant toute action → reprise depuis le chat jusqu'à « terminée » ;
   seconde reprise d'une mission vivante non lancée.
2. Les nouveautés de la nuit (routage explicable, espace documentaire, `--history`, `--cancel`, `--active`, `--data`) sont
   **CLI seulement**. Aucune n'est exposée au chat : c'est voulu pour `--confirm` (décision humaine hors du modèle),
   discutable pour `--history` et `--cancel` (lecture et arrêt ne présentent pas de risque d'action).
3. Le chat a `fygo_plan` (routage expliqué ancien) mais pas `fygo route` : deux explications de routage coexistent.
   À trancher avant toute exposition au chat.
4. Le tableau de bord n'est pas accessible depuis le chat ; `mission_status` donne seulement le lien de suivi.

## Propositions (soumises au propriétaire, rien n'est fait)

- Outils de chat en lecture seule : `mission_history` (chronologie, actions à confirmer, état du processus) et
  `mission_cancel` proposé puis confirmé par « oui » (même schéma que `mission_resume`). `--confirm` reste hors chat.
- `docspace_inventory` en lecture seule (racines autorisées seulement) ; l'analyse isolée reste en CLI ou en mission.
- Remplacer `fygo_plan` par `fygo route` dans le chat, ou documenter la différence.

## Lacune de traçabilité relevée au palier 3 — corrigée le 19/11, **en production depuis 12 h 17** (vérifiée en réel)

Quand `mission_propose`, `mission_resume` ou `image_propose` aboutissent à une proposition, l'outil rend la main avant
d'écrire l'événement `tool` (les refus et erreurs, eux, sont journalisés). La proposition reste tracée par `chat_proposal`,
`chat_assistant` (liste des actions) et `chat_mission` (lancement après « oui ») : rien n'est perdu, mais le décompte des
outils du chat dans le journal `tool` sous-estime ces trois outils.

**Correctif (19/11, accord du propriétaire, sans redémarrage)** — `chat/assistant.py`, `Assistant.execute` : une proposition
aboutie écrit désormais une ligne `tool` réduite à la corrélation :
`{"tool", "risk": "chat", "verdict": "ok", "outcome": "proposed", "proposal": "P-…", "mission": N ou null, "user"}`.
- Corrélation : `proposal` est l'identifiant de `chat_proposal` (id), de `chat_assistant` (verdict « proposée (P-…) ») et de
  `chat_mission` (lancement après « oui ») ; `mission` = mission reprise (`mission_resume`), `null` avant lancement (la
  mission naît au « oui » : `chat_mission.mission`).
- Pas de doublon : la ligne reste dans le journal du chat (`mission_id` NULL) ; le journal de la mission ne reçoit que
  `chat_mission`, comme avant ; « oui » n'ajoute pas de seconde ligne `tool`.
- Pas de contenu inutile ni sensible : ni objectif, ni description d'image, ni texte de l'utilisateur, ni sortie (déjà
  une seule fois dans `chat_proposal`) ; `user` = identifiant interne (« local » sans identité), jamais un courriel.
- Inchangé : `chat_proposal`, `chat_assistant`, `chat_mission`, et la forme des refus et erreurs (`args`, `output`).
- Tests : `tests/test_chat_assistant.py`, classe `TestProposalJournal` (4 tests ; 3 échouent sur l'ancien code, le
  4e garde la forme des refus) ; suite complète 285 tests OK. Effet en production : au prochain redémarrage autorisé de
  `fygo-chat-adapter` (les missions lancées depuis le chat, elles, exécutent déjà le code du disque).
