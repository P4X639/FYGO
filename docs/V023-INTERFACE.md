# Interface unifiée portail ↔ chat — V0.24, chantier E (interface CANDIDATE, non mise en service)

État au 26/11/2026 : développé, vu en réel sur l'essai isolé (captures ci-dessous), **non activé en production**. Nom
« FYGO OS », couleurs et typographie inchangés (mêmes jetons CSS clair/sombre).

## 1. Principe

- **Une seule navigation, huit entrées, même ordre partout** : Assistant · Documents et bases · Missions et agents ·
  Outils et compétences · Modèles · Observatoire IA · Surveillance · Administration. Pages secondaires à côté : Portail,
  Tableau de bord, À propos.
- **État affiché sur chaque entrée**, lu dans le registre vérifié du portail (`/api/portal`, service principal de
  l'entrée) : opérationnel, expérimental, désactivé, indisponible, prévu. Rien n'est écrit en dur. L'état « simulé » est
  prévu dans l'affichage, mais aucun des huit services n'est marqué simulé dans le registre : il n'apparaît donc pas.
- **Droits** : avec l'identité web, les entrées Observatoire IA, Surveillance et Administration sont marquées
  « réservé » et désactivées pour un compte sans `supervision.lire` (l'API refuse de toute façon).
- **Sans dupliquer Open WebUI** : le chat reste Open WebUI. Côté chat, un **bandeau** d'information natif
  d'Open WebUI (`WEBUI_BANNERS`, facultatif : `FYGO_CHAT_NAV=1` dans `scripts/openwebui.sh`) renvoie vers les mêmes
  entrées du portail et rappelle `/portail` pour se connecter avec son compte.

Fichiers : `fygo/static/ui.js` (navigation des pages Missions, Documents, Labo, Surveillance, Connexion),
`fygo/static/ui.css`, `fygo/portal.html` (accès rapides de l'accueil), `scripts/openwebui.sh` (bandeau).

## 2. Captures (interface réelle de l'essai, Firefox sans affichage, 26/11)

Dossier `docs/captures-v024/` — produites par `evals/v024_captures.py` à partir de vraies sessions (`/portail` dans
Open WebUI → lien à usage unique → session du portail).

| Vue | Ordinateur (1366 px) | Mobile (390 px) |
|---|---|---|
| Accueil du portail (administrateur) | `portail-admin-ordinateur.png` | `portail-admin-mobile.png` |
| Documents et bases, administrateur (3 bases) | `documents-admin-ordinateur.png` | `documents-admin-mobile.png` |
| Documents et bases, compte u1 (1 base, 3 entrées « réservé ») | `documents-u1-ordinateur.png` | `documents-u1-mobile.png` |
| Chat avec bandeau, administrateur | `chat-admin-ordinateur.png` | `chat-admin-mobile.png` |
| Chat avec bandeau, compte u1 | `chat-u1-ordinateur.png` | `chat-u1-mobile.png` |

Constats : à 390 px la navigation passe sur deux colonnes, sans défilement horizontal ; les états restent lisibles.
Le bandeau d'Open WebUI s'affiche en haut de la conversation et se ferme d'un clic.

## 3. Limites connues

- L'entrée « Assistant » pointe vers l'adresse du service `fygo-chat` du registre (production :8092) ; dans l'essai, le
  registre sondait la production, d'où un lien vers :8092 et non :8088.
- La page d'accueil du portail n'a pas d'information de session : elle n'affiche pas « réservé » (les autres pages oui).
- Le bandeau du chat est statique : il ne montre pas l'état des fonctions (il renvoie au portail qui l'affiche).
- `/api/portal` est appelé une fois par page pour les états (coût non mesuré ; l'accueil l'appelait déjà).

## 4. Mise en service (proposée, non décidée)

Fusion de la branche ; bandeau : `FYGO_CHAT_NAV=1` dans l'environnement de `fygo-chat` puis redémarrage. Retour arrière :
retirer la variable ; `git revert` des fichiers listés au § 1.
