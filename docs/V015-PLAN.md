# V0.15 — Fiabilisation de l'Observatoire IA : bilan, corrections et plan (22/11/2026)

**Statut :**

- Les corrections sont sur la branche **`v015`**, dans le clone `~/experiments/fygo-v015`. Elles ne sont **pas fusionnées**.
- La production reste en V0.14 (`main` 3fb382a). Aucun service n'a été redémarré.
- Rien n'a été activé : ni collecte automatique, ni minuteur, ni jeton.

## 1. Bilan final de la surveillance V0.12 (21/11 08 h 20 → 22/11 08 h 20)

Le bilan est produit par `python3 scripts/surveillance-v012.py --bilan`. Le minuteur `fygo-surv-v012` s'est arrêté
comme prévu.

| Mesure | Résultat |
|---|---|
| Passages | 87 (période de 15 min), du 21/11 10 h 46 au 22/11 08 h 15 |
| Santé | **VERTE sur 87 passages sur 87** |
| Requêtes HTTP non 200 | 0 |
| Traceback ou exceptions | 0 sur les 5 services |
| VRAM | de 1,3 à 15,9 Gio ; GTT de 0,9 à 2,0 Gio |
| Gros modèle chargé | gpt-oss-20b sur 2 passages sur 87, après usage : pas de régression du correctif `/slots` |

**Lacune de mesure :**

- Du 21/11 08 h 20 au 21/11 10 h 46, soit 2,4 h, aucun passage n'a eu lieu : le minuteur a démarré après la fenêtre
  visée.
- Les journaux de cette période ont été relus au premier passage. Les erreurs y auraient donc été vues, mais la santé, la
  mémoire et les modèles chargés n'y sont pas mesurés.

**Anomalies, toutes bénignes :**

- **fygo-chat, le 21/11 à 15 h 51** : 2 lignes `pasta … ERROR on epoll_ctl()`. Elles viennent de la couche réseau du
  conteneur sans privilège (pasta), sur une connexion déjà fermée, et non d'Open WebUI. Le service est resté actif,
  l'adaptateur aussi, et aucune requête n'a échoué.
- **fygo-ui** : 2 déconnexions de clients, sans incidence.

**Conclusion : la V0.12 est stable sur 22 h mesurées.** Aucune action n'est requise.

## 2. Production V0.14 (vérifiée le 22/11 à 11 h)

- **Services :** les 5 sont actifs :
  - fygo-ui, depuis la fusion du 21/11 à 15 h 54 ;
  - fygo-chat-adapter ;
  - fygo-llm ;
  - fygo-chat ;
  - fygo-search.
- **Routes :** le portail, « À propos », l'Observatoire et ses API, `/dashboard` et l'adaptateur répondent tous 200.
- **Journaux :** fygo-ui n'a enregistré aucune erreur depuis la fusion.
- **Veille du 22/11 à 6 h 15** : 60 requêtes, 64 nouveaux éléments.
  - **Les 5 recherches GitHub en échec chaque matin sont rétablies** : la reprise sur 403 de la V0.14 fonctionne.
  - Les 5 requêtes arXiv restent en échec (§ 3.2).

## 3. Diagnostics et corrections (branche `v015`)

### 3.1 Anomalie tarifaire Lyria : corrigée

- **Constat :** OpenRouter publie `prompt = 0` et `completion = 0` pour `google/lyria-3-pro-preview` et
  `google/lyria-3-clip-preview`.
  - Ces deux modèles produisent de la musique (texte et image vers texte et audio).
  - Ils n'ont aucun autre champ de prix et aucune offre gratuite déclarée.
  - Le 0 traduit donc une facturation qui ne s'exprime pas en jetons (au morceau), pas une gratuité.
- **Correction :**
  - un 0 / 0 hors gratuité déclarée (`:free`, `openrouter/free`, nom « (free) ») devient « **non publié en jetons** » ;
  - la valeur brute est conservée (`prix_brut`) ;
  - le modèle est exclu du simulateur ;
  - le contrôle liste ces modèles dans `tarifs_non_publies_en_jetons` au lieu de signaler une anomalie.
- **Champs ajoutés quand la source les publie :** prix audio, image, sortie audio et sortie image.
- **Vérification réelle** (collecte des tarifs dans le clone, une requête) : **0 anomalie**, aucun événement de variation
  parasite.

### 3.2 arXiv : une requête au lieu de cinq

- **Constat :**
  - Les 5 recherches échouent depuis le 18/11, mais seulement dans le créneau de 6 h 15 (429 et délais de 25 s
    dépassés).
  - Le 22/11 à 11 h, la même requête répond 200 en 0,36 s.
  - Seule la veille interroge arXiv ; fygo-watch ne le fait pas.
- **Cause :** une rafale de 5 requêtes à 3,2 s d'intervalle, à une heure chargée.
- **Correction :**
  - Les 5 recherches sont regroupées en **une seule requête** (`OR`, 60 résultats, délai de 60 s).
  - Chaque prépublication est rattachée à la recherche dont elle contient le plus de termes.
  - L'audit garde une ligne d'état par recherche.
  - Un refus ne déclenche jamais d'autre requête.
- **Vérification réelle :** 1 requête, 0,6 s, 60 prépublications réparties sur les 5 recherches.
- **Limite :** les recherches très actives dominent les 60 résultats (« LLM agents » : 31, « Model Context Protocol » :
  1).

### 3.3 Historique des classements : ajouté

- **LMArena :** chaque résultat porte son rang dans la publication précédente collectée, son évolution (▲, ▼ ou =) et la
  mention « entrant ».
- **Garde-fous :**
  - Rien n'est déduit de la date de collecte.
  - Tant qu'une seule publication est collectée, la page l'indique.
- **Projets GitHub :** l'historique des étoiles existait déjà (graphique daté par dépôt).

### 3.4 Défauts d'affichage : corrigés

- **Évolutions :** deux changements de filtre rapprochés affichaient la réponse périmée (186 lignes au lieu de 9). Chaque
  requête est désormais numérotée et seule la dernière s'affiche.
- **Classements :** le même défaut pouvait remettre le sélecteur sur l'ancien usage. Il est corrigé de la même façon.
- **Vérification :** Firefox, aperçu isolé `essai v015` (port 8098, supprimé ensuite), en 1 280 et 390 px.
  - Après une course provoquée : 5 lignes affichées, 5 attendues par l'API.
  - Lyria est affiché « non publié en jetons ».
  - 0 erreur JavaScript, aucun débordement.

### 3.5 Collecte quotidienne : préparée, non installée

- `deploy/fygo-observatoire.service` passe à `--dues`. Seules les sections arrivées à échéance sont collectées : GitHub,
  modèles et tarifs chaque jour, benchmarks chaque semaine.
- Le minuteur proposé reste à 7 h 40, à au moins 85 minutes de la veille et de fygo-watch (6 h 15).

## 4. Tests

- **`tests/test_v015_observatoire.py` : 7 tests.**
  - Tarifs non publiés, et gratuité déclarée conservée.
  - Ancienne valeur 0 / 0 encore signalée.
  - Rang précédent et entrants.
  - arXiv : une seule requête, rattachement, échec partagé sans rafale.
  - Garde anti-course dans la page.
  - Minuteur proposé en `--dues`.
- **Tests ciblés de l'Observatoire et de la veille** (V0.13, V0.14, V0.15, `test_intel`) : 75 OK.
- **Suite complète :** une seule exécution, sur la candidate : **915 tests OK** (908 en V0.14, plus 7), 1 ignoré, en 407 s. Aucune
  régression.

## 5. Plan V0.15 : fiabilisation de l'Observatoire

| # | Chantier | Fait sur la branche | Reste à faire | Décision nécessaire |
|---|---|---|---|---|
| 1 | Collecte quotidienne autonome et incrémentale | `--dues` dans le service proposé | Installer le minuteur ; en cas d'échec, notification ntfy sans contenu sensible | **Oui** : activer le minuteur |
| 2a | Quotas GitHub | Reprise sur 403 (V0.14, efficace le 22/11) ; enrichissement par rotation, 12 dépôts par collecte | Sans jeton, couverture complète en environ 16 collectes (203 dépôts) | **Oui** : jeton GitHub en lecture seule (5 000 requêtes par heure) |
| 2b | Quotas arXiv | Une requête au lieu de 5 | Observer la veille après fusion ; si les refus persistent, déplacer arXiv hors du créneau de 6 h 15 | Oui, pour la fusion |
| 3 | Tarifs officiels et variations | 0 / 0 non publié ; prix audio et image ; événements de variation au-delà de 10 % (existant) | Grille officielle des 5 fournisseurs principaux dans `var/observatoire-manuel.json`, contrôlée contre OpenRouter (contradiction au-delà de 5 %, déjà codé) | **Oui** : qui saisit la grille, et à quel rythme |
| 4 | Couverture des assistants | — | Copilot : aucune source lisible (flux supprimé). Perplexity : page bloquée aux robots. Claude, Grok, Kimi : versions API seulement | **Oui** : saisie manuelle datée, ou absence affichée telle quelle |
| 5 | Historique des classements et des projets GitHub | Rang LMArena entre publications | Évolution du rang SWE-bench, par date de soumission ; classement GitHub hebdomadaire par croissance | Non |
| 6 | Anomalies d'affichage connues | Course des filtres (Évolutions et Classements) ; affichage « non publié » | — | Non |

## 6. Limites

- **Historique des rangs :** il ne devient visible qu'à la publication LMArena suivante. Une seule (19/11) est collectée
  à ce jour.
- **arXiv :**
  - le regroupement concentre les résultats sur les recherches actives ;
  - l'efficacité contre les refus de 6 h 15 ne sera prouvée qu'après fusion, par la veille réelle.
- **Grilles officielles :** elles ne sont pas lisibles automatiquement. Les prix restent ceux de l'intermédiaire
  OpenRouter, avec une confiance moyenne.
- **Couverture Copilot :** inchangée.

## 7. Décisions qui demandent votre accord

1. **Fusion de `v015` en production**, au palier 1 : sauvegarde vérifiée, fusion, redémarrage de fygo-ui seul. La
   veille (`fygo/intel/sources.py`) est concernée : l'effet sur arXiv se verra à la collecte de 6 h 15 suivante.
2. **Activation du minuteur de l'Observatoire** : 7 h 40, `--dues`.
3. **Jeton GitHub en lecture seule.**
4. **Grille tarifaire officielle** saisie à la main, et son rythme.
5. **Copilot** : saisie manuelle datée, ou absence affichée.
