# Intégration de V0.28 et M1-C en production (27–28/11/2026)

Mission « Intégration V0.28 et M1-C », lancée par le propriétaire (accord explicite). Décision : ADR-083.
**Bêta non lancée.** Aucun composant installé, aucun sous-agent, aucune dépense.

## 1. Déroulé vérifié

| Étape | Fait (vérifié par commande) |
|---|---|
| Reprise | `main` 00c2a94 propre, boîte vide, 5 services actifs, santé VERT ; mission ntfy 3736c8192da4 ouverte |
| Sauvegarde 1 | `~/backups/fygo-full-20261127-235430`, `--verify` **14/14** ; `~/backups/fygo-os-avant-v028.bundle` ; drop-ins dans `~/backups/units-avant-v028/` |
| V0.28 | étiquette `prod-avant-v028` ; `git merge --no-ff v028` → **bf0b080**, 0 conflit |
| Activation | `fygo-chat-adapter.service.d/40-modeles.conf` (`FYGO_CHAT_MODELES=simple`) ; `fygo-chat.service.d/30-nav.conf` (`FYGO_CHAT_NAV=1`) ; redémarrage de `fygo-ui`, `fygo-chat-adapter`, `fygo-chat` (pas `fygo-llm` : ni `fygo.toml` ni `compute.py` modifiés) |
| Budget approfondi | inchangé : `FYGO_CHAT_APPROFONDI_FACTEUR` absent (facteur 1) |
| Contrôles V0.28 | santé VERT ; `/v1/models` : 3 entrées ; portail `/`, `/aide`, `/signaler`, `/signalements`, `/missions`, `/surveillance`, `/import`, `/dashboard` : HTTP 200 ; bandeau `WEBUI_BANNERS` et suggestions présents dans le conteneur, liens vers 127.0.0.1:8090 |
| Chat réel | FYGO (gpt-oss-20b) : 21 s, réponse citée ; FYGO approfondi (qwen3.6) : **à froid > 150 s** (chargement du modèle par le routeur pendant la requête), **à chaud 33 s**, réponse citée |
| Écart M1-C constaté | le contrôle de dérive de M1-C aurait signalé `FYGO_CHAT_MODELES=simple hors profil` (critère 3) ; corrigé **dans le clone** `m1c` (987a00a) : profil à 11 variables, test de liste scindé ; tests ciblés 85/85 ; écart mesuré sur l'unité réelle : **0** |
| Sauvegarde 2 | `--verify` **14/14** ; étiquette `prod-avant-m1c` |
| M1-C | `git merge --no-ff m1c` → **1730497**, 0 conflit ; ETAT.md et rapport de convergence de `main` préservés (diff nul) ; redémarrage de `fygo-chat-adapter` seul (`fygo-ui` n'importe pas `release.py`) |
| Validation finale | **un** passage de `release-check` : **11/11**, 1 285 tests, 0 échec, **0 ignoré** (hors bac à sable : aucun test à justifier) ; profil rc5 conforme ; santé VERT ; `doctor` en ordre |

## 2. Les cinq corrections de M1-C

| Correction | Preuve |
|---|---|
| Appel d'outil identique non réexécuté ; proposition de mission non dupliquée | démonstration réelle en production : 1 demande → **1** évènement de proposition (77 → 78), 0 mission lancée (33 → 33) ; tests du parcours rc5 |
| Plafond de 4 appels par outil | tests du parcours de production (`test_chat_v08`, garde-fous) dans la suite complète |
| Délai des outils lents en rc5 | idem (`test_slow_tool_gets_a_clear_timeout`) |
| Validation des outils de données (fonction désactivée en production) | tests seulement : non démontrable en production tant que la fonction est désactivée |
| Texte des propositions selon le type | réel : « rien n'est lancé tant que vous ne répondez pas **oui** » pour un lancement ; annulation et suspension : tests |

## 3. Interfaces (toutes sur 127.0.0.1, depuis cette machine)

- Chat : http://127.0.0.1:8092 (Open WebUI, sélecteur à 3 entrées, bandeau, suggestions) ;
- Portail : http://127.0.0.1:8090/ — Aide `/aide`, Signaler `/signaler`, Signalements `/signalements`, Missions
  `/missions`, Surveillance `/surveillance`, Import `/import`, Tableau de bord `/dashboard` ;
- Adaptateur (API, clé interne) : 127.0.0.1:8091 — pas une interface utilisateur.

## 4. Tests manuels à faire par le propriétaire (Firefox, 1280 px puis 390 px)

1. **U1** question simple avec « FYGO » : réponse citée, liens d'extraits ouvrables.
2. **U2** « FYGO approfondi » : première question lente (chargement du modèle, plus de 2 min possible), suivantes ~30–50 s.
3. Sélecteur : 3 entrées avec leur description ; anciennes conversations toujours ouvrables.
4. Bandeau : chaque lien ouvre le bon écran du portail ; retour au chat en un clic (**U10**, A1 8092 → 8090).
5. Les 5 suggestions d'accueil ; mentions et logo Open WebUI intacts.
6. **U11** `/signaler <texte>` dans le chat, puis vérifier l'entrée dans `/signalements`.
7. **U3, U4, U7, U8** : document joint, PDF numérisé, Word/PDF/PowerPoint, `/web …`.
8. **C4 / U5** : ouvrir un fichier Excel produit dans un vrai tableur, vérifier les totaux.
9. **U9** (facultatif) : mission en plusieurs étapes, répondre « oui », suivre au portail.
10. **U14** le lendemain (reprise d'une conversation) ; **U16** avis d'ensemble.

## 5. Limitations présentes

- Mode approfondi : premier appel à froid très lent (garder chaud ne maintient que gpt-oss-20b) ; budget de 18/26 s
  conservé, donc au plus une recherche et pas de revérification (`docs/V028-ESSAI-APPROFONDI.md`) ; non mesuré par mode (D2 : bêta).
- Portail sans authentification ; identité par compte désactivée ; `/signaler` du chat seul moyen de signaler sans session.
- Outils de données, mémoire du chat, édition d'image depuis le chat : désactivés. Creative : expérimental.
- Messages techniques rc5 visibles (« Sources citées », `_⚙ kb_search…_`).
- fygo-docs contient des documents périmés (M8-R1) : une réponse peut citer une procédure ancienne (constaté : réponse sur
  la sauvegarde fondée sur `ROLLBACK.md`). Pas de réindexation avant L6.
- `tests/test_v020_resilience.py` lit une copie de la base de surveillance (jeu figé à faire) ; parcours de base gardé comme repli nommé.
- Aucune copie hors machine (L7).

## 6. Retour arrière

- Fonctions : supprimer `40-modeles.conf` et/ou `30-nav.conf`, `systemctl --user daemon-reload`, redémarrer le service
  concerné (le profil `chat/profil.py` signalera alors une dérive : revenir aussi sur M1-C ou ajuster le profil).
- M1-C : `git revert -m 1 1730497`, redémarrer `fygo-chat-adapter`.
- V0.28 : `git revert -m 1 bf0b080`, redémarrer `fygo-ui`, `fygo-chat-adapter`, `fygo-chat`.
- Dernier recours sans commit postérieur : `git reset --hard prod-avant-v028` ; restauration complète :
  `docs/V024-SECURITE-RESILIENCE.md` § 3 avec `~/backups/fygo-full-20261127-235430`.
