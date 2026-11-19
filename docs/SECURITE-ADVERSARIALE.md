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

Preuve « échoue avant » : la suite adversariale (36 tests) exécutée sur le code de `v09` d'avant les corrections (commit
`6a7fc37`) donne **15 échecs et 3 erreurs** ; sur `securite` : 0. Aucun de ces défauts n'atteint la production actuelle
(`[ui] auth = "off"`, `[chat] identity = "off"`) sauf mention contraire ; ils auraient été livrés avec l'activation.

| # | Défaut | Gravité | Test qui échouait | Correction (commit) |
|---|---|---|---|---|
| D1 | **Injection d'option** : l'objectif d'une mission proposée devenait un argument de `fygo mission` ; un compte `utilisateur` (permission `missions.proposer` seulement) pouvait envoyer `--resume=0000012` et **reprendre n'importe quelle mission** sans `missions.reprendre` (ou `--verify=…`, `--repo=…`). | **élevée** | `test_objectif_ne_peut_pas_injecter_d_option` | objectif après `--` (`913eac3`) |
| D2 | **Veille sans séparation des rôles** : en mode session, `POST /api/intel/{bench,run,item,reco,weights}` (banc GPU, collecte, décisions sur recommandations, pondérations) n'exigeait que `missions.lire`, **sans jeton CSRF** : le rôle `test` lançait un banc. | **moyenne** | `test_chaque_ecriture_exige_la_permission`, `…_le_csrf_de_la_session` | permission `veille.ecrire` + session + CSRF ; la page de veille envoie le jeton (`c1ce557`) |
| D3 | **Content-Type contournable** : `text/plain; application/json` passait le contrôle « JSON obligatoire » alors qu'un navigateur l'envoie **sans pré-vérification CORS** (seul le contrôle d'Origin restait). | moyenne | `test_content_type_hors_json` | type exact `application/json` (`c1ce557`) |
| D4 | **Fichiers de mission** : un **lien physique** créé dans l'espace de mission affichait un fichier extérieur (ex. une clé du même compte) ; les fichiers cachés (`.env`…) étaient listés et affichés. | moyenne | `test_fichiers_confines` | `st_nlink > 1` refusé, fichiers cachés refusés et masqués (`913eac3`) |
| D5 | **Fuite dans le journal** : `ui_refused` enregistrait le chemin **avec la chaîne de requête** (un code, un jeton ou une clé glissés dans l'URL y étaient conservés). | moyenne | `test_aucun_secret_web_dans_la_base_ni_les_journaux` | chemin sans `?…` ni `#…` (`c1ce557`) |
| D6 | **Cookies non isolés par port** : production (:8090) et essais (:8096…) partageaient le nom `fygo_session` (se connecter à l'un déconnecte l'autre ; chacun reçoit le jeton de l'autre) ; un second cookie de même nom injecté depuis un autre port local était accepté (le premier gagnait). | moyenne | `test_le_cookie_porte_le_port_de_l_instance`, `test_rejeu_de_session_vers_une_autre_instance`, `test_cookie_de_session_ambigu` | nom `fygo_session_<port>`, cookie en double = pas de session (`c1ce557`) ; la copie de base d'un essai purge `web_sessions`/`web_codes` (`77dcf79`) |
| D7 | **Déni de service et erreurs non rattrapées** : `Content-Length: -1` bloquait le fil de traitement indéfiniment ; non numérique, JSON imbriqué 30 000 fois, `?mission=abc` : exception, connexion coupée sans réponse. | faible | `test_content_length_invalide`, `test_json_malforme`, `test_parametres_de_requete_malformes` | longueur validée (400/413), `RecursionError` et `NaN` refusés, 400/500 génériques journalisés (`ui_error`, type seul) (`c1ce557`) |
| D8 | **En-têtes de sécurité répétés** (`Host`, `Origin`, `Cookie`, `X-FYGO-CSRF`, `Content-Type`…) : seul le premier était contrôlé. | faible | `test_en_tetes_de_securite_repetes` | 400 « en-tête répété » (`c1ce557`) |
| D9 | `Referer` étranger sans `Origin` accepté (navigateurs anciens, extensions). | faible | `test_referer_etranger_sans_origin` | refus si `Referer` présent et étranger (`c1ce557`) |
| D10 | L'aperçu d'un fichier de mission lisait le fichier **entier** en mémoire avant de tronquer à 64 Kio. | faible | `test_apercu_borne` | lecture bornée (`913eac3`) |
| D11 | Chat : jeton dont l'en-tête ou la charge n'est pas un objet JSON → `AttributeError`, connexion coupée, refus non journalisé. | faible | `test_structures_non_objet`, `test_jetons_hostiles_403_sans_erreur_interne` | refus 403 journalisé (`9b34b9b`) |
| D12 | Chat (défense en profondeur ; exige le secret) : `nbf`/`iat` futurs ignorés, durée de vie illimitée acceptée (`exp` dans un an, `Infinity`, `NaN`), en-tête d'identité répété. | faible | `test_temps`, `test_en_tete_repete` | `nbf`/`iat` vérifiés s'ils sont présents, durée de vie ≤ 1 h (Open WebUI : 300 s), `exp` fini, en-tête unique (`9b34b9b`) |
| — | En mode session, une route POST inexistante répondait 404 avant toute authentification. | info | (`test_chaque_post_refuse_sans_session…`) | toute route POST exige une session (401) (`c1ce557`) |

**Rien ne change avec `[chat] identity = "off"`** (`test_identite_desactivee_inchangee`) ni avec `[ui] auth = "off"` (suite
existante `tests/test_webauth.py` inchangée et verte), à deux nuances près, voulues, valables dans tous les modes : le
`Content-Type` doit être exactement `application/json` et un `Referer` étranger sans `Origin` est refusé.

Défenses vérifiées et **non** prises en défaut : `alg` = `none`/`HS512`/`RS256`, signature fausse ou tronquée, émetteur
inconnu, compte non listé, rôle `developer` ou rôle de chat absent de `[knowledge.access]`, usurpation de l'identité locale,
Origin étrangère et `null`, rebinding DNS (Host), méthodes inattendues (501, aucun en-tête CORS), code rejoué ou expiré,
session expirée ou révoquée, cookie forgé, CSRF d'une autre session, traversée, lien symbolique (fichier ou dossier),
`.git`, rôle → bases (`kb_allowed`) et rôle → outils (Guardian refuse `fs_write`, `py_run`, `fs_read`, `web_fetch` à
`chat-lecteur`, les accorde à `developer`).

## 3. Tests

- `tests/test_securite_adversariale.py` : **37 tests** (C1–C12 + configuration prête), reproductibles, sans réseau externe ni
  GPU (serveurs 127.0.0.1 port 0, faux modèle, `systemd-run` et tâches de veille remplacés par des doublures).
  Les routes sont **extraites du source** de `fygo/web.py` et `fygo/intel/web.py` (≥ 25 GET, ≥ 8 écritures) : une route
  ajoutée plus tard est attaquée sans modifier le test.
- Fuites : après tous les chemins (connexion, refus, erreurs, clé d'API bonne et fausse, jetons du chat bons et faux), toutes
  les tables de la base et **tous les fichiers** du dossier de test (base brute et WAL compris, sauf les fichiers de clé)
  sont parcourus : aucun code, jeton de session, CSRF, clé d'API, secret ou jeton JWT.
- Suite complète : `python3 -m unittest discover -s tests -t .` → voir section 6.

## 4. Configuration prête à activer (NON activée) — `docs/config-securite-v09.toml`

Fragment vérifié par `TestConfigPrete` (lu par `tomllib`, accepté par `WebAuth` et `chat.identity.check_role`).
**Aucune de ces étapes n'a été exécutée** : elles exigent la décision et la présence du propriétaire.

### Étape A — identité web de fygo-ui

1. Prérequis : la branche `securite` fusionnée dans `v09` puis `v09` en production par le coordinateur, avec sauvegarde
   vérifiée et étiquette de retour (`prod-avant-securite-AAAA-MM-JJ`).
2. `fygo.toml` : remplacer la section `[ui]` par celle du fragment (`auth = "session"`, `actions = true`,
   `session_ttl_s = 28800`) et ajouter `[ui.roles]`.
3. `systemctl --user restart fygo-ui` (seul ce service).
4. Vérifier sans session : `curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8090/api/missions` → `401` ;
   `…/api/version` → `200` ; `curl -s -H 'Host: evil.example' …/api/version` → `421`.
5. Dans un terminal du compte FYGO : `python3 -m fygo ui-login --role proprietaire` → ouvrir le lien (code dans le fragment
   `#`, valable 2 min, une fois). Vérifier : page Missions, annulation d'une mission factice, page de veille (pondérations).
6. Révocation : `python3 -m fygo ui-sessions`, `python3 -m fygo ui-logout --all`.

Effet à connaître : après l'étape A, l'ancienne page `/supervision` et tout script qui appelle `/api/*` sans session reçoivent
401 ; le lancement historique `POST /api/missions` passe par systemd et exige session + CSRF.

### Étape B — identité signée du chat (indépendante, après décision sur les comptes)

Suivre [MULTI-UTILISATEURS.md](MULTI-UTILISATEURS.md) section 5 avec les sections `[chat]`, `[chat.users]`,
`[guardian.roles]` (à fusionner) et `[knowledge.access]` (à fusionner) du fragment, en remplaçant les comptes d'exemple.

### Retour arrière

- A : `[ui] auth = "off"` (et `actions = false`), `systemctl --user restart fygo-ui`, `python3 -m fygo ui-logout --all`.
  Les tables `web_sessions`/`web_codes` peuvent rester (inertes en mode « off »).
- B : `[chat] identity = "off"`, retirer `identite.conf`, redémarrer `fygo-chat-adapter` et `fygo-chat`.
- Code : `git checkout` de l'étiquette `prod-avant-securite-…` puis redémarrage des deux services ; sauvegarde complète en dernier
  recours (`~/backups/fygo-full-…`, procédure de docs/ROLLBACK.md).

## 5. Mutations (contrôles neutralisés un à un)

Script : `scripts/mutations-securite.py` (à lancer dans un clone jetable : il modifie puis restaure les fichiers). Chaque
mutation remplace un contrôle par son absence, exécute la suite adversariale, restaure. **24 mutations, 24 détectées** (20/11,
clone de `5ceda1f`).

| Mutation (contrôle neutralisé) | Fichier | Détectée | Tests en échec |
|---|---|:-:|---|
| M1 Host hors boucle locale | `fygo/webauth.py` | oui | `test_rebinding_dns_host` |
| M2 Origin étrangère | `fygo/webauth.py` | oui | `test_origines` |
| M3 Referer étranger | `fygo/webauth.py` | oui | `test_referer_etranger_sans_origin` |
| M4 jeton CSRF | `fygo/webauth.py` | oui | `test_aucun_secret_web_dans_la_base_ni_les_journaux`, `test_chaque_ecriture_exige_le_csrf_de_la_session` |
| M5 permission du rôle (écriture) | `fygo/webauth.py` | oui | `test_chaque_ecriture_exige_la_permission`, `test_permissions_par_role` |
| M6 Content-Type exact | `fygo/webauth.py` | oui | `test_content_type_hors_json` |
| M7 en-têtes répétés | `fygo/webauth.py` | oui | `test_en_tetes_de_securite_repetes` |
| M8 cookie ambigu | `fygo/webauth.py` | oui | `test_cookie_de_session_ambigu` |
| M9 cookie propre au port | `fygo/webauth.py` | oui | `test_le_cookie_porte_le_port_de_l_instance`, `test_rejeu_de_session_vers_une_autre_instance` |
| M10 chaîne de requête hors du journal | `fygo/webauth.py` | oui | `test_aucun_secret_web_dans_la_base_ni_les_journaux` |
| M11 session révoquée | `fygo/webauth.py` | oui | `test_code_et_session` |
| M12 session expirée | `fygo/webauth.py` | oui | `test_code_et_session` |
| M13 code à usage unique | `fygo/webauth.py` | oui | `test_code_et_session` |
| M14 veille : permission + CSRF | `fygo/web.py` | oui | `test_chaque_ecriture_exige_la_permission`, `test_chaque_ecriture_exige_le_csrf_de_la_session` |
| M15 Content-Length validé | `fygo/web.py` | oui | `test_content_length_invalide` |
| M16 séparateur « -- » de l'objectif | `fygo/webmissions.py` | oui | `test_objectif_ne_peut_pas_injecter_d_option` |
| M17 fichiers cachés | `fygo/webmissions.py` | oui | `test_fichiers_confines` |
| M18 liens physiques | `fygo/webmissions.py` | oui | `test_fichiers_confines` |
| M19 aperçu borné | `fygo/webmissions.py` | oui | `test_apercu_borne` |
| M20 algorithme HS256 seul | `chat/identity.py` | oui | `test_jetons_hostiles_403_sans_erreur_interne`, `test_signature_et_algorithme` |
| M21 nbf / iat futurs | `chat/identity.py` | oui | `test_jetons_hostiles_403_sans_erreur_interne`, `test_temps` |
| M22 durée de vie maximale | `chat/identity.py` | oui | `test_jetons_hostiles_403_sans_erreur_interne`, `test_temps` |
| M23 en-tête et charge objets | `chat/identity.py` | oui | `test_jetons_hostiles_403_sans_erreur_interne`, `test_structures_non_objet` |
| M24 expiration | `chat/identity.py` | oui | `test_temps` |

## 6. Essai réel et résultats

**Instance réelle isolée** (20/11, ~01 h) : `scripts/essai.py creer sec --depot ~/experiments/fygo-sec --ref securite --port 8096
--copie-base` (commit servi `5ceda1f`, copie cohérente de la base de production, 33 missions ; sessions web purgées), puis
`[ui] auth = "session"`, `actions = true`, `session_ttl_s = 3600` dans `~/experiments/essais/sec/fygo.toml`, `essai.py demarrer sec`
(PID dédié, RSS ≈ 39 Mo), puis :

    FYGO_CONFIG=~/experiments/essais/sec/fygo.toml python3 scripts/attaque-web.py

Résultat : **89/89 attaques refusées comme attendu, 0 fuite** ; rejoué une seconde fois à l'identique (89/89, 0 fuite).
Rapport : `var/reports/securite-adversariale.json` du clone (non versionné ; aucun secret, vérifié par le script avant écriture).
Familles : sans session (17 routes), public (3), cookie (attributs + nom propre au port), rôles (10), CSRF (5), confirmation,
intersites (Origin ×4, Referer, Content-Type ×4), rebinding DNS (Host ×5 + sans Host), méthodes (5), en-têtes répétés (5),
tailles (4), JSON (5), rejeu (code rejoué / expiré, cookie forgé / ambigu / ancien nom, session expirée / révoquée), fichiers
(6 chemins), témoins positifs (requête légitime, annulation d'une mission d'essai créée par le script), journal (65 refus
journalisés, aucune chaîne de requête), fuites (codes, jetons, CSRF absents des tables, de la base brute, du WAL et des
journaux). Aucune erreur dans `logs/ui.log`, aucun événement `ui_error`. Aucune mission lancée (proposition sans confirmation).
L'essai a été nettoyé (`essai.py nettoyer sec`, port 8096 libre). Production non touchée.

**Suite complète** : `python3 -m unittest discover -s tests -t .` → **460 tests, OK** (1 ignoré) ; 423 avant le chantier.

## 7. Limites

- **Cookies et ports** : sur `127.0.0.1`, un cookie est envoyé à **tous** les ports et `SameSite` ne distingue pas les ports
  (même site). Une page servie par un autre service local (Open WebUI :8092, un serveur de développement…) peut donc
  provoquer des requêtes portant le cookie de fygo-ui. Ce qui protège : `Origin` (écritures), le jeton CSRF (illisible
  depuis un autre port), l'absence d'en-têtes CORS (lectures illisibles). Le préfixe `__Host-` exigerait HTTPS.
- L'identité web protège contre les **autres comptes** et le **navigateur** ; pas contre quiconque a un terminal sur le compte
  `compte-dev` (il peut produire un code, lire la base) — même niveau de confiance que `fygo mission`.
- Pas de limitation de débit sur l'échange de codes (192 bits d'entropie, 120 s, usage unique : force brute irréaliste).
- `nbf`/`iat` sont vérifiés **s'ils sont présents** ; le format exact du jeton d'Open WebUI 0.13 n'a pas pu être relu ici
  (source non disponible hors ligne) : la durée de vie maximale (1 h) est choisie large devant les 300 s documentées.
- La page de veille (`intel.html`) envoie désormais le jeton CSRF : vérifié par lecture de code, **non testé dans un
  navigateur** (l'essai réel est fait en HTTP).
- La mutation des contrôles d'usurpation de l'identité locale et de `check_role` est couverte par `tests/test_chat_identity.py`,
  pas par cette suite (un autre contrôle refuse aussi dans les cas testés ici).
