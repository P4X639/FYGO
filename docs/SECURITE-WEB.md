# Sécurité de l'interface web fygo-ui (V0.9, branche `v09`)

## Constat d'audit (19/11 au soir, code en production b61e11a)

| # | Constat | Gravité |
|---|---|---|
| A1 | `POST /api/missions` lance une mission **sans identité** : tout processus local, de n'importe quel compte de la machine, peut le faire. | élevée |
| A2 | Aucun contrôle de l'en-tête `Host` : une page web malveillante peut, par **rebinding DNS**, faire passer son domaine pour 127.0.0.1 et appeler l'API depuis le navigateur du propriétaire *dans la même origine* (le contrôle « JSON obligatoire » ne protège pas dans ce cas). | élevée |
| A3 | Les lectures (`/api/missions`, `/api/events`…) sont ouvertes à tout compte local. | moyenne |
| A4 | `POST /api/missions` exécute la mission dans un fil de fygo-ui, hors du lanceur systemd utilisé par le chat : un redémarrage de l'interface l'interrompt. | moyenne (fiabilité) |

Rien de cela n'a été modifié en production (aucune autorisation de redémarrage). Les corrections sont sur `v09`.

## Critères d'acceptation (fixés avant le développement)

1. **Host** : toute requête dont l'en-tête `Host` n'est pas `127.0.0.1:PORT`, `localhost:PORT` ou `[::1]:PORT` est refusée (421),
   dans tous les modes, et le refus est journalisé.
2. **Origine** : tout `POST` portant un en-tête `Origin` différent de l'origine de l'interface est refusé (403).
3. **Mode par défaut inchangé** (`[ui] auth = "off"`, `actions = false`) : les pages et lectures existantes répondent comme avant ;
   les **nouvelles** actions sensibles (annuler, reprendre, déposer) répondent 403 « actions web désactivées ».
4. **Mode `auth = "session"`** : sans session valide, toute API privée répond 401 (le portail et `/api/version` restent publics,
   sans donnée sensible) ; la page de connexion est la seule accessible.
5. **Session** : créée seulement en échangeant un **code à usage unique** (120 s) produit en ligne de commande par le compte
   système de FYGO ; jeton aléatoire de 256 bits, seule son empreinte SHA-256 est stockée ; cookie `HttpOnly`,
   `SameSite=Strict`, `Path=/` ; expiration (8 h par défaut) ; révocation unitaire ou totale ; un code ne sert qu'une fois.
6. **Écritures** : session + permission du rôle + jeton anti-falsification (en-tête `X-FYGO-CSRF`) + JSON + confirmation explicite
   propre à l'action. L'absence de l'un d'eux → refus journalisé (`ui_refused`), sans le jeton ni le code dans le journal.
7. **Rôles** : `proprietaire`, `utilisateur`, `test`, permissions minimales par défaut ; un rôle inconnu ou une permission
   inconnue dans la configuration est refusé au démarrage.
8. **Secrets** : aucune clé, aucun jeton, aucun code dans les réponses autres que celle qui le crée, ni dans les journaux.
9. **Non-régression** : tests automatisés de chaque refus ci-dessus et de la suite complète.

## Rôles et permissions par défaut

| Permission | proprietaire | utilisateur | test |
|---|:-:|:-:|:-:|
| `missions.lire` (liste, historique, fichiers produits) | ✓ | ✓ | ✓ |
| `missions.proposer` | ✓ | ✓ | |
| `missions.annuler` | ✓ | | |
| `missions.reprendre` | ✓ | | |
| `import.lire` (bases, boîte de dépôt, analyse préalable) | ✓ | ✓ | ✓ |
| `import.deposer` (dépôt d'un fichier dans la boîte, sans indexation) | ✓ | ✓ | |
| `import.indexer` | ✓ | | |
| `veille.ecrire` (veille : décisions, pondérations, collecte, bancs — ajouté le 20/11, docs/SECURITE-ADVERSARIALE.md) | ✓ | | |

Modifiables par `[ui.roles]` dans `fygo.toml` ; les permissions hors de cette liste sont refusées.

## Activation (décision du propriétaire, en sa présence)

1. `fygo.toml` : `[ui] auth = "session"` (puis, quand l'identité est vérifiée, `actions = true`).
2. Redémarrer fygo-ui seul.
3. Dans un terminal du compte FYGO : `python3 -m fygo ui-login --role proprietaire` → ouvrir le lien affiché (le code est dans
   le fragment `#`, jamais envoyé au serveur dans l'URL ni conservé dans l'historique du serveur).
4. Révocation : `python3 -m fygo ui-sessions` (liste), `python3 -m fygo ui-logout --all`.

Limite assumée : quiconque dispose d'un terminal sur le compte système de FYGO peut produire un code ; c'est le même niveau
de confiance que la ligne de commande `fygo mission`, qui agit déjà sans interface. L'agent n'en produit **jamais** en production.
