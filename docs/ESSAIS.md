# Instances d'essai isolées (`scripts/essai.py`)

## Pourquoi

Le 19/11, l'aperçu du portail (:8098) tournait depuis un clone de développement. Un changement de branche de ce clone a
retiré `fygo/portal.html` au processus en marche : le port restait ouvert, mais chaque connexion était coupée. La cause est
structurelle : le code servi par un essai et le code en cours de développement étaient le même répertoire.

## Règle

Une expérimentation = un dossier `~/experiments/essais/NOM/` qui contient :

| Élément | Contenu |
|---|---|
| `src/` | extraction Git **dédiée**, figée (HEAD détachée) sur le commit noté dans le manifeste ; jamais utilisée pour développer |
| `fygo.toml` | copie de la configuration de la référence ; seuls `paths.data` et `ui.port` changent |
| `var/` | données de l'essai ; `--copie-base` y copie `fygo.db` par l'API de sauvegarde SQLite (cohérente, base de production intacte) |
| `logs/ui.log` | journaux du processus |
| `essai.json` | manifeste : référence, commit, port, PID, dates |

- **Ports réservés** : 8096 à 8099. Refusés : 8080, 8090, 8091, 8092, 8888 (production), 8094 (palier 5), 8095 (fournisseur simulé).
  Un port occupé ou déjà réservé par un autre essai est refusé.
- **Processus identifiable** : lancé avec `FYGO_ESSAI=NOM` ; `arreter` et `etat` ne reconnaissent un PID que s'il porte cette
  variable (un numéro réutilisé par un autre processus n'est jamais tué).
- **Dérive détectée** : `etat` signale un commit servi différent du manifeste, une extraction modifiée, un processus vivant
  dont la page ne répond pas, un port occupé par un tiers (code de sortie 1).

## Commandes

```
python3 scripts/essai.py creer portail --ref portail --port 8098 --copie-base
python3 scripts/essai.py demarrer portail
python3 scripts/essai.py etat
python3 scripts/essai.py arreter portail
python3 scripts/essai.py nettoyer portail      # arrête puis supprime ~/experiments/essais/portail, rien d'autre
```

Restauration d'un essai : `nettoyer` puis `creer` avec la même référence (le manifeste la garde).

## Vérifié le 19/11 au soir

- Aperçu du portail migré : `essais/portail`, commit 09359dd, port 8098, HTTP 200.
- Le clone de développement `~/experiments/fygo-portail` basculé sur une autre branche pendant que l'essai tourne : l'essai
  répond toujours 200 (c'était la panne d'origine).
- Port de production demandé (8090) : refusé. Port d'essai attribué automatiquement au suivant libre (8096).
- 4 tests unitaires (`tests/test_essai.py`).

Reste à nettoyer après accord : l'ancien dossier `~/experiments/essai-portail` (copie de base de l'aperçu précédent, plus utilisé).
