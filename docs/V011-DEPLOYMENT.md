# FYGO OS V0.11 — procédure de déploiement et de retour arrière (proposée, NON exécutée)

Rien n'est fusionné dans main ni déployé. La branche est `v011` (clone `~/experiments/fygo-v011`), et la version candidate
porte l'étiquette `v011-rc1`. Chaque palier demande l'accord explicite du propriétaire ; on passe au suivant seulement si
les critères du palier précédent sont tenus.

## Palier 0 — point de restauration (aucun effet sur le service)

1. Faire une sauvegarde complète :
   ```
   python3 scripts/fygo-snapshot.py
   ```
   Puis vérifier la restauration : 14/14 attendu, comme le 20/11 à 14 h.
2. Poser l'étiquette `prod-avant-v011` sur main.

## Palier 1 — fusion, options désactivées (redémarre fygo-ui et fygo-chat-adapter)

```
cd ~/workspace/fygo-os
git fetch ~/experiments/fygo-v011 v011
git merge --no-ff FETCH_HEAD
python3 -m unittest discover -s tests -t .
python3 -m fygo release-check
systemctl --user restart fygo-ui fygo-chat-adapter
```

Ce qui change **sans rien activer** :

- **Sécurité (actif, ce sont des correctifs).** Voir docs/V011-MISSIONS-SECURITE.md.
  - `-- objectif` dans le lancement des missions depuis le chat : plus d'option injectée.
  - `fs_grep` ne suit plus les liens hors de l'espace de travail.
  - Détection des injections MCP masquées.
  - Droits MCP revérifiés à la reprise.
  - Adresses ambiguës refusées par `web_fetch`.
- **Missions (actif).**
  - Écriture atomique.
  - Détection de boucle et délai par étape.
  - Rapport final.
  - Droits limités au plan de la mission.
  - La vérification des chiffres est **non bloquante** par défaut (`[missions] claims_blocking = false`) : elle signale
    sans changer le statut.
- **Portail (actif).** Cartes complètes (autorisation, limites, statut) et recherche par intention côté serveur.
  Docs/V011-PORTAIL.md.
- **Données.** Formats français, unités, colonnes ambiguës refusées, doublons signalés (docs/V011-DATA.md). Le chat n'y
  a accès que si `[chat] outils_donnees = true`, ce qui reste désactivé.

Critères de passage :

- santé VERTE ;
- suite de tests verte ;
- `release-check` 11/11 (hors mémoire libre si un modèle d'évaluation est chargé) ;
- 24 h sans `ui_error` ;
- portail : 0 rejet, aucune carte « active » non vérifiée.

## Palier 2 — Assistant : palier 5 + second regard + garde anti-boucle

Variables d'environnement de fygo-chat-adapter (`systemctl --user edit fygo-chat-adapter`) :

```
FYGO_CHAT_EXPERIMENTAL=1  FYGO_CITE_LABELS=1  FYGO_CHAT_FINAL_RETRY=1  FYGO_CHAT_SECOND_LOOK=1  FYGO_CHAT_REPEAT_GUARD=1
```

Le palier 5 seul (sans les deux derniers) est le palier 2 de la V0.10. Il reste possible si le propriétaire préfère avancer
par étapes. Mesures : docs/V011-BENCHMARKS.md.

Critères :

- sur 50 vraies questions de la semaine : aucune réponse vide, aucun renvoi invalide non signalé ;
- latence médiane de l'Assistant inférieure à 30 s.

## Palier 3 — outils de données dans le chat

`[chat] outils_donnees = true`. Puis un essai réel sur un fichier du propriétaire : la colonne ambiguë doit être
redemandée, et les totaux recoupés avec un tableur.

## Palier 4 — édition d'images dans le chat (`[creative.edit] chat = true`)

Il faut d'abord un essai réel complet, génération puis édition, mémoire libre suffisante : à l'essai d'intégration du 20/11,
le contrôle d'admission a refusé à juste titre (10,2 Gio libres pour 12). Voir docs/V011-REPORT.md.

## Retour arrière (chaque palier)

- Palier 2, 3 ou 4 : retirer la variable ou remettre l'option à `false`, puis
  `systemctl --user restart fygo-chat-adapter`.
- Palier 1 :
  ```
  git checkout prod-avant-v011   (ou, après accord : git reset --hard prod-avant-v011 sur main)
  systemctl --user restart fygo-ui fygo-chat-adapter
  ```
  La sauvegarde du palier 0 couvre la base.
- Aucune migration de schéma irréversible dans la V0.11 : les tables existantes sont inchangées et les nouveaux
  événements du journal sont ignorés par le code antérieur.
