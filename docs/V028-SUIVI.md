# V0.28 — journal d'étapes (reprise après interruption)

Clone `~/experiments/fygo-v028`, branche `v028`, partie de `main` 3e40689. Production intouchée. Budget : 120 appels, 0 sous-agent,
une seule validation complète finale. Reprendre à la première étape non cochée ; chaque étape = un commit.

- [x] E1 Identité et navigation : licence Open WebUI lue ; bandeau réduit ; suggestions métier ; accueil du portail à 4 actions ; Administration regroupée
- [x] E2 Sélecteur simplifié (M6-R1) et entrée « FYGO approfondi » (A4)
- [x] E3 Messages compréhensibles (A3, M6-R4, R9, R13) + test des termes interdits
- [x] E4 Signalement `/signaler` + page Signalements (A5)
- [x] E5 Tableau de bord : cache maîtrisé + pause onglet masqué (M2-R2), mesure avant/après
- [x] E6 Guide utilisateur + recette U1–U16 (A6)
- [x] E7 Vérification : instance d'essai, captures, contrôle du modèle approfondi, 32 parcours, suite complète (A7)
- [x] E8 Rapport, proposition d'activation, ETAT.md, ntfy
  - E1 fait : licence Open WebUI = clause 4 (marque conservée ; seul WEBUI_NAME, prévu, est réglé ; logo intact) — texte non présent dans l'image, référence docs/LICENSES.md (lu le 17/11). Pages /aide, /signaler, /signalements à créer (E4, E6).
  - E2 fait : FYGO_CHAT_MODELES=simple (désactivé par défaut) → FYGO / FYGO approfondi (fygo-assistant/qwen3.6, parcours rc5 : experimental.py:772) / FYGO sans documents (fygo-fast, modèle des tâches d'Open WebUI). Identifiants masqués toujours acceptés. Vérification du modèle servi : E7.
  - E3 fait : chat/messages.py (refus de fichier, refus d'image « en essai », échec de mission) ; motifs techniques conservés dans les évènements (chat_livrable, chat_media_refused, chat_mission_erreur) ; identifiants P-… retirés des messages de mission ; test des termes interdits.
  - E4 fait : /signaler (chat, sans conversation), pages /signaler, /signalements, /aide ; POST /api/signalement (session + permission signalement.ecrire, jamais le rôle test) ; GET /api/signalements (supervision.lire). Compteur ntfy : NON fait — aucun mécanisme ntfy dans le noyau (claude-ntfy est un outil de développement) : limite consignée. Guide (E6) rédigé.
  - E5 fait : cache partagé 10 s (fygo/dashboard.py cached_snapshot), page en pause onglet masqué. Avant (production) : 0,70 / 0,96 / 0,81 s par appel. Après : mesure en E7.
  - E7 fait : 24 scénarios sur l'essai 21/24 auto, 23/24 après relecture (prod 22/24 + 1 partiel) ; A4 vérifié au journal ; captures après rendu. Reste : validation complète finale, puis E8.
  - E8 fait : rapport docs/V028-RAPPORT.md ; release-check du clone 7/11 (4 KO d'environnement), tests 1 273 OK.

## Mission autonome « Convergence V1.0 » (propriétaire, 27/11, jusqu'à minuit)

Étapes : 1. clôture V0.28 (mesures du mode approfondi, 8 scénarios restants, Open WebUI d'essai, nettoyage) ;
2. M1-C (R1, R2, R3, R4, R7) dans un clone dédié ; 3. validation M1-C ; 4. préparation de la bêta (jeu 14), si le temps le permet.
Interdits : fusion vers main, production, services, bases de production, installation, dépôt distant, sous-agent.
Point de reprise : la première étape non cochée ci-dessous.
- [x] Open WebUI d'essai : bandeau, sélecteur, suggestions, mobile, navigation (captures owui-*.png) ; licence clause 4 lue (v0.13.3)
- [x] Mesure du mode approfondi : ×2,5 non retenu (docs/V028-ESSAI-APPROFONDI.md)
- [x] 8 scénarios restants : 8/8 après relecture (31/32 au total)
- [x] Nettoyage, rapport V0.28 consolidé (eb7dd55), ntfy « étape »
- [ ] M1-C
- [ ] Préparation de la bêta (jeu 14)
