# Mission du soir, 19/11/2026 : intégration, autonomie et fiabilité (branche `v09`)

## 1. Résumé exécutif

- **Production inchangée** : `main` à ff4b9e3, fygo-ui et fygo-chat-adapter sur les mêmes processus depuis 16 h 21,
  santé VERT, identification par compte non activée.
- **Point de restauration** : `~/backups/fygo-full-20261119-195541`, vérifié 14/14 ; étiquette `avant-soiree-2026-11-19`.
- **Branche `v09`** (clone `~/experiments/fygo-v09`) : `main`, plus `portail`, `fix-annulation`, `donnees` et `fiabilite`.
  **423 tests** passent (321 sur `main`).
- **Aperçu** : http://127.0.0.1:8097/ (instance d'essai isolée, copie de la base, lecture seule).

## 2. Ce qui est développé, par niveau de preuve

| Élément | Statut |
|---|---|
| Instances d'essai isolées (`scripts/essai.py`) : correction de la panne de l'aperçu | **Développé et testé** (4 tests ; panne reproduite puis évitée) |
| Défenses permanentes de fygo-ui : en-tête Host (rebinding DNS), Origin, en-têtes de sécurité | **Développé et testé** (tests de refus ; mutations détectées) |
| Identité web : sessions, rôles proprietaire / utilisateur / test, anti-falsification, expiration, révocation, refus journalisés | **Développé et testé** (19 tests, 5 mutations détectées, parcours complet dans Firefox avec le rôle utilisateur) ; **désactivée par défaut** |
| Console des missions `/missions` : liste, progression, durée, étapes, actions, erreurs, relecture, fichiers produits, chronologie | **Développé et testé** (API et Firefox, sur copie de la base) |
| Annulation, reprise et lancement depuis la console (même moteur, systemd, verrou, confirmations) | **Développé, testé par tests unitaires** ; non exercé sur une vraie mission (exige l'identité web) |
| Documents `/import` en lecture seule : bases, documents et sources, analyse préalable, doublons dans la boîte, aperçu | **Développé et testé** |
| Portail : actions principales, dépendances, état « indisponible », prérequis, navigation commune | **Développé et testé** (12 tests du portail) |
| Correctif d'annulation pendant la relecture (branche `fix-annulation`) | **Développé et testé** (2 tests qui échouent sans lui) |
| Assistant d'analyse de données `fygo data` | **Prototype expérimental testé** (57 tests, démonstration recoupée par awk et SQLite) |
| Contrôle automatique de l'Assistant corrigé (renvois complets journalisés, abstentions, typographie) | **Développé et testé** |
| Tour de conclusion « aplati » de l'Assistant | **Développé, non validé** (désactivé ; un seul passage) |
| Banc de concurrence `--mix` | **Développé et mesuré** |
| Propositions A, C, D, E (docs/PROPOSITIONS-V09.md) | **Propositions** |
| Déployé en production ce soir | **Rien** |

## 3. Démonstration

- Aperçu : http://127.0.0.1:8097/ → « Actions principales » → Console des missions (cliquer une mission), Documents
  (cliquer une base).
- Captures : `var/reports/captures-v09/` (bureau et 390 px, sans identité ; `session-missions.png` avec identité).
- Données : `python3 -m fygo data profile FICHIER` (racines de docspace), `data groupby`, `data report`, `data verify`.

## 4. Avant / après, qualité et performance

**Assistant, jeu n° 3 (35 questions)** : le contrôle automatique d'origine se trompait. Le journal tronque la sortie de
`kb_search` à 500 caractères (fygo/guardian.py), alors que chaque extrait en compte jusqu'à 1 500 : tout renvoi au-delà du
premier extrait était compté invalide.

| | Contrôle d'origine | Contrôle corrigé |
|---|---|---|
| Production (17 h 54) | 7 | **9** (12 à 13 sur un second passage) |
| P1–P4 + libellés | 18 | **29 à 30** (deux passages) |

- Re-notation recalculée de mon côté : 9 et 30, le sous-agent annonçait 9 et 29.
- Chaque correction seule (un passage par configuration) : libellés 16, P1 11, P2 15, P3 15, P4 10. **Le bruit entre deux
  passages (environ ±4) est du même ordre que ces écarts** : aucune contribution isolée n'est établie.
- Seul le paquet complet fait une différence nette, et P4 seul dégrade le résultat.
- Hallucinations relues sur les questions sans réponse : 0 dans toutes les configurations.

**Pourquoi des réponses restent fausses alors que l'information existe** (docs/FIABILITE-ASSISTANT.md, branche `fiabilite`) :
1. Mauvaise base interrogée, ou aucune recherche : 10 échecs de production sur 28. Une fois la bonne base interrogée,
   **aucun document n'est introuvable**.
2. Le dernier tour sans outil rend un **texte vide** (8 fois sur 8 en production) : le modèle raisonne puis s'arrête sans
   contenu. La cause exacte reste à établir. P1 la contourne en grande partie.
3. Réponses justes sans renvoi exploitable : 14 échecs.
4. Restes réels avec P1–P4 : réponse incomplète, abstention à tort, signal P2 non déclenché (« argparse », « logging »),
   confusion entre l'adaptateur (8091) et l'interface (8092), absence de demande de précision.

**Modèles** (docs/MODELES-V09.md) : deux requêtes sur deux modèles différents n'attendent plus (premier jeton 0,14 s,
contre 2,3 à 3,3 s sur un même modèle). En contrepartie, chaque génération ralentit d'environ 30 %.

## 5. Services et sécurité

- Production : fygo-llm, fygo-ui, fygo-chat-adapter, fygo-chat, fygo-search actifs ; minuteries actives sauf fygo-watch
  (installée, désactivée) ; 0 mission en cours.
- Essais : `portail` (:8098, aperçu d'avant) et `v09` (:8097), isolés, PID vérifiés. Port :8094 libre.
- **Constats sur la production, non corrigés** faute de redémarrage autorisé (docs/SECURITE-WEB.md) :
  - A1 : lancement de mission sans identité par tout compte local ;
  - A2 : pas de contrôle de l'en-tête Host (rebinding DNS depuis une page web) ;
  - A3 : lectures ouvertes à tout compte local ;
  - A4 : missions lancées par l'interface exécutées dans son processus.

## 6. Régressions et limites

- Mode identité : les pages du tableau de bord et de la veille n'envoient pas vers la connexion en cas de 401 (seules
  Missions, Documents et Connexion le font). `health-check` et `release-check` ont été adaptés (sinon santé rouge à tort).
- `/` reste le portail ; l'ancienne page est sous `/supervision` (inchangé depuis la branche `portail`).
- `fygo data profile --format md` sort du JSON. XLSX récents non essayés. Tout est chargé en mémoire.
- Dépôt de fichiers depuis le navigateur : non développé (exige l'identité web).
- Re-notation de l'Assistant : un seul jeu de 35 questions, variabilité importante entre passages.
- Le réglage `[ui] auth = "session"` n'a pas d'effet sur Open WebUI, qui garde ses propres comptes.

## 7. Prêt à déployer (après votre accord)

| Lot | Effet en production | Redémarrage |
|---|---|---|
| `fix-annulation` | annulation appliquée aussi pendant la relecture | aucun (prochaine mission) |
| Défenses Host, Origin et en-têtes (`v09`, mode « off ») | corrige A2 ; rien d'autre ne change | fygo-ui |
| Portail, console des missions et documents en lecture seule (`v09`, mode « off ») | nouvelles pages ; actions désactivées | fygo-ui |
| Contrôle automatique corrigé et journal `llm` enrichi | mesures fiables | fygo-chat-adapter (journal) |
| Palier 5 (P1–P4 + libellés) | 29 à 30/35 contre 9 à 13 | fygo-chat-adapter |

Non prêts : identité web en production (à activer en votre présence), tour aplati, `fygo data` dans le chat.

## 8. Décisions qui vous reviennent

1. Fusion de `v09` dans `main` et redémarrage de **fygo-ui** seul : portail, missions, documents, défenses Host et Origin.
2. Palier 5 : activation en production (redémarrage de fygo-chat-adapter), avec réserve sur les suppressions (h12).
3. Identité web : activation en votre présence (`[ui] auth = "session"`, puis `fygo ui-login --role proprietaire`).
   Ensuite `actions = true` pour annuler et reprendre depuis la console.
4. Nettoyage : `~/experiments/essai-portail` (ancien aperçu), essai `portail` (:8098), clones `fygo-portail`, `fygo-fiab`,
   `fygo-donnees`, données de mesure `fygo-fiab-data` (copie de la base).

## 9. Feuille de route V0.9, par priorité

1. **Sécurité de fygo-ui en production** :
   - défenses Host et Origin (A2) dès la fusion ;
   - identité web activée en votre présence (A1, A3) ;
   - lancement de mission web par systemd seulement (A4).
2. **Assistant** :
   - palier 5 ;
   - cause des tours vides (finish_reason désormais journalisé) ;
   - signal P2 élargi ;
   - consignes : précision, questions doubles, 8091 / 8092 ;
   - jeu n° 3 corrigé (x-abs-03, « clarifier ») et deux passages par décision.
3. **Console des missions** :
   - points d'arrêt avec validation humaine (proposition C) ;
   - lien de suivi du chat vers `/missions?id=N`.
4. **Import guidé** : dépôt depuis le navigateur (identité exigée), confirmation par fichier, suivi de l'indexation.
5. **Routage selon la charge**, en mode conseil, puis décision après une semaine de journal (docs/MODELES-V09.md).
6. **`fygo data`** dans le chat (lecture seule ; rapport sur « oui »), puis page web.
7. **Laboratoire de modèles** et **centre de recommandations** (propositions D et E).
