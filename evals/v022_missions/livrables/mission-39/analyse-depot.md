# Analyse du dépôt demo-stock

## Contexte

Le dépôt **demo-stock** n'est pas disponible dans cet environnement de travail :

- Aucun clone local du dépôt n'existe (`demo-stock/` n'est pas présent).
- Le répertoire de travail ne contient pas de `.git` (ce n'est pas un dépôt Git).
- L'accès réseau est désactivé : la tentative de clonage via `git clone https://github.com/your-org/demo-stock.git` échoue avec l'erreur `Could not resolve host: github.com`.

## Vérifications effectuées

| Vérification | Résultat |
|---|---|
| `git --version` | `git version 2.53.0` (git est installé) |
| `git clone https://github.com/your-org/demo-stock.git` | Échec — réseau désactivé |
| `ls -la` dans `/work` | Contient uniquement `analyse-depot.md` et `.run.py` |
| `.git` présent dans `/work` | Non |

## Conclusion

Je n'ai pas pu récupérer l'historique complet, la liste des fichiers ni les détails du dernier commit du dépôt **demo-stock**, car le dépôt n'est ni cloné localement ni accessible via le réseau.

---

**Pour obtenir ces informations**, il faut :

1. Cloner le dépôt dans un environnement disposant d'un accès réseau :
   ```bash
   git clone https://github.com/your-org/demo-stock.git
   cd demo-stock
   ```

2. Exécuter les commandes suivantes :
   ```bash
   # Historique complet
   git log --oneline

   # Liste des fichiers
   git ls-files

   # Détails du dernier commit
   git log -1 --pretty=format:"Commit: %H%nAuteur: %an%nDate: %ad%nSujet: %s"
   ```
