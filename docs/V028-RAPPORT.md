# V0.28 — Alpha « une seule plateforme » : rapport (27/11/2026)

Branche `v028` du clone `~/experiments/fygo-v028`, partie de `main` 3e40689. **Rien n'est activé en production.**
Budget : environ 120 appels, 0 sous-agent ; une seule validation complète finale. Journal d'étapes : `docs/V028-SUIVI.md`.

## 1. Ce qui a été livré

| Étape | Contenu | Fichiers |
|---|---|---|
| E1 | Accueil du portail à 4 actions (Poser une question, Ajouter des documents, Lancer une mission, Voir l'état), navigation réduite (Assistant, Documents, Missions, Aide, Administration), bloc **Administration** regroupant Tableau de bord, Surveillance, Signalements, Modèles, Observatoire, Outils, Sécurité, À propos. Bandeau d'Open WebUI réduit (Accueil, Mes documents, Mes missions, État, Aide, `/signaler`), suggestions orientées métier | `fygo/portal.html`, `scripts/openwebui.sh` |
| E2 | Sélecteur simplifié derrière `FYGO_CHAT_MODELES=simple` : **FYGO** (modèle rapide, inchangé), **FYGO approfondi** (qwen3.6-35b-a3b, même parcours rc5), **FYGO sans documents**. Les autres identifiants restent acceptés | `chat/adapter.py` |
| E3 | Messages de refus (fichier, image « en essai ») et de mission en langage courant ; motif technique conservé dans le journal ; identifiants P-… retirés ; test des termes interdits | `chat/messages.py`, `chat/assistant.py`, `chat/livrables_chat.py` |
| E4 | `/signaler` dans le chat (date, origine, compte, version, description ; **jamais la conversation**), pages Signaler, Signalements, Aide ; permission `signalement.ecrire` (jamais le rôle `test`) | `fygo/signalement.py`, `fygo/web.py`, `fygo/webauth.py`, `fygo/*.html` |
| E5 | M2-R2 : instantané du tableau de bord partagé 10 s, interrogation suspendue quand l'onglet est masqué | `fygo/dashboard.py`, `fygo/dashboard.html` |
| E6 | Guide utilisateur d'une page (affiché par `/aide`), recette U1–U16, `DEMARRAGE-RAPIDE` corrigé (M8-R3) | `docs/GUIDE-UTILISATEUR.md`, `docs/RECETTE-UTILISATEUR.md` |

**Licence d'Open WebUI (D5)** : le texte de licence n'est pas présent dans l'image locale (`/app` ne contient que
`CHANGELOG.md`, `package.json` et les licences des bibliothèques). La référence reste `docs/LICENSES.md` (fichier `LICENSE`
lu le 17/11 : clause 4, interdiction de retirer ou remplacer la marque au-delà de 50 utilisateurs). La V0.28 **ne touche ni
au logo ni à la mention Open WebUI** ; seuls le nom affiché (`WEBUI_NAME`, déjà en place), le bandeau et les suggestions,
prévus par l'application, sont réglés. L'identité visuelle propre à FYGO porte sur le portail.

## 2. Critères A1–A7 — résultats consolidés (27/11, fin de V0.28)

Légende : **réel** = vérifié sur une instance réelle (essai) ou au navigateur ; **partiel** ; **non réalisé**.

| Critère | Statut | Preuve |
|---|---|---|
| A1 navigation dans les deux sens | **réel (essai)** : chat d'essai :8098 → portail (5 liens du bandeau : Accueil, Mes documents, Mes missions, État, Aide ; « État » ouvre Surveillance) ; portail → chat (carte et lien Assistant), 1280 et 390 px. En production : après activation seulement | `owui-accueil*.png`, `owui-bandeau-vers-etat.png`, `accueil*.png` |
| A2 accueil à 4 actions | **réel** | `accueil.png`, `accueil-mobile.png` |
| A3 messages sans terme technique | **réel pour les messages réécrits** (refus de fichier, d'image, de mission, fichier produit, descriptions du sélecteur) ; **partiel** : le pied rc5 « Sources citées » et la ligne d'outil `_⚙ kb_search…_` restent | `tests/test_v028_alpha.py` |
| A4 FYGO approfondi | **réel (essai)** : servi par qwen3.6 (journal) ; budget ×2,5 essayé et **non retenu** (hypothèse réfutée, `docs/V028-ESSAI-APPROFONDI.md`) ; mode approfondi ×1 : 23/24 automatique, médiane 20,9 s, maximum 106 s. Aucun gain de qualité affirmé (une passe) | `res/approfondi-A.json`, `res/approfondi-B.json` |
| A5 signalement | **réel** | `signalements.png` |
| A6 guide et recette | **réel** (guide, recette) ; U16 : humain | `docs/GUIDE-UTILISATEUR.md`, `docs/RECETTE-UTILISATEUR.md` |
| A7 non-régression | **réel : 31/32 après relecture**, au niveau de la V0.23 (31/32) : 23/24 (`res/essai-v028.json`) + **8/8** (`res/essai-v028-8.json` : D1 juste, trait d'union insécable « Orme‑Bleu » non reconnu par le correcteur ; N1 abstention juste ; M1 mission réellement lancée, n° 34). Seul X3 échoue, comme en production. Suite complète : 1 273 tests OK ; `release-check` du clone 7/11, les KO venant du clone (§ 4) | fichiers de résultats |

**Sélecteur, suggestions, bandeau** (Open WebUI d'essai, compte temporaire, base séparée) : 3 entrées décrites, 5
suggestions, bandeau, logo « OI » et mention « FYGO Chat (Open WebUI) » intacts (clause 4 de la licence v0.13.3, lue
le 27/11 : `LICENSE` d'empreinte 5f1bd74c…). La personnalisation reste dans le cas (i) de la clause : 50 utilisateurs
au plus.

## 3. Défauts trouvés par la vérification réelle (et corrigés)

Les tests unitaires passaient, mais le navigateur a montré deux défauts : la page Signalements lisait mal la réponse de
l'API ; le guide séparait les lignes de suite des puces. Le journal a montré la version absente des signalements, et
l'essai a montré « Sources » dans le message d'un fichier produit. Tous ont été corrigés et revérifiés.

## 4. Validation complète finale

Passage unique dans le clone (27/11, `release-check`) : **suite complète 1 273 tests OK** (1 263 avant la V0.28, plus les
nouveaux tests). Critères **7/11** : les 4 critères KO viennent de l'environnement du clone, pas du code :
- 2 et 7 : dépôt distant `origin` créé par le clonage (il pointe vers le dépôt local de production), et ce rapport, non
  commité au moment du passage ;
- 4 et 5 : base `var/` du clone neuve, sans mission réelle ni score.

Ce passage n'a pas été relancé (pas de passage redondant). Les 11/11 seront vérifiés sur la production après la fusion
(proposition § 6, étape 4).

## 5. Limites restantes

- Interface Open WebUI vue par l'agent **sur une instance d'essai seulement** (:8098) ; en production, après activation.
- La navigation commune des pages secondaires (`ui.js`, 8 entrées V0.24) n'a pas été réduite ; seul l'accueil l'est.
- Aucun compteur ntfy des signalements : le noyau n'a pas de mécanisme ntfy (l'outil `claude-ntfy` sert au développement).
- Sans identité web (`[ui] auth` absent), seul `/signaler` dans le chat permet de signaler ; le formulaire du portail exige une session.
- Les messages techniques du parcours rc5 (« Sources citées », appel d'outil `_⚙ kb_search…`) restent.
- U3, U4, U7, U8, U14, U16 : contrôle humain.
- Ces corrections **ne résolvent pas** les anomalies M1 (réserve du propriétaire) : traitées par M1-C, branche `m1c` (`docs/M1C-RAPPORT.md`).

## 6. Proposition d'activation (à décider par le propriétaire)

1. Sauvegarde vérifiée, étiquette `prod-avant-v028` sur `main`, fusion de `v028` dans `main`.
2. Redémarrer `fygo-ui` (accueil, Aide, Signaler, Signalements, cache du tableau de bord) et `fygo-chat-adapter` (messages,
   `/signaler`). Sans autre réglage, la liste des modèles **ne change pas**.
3. Facultatif, séparément :
   - sélecteur simplifié : drop-in `fygo-chat-adapter.service.d/40-modeles.conf` avec `Environment=FYGO_CHAT_MODELES=simple` ;
   - bandeau : drop-in `fygo-chat.service.d/30-nav.conf` avec `Environment=FYGO_CHAT_NAV=1`, puis redémarrer `fygo-chat`.
     **Attention** : tout redémarrage de `fygo-chat` après la fusion applique aussi les nouvelles suggestions (non
     conditionnées par un réglage).
4. Contrôles : `scripts/health-check.py`, `fygo doctor`, U1, U2, U10, U11 dans Firefox.

**Retour arrière** : `git -C ~/workspace/fygo-os reset --hard prod-avant-v028`, suppression des drop-ins `40-modeles.conf`
et `30-nav.conf`, `systemctl --user daemon-reload`, redémarrage de `fygo-ui`, `fygo-chat-adapter` et `fygo-chat`. Les
signalements déjà enregistrés restent dans le journal (évènements `signalement`), sans effet sur l'ancienne version.
