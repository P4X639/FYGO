# Audit : fonctions utilisables depuis FYGO Chat ou seulement en CLI (19/11)

Méthode reproductible : `python3 evals/chat_cli_audit.py` (rapport `var/reports/jour19-chat-cli-audit.json`). Preuves :
option présente dans l'analyseur de `python3 -m fygo` ; outil réellement proposé au modèle par FYGO Assistant pour le
compte propriétaire (`Assistant.tools()`, code actuel) ; service démarré après le commit qui introduit la fonction.
Les services de production `fygo-ui` et `fygo-chat-adapter` tournent depuis le **18/11 à 11 h 49** (code ≈ 9f06a89).

| Fonction | Chat (outil) | CLI | Actif en production aujourd'hui |
|---|---|---|---|
| Lancer une mission | `mission_propose` (lancée après « oui ») | `fygo mission "…"` | oui, mais **moteur du 18/11 matin** dans le chat |
| Suivre une mission | `mission_status` | `fygo mission --history ID` | chat : statut et progression ; pas l'historique détaillé |
| Reprendre une mission arrêtée | `mission_resume` (après « oui ») | `fygo mission --resume ID` | chat : **sans garde de reprise** jusqu'au redémarrage |
| Reprise confirmée (actions déjà faites) | non | `--resume ID --confirm` | CLI seulement, volontairement (vérification humaine hors chat) |
| Message « reprise suspendue, vérification requise » | `mission_resume` | — | non (8bc5c61, au redémarrage) |
| Annuler une mission | non | `--cancel ID --reason …` | CLI seulement |
| Missions actives et état du processus | non | `--active` | CLI seulement (nouveau) |
| Jeu de données d'entrée d'une mission | non | `--data DOSSIER` | CLI seulement (nouveau) |
| Garde de reprise : intentions, verrou | hérité par `mission_resume` | `--resume` | non (au redémarrage) |
| Routage explicable (profils, chargement, file) | non (le chat a `fygo_plan`, l'ancien routage expliqué) | `fygo route` | CLI seulement |
| Espace documentaire (inventaire, analyse isolée) | non | `fygo docspace` | CLI seulement |
| Tableau de bord, section Exploitation | lien de suivi seulement | — | non (fygo-ui au redémarrage) |
| Corrections P1–P4 | non (instance d'essai seulement) | — | non, désactivées |
| Renvois non ambigus (libellés) | via `kb_search`, si l'option est active | `fygo kb search` | non, option désactivée |
| Recherche documentaire, skills, pipelines | `kb_search`, `skill_run`, `skill_test`, `pipeline_run` | `fygo kb`, `fygo skills`, `fygo pipeline` | oui |

## Constats

1. **Risque actuel** : une mission reprise **depuis le chat** passe par le moteur du 18/11 matin, qui rejoue l'étape
   interrompue sans vérifier ses actions. Tant que `fygo-chat-adapter` n'est pas redémarré : reprendre en CLI.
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
