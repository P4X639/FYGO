# Procédure de sauvegarde complète (FYGO OS)

Cette procédure décrit comment réaliser une sauvegarde complète de FYGO OS, incluant le dépôt, les bases RAG, les conversations, la configuration, les unités systemd et les secrets locaux, tout en excluant les modèles.

## Étapes

1. **Sauvegarde de la base FYGO seule**  
   ```bash
   python3 -m fygo backup
   ```  
   Rotation : `[backup] keep`  
   Référence : `[fygo-docs · ADMINISTRATION.md #10/22]`

2. **Lancer une sauvegarde complète à la demande**  
   ```bash
   python3 -I scripts/fygo-snapshot.py
   ```  
   Référence : `[fygo-docs · ADMINISTRATION.md #10/22]`

3. **Répertoire de destination**  
   La sauvegarde complète crée un répertoire : `~/backups/fygo-full-AAAAMMJJ-HHMMSS/`  
   Référence : `[fygo-docs · ADMINISTRATION.md #10/22]`

4. **Contenu de la sauvegarde complète**  
   - dépôt  
   - bases RAG  
   - conversations  
   - configuration  
   - unités systemd  
   - secrets locaux en mode 600  
   - **exclut** les modèles  
   Référence : `[fygo-docs · ADMINISTRATION.md #10/22]`

5. **Vérifier la sauvegarde en la restaurant**  
   ```bash
   python3 -I scripts/fygo-snapshot.py --verify ~/backups/fygo-full-…
   ```  
   Référence : `[fygo-docs · ADMINISTRATION.md #10/22]`

6. **Étapes de restauration sur un autre arbre**  
   1. `clone repo.bundle`  
   2. `extract var.tar.gz`  
   3. Copier les deux bases  
   4. Copier les unités `systemd.tar.gz` dans `~/.config/systemd/user`  
   5. `systemctl --user daemon-reload`  
   Référence : `[fygo-docs · ROLLBACK.md #14/19]`

7. **Modèles non inclus dans la sauvegarde**  
   Liste des modèles dans `MANIFEST.json`  
   Référence : `[fygo-docs · ROLLBACK.md #14/19]`

8. **Planification hebdomadaire de la sauvegarde complète**  
   Minuteur systemd utilisateur pour `scripts/fygo-snapshot.py` (hebdomadaire) avec rotation ; vérification `--verify` automatique de la dernière ; état visible dans le dashboard (date, taille, résultat de la vérification)  
   Référence : `[fygo-docs · V0.8.md #7/11]`

9. **Taille et performance**  
   ~60 Mio par sauvegarde, < 1 min de CPU  
   Référence : `[fygo-docs · V0.8.md #7/11]`

10. **Critères de vérification**  
    Deux sauvegardes planifiées réussies et vérifiées 14 / 14 ; rotation constatée ; dashboard à jour ; `fygo doctor` signale une sauvegarde de plus de 8 jours  
    Référence : `[fygo-docs · V0.8.md #7/11]`

11. **Rétention**  
    Décision : rétention (proposé : 8 sauvegardes)  
    Référence : `[fygo-docs · V0.8.md #7/11]`

12. **Résultat de vérification type**  
    Sauvegarde complète `~/backups/fygo-full-20261117-164023` (62 Mio, dossier 700, fichiers 600, hors Git) ; `--verify` : 14 / 14 — empreintes, dépôt et étiquettes, intégrité et comptes des deux bases (4 bases RAG, 148 documents, 7 352 extraits ; 1 compte, 19 conversations), secrets restaurés en 600, `fygo kb list` et recherche RAG dans l'instance restaurée, unités systemd  
    Référence : `[fygo-docs · RAPPORT-VALIDATION-V0.7.md #14/14]`

13. **Surveillance et purge**  
    `surveillance integrite DOSSIER` vérifie une sauvegarde complète `~/backups/fygo-full-…` ; `surveillance purge` applique la rétention  
    Référence : `[fygo-docs · ADMINISTRATION.md #16/22]`
