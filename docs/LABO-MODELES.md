# Laboratoire de modèles (V0.9, nuit du 19 au 20/11) — EXPÉRIMENTAL, lecture seule

Proposition D de docs/PROPOSITIONS-V09.md. Page `/labo` de fygo-ui, API `GET /api/labo`, commande `fygo labo`.

## Critères d'acceptation (fixés au début du chantier)

1. La page compare les modèles locaux sur : débit de génération, premier jeton, lecture de l'invite, mémoire, latence,
   qualité, concurrence, stabilité (dispersion entre mesures), temps de chargement et de réveil.
2. **Chaque chiffre porte sa source et sa date** (test : aucune mesure sans `source` ni `date`).
3. **Aucune mesure n'est lancée depuis la page ni l'API** : lecture des tables `bench`, `model_scores`, évènements `eval`,
   `intel.db` (bancs complets), `var/reports/*.json`, `var/compute-plan.json` (test : aucune requête au modèle, aucune
   écriture acceptée).
4. Même style et même navigation que les autres pages de la branche (`/static/ui.css`, `/static/ui.js`, lien « Labo
   modèles » dans la barre commune) ; DOM construit sans `innerHTML` (test).
5. Droits inchangés : l'API suit la règle de lecture des autres API (`missions.lire` en mode session ; test).
6. Entrée `labo-modeles` au registre `fygo/services.toml` (maturité `experimental`, sonde `route`) ; tests du portail verts.
7. Mesures manquantes complétées par des bancs **courts sous verrou** (`flock ~/experiments/.gpu-bench.lock`), sans
   chargement de modèle non chargé ; ce qui n'est pas mesuré est dit et motivé.

## Sources lues

| Source | Ce qu'elle apporte | Produite par |
|---|---|---|
| table `bench` | débit llama-bench (génération 128, lecture 512), répété → CV | `fygo autotune`, `fygo bench` |
| table `model_scores` | qualité par catégorie et par suite | `fygo eval` |
| évènements `eval` | durée par tâche des évaluations agentiques | `fygo eval` |
| `intel.db`, table `benches` | bancs complets : débit, premier jeton, hausse mémoire, qualité 33, RAG 43, aiguille | `fygo intel bench` |
| `var/compute-plan.json` | latence d'un échange type, pic VRAM | `fygo autotune` |
| `var/reports/jour19-concurrence*.json` | premier jeton et débit à N requêtes simultanées, deux modèles en même temps | `evals/concurrency_bench.py` |
| `var/reports/labo-stabilite-*.json` | 5 répétitions d'une consigne : CV du débit et du premier jeton | `scripts/labo-stabilite.py` |
| `var/reports/labo-journal-llm.json` | **production réelle** : débit et lecture de chaque requête, temps de chargement, réveils, veilles, évictions | `fygo labo --collecte` (`fygo/llmjournal.py`) |
| `var/reports/labo-memoire-routeur.json` | mémoire GPU / hôte de chaque modèle estimée par le routeur llama-server (`GET /models`, champ `memory`), y compris pour un modèle **non chargé** | `fygo labo --collecte` |

`fygo labo --collecte` ne fait que lire (journal systemd `fygo-llm`, `GET /models`) : aucune génération, aucun
chargement. Il doit tourner hors bac à sable (bus utilisateur, boucle locale).

## Mesures nouvelles de cette nuit

### Journal du llama-server de production (15/11 18 h 57 → 20/11 0 h 04, 10 s d'analyse)

Lecture des lignes `print_timing`, `spawning server instance`, `model loaded`, `entering/exiting sleeping state`,
`evicting idle LRU` (format llama.cpp b12418). Générations de moins de 64 jetons et invites de moins de 512 jetons
écartées (débit non significatif).

| Modèle | Requêtes | Génération médiane (p10–p90), CV | Lecture invite médiane | Chargement médian (n) | Réveil médian (n) | Veilles / évictions |
|---|---|---|---|---|---|---|
| gpt-oss-20b | 13 151 | 71,8 t/s (66,3–74,0), 7,9 % | 1 958 t/s | 4,0 s (35) | 4,1 s (29) | 36 / 13 |
| qwen3.6-35b-a3b | 1 272 | 58,2 t/s (53,1–60,1), 10,6 % | 1 250 t/s | 8,0 s (25) | 8,2 s (11) | 16 / 16 |
| gpt-oss-120b | 717 | 51,1 t/s (45,7–52,6), 7,9 % | 791 t/s | **21,4 s** (19) | — | 10 / 12 |
| embed | — | — | — | 0,7 s (16) | 0,7 s (29) | 34 / 11 |
| rerank | — | — | — | 0,7 s (5) | 1,0 s (29) | 30 / 2 |

Lecture :
- Les débits **en production** recoupent les bancs à quelques pour cent (20b : 71,8 contre 74,8 au banc n° 4 ;
  qwen3.6 : 58,2 contre 60,9 ; 120b : 51,1 contre 52,9) : les bancs sont représentatifs.
- **Un réveil coûte autant qu'un chargement** (20b : 4,1 contre 4,0 s ; qwen3.6 : 8,2 contre 8,0 s) : la mise en veille
  libère les poids, le réveil les relit (depuis le cache de pages). Voir docs/ARCHITECTURE-V09.md.
- Le chargement de gpt-oss-20b est bimodal (1,2 s ou 4–5 s, p10 1,26 s, p90 4,63 s) : à éclaircir (cache de pages
  chaud ou non, profil) ; aucun essai fait pour ne pas décharger un modèle en service.

### Mémoire estimée par le routeur (`GET /models`, 20/11 vers 0 h)

| Modèle | GPU | Hôte | Contexte | État |
|---|---|---|---|---|
| gpt-oss-20b | 11,58 Gio | 0,63 Gio | 32 768 | chargé |
| qwen3.6-35b-a3b | 20,89 Gio | 0,55 Gio | 32 768 | chargé |
| gpt-oss-120b | 60,04 Gio | 0,63 Gio | 32 768 | non chargé (estimation « max ») |
| embed / rerank | 1,49 Gio chacun | 0,17 Gio | 8 192 | chargés |

Ces valeurs sont l'estimation d'ajustement du routeur (poids + cache KV + tampons de calcul), pas une lecture sysfs ; elles
sont cohérentes avec les hausses mesurées par les bancs (qwen3.6 : 24,9 Gio de hausse au banc n° 6, cache de pages compris).

### Stabilité (banc court, 5 répétitions, 20/11 0 h 12, sous verrou GPU)

`scripts/labo-stabilite.py` : même consigne (256 jetons), température 0, 5 répétitions après un préchauffage, sur le
llama-server de production. Rapport : `var/reports/labo-stabilite-1.json`.

| Modèle | Génération médiane (min–max), CV | Premier jeton médian (min–max) | Durée médiane, CV | Mémoire GPU avant / après |
|---|---|---|---|---|
| gpt-oss-20b | 75,8 t/s (74,9–76,4), **0,7 %** | 0,086 s (0,085–0,125) | 3,43 s, 0,8 % | 38,8 / 38,8 Gio |
| qwen3.6-35b-a3b | 61,7 t/s (61,6–61,8), **0,1 %** | 0,046 s (0,045–0,135) | 4,18 s, 0,9 % | 38,8 / 38,8 Gio |
| gpt-oss-120b | non mesuré : non chargé (le banc ne charge jamais un modèle) | | | |

Lecture : à conditions identiques, le débit est **très stable** (CV < 1 %) ; la dispersion observée en production (CV 8 à
11 %) vient donc des conditions (longueur du contexte, requêtes concurrentes, réveils), pas du moteur. Un écart de débit
inférieur à 1 % entre deux bancs courts n'est pas significatif ; le seuil de 3 % d'ADR-064 est prudent. Le premier jeton
varie surtout sur la première répétition (cache d'invite froid). Aucune hausse de mémoire GPU pendant le banc (modèles
déjà chargés).

## Non mesuré, et pourquoi

- **Chargement à froid contrôlé** (cache de pages vidé) : il faudrait décharger un modèle en service ou vider le cache
  (privilège administrateur) ; le chantier « fiabilité » utilisait gpt-oss-20b et qwen3.6 toute la nuit. Les durées
  observées en production (tableau ci-dessus) en tiennent lieu ; elles sont « tièdes » (fichier probablement en cache).
- **gpt-oss-120b** : non chargé, 60 Gio requis pour ≈ 59 Gio libres — le charger aurait évincé un modèle en service.
  Ses chiffres viennent du banc n° 7 (19/11) et du journal.
- **qwen3.8-27b** : présent dans le journal (46 requêtes, 10,8 t/s), absent du registre actuel : non affiché.

## Limites

- La page montre la mesure la plus récente par grandeur ; le détail par modèle liste toutes les mesures. Des mesures de
  natures différentes (llama-bench, banc complet, production) ne se comparent qu'avec leur source sous les yeux.
- La qualité mélange des suites différentes (core, hard, agentic, banc complet) : chaque ligne porte sa suite.
- Le banc n° 5 a tourné avec un moteur candidat (llama-b12430) : sa source l'indique.
