# V0.13 — Observatoire IA et architecture commune de la veille (chantiers B et C)

Branche `v013-observatoire` (clone `~/experiments/fygo-v013-b`). Rien n'est activé en production : aucune unité systemd
installée, aucun service redémarré, aucune notification externe.

Statut : **expérimental** — code et page fonctionnels, testés (tests ciblés) et alimentés par deux collectes réseau
réelles du 21/11/2026 ; planification réelle et mise en service = décision du propriétaire.

## 1. Audit de la veille existante (C1)

| Brique existante | Rôle | Réutilisée par l'Observatoire |
|---|---|---|
| `fygo/intel/db.py` — `var/intel.db` (SQLite, WAL) | éléments, sources, exécutions, journal, réglages | **oui** : mêmes base et classe `IntelDB` ; quatre tables ajoutées (`obs_*`) |
| table `sources` | état par source (dernière réussite, dernière erreur) | **oui** : sources nommées `obs:<section>:<nom>` |
| table `journal` | erreurs de collecte | **oui** (`erreur_source`) |
| table `settings` | réglages | **oui** (tête de classement par usage, pour détecter un changement) |
| table `items` (flux RSS/Atom de la veille) | actualités dédoublonnées | **oui** : les annonces fournisseurs reprennent d'abord les éléments déjà collectés par la veille (< 2 jours) ; le flux n'est lu directement qu'à défaut |
| `sources.py` : `clean`, `iso`, `norm_url`, `fingerprint`, `parse_feed`, `SourceError`, `UA` | nettoyage du contenu non fiable, dates, déduplication, flux sans entités XML | **oui** |
| `sources.Fetcher` | HTTP vers hôtes approuvés, pauses | non réutilisé tel quel : il n'expose ni les en-têtes (ETag, quotas GitHub, en-tête Link) ni le cache. `observatoire.Http` reprend ses règles (hôtes approuvés, https, taille bornée, pauses) et ajoute cache conditionnel et quotas |
| `discovery.score`, recherche GitHub de la veille (`github_queries`) | quelques dépôts par requête, score étoiles/âge/licence | non : l'Observatoire a besoin d'instantanés datés et d'indicateurs séparés ; la recherche de la veille reste inchangée |
| `core.Intel.run` (phases, minuterie 6 h 15) | exécution quotidienne | **non modifiée** : l'Observatoire a sa commande et son unité proposées, pour ne rien changer à la veille en production |
| `intel/web.py`, pages `/dashboard/*` | API et pages de la veille | **oui** : routes ajoutées dans le même module (`handle_obs_get`), même instance de base |

Conclusion : pas de second système. Un module (`fygo/intel/observatoire.py`, ≈ 800 lignes, bibliothèque standard seule)
et une page (`fygo/intel/observatoire.html`) branchés sur la base, l'état des sources, le journal et les analyseurs de
la veille.

## 2. Architecture

```
python3 -m fygo intel observatoire [--sections github modeles benchmarks tarifs] [--resume]
        │  verrou var/observatoire.lock (une collecte à la fois)
        ▼
Observatoire.collect ── Http (hôtes approuvés, https, ≤ 3–8 Mo, pauses, ETag/If-Modified-Since → table obs_http,
        │                     quotas GitHub lus dans X-RateLimit-*, arrêt avant épuisement)
        ├─ B1 collect_github     : 13 recherches « émergents » (créés < 180 j) + 3 « confirmés », puis détail des 12 plus étoilés
        ├─ B2 collect_models     : comptes Hugging Face officiels (12 fournisseurs) + flux officiels (veille d'abord)
        ├─ B3 collect_benchmarks : SWE-bench (JSON public) + Open LLM Leaderboard (API datasets-server, 4 métriques)
        └─ B4 collect_prices     : OpenRouter (API publique des modèles, prix par jeton)
        ▼
obs_records (section, clé, sha du contenu suivi, première collecte, dernière vérification, publication, source, URL,
             confiance, validité, version, données)  ← une ligne nouvelle seulement si le contenu suivi change
obs_events  (clé unique → jamais deux fois la même alerte ; préparées, jamais envoyées)
obs_collects (durée, requêtes, réponses servies par le cache, octets, erreurs) · sources · journal
        ▼
GET /api/observatoire/{resume,github,modeles,benchmarks,tarifs,historique,simulateur}  (lecture seule, droits du portail)
GET /observatoire (et /dashboard/observatoire) : page « Observatoire IA », en-tête Content-Security-Policy strict
```

Traçabilité (C2) : chaque enregistrement porte source, URL directe, date de publication si connue (`published`),
première collecte (`first_seen`), dernière vérification (`verified`), niveau de confiance, validité (`valide`,
`retiré`, `renommé → X`) et identifiant de version/modèle. Modifications : nouvelle version datée ; suppressions :
pour les sources à liste intégrale (OpenRouter), une clé absente d'une collecte réussie passe « retiré » ; renommage :
même identifiant canonique ou Hugging Face → `renomme_depuis` sur la nouvelle clé, `renommé → …` sur l'ancienne.
Annonces : même URL normalisée = même entrée ; même empreinte de titre sur 10 jours depuis une autre URL = « reprise »
rattachée, pas de doublon.

## 3. Sources retenues et écartées

| Section | Source | Statut | Raison |
|---|---|---|---|
| B1 | API GitHub publique sans jeton (`search/repositories`, `contributors`, `commits`, `releases`) | **retenue** | officielle, déterministe ; 10 recherches/min et 60 requêtes/h → pause 6,5 s, détail limité à 12 dépôts (36 requêtes), ETag |
| B1 | téléchargements / adoption | écartée | aucune source générale fiable ; forks utilisés comme indicateur d'adoption (poids 5) |
| B2 | comptes Hugging Face officiels (openai, google, mistralai, microsoft, xai-org, deepseek-ai, Qwen, moonshotai, perplexity-ai, meta-llama, nvidia, CohereLabs) | **retenue** | API publique, date de création, licence, tâche |
| B2 | flux officiels OpenAI, Google (blog IA + DeepMind), Mistral | **retenue** | déjà dans la veille ; classés application / API / modèle / annonce par mots-clés (affirmations du fournisseur) |
| B2 | Anthropic | **aucune source lisible par programme vérifiée** | pas de flux officiel, pas de compte de modèles ; pages officielles en lien |
| B2 | xAI, Perplexity, DeepSeek, Qwen, Moonshot, Meta, NVIDIA, Cohere, Microsoft : flux | non vérifiés | seul le compte Hugging Face est lu ; pages officielles en lien |
| B2 | contexte maximal | non lu | exigerait `config.json` par modèle ; affiché « non lu » |
| B3 | SWE-bench (`data/leaderboards.json` du site, ≈ 4 Mo) | **retenue** | résultats et méthodologie publics ; tableau par tableau (Verified, Lite, Multimodal, Multilingual, Test) |
| B3 | Open LLM Leaderboard (jeu `open-llm-leaderboard/contents`) | **retenue, archivée** | MMLU-PRO, GPQA, MATH Lvl 5, IFEval des fournisseurs officiels ; plus mis à jour |
| B3 | LiveCodeBench | lien seulement | JSON du site au format non documenté, analyseur non écrit |
| B3 | LMArena | lien seulement | pas d'export stable vérifié |
| B3 | Artificial Analysis | écartée | clé d'API requise → décision du propriétaire |
| B3 | GPQA, MMLU-Pro | via Open LLM Leaderboard | pas de classement officiel lisible |
| B3 | AIME | écartée | aucun classement officiel ; scores = affirmations des fournisseurs |
| B3 | MMMU, LongBench v2 | lien seulement | tableaux HTML ; analyseurs non écrits en V0.13 |
| B4 | OpenRouter `api/v1/models` | **retenue, confiance moyenne** | seule source publique lisible par programme couvrant tous les fournisseurs ; ce sont les **prix de l'intermédiaire**, pas les grilles officielles (liens officiels affichés). Variantes `:batch` → prix batch du modèle de base |
| B4 | pages de tarifs officielles | lien seulement | HTML dynamique ; jamais estimées ; saisie manuelle possible (`var/observatoire-manuel.json` : URL https officielle et date obligatoires, mention « saisie manuelle ») |
| B4 | abonnements | « non vérifié » | aucune grille lisible par programme |
| B4 | inférence locale | mesures FYGO | débit médian des bancs `fygo intel bench` (table `benches`) ; énergie **non mesurée** : coût seulement si l'utilisateur saisit puissance et prix du kWh (hypothèses affichées) |

## 4. Formules

**Croissance d'étoiles (7/30/90 j)** : Δn = étoiles(maintenant) − étoiles(instantané en vigueur il y a n jours) ;
relative = Δn / précédent × 100. Sans instantané assez ancien : « non disponible (premier instantané du JJ/MM) ». Rien
n'est extrapolé.

**Popularité (0–100)** = 100 × Σ wᵢ·cᵢ / Σ wᵢ sur les seules composantes disponibles ; `couverture` = part des poids
disponibles (affichée). cᵢ ∈ [0, 1] :

| composante | poids | formule |
|---|---|---|
| étoiles | 20 | log10(étoiles+1)/5 |
| croissance 30 j | 25 | ½·log10(Δ30+1)/3,5 + ½·min(1, Δ30 relatif / 50 %) |
| croissance 7 j | 10 | ½·log10(Δ7+1)/2,7 + ½·min(1, Δ7 relatif / 15 %) |
| vitesse moyenne | 15 | log10(étoiles par jour depuis la création + 1)/2,5 |
| activité | 15 | log10(commits 30 j + 1)/2 |
| contributeurs | 10 | log10(contributeurs + 1)/2,5 |
| adoption | 5 | log10(forks + 1)/4 |

**Maturité** (distincte) = 30·min(1, âge/730 j) + 25·min(1, releases/5) + 20 (licence identifiée) + 25·min(1, contributeurs/20).
**Maintenance** = 40·(1 si dernier envoi ≤ 7 j, décroissance linéaire jusqu'à 0 à 180 j) + 40·min(1, commits 30 j / 30) +
20 (release ≤ 90 j) ou 10 (≤ 365 j) ; 0 si archivé.
**Pertinence FYGO** (distincte, thématique) = 60 × intérêt FYGO du domaine le plus proche + 25 (mots-clés llama.cpp,
gguf, vulkan, rocm, local, self-hosted…) + 15 (licence permissive).
**Catégorie** : émergent (créé < 180 j), confirmé (≥ 1 an, ≥ 5 000 étoiles, maintenance ≥ 50), sinon en croissance.
**Signaux à vérifier** (jamais une conclusion sur une manipulation) : fork, archivé, abandon possible (> 180 j sans
envoi), popularité élevée avec ≤ 2 contributeurs et ≤ 2 commits/30 j, croissance concentrée sur 7 j, > 5 000 étoiles en
< 30 j, nom identique chez un autre propriétaire.

**Variation de prix** = (actuel − précédent) / précédent × 100, entrée et sortie séparément ; sur 7/30/90 j, le précédent
est le prix en vigueur à cette date dans l'historique ; non calculable si l'historique est plus court ou si le précédent
vaut 0. Un tarif absent ou variable (`-1`) vaut `None`, jamais 0 ; « 0 » n'est affiché que si la source le déclare.

**Simulateur** : coût = requêtes × (entrée × (1 − cache) × prix_entrée + entrée × cache × prix_cache + sortie × prix_sortie) / 10⁶.
Prix entrée ou sortie absent → non calculable ; prix du cache absent → prix d'entrée (borne haute, signalée).
Scénario de référence : 1 000 requêtes, 2 000 jetons d'entrée, 500 de sortie, 0 % de cache.
Inférence locale : durée = jetons ÷ débit mesuré ; énergie = W × durée ; coût = kWh × prix (W et prix = hypothèses saisies).

**Classements** : un classement = un tableau d'un seul benchmark (ex. SWE-bench Verified) ; pas de mélange, pas de
score global (composite non implémenté, volontairement). Changement de méthodologie : empreinte du schéma de chaque
tableau, versionnée ; un changement est signalé à côté du classement.

## 5. Fraîcheur, résumés, notifications (C3, C4)

Fréquences proposées : GitHub quotidienne ; évolutions quotidienne ; benchmarks hebdomadaire (fichiers servis avec
ETag : une collecte quotidienne ne recharge rien d'inchangé) ; tarifs quotidienne. Une section est « ancienne » après
2 périodes sans réussite ; en cas d'échec, le dernier résultat valide reste affiché avec sa date et l'erreur de la source.
Résumé 24 h et bilan 7 j calculés (nouveaux, modifiés, événements). Événements « importants » (dédoublonnés) : au plus 3 projets
émergents par collecte (pertinence ≥ 70, popularité ≥ 55 avec couverture ≥ 60 %, ≥ 1 000 étoiles, maintenance ≥ 50, aucun
signal à vérifier — seuils resserrés après une première collecte réelle qui en signalait 30), nouveau modèle officiel de génération de texte publié depuis < 7 j,
variation de tarif ≥ 10 %, nouveau premier d'un classement par usage. Ils sont **préparés** (`a_notifier`) et jamais
envoyés : toute notification externe exige l'accord du propriétaire.

Planification : `deploy/fygo-observatoire.service` et `.timer` (7 h 40, `Nice=10`, `CPUQuota=50%`, `MemoryMax=512M`)
sont **proposés, non installés**.

## 6. Mesures de ressources (collectes réelles du 21/11/2026, clone, hors production)

| Mesure | 1ʳᵉ collecte (cache vide) | 2ᵉ collecte (≈ 5 min après) |
|---|---|---|
| durée (horloge) | 187 s | 152 s |
| dont pauses imposées (16 recherches GitHub × 6,5 s) | ≈ 104 s | ≈ 104 s |
| requêtes | 73 (GitHub 52 = 16 recherches + 36 détails ; Hugging Face 12 ; flux 4 ; benchmarks 4 ; OpenRouter 1) | 63, dont **30 servies par le cache** (304) |
| volume reçu | 8,7 Mo (SWE-bench ≈ 4 Mo, OpenRouter ≈ 0,9 Mo) | 3,5 Mo |
| CPU | 0,65 s | — |
| mémoire maximale (RSS) | 58 Mo | 51 Mo |
| erreurs | 1 : Open LLM Leaderboard « MATH Lvl 5 », délai dépassé (25 s) → dernier résultat valide conservé, source signalée | 1 : quota GitHub « core » atteint (réserve de 5) → détail arrêté proprement, valeurs précédentes conservées |
| enregistrements | 1 285 (203 dépôts, 183 entrées modèles/annonces + 2 reprises, 383 résultats de benchmarks, 476 tarifs) | 35 dépôts modifiés (étoiles), le reste « inchangé » (vérifié, non dupliqué) |

Base : `var/intel.db` du clone 6,7 Mo, dont 5,5 Mo de cache HTTP (corps conservés pour les réponses 304) et 0,7 Mo
d'enregistrements. API locales : 1 à 19 ms par route (réponse tarifs : 600 Ko). Aucun GPU, aucun LLM.
Données réellement collectées : toutes les valeurs affichées des quatre sections (GitHub, Hugging Face, flux officiels,
SWE-bench, Open LLM Leaderboard, OpenRouter). Saisies manuelles : **aucune**. Non disponibles : croissance 7/30/90 j
(premier instantané du 21/11), variations de prix (idem), prix d'abonnement, prix officiels, inférence locale (aucun
banc dans la base du clone : la production en a, lus automatiquement après fusion).

## 7. Tests

`python3 -m unittest tests.test_v013_observatoire` (22 tests, réponses HTTP simulées, dont l'absence d'interblocage des routes web) — 48 tests OK avec `tests.test_intel` et `tests.test_fiches` et `tests.test_intel` (non-régression).

## 8. Limites et suite

- Croissance 7/30/90 j : non disponible tant que la collecte quotidienne n'a pas tourné 7/30/90 jours.
- Tarifs : prix OpenRouter (intermédiaire), pas les grilles officielles ; aucune grille officielle lisible par programme
  vérifiée. Devise USD, taxes et régions non connues.
- Classements : Open LLM Leaderboard archivé (modèles anciens) ; SWE-bench mesure des systèmes agent + modèle.
  Aucune source collectée pour vision, contexte long, rapidité, préférence humaine.
- B2 : contexte maximal, dates de disponibilité API et capacités détaillées non lues ; annonces classées par mots-clés.
- Popularité : les très grands dépôts saturent les composantes étoiles et vitesse ; la croissance départagera quand
  l'historique existera.
- Purge : l'historique GitHub ajoute ≈ 200 lignes par jour (étoiles changeantes) ; une purge des instantanés de plus
  de 120 jours (sauf un par semaine) sera à prévoir.
- Firefox, captures : à faire par le coordinateur lors de l'intégration (le bac à sable ne joint pas le service).

## 9. Décisions à soumettre au propriétaire

1. Installer le minuteur `fygo-observatoire.timer` (et l'heure).
2. Fournir ou non un jeton GitHub en lecture seule (5 000 requêtes/h : détail de tous les dépôts).
3. Clé Artificial Analysis (gratuite) : oui / non.
4. Notifications externes (ntfy) des événements importants : oui / non, et seuils.
5. Lien « Observatoire IA » dans le portail de production (le tableau de bord du clone en a un).
