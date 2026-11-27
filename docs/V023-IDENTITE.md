# Identité par compte et sécurité multi-utilisateur — V0.23/V0.24, chantier E

État au 26/11/2026, 21 h : **développé, testé (unitaires + essai réel isolé), NON activé**. En production :
`[chat] identity = "off"`, `[ui] auth` absent (= `off`), un seul compte Open WebUI, inscriptions fermées. Rien n'a été
modifié en production. Branche `v023-identite` (commits cda94ed, be819fd, 74a7a8f et suivants).

Documents liés : `docs/MULTI-UTILISATEURS.md` (lot G, V0.8), `docs/SECURITE-WEB.md` (sessions du portail).

## 1. Chaîne de confiance

```
navigateur ──(session Open WebUI)──▶ Open WebUI ──(clé de l'adaptateur + jeton HS256 signé, 300 s)──▶ adaptateur FYGO
                                                                                          │ vérifie signature, alg, iss, exp, durée
                                                                                          ▼
                                                       compte (courriel du jeton) → rôle de chat → bases, outils, missions
                                                                                          │ /portail : code à usage unique (120 s)
navigateur ──(cookie HttpOnly SameSite=Strict + CSRF)──▶ portail FYGO ◀───────────────────┘ session « compte:<sub>@<rôle> »
```

- L'identité vient **uniquement** du jeton `X-OpenWebUI-User-Jwt` signé par Open WebUI avec le secret partagé
  `var/chat-identity-key` (600). Aucun en-tête libre (`X-OpenWebUI-User-Email`, `-Id`, `-Role`), aucun texte, aucun
  paramètre n'est cru. Deux en-têtes d'identité → refus.
- Le portail ne lit jamais l'identité d'Open WebUI : il ne connaît que ses propres sessions, ouvertes par un code produit
  par l'adaptateur **après** vérification du jeton. Le code transite dans le fragment `#code=` (jamais dans un journal).
- Journal : identifiant interne Open WebUI (`sub`), jamais le courriel.

## 2. Ce qui est isolé, et par qui

| Ressource | Mécanisme | Vérifié en réel (§ 5) |
|---|---|---|
| Conversations, fichiers Open WebUI | Open WebUI | oui : u1 ne lit, ne clone, ne partage pas une conversation de u2 (401) ; fichier de u2 : 404 pour u1 |
| Sélecteur de modèles | fiches Open WebUI + droits de lecture | oui : u1 ne voit que ses 3 entrées ; entrée sans droit → 400 « Model not found » |
| Bases RAG | adaptateur (`[knowledge.access]` explicite) | oui : `@beta` → 403, recherche automatique limitée à `alpha`, entrée `fygo-rag:beta` → 403 avant tout traitement |
| Documents temporaires du chat | dossier par compte (`sha256("compte:"+sub)`) + lien signé lié au compte | oui : lien avec l'identifiant d'un autre compte → 404, signature forgée → 404, « oublie les documents » de u1 n'efface rien de u2 |
| Missions | `lance_par = chat:<sub>` ; portail : missions de la session et du compte | unitaires (pas de mission réelle lancée : pas de GPU dans l'essai) |
| Bases dans le portail | `check_base` (liste, documents, registre, dépôt, orientation, progression d'import) | oui : 403 sur beta/gamma pour u1, dépôt refusé |
| Vues d'ensemble du portail | **nouveau** : permission `supervision.lire` | oui : 8 routes → 403 pour u1, 200 pour l'administrateur |
| Outils de l'assistant | rôle Guardian du compte (`kb`, `mcp`, `media`, `missions` seulement) | unitaires (lot G) |

Rôles : `chat` = propriétaire (portail `proprietaire`) ; tout autre rôle `chat-…` → portail `utilisateur` (jamais
`proprietaire`, même par configuration). Un rôle de compte ne peut pas porter `write`, `exec`, `net`.

## 3. Modèle de menaces

| Menace | Défense | Résultat |
|---|---|---|
| Un compte lit les documents/bases d'un autre | bases par rôle ; liens d'extraits signés avec le rôle ; documents temporaires par compte | bloqué |
| Usurpation par en-tête forgé (navigateur → Open WebUI) | Open WebUI remplace l'en-tête par le sien | bloqué (u1 reste `utilisateur`) |
| Usurpation directe de l'adaptateur | clé d'adaptateur **et** jeton signé ; alg none, autre secret, signature recopiée, expiré, durée > 1 h, émetteur local, compte inconnu | 11/11 refusés |
| Rejeu d'un jeton authentique (300 s) | n'apporte que les droits de ce compte ; exige aussi la clé de l'adaptateur | rejeu de u1 vers beta → 403 |
| Rejeu d'un code de portail | supprimé au premier essai | 401 |
| Vol de session portail par une autre origine (CSRF) | SameSite=Strict, Origin, jeton CSRF, JSON obligatoire | 403 |
| Compte retiré de `[chat.users]` garde un accès portail | **nouveau** : l'adaptateur révoque les sessions du pont de ce `sub` au premier jeton refusé ; `fygo ui-logout --compte SUB` | sessions révoquées (2 → 0) |
| Compte supprimé dans Open WebUI | Open WebUI refuse son jeton (401) ; sessions portail : `fygo ui-logout --compte SUB` | 4 sessions révoquées par la commande |
| Identité désactivée (retour arrière) mais sessions du pont encore ouvertes | **nouveau** : une session du pont n'est valable qu'avec `identity = "jwt"` et un rôle encore présent | unitaires |
| Un `utilisateur` lit les objectifs de mission de tous (tableau de bord, surveillance) | **nouveau** : `supervision.lire` | 403 |
| Un compte change son courriel pour celui d'un autre (correspondance par courriel) | Open WebUI 0.13.3 ignore le courriel dans la mise à jour du profil | courriel inchangé |

**Risques résiduels (acceptés, documentés) :**
1. Un **administrateur d'Open WebUI** voit les fichiers et conversations de tous, et la **clé de l'adaptateur**
   (`/api/v1/configs/export`). Il ne voit pas le secret d'identité (vérifié sur 5 routes de configuration) : il ne peut
   donc pas se faire passer pour un autre compte auprès de FYGO. → Ne nommer administrateur que le propriétaire.
2. Les liens de renvoi de documents temporaires sont des liens **porteurs** (signés, 24 h) : quiconque reçoit le lien et
   joint 127.0.0.1 peut lire le passage. Limité à la machine locale.
3. Suppression d'un compte Open WebUI : ses sessions de portail restent valables jusqu'à expiration (4 h) tant que
   `fygo ui-logout --compte SUB` n'est pas passé — à inscrire dans la procédure de suppression.
4. La correspondance compte → rôle se fait par **courriel** (signé par Open WebUI) ; si un administrateur d'Open WebUI
   change le courriel d'un compte, il change son rôle FYGO. Évolution possible : correspondance par `sub`.
5. La page d'accueil du portail n'affiche pas « réservé » pour les entrées d'administration (les autres pages oui) ; les
   API refusent de toute façon.

## 4. Tests unitaires

`tests/test_v023_identite.py` (20 tests, dont 7 nouveaux en V0.24) et `tests/test_chat_identity.py` : révocation par
compte (pas de joker SQL), révocation automatique sur jeton authentique d'un compte retiré, aucune révocation sur jeton
forgé, session du pont invalide si rôle retiré ou identité désactivée (sessions de la ligne de commande inchangées),
étiquette non injectable, entrée de base interdite refusée avant `/portail`, vues d'ensemble refusées au rôle
`utilisateur`. Suite complète : **1171 tests OK** (5 ignorés) avant le dernier correctif ; identité : 33/33 après.

## 5. Essai réel isolé (26/11, ≈ 20 h 50 – 21 h 05)

- **Montage** (`evals/v024_essai_identite.sh`) : Open WebUI d'essai `ghcr.io/open-webui/open-webui:v0.13.3-slim` (même
  image que la production) sur :8088, identité signée activée ; adaptateur d'essai :8097 et portail d'essai :8098 depuis
  une extraction figée de la branche (`scripts/essai.py`), `identity = "jwt"`, `auth = "session"` ; **faux serveur de
  modèles** :8089 (`evals/v024_faux_llm.py`, aucune utilisation du GPU) ; base FYGO neuve (pas de copie de la
  production) avec trois bases fictives `alpha`, `beta`, `gamma`. Comptes : `essai-admin` (rôle `chat`),
  `essai-u1` (`chat-lecteur` → alpha), `essai-u2` (`chat-equipe` → beta, missions). Aucun compte du propriétaire utilisé.
- **Pilote** : `evals/v024_identite_essai.py preparer | tester | apres-revocation`.
- **Résultats bruts** : `evals/data_v024/identite-essai.json` — **70/70 OK** (secrets, codes et jetons masqués).
- **Constat corrigé pendant l'essai** : `/portail` (et le chemin des documents) répondait même sur une entrée de
  sélecteur d'une base interdite (`fygo-rag:beta` pour u1) — pas de fuite de données, mais contrôle mal ordonné. Corrigé
  (74a7a8f) : la base de l'entrée est vérifiée avant tout chemin spécial ; rejoué : 403.
- **Non testé en réel** : missions réelles par compte (exigent un modèle), images, outils MCP par compte (couverts par les
  tests unitaires du lot G) ; surcoût de vérification (non mesuré dans cet essai).
- L'essai est supprimé (`nettoyer` : unités, conteneur, données, dossier). Services de production vérifiés actifs.

## 6. Procédure d'activation (NON exécutée — décision du propriétaire)

1. Fusionner la branche après relecture ; `python3 -m unittest discover -s tests -t .`.
2. Décider comptes, rôles, bases (`[knowledge.access]` explicite), missions oui/non (cf. MULTI-UTILISATEURS.md § 3).
3. `fygo.toml` : `[chat] identity = "jwt"`, `[chat.users]`, rôles ; `[ui] auth = "session"` (et `actions = true` si
   les dépôts web sont voulus) ; `systemctl --user restart fygo-chat-adapter fygo-ui`.
4. Drop-in `~/.config/systemd/user/fygo-chat.service.d/identite.conf` : `Environment=FYGO_CHAT_IDENTITY=1`
   (facultatif : `FYGO_CHAT_NAV=1`, bandeau) ; `systemctl --user daemon-reload && systemctl --user restart fygo-chat`.
5. Créer les comptes dans l'administration d'Open WebUI (rôle `user`, inscriptions fermées) ; droits de lecture des
   fiches de modèle par compte ou groupe.
6. Valider en rejouant `evals/v024_identite_essai.py` adapté aux comptes réels, avant d'ouvrir à quiconque.
7. Supprimer un compte : Open WebUI (administration) **puis** `python3 -m fygo ui-logout --compte <sub>`.

## 7. Retour arrière

`[chat] identity = "off"`, `[ui] auth = "off"` (ou retirer la clé), retirer `identite.conf`, redémarrer `fygo-chat`,
`fygo-chat-adapter`, `fygo-ui`. Effet immédiat : toutes les sessions du pont deviennent invalides (contrôle V0.24) ; les
sessions de la ligne de commande restent révocables par `fygo ui-logout --all`. Les comptes Open WebUI restent mais
n'ont plus accès à FYGO sans droit sur les modèles. Code : revenir au commit de production (`git revert` des commits du
chantier E).
