# Sécurité adversariale de fygo-ui et de l'identité du chat (V0.9, branche `securite`)

Chantier S1 de la mission de nuit du 19/11 : attaquer réellement les défenses décrites dans
[SECURITE-WEB.md](SECURITE-WEB.md) et [MULTI-UTILISATEURS.md](MULTI-UTILISATEURS.md), corriger ce qui cède, préparer une
configuration prête à activer **sans l'activer**. Rien n'a été déployé ; la production (main, :8090, :8091, :8092) n'a pas été
touchée.

## 1. Critères d'acceptation (fixés AVANT le code)

Chaque critère est vérifié par au moins un test de `tests/test_securite_adversariale.py` (unittest, sans réseau externe ni GPU)
et, pour les critères HTTP, par `scripts/attaque-web.py` contre une instance d'essai réelle.

| # | Critère |
|---|---|
| C1 | **Énumération automatique des routes** : les routes GET et POST de `fygo/web.py` sont extraites du code source (pas d'une liste écrite à la main). En mode `auth = "session"`, chaque route GET `/api/…` non publique répond 401 sans session ; chaque route POST répond 401/403 sans session ; aucune n'a d'effet (base inchangée). |
| C2 | **Écritures** : chaque route POST qui modifie un état (missions, veille, session) exige session + permission du rôle + jeton `X-FYGO-CSRF` de **cette** session ; un rôle sans la permission reçoit 403 ; aucun effet. |
| C3 | **Identité signée du chat** : refus (403, `chat_identity_refused`) d'une signature fausse, `alg` = `none` / `HS512` / `RS256` (confusion d'algorithme), en-tête ou charge non-objet, jeton expiré, jeton futur (`nbf` ou `iat` au-delà de la tolérance), durée de vie excessive (rejeu au-delà de la durée prévue), `exp` non fini, émetteur inconnu, rôle hors chat, compte non listé ; jamais d'erreur 500. |
| C4 | **Rôle → bases et outils** : le rôle d'un compte de chat fixe ses bases (`[knowledge.access]`) et ses outils (`[guardian.roles]`) ; Guardian refuse à un rôle de chat les outils des agents (`fs_write`, `py_run`…) qu'il accorde au rôle `developer`. |
| C5 | **Requêtes intersites** : refus d'un POST avec `Origin` étrangère, `Origin: null`, sans `Origin` mais avec `Referer` étranger, `Content-Type` autre que `application/json` (y compris `text/plain; application/json`, qui échappe à la pré-vérification CORS), `Host` étranger (rebinding DNS) ou répété ; méthode inattendue (PUT, DELETE, PATCH…) sans effet. |
| C6 | **Rejeu et expiration** : code de connexion réutilisé, expiré ; session expirée, révoquée ; cookie forgé ; CSRF d'une autre session : refus. Les sessions de deux instances (production :8090, essai :8096) ne se mélangent pas (les cookies ne sont pas isolés par port). |
| C7 | **Missions** : annuler / reprendre / proposer selon le rôle ; un objectif de mission ne peut pas injecter d'option dans `fygo mission` (ex. `--resume=…` pour reprendre sans la permission `missions.reprendre`). |
| C8 | **Fichiers de mission** : traversée, chemin absolu, octet nul, lien symbolique (fichier ou dossier), lien physique (`st_nlink > 1`, qui exposerait un fichier hors de l'espace), fichier caché, `.git` : refusés à l'aperçu et absents de la liste ; l'aperçu ne lit jamais plus que sa limite. |
| C9 | **Absence de fuite** : après avoir exercé tous les chemins (connexion, refus, erreurs), aucune table de la base de test ni aucun journal produit ne contient de code, jeton de session, CSRF, clé d'API ou secret JWT ; les refus journalisent le chemin **sans** la chaîne de requête. |
| C10 | **Robustesse** : corps > 64 Kio → 413 ; `Content-Length` négatif ou non numérique → 400 (jamais de lecture bloquante) ; JSON malformé, non-objet ou trop imbriqué → 400 ; en-têtes de sécurité répétés (`Host`, `Origin`, `Cookie` de session, `X-FYGO-CSRF`) → refus ; jamais d'exception non rattrapée. |
| C11 | **Mode par défaut inchangé** : `[ui] auth = "off"` et `[chat] identity = "off"` se comportent comme avant (suite existante verte). |
| C12 | **Mutations** : au moins 8 contrôles neutralisés un à un sont détectés par la suite (section 5). |

## 2. Défauts trouvés et corrections

(complété après exécution — voir section 2 ci-dessous, mise à jour en fin de chantier)
