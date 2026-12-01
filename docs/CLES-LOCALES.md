# Clés locales de FYGO Chat : création, remplacement, révocation, restauration

Public : administrateur. Décision : ADR-084 (01/12/2026). Aucune commande n'affiche de clé.

## Règles

- `var/chat-adapter-key` et, si l'identité par compte est activée, `var/chat-identity-key` sont **obligatoires**.
- **Aucun service ne crée ni ne remplace une clé.** L'adaptateur et le lanceur d'Open WebUI refusent de démarrer (code 78, sans
  relance en boucle) si une clé nécessaire est absente, vide, mal formée, illisible, révoquée, d'un autre compte,
  accessible à d'autres, ou si c'est un lien symbolique.
- Le registre `~/.local/share/fygo/cles-revoquees.txt` (600) ne contient que des empreintes SHA-256. Il est **exigé** par les
  unités systemd (`FYGO_CLES_REVOQUEES`) : absent, vide ou mal formé, il bloque aussi le démarrage.
- Le registre est **hors de `var/`** : restaurer une sauvegarde ne l'écrase pas. Il n'est pas dans les sauvegardes complètes :
  en garder une copie à part. **Ne jamais l'effacer pour débloquer un démarrage.**

## Première installation

```
python3 scripts/cles-revoquees.py initialiser      # refuse si le registre existe
python3 -m chat.cle provisionner adaptateur        # refuse si un fichier existe
python3 -m chat.cle provisionner identite          # seulement avant d'activer l'identité
```
Sur une machine où une clé a déjà été révoquée, **recopier le registre conservé** au lieu de l'initialiser.

## Contrôler, remplacer

```
python3 -m chat.cle verifier adaptateur
systemctl --user stop fygo-chat fygo-chat-adapter
python3 -m chat.cle remplacer adaptateur --je-confirme   # révoque d'abord l'ancienne clé
systemctl --user start fygo-chat-adapter fygo-chat
```
Les anciens liens signés deviennent invalides et les utilisateurs doivent se reconnecter. Après un remplacement : nouvelle
sauvegarde complète, `--verify`, et nouvelle copie du registre.

## Restaurer une sauvegarde

1. Vérifier le registre, puis arrêter les deux services. Travailler dans un dossier neuf.
2. `python3 scripts/cles-revoquees.py archive SAUVEGARDE/var.tar.gz` indique si la clé de l'archive est révoquée.
3. `python3 scripts/cles-revoquees.py extraire SAUVEGARDE/var.tar.gz DOSSIER_VIDE` restaure les données **sans** les clés de
   l'adaptateur et d'identité. La clé du LLM (`llm-api-key`) est restaurée.
4. Recopier les bases comme dans `docs/V024-SECURITE-RESILIENCE.md` § 3, **sans son `tar -xzf`**, qui restaurerait l'ancienne clé.
   `webui.db` va dans `var/openwebui/data/`.
5. `python3 -m chat.cle provisionner adaptateur` (et `identite` si besoin), puis démarrer les services.

## Registre perdu

Ne pas l'initialiser à vide. Remettre la copie conservée ou, à défaut, le recréer à partir des anciennes sauvegardes :
`python3 scripts/cles-revoquees.py revoquer ANCIENNE/var.tar.gz …`. Citer **toutes** les sauvegardes antérieures au dernier
remplacement : une clé absente de cette liste n'est pas bloquée. La commande refuse d'ajouter la clé en service. Contrôler
ensuite avec `archive` et `verifier` (en définissant `FYGO_CLES_REVOQUEES`).

## Limites

- **Retour à un code antérieur à ADR-084 :** il ignore le registre et peut créer une clé. Garder la clé en service et **ne
  jamais y associer la clé d'une ancienne sauvegarde**.
- La protection ne couvre pas un compte qui peut modifier à la fois le code, la clé et le registre.
- Lancé à la main sans `FYGO_CLES_REVOQUEES`, le code cherche le registre au même emplacement par défaut, mais ne l'exige pas.
