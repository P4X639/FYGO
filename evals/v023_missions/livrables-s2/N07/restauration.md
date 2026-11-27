# Procédure de restauration FYGO OS

## Contexte documentaire
Suite à une recherche sur le Web, il n'a pas été possible de localiser de documentation officielle publique spécifiquement dédiée aux commandes de sauvegarde et restauration de FYGO OS. Les informations ci-dessous sont extraites des bases de connaissances internes du projet.

## Prérequis et génération de la sauvegarde
La commande `python3 -I scripts/fygo-snapshot.py` génère un dossier nommé `~/backups/fygo-full-AAAAMMJJ-HHMMSS/` [fygo-docs · ADMINISTRATION.md #10/22]. Cette sauvegarde complète inclut le dépôt, les bases RAG, les conversations, la configuration, les unités systemd et les secrets locaux (en 600), mais exclut les modèles [fygo-docs · ADMINISTRATION.md #10/22].

## Restauration complète (perte de disque ou corruption)
Une restauration complète sur une autre arborescence est vérifiée et détaillée par la commande :
`python3 -I scripts/fygo-snapshot.py --verify DOSSIER` [fygo-docs · ROLLBACK.md #14/19].

Cette procédure implique les étapes suivantes :
* Clone du `repo.bundle`.
* Extraction de `var.tar.gz`.
* Copie des deux bases.
* Copie des unités de `systemd.tar.gz` dans `~/.config/systemd/user`.
* Exécution de `systemctl --user daemon-reload` [fygo-docs · ROLLBACK.md #14/19].

## Restauration de la base de données (Rollback ou récupération)
Les documents détaillent la restauration de la base `fygo.db` en plusieurs scénarios :

### Restauration générale (ex: régression de la V0.7.0 à la V0.6.0)
* Arrêt des services dépendants (ex: `systemctl --user stop fygo-chat-adapter fygo-chat fygo-ui`) [fygo-docs · ROLLBACK.md #13/19].
* Copie de la base sauvegardée : `cp ~/backups/fygo-full-…/fygo.db var/fygo.db` [fygo-docs · ROLLBACK.md #13/19].
* Prérequis : supprimer les fichiers `var/fygo.db-wal` et `-shm` avant la copie [fygo-docs · ROLLBACK.md #13/19].
* Redémarrage : `systemctl --user restart fygo-llm fygo-ui` [fygo-docs · ROLLBACK.md #13/19].

### Restauration spécifique (ex: retour à la livraison V0.1)
* Arrêt des services : `systemctl --user stop fygo-ui fygo-llm` [fygo-docs · ROLLBACK.md #11/19].
* Restauration de la base spécifique : `~/backups/fygo-20261116-183513.db` vers `var/fygo.db` [fygo-docs · ROLLBACK.md #10/19] [fygo-docs · ROLLBACK.md #11/19].
* Redémarrage : `systemctl --user restart fygo-llm fygo-ui` [fygo-docs · ROLLBACK.md #10/19].

## Limites et éléments non documentés
* **Restauration des modèles :** Les documents indiquent que les modèles (`~/models`) ne sont pas inclus dans la sauvegarde et que leur liste se trouve dans `MANIFEST.json`, mais ils ne fournissent pas la procédure exacte pour les restaurer à partir de cette liste [fygo-docs · ROLLBACK.md #14/19].
* **Restauration du bundle Git :** Bien que la commande `git -C ~/workspace/fygo-os bundle create ...` soit mentionnée pour la création du bundle, les documents ne détaillent pas la procédure de restauration spécifique de ce fichier `.bundle` autre que via la vérification globale [fygo-docs · ROLLBACK.md #1/19].
