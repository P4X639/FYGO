# Procédure de sauvegarde complète

Exécuter `python3 -m fygo backup` pour lancer la sauvegarde [fygo-docs · ADMINISTRATION.md #10/22].

Cette commande réalise une sauvegarde complète de la base FYGO (rotation : `[backup] keep`), incluant le dépôt, les bases RAG, les conversations, la configuration, les unités systemd et les secrets locaux en 600, à l'exclusion des modèles [fygo-docs · ADMINISTRATION.md #10/22].

Pour créer la sauvegarde et vérifier sa restauration, utiliser les commandes suivantes [fygo-docs · ADMINISTRATION.md #10/22] :
```bash
python3 -I scripts/fygo-snapshot.py                         # → ~/backups/fygo-full-AAAAMMJJ-HHMMSS/
python3 -I scripts/fygo-snapshot.py --verify ~/backups/fygo-full-…
```

Pour revenir à une version publiée (par exemple la 0.6.0), consulter `docs/ROLLBACK.md` [fygo-docs · ADMINISTRATION.md #10/22].

La vérification par restauration permet de restaurer complètement sur une autre arborescence en cas de perte du disque ou de corruption [fygo-docs · ROLLBACK.md #14/19].

La commande `python3 -I scripts/fygo-snapshot.py --verify DOSSIER` montre la marche à suivre et la vérifie (clone du `repo.bundle`, extraction de `var.tar.gz`, copie des deux bases, unités de `systemd.tar.gz` dans `~/.config/systemd/user`, puis `systemctl --user daemon-reload`) [fygo-docs · ROLLBACK.md #14/19].

Les modèles (`~/models`) ne sont pas dans la sauvegarde ; leur liste est dans `MANIFEST.json` [fygo-docs · ROLLBACK.md #14/19].
