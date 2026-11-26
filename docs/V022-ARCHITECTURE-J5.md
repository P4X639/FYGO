# V0.22 — Jalon J5 : porte d'entrée unique, identité et isolation par compte (étude, RIEN n'est activé)

Statut : **étude**, aucune modification de production. Les éléments marqués « vérifié » ont été constatés sur la machine
le 26/11/2026. Ceux marqués « à vérifier » sont des hypothèses à confirmer en essai avant toute décision.

## 1. Existant (vérifié)

| Surface | Adresse | Identité aujourd'hui | Ce qu'elle porte |
|---|---|---|---|
| Open WebUI 0.13.3-slim (`fygo-chat`) | 127.0.0.1:8092 | comptes Open WebUI (inscription fermée) | conversations, pièces jointes, sélecteur de modèles, historique |
| Adaptateur FYGO (`fygo-chat-adapter`) | 127.0.0.1:8091 | clé partagée `var/chat-adapter-key` ; identité par compte **préparée**, non activée (`[chat] identity = "jwt"`, lot G) | RAG, palier 5, documents, web, propositions de mission |
| Portail FYGO (`fygo-ui`) | 127.0.0.1:8090 | `[ui] auth` absent = `off` (boucle locale seulement) ; mode `session` prêt (`fygo/webauth.py` : code à usage unique en ligne de commande, cookie HttpOnly SameSite=Strict, CSRF, rôles, expiration) | missions, bases (`/import`), modèles, compétences, Observatoire, Surveillance, Efficacité, paramètres |
| Routeur de modèles (`fygo-llm`) | 127.0.0.1:8080 | clé `var/llm-api-key` | inférence |

**Ce qui est déjà cloisonné par compte** (docs/MULTI-UTILISATEURS.md, tests `tests/test_chat_identity.py`) :

- les bases, par `[chat.users]` → rôle → `[knowledge.access]` ;
- les liens d'extraits (signature liée au rôle) ;
- les outils ;
- les propositions de mission et d'image ;
- l'état des missions.

**Ce qui ne l'est pas encore :**

- le portail : un seul niveau, local, sans compte ;
- les documents temporaires du chat : sans `identity = "jwt"`, tous les comptes partagent l'identité de l'adaptateur. Le
  cloisonnement des fichiers est alors celui d'Open WebUI (constat de la V0.21).

Open WebUI 0.13.3 prend en charge, dans `env.py` et `config.py` de l'image installée (vérifié) :

- `WEBUI_AUTH_TRUSTED_EMAIL_HEADER` (identité fournie par un mandataire de confiance) ;
- OAuth / OIDC (`OPENID_PROVIDER_URL`, `ENABLE_OAUTH_SIGNUP`).

## 2. Exigences

1. **Une seule porte d'entrée** vers : chat, missions, bases, modèles, compétences, Observatoire, Surveillance,
   paramètres.
2. **Une seule identité**, propagée à chaque service. Les droits restent appliqués côté serveur, jamais par
   l'interface.
3. **Ne pas réécrire ce qu'Open WebUI fait déjà** : conversations, pièces jointes, comptes, sélecteur.
4. **Boucle locale**, aucun service exposé, aucune dépendance externe nouvelle sans accord, retour arrière simple.

## 3. Architectures possibles

### A — Portail FYGO comme sommaire, identités séparées (coût minimal)

- **Principe.**
  - Le portail :8090 devient la page d'accueil, avec une barre de navigation commune.
  - Le chat s'ouvre dans Open WebUI :8092 (lien, pas d'iframe).
  - Le chat renvoie vers le portail par un lien dans la bannière d'Open WebUI (`WEBUI_BANNERS`, à vérifier) et dans les
    réponses : liens d'extraits, « mission lancée ».
- **Identité.** Deux mécanismes inchangés : comptes Open WebUI d'un côté, `[ui] auth = "session"` de l'autre.
- **Avantages.** Quelques heures de travail. Aucun composant nouveau. Retour arrière par un `git revert`.
- **Risques et limites.**
  - Deux connexions.
  - Pas d'isolation par compte dans le portail.
  - Pour un propriétaire seul, c'est acceptable ; pour plusieurs comptes, non.
- **Coût de migration.** Faible.

### B — Open WebUI comme porte d'entrée, FYGO derrière (identité Open WebUI)

- **Principe.**
  - Tout part d'Open WebUI.
  - Les fonctions FYGO apparaissent comme des « modèles » (déjà fait : fygo-assistant, fygo-rag:*) et comme des outils ou
    commandes du chat (missions, bases).
  - Les pages de supervision restent dans le portail, ouvertes par lien.
  - L'identité d'Open WebUI est transmise par le jeton signé déjà prêt (lot G) à l'adaptateur **et** au portail. Le
    portail apprend à vérifier le même jeton, ou un jeton de session dérivé.
- **Avantages.**
  - Une seule connexion.
  - Réutilise les comptes, l'historique et les fichiers d'Open WebUI.
  - L'isolation par compte de l'adaptateur existe déjà, avec 11 tests.
- **Risques et limites.**
  - Le portail dépend d'Open WebUI pour l'authentification.
  - Les pages riches (Observatoire, Surveillance) ne s'intègrent pas dans Open WebUI sans fonctions personnalisées, ce
    qu'on veut éviter.
  - Le jeton n'est envoyé qu'aux appels de modèles, pas à la navigation vers :8090 : il faut un pont de connexion
    (lien signé à usage unique produit par l'adaptateur). C'est du code nouveau, sensible.
- **Coût de migration.** Moyen.
  - Activer `identity = "jwt"` et `[chat.users]`.
  - Écrire le pont adaptateur → portail.
  - Faire la validation réelle à deux comptes prévue en docs/MULTI-UTILISATEURS.md § 6.

### C — Mandataire local unique sur une même origine, portail fournisseur d'identité

- **Principe.**
  - Un mandataire HTTP local, par exemple `fygo/web.py` étendu ou un petit service Python, sans nouvelle dépendance,
    sert `127.0.0.1:8090/` (portail) et `127.0.0.1:8090/chat/` (Open WebUI en mandataire inverse, WebSocket compris).
  - Le portail authentifie (mode `session`) et ajoute `X-FYGO-User-Email` vers Open WebUI
    (`WEBUI_AUTH_TRUSTED_EMAIL_HEADER`), puis l'en-tête d'identité vers l'adaptateur.
- **Avantages.**
  - Une seule origine : cookies, CSRF et liens cohérents.
  - Une seule connexion.
  - FYGO maîtrise l'identité, et Open WebUI ne voit que l'adresse.
- **Risques et limites.**
  - Le mandataire inverse avec WebSocket et téléversements de 20 Mio est à écrire et à durcir.
  - **L'en-tête de confiance est dangereux si :8092 reste joignable directement.** N'importe quel processus local pourrait
    forger l'en-tête. Il faut que le conteneur n'écoute plus que pour le mandataire (réseau pasta dédié, à vérifier).
  - Les mises à jour d'Open WebUI peuvent changer ses chemins (sous-chemin `/chat/` : à vérifier ; un port séparé derrière
    le même mandataire est plus sûr).
- **Coût de migration.** Élevé : mandataire, durcissement réseau, tests de sécurité, migration des comptes.

### D — Fournisseur OIDC local (Authelia, Keycloak, Authentik…)

- **Principe.** Un fournisseur OIDC local. Open WebUI le consomme en OIDC (pris en charge), le portail et l'adaptateur
  valident ses jetons.
- **Avantages.** Standard, multi-applications, prêt pour plusieurs comptes et pour l'authentification à deux facteurs.
- **Risques et limites.**
  - **Nouveau composant externe**, à télécharger et installer sur accord, et à maintenir (base, mises à jour).
  - Surdimensionné pour un propriétaire seul.
  - Surface d'attaque supplémentaire.
- **Coût de migration.** Élevé.

## 4. Comparaison

| Critère | A | B | C | D |
|---|---|---|---|---|
| Connexions pour l'utilisateur | 2 | 1 (+ pont) | 1 | 1 |
| Isolation par compte dans le portail | non | oui (pont) | oui | oui |
| Duplication d'Open WebUI | aucune | aucune | aucune | aucune |
| Composant nouveau | aucun | aucun | mandataire (code FYGO) | fournisseur OIDC externe |
| Risque principal | deux identités | pont de connexion | en-tête de confiance forgeable | exploitation d'un service de plus |
| Coût | faible | moyen | élevé | élevé |
| Retour arrière | trivial | simple (désactiver `jwt`) | moyen | moyen |

## 5. Recommandation

**Faire A tout de suite, puis B ; garder C pour plus tard ; écompte-tiers D tant qu'il n'y a qu'un propriétaire.**

1. **J5-a, sans risque.**
   - Barre de navigation commune dans le portail : Chat ↗, Missions, Bases, Modèles, Compétences, Observatoire,
     Surveillance, Paramètres.
   - Lien de retour dans Open WebUI.
   - Le guide de démarrage rapide (docs/DEMARRAGE-RAPIDE.md) part déjà de cette carte.
2. **J5-b, décision du propriétaire.**
   - Activer `[chat] identity = "jwt"` avec un compte propriétaire et un compte d'essai.
   - Faire la validation réelle à deux comptes (MULTI-UTILISATEURS § 6).
   - Ajouter le cloisonnement des documents temporaires par `sub`.
   - Écrire le pont de connexion vers le portail (lien signé à usage unique, 60 s, rôle du compte), avec ses tests de
     sécurité.
3. **J5-c, plus tard.** Le mandataire sur une seule origine, seulement si l'usage à plusieurs comptes devient réel.

## 6. Points à vérifier en essai avant J5-b

- `WEBUI_BANNERS` ou un équivalent permet-il un lien permanent vers le portail ?
- L'en-tête JWT est-il envoyé pour **tous** les appels d'Open WebUI vers l'adaptateur, y compris `/process`, le titre et
  la génération de tâches ?
- Les fichiers d'un compte sont-ils invisibles pour un autre compte `user`, dans l'interface et dans l'API
  (`/api/v1/files`) ?
- Que se passe-t-il quand un compte est supprimé dans Open WebUI alors qu'il figure encore dans `[chat.users]` ?
