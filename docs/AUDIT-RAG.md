# Audit de bout en bout du RAG et de FYGO Assistant (18/11/2026)

**Statut : diagnostic. Aucune correction appliquée ; production V0.7 inchangée ; option bilingue toujours désactivée.**
Point de départ : la question « À quoi correspond P4X ? » posée par le propriétaire dans Open WebUI (6 recherches,
64,6 s, aucune réponse). P4X n'est ajouté ni aux bases ni à la mémoire.

## 1. Reproduction de P4X

| Élément | Constat (testé) |
|---|---|
| Présence de « P4X » dans les bases | 0 extrait ; 0 occurrence dans l'index lexical FTS5 |
| Rejeu par le chemin d'Open WebUI (`chat-adapter` :8091, modèle `fygo-assistant`, flux), 3 essais au calme | 3/3 : 6 `kb_search`, 7 appels au modèle, « _Le modèle n'a pas conclu._ », 21,2 à 23,7 s |
| Requêtes | quasi identiques : « P4X » jusqu'à 5 fois sur 6 dans un même essai, toujours `kb=fygo-docs` |

**Pourquoi six recherches.**
- La boucle d'outils de `chat/assistant.py` autorise six tours d'outils (`MAX_STEPS = 6`).
- `kb_search` renvoie toujours les 5 extraits les plus proches, sans score ni signal « terme absent ». Le modèle ne peut
  donc pas distinguer « pas trouvé » de « mal cherché ».
- Rien n'empêche de relancer une requête identique.

**Pourquoi aucune réponse.**
- Au 7ᵉ appel, les outils sont retirés (`tools=None`), mais aucun message ne demande de conclure.
- gpt-oss-20b raisonne encore (« Search again ») et rend un contenu vide.
- L'adaptateur affiche alors « n'a pas conclu ».

**Pourquoi 64,6 s.** Le journal `events` (ids 14327 à 14359) montre la même mécanique, ralentie par la concurrence :
- Un banc d'évaluation lancé par l'agent utilisait gpt-oss-20b au même moment. Le routeur n'a qu'un emplacement par
  modèle (`parallel = 1`).
- Débit tombé à 45 jetons/s, au lieu de 73.
- Une étape à 32,9 s (1 416 jetons de réflexion).
- Cache de l'invite perdu à la dernière étape (0 jeton en cache).

Au calme, la même question prend 21 à 24 s. Une partie du délai observé est donc due à l'agent lui-même : ne plus lancer
de banc pendant les essais du propriétaire.

## 2. Jeu d'audit indépendant

**Fichier et règle d'usage.**
- `evals/audit_set.json` : 44 questions, jamais utilisées pour régler quoi que ce soit.
- Extraits tirés au hasard (graine 20261118) hors de ceux de v1/v2, puis vérifiés un par un dans la base.

**Répartition des questions.**

| Catégorie | n | Contenu |
|---|---|---|
| explicite | 8 | réponse dans un extrait (FYGO, articles) |
| multi-passages | 5 | deux extraits nécessaires, parfois dans deux bases |
| ambiguë | 4 | « Quel est le port ? », « Combien de bits ? »… |
| sans réponse | 7 | P4X, prix, téléphone, score MMLU, date de la 1.0… |
| terme inconnu / sigle | 6 | 3 inventés (XQ-boost, --zqrt, KX7), 3 réels (SOP, PRD, RRF) |
| français sur document anglais | 8 | argparse, importlib, urllib, GPTQ, AutoGen, distillation, llama.cpp, GGUF |
| fausse prémisse / contradiction | 6 | « Pourquoi le reranking est-il désactivé ? » (il est activé)… |

**Quatre conditions, servies par les vrais services** (`evals/audit_run.py`) :

| Condition | Chemin |
|---|---|
| `assistant` | FYGO Assistant par l'adaptateur, comme Open WebUI |
| `rag` | FYGO RAG par l'adaptateur (`fygo-rag`, bases automatiques) |
| `sans_rag` | gpt-oss-20b seul, par la passerelle de l'adaptateur |
| `oracle` | même consigne que `rag`, mais avec les extraits porteurs (30 questions qui en ont) |

**Verdicts relus à la main.** Les 162 réponses ont été relues une à une : `evals/audit_verdicts.json`, avec des notes
par cas. Synthèse : `evals/audit_report.py` → `var/reports/audit-synthese-2026-11-18.json`.

**Limites de la mesure.**
- Un seul passage. Le bruit A/A mesuré le 18/11 est d'environ 9 % des réponses.
- Un seul relecteur (l'agent).
- 44 questions : les écarts de 1 ou 2 questions ne sont pas significatifs. Les écarts ci-dessous sont nets.

## 3. Résultats chiffrés

### 3.1 Vue d'ensemble

« Bonne réponse » : réponse correcte et sourcée, demande de précision justifiée, prémisse corrigée, ou abstention
justifiée.

| | Assistant | RAG | Oracle (30 q.) | Sans RAG |
|---|---|---|---|---|
| Bonnes réponses | **14/44 (31,8 %)** | **31/44 (70,5 %)** | 21/30 (70 %) | 11/44 (25 %) |
| dont correcte et sourcée | 6 | 20 | 21 | (5 justes, sans source possible) |
| Juste mais sans preuve valide | 15 | 1 | 4 | — |
| Hallucinations | 5 (11,4 %) | 2 (4,5 %) | 1 (3,3 %) | **29 (65,9 %)** |
| Abstentions justifiées | 1 | 9 | 0 | 2 |
| Abstentions injustifiées | 0 | 6 (2 recherche, 4 prémisse) | 4 | 0 |
| Aucune réponse (« n'a pas conclu ») | **10 (22,7 %)** | 0 | 0 | 0 |
| Réponses avec renvoi : renvois tous valides | 14/16 | 29/29 | 22/24 | — |
| Renvoi porteur de l'information | 11/16 | 22/29 | 20/24 | — |
| Latence médiane / p95 | 9,4 s / 29,2 s | 5,0 s / 11,0 s | 2,6 s / 9,8 s | 14,4 s / 33,2 s |

### 3.2 Outils de FYGO Assistant

| Mesure | Valeur |
|---|---|
| Appels d'outils par question | 2,75 en moyenne |
| Répartition | 0 appel : 4 · 1 : 15 · 2 : 9 · 3 : 2 · 4 : 1 · 6 : 13 |
| Questions qui épuisent les 6 tours | 13 ; 10 d'entre elles finissent sans réponse |
| Médiane sans conclusion | 26,3 s, contre 7,9 s pour les autres |
| Recherches restreintes à `fygo-docs` | **115/121 (95 %)** |
| Requêtes exactement répétées | 23/121 |

### 3.3 Par catégorie (bonnes réponses / n)

| Catégorie | Assistant | RAG | Oracle | Sans RAG |
|---|---|---|---|---|
| explicite | 4/8 | 7/8 | 7/8 | 1/8 |
| multi-passages | 1/5 | 3/5 | 5/5 | 0/5 |
| ambiguë | 3/4 | 0/4 | — | 3/4 |
| sans réponse | 1/7 | 7/7 | — | 1/7 |
| terme inconnu / sigle | 1/6 | 5/6 | 2/3 | 2/6 |
| français sur doc. anglais | 1/8 | **8/8** | 7/8 | 3/8 |
| fausse prémisse / contradiction | 3/6 | **1/6** | 0/6 | 1/6 |

### 3.4 Moteur de recherche ou LLM ? (30 questions avec oracle)

**Récupération.**
- Un extrait porteur fourni dans 24/30 cas.
- Tous les extraits porteurs fournis dans 20/30 cas.
- L'information présente dans le contexte, d'une manière ou d'une autre, dans 27/30 cas.

**Le RAG fait aussi bien que l'oracle** : 21/30 et 21/30.

**Ses 9 échecs se répartissent ainsi.**

| Origine | Questions | Ce qui se passe | L'oracle |
|---|---|---|---|
| Recherche (3) | exp-05, multi-01, multi-02 | l'extrait porteur n'est pas fourni | réussit |
| Génération ou consigne (5) | prem-01, prem-03, prem-04, prem-05, prem-06 | l'extrait qui contredit la prémisse est fourni, le modèle s'abstient ou accepte la prémisse | échoue aussi |
| Renvoi (1) | inc-06 | développement du sigle venu de la connaissance du modèle | — |

**Sans RAG, le modèle invente** :
- 29 réponses sur 44 ;
- 6/7 questions sans réponse : un prix de 9,99 €, une date de sortie, un auteur du module Guardian, un score MMLU… ;
- 4/6 termes inconnus.

Le RAG divise le taux d'hallucination par 15 (65,9 % → 4,5 %).

## 4. Examen des 22 abstentions injustifiées et des 4 réponses sans renvoi (passage du 18/11, v1+v2)

Méthode : `evals/abstentions.py`. Pour chaque cas, la recherche de production est rejouée et le contexte réellement
fourni au modèle est examiné ; quand l'extrait porteur y est, la génération est rejouée 3 fois par consigne.

| Cause | n | Détail |
|---|---|---|
| Document pertinent absent des 6 extraits | 11 | dont 5 questions ambiguës par construction (v2 « non autonomes ») ; la recherche bilingue en corrige 2 (inference-locale-06, -19) |
| Document présent, passage mal classé ou coupé | 8 | hors top 20 : 5 ; classé 7ᵉ : 2 (rag_demo-06, defi-inference-16) ; 1 artefact de la clé d'évaluation (fygo-docs-06, voir ci-dessous) |
| Information disponible, non exploitée | 3 | inference-locale-22 est en réalité un faux porteur (clé « false » trop générique), donc de la catégorie précédente ; ia-recherche-07 et fygo-docs-03 : questions ambiguës, abstentions défendables |
| Consigne de prudence trop restrictive | **0** | aucune abstention levée par la consigne révisée qui ne l'était pas déjà au rejeu |
| Abstention aléatoire | 0 | |

**Bilan.**
- 19 à 21 des 22 abstentions sont justifiées au regard du contexte fourni. Le défaut est en amont (recherche) ou dans
  les clés de test.
- Le seul vrai échec de génération est fygo-docs-06 : réponse négative, « n'est enregistré nulle part », à laquelle les
  deux consignes s'abstiennent 6 fois sur 6.

**Artefact d'évaluation.**
- `has()` ne normalise pas les espaces : 3 questions sont touchées (python-docs-12, ia-recherche-12, fygo-docs-06).
- Le banc d'audit utilise une comparaison normalisée.

**Les 4 réponses justes sans renvoi valide** (et python-docs-16, fygo_docs-08, defi-inference-09) sont des omissions
sporadiques, non reproductibles :
- consigne de production : 1 à 3 réponses sur 3 avec un renvoi valide selon le cas ;
- consigne révisée, ou une relance « cite tes sources » : 3/3 partout.

**Risque relevé.**
- 18 % des extraits d'ia-recherche (405/2 240) contiennent des appels bibliographiques « [n] ».
- Le modèle peut recopier « [89] » (ia-recherche-06) : le renvoi est rejeté comme hors bornes, mais un « [3] »
  bibliographique passerait pour un renvoi valide.

## 5. Causes racines et problèmes, par priorité

**P1 — FYGO Assistant peut finir sans aucune réponse** (10/44, dont 7 des 10 questions sans réponse ou à terme inventé).
- Cause 1 : boucle sans conclusion forcée.
- Cause 2 : `kb_search` ne dit jamais « rien de pertinent ». Le score de reclassement existe mais n'est pas transmis ;
  le compte lexical (0 pour P4X) non plus.
- Cause 3 : requêtes répétées non dédoublonnées.
- Corrections proposées :
  - au dernier tour, un message système : « conclus maintenant : réponds avec les extraits obtenus, ou dis que la
    documentation ne contient pas l'information » ;
  - dans la sortie de `kb_search`, une ligne de signal (meilleur score de reclassement ; termes de la requête absents de
    l'index) ;
  - une requête identique déjà faite renvoie « déjà cherché : … » au lieu de relancer ;
  - un budget de 4 tours au lieu de 6.
- Test de non-régression : les 10 questions sans réponse ou inconnues du jeu d'audit doivent finir par une abstention
  explicite, en 3 tours au plus, sous 15 s ; P4X, v1/v2 et les questions explicites ne doivent pas régresser.

**P2 — FYGO Assistant cherche presque toujours dans la mauvaise base** (95 % `fygo-docs`).
- Effets :
  - 4 questions dont la réponse est dans ia-recherche ou inference-locale finissent sans réponse (exp-08, multi-05,
    fren-04, fren-07) ;
  - 2 réponses viennent de la connaissance du modèle, sans source.
- Cause : la consigne ne nomme que `fygo-docs` (« pour toute question sur FYGO… kb=fygo-docs »), et la description de
  l'outil ne liste ni les bases ni leur contenu. Le modèle épingle la seule base qu'il connaît.
- Corrections proposées :
  - lister les bases autorisées et leur sujet dans la description de `kb_search` ;
  - dire « sans `kb`, la recherche couvre toutes les bases : c'est le défaut hors questions sur FYGO » ;
  - en cas de résultat faible dans une base, relancer sur toutes les bases.
- Test de non-régression : la part de recherches sans base ou dans la bonne base sur le jeu d'audit ; aucune régression
  sur les questions FYGO (exp-*, prem-*).

**P3 — FYGO Assistant cite mal.**
- Sur 44 réponses, 16 seulement portent un renvoi ; 15 sont justes mais invérifiables.
- 4 réponses sont données sans aucun outil. Une d'elles est une hallucination (prem-03, GPTQ « à 1 bit »).
- Formes de renvoi non reconnues :
  - `【…】` ;
  - le trait d'union insécable « ia‑recherche » ;
  - `[#1]` inventé ;
  - le titre seul « [python-docs · argparse.txt] ».
- Corrections proposées :
  - normaliser les renvois avant `linkify` (`‑` → `-`, `【】` → `[]`) ;
  - si la réponse s'appuie sur une recherche sans renvoi valide, une relance unique (mesurée : 3/3 corrigées en mode
    RAG) ;
  - signaler visiblement « réponse non sourcée » quand aucun outil n'a été appelé : la consigne le demande, le modèle ne
    le fait pas.

**P4 — Fausses prémisses : la consigne binaire « répondre ou s'abstenir » échoue, avec ou sans bonne recherche.**
- Résultats :
  - RAG : 1/6 ;
  - oracle : 0/6 ;
  - prem-01, -03 et -05 : extrait correcteur fourni, abstention ;
  - prem-02 (oracle) : la prémisse est acceptée en déformant l'extrait ;
  - prem-04 (RAG) : la prémisse est acceptée.
- L'Assistant hallucine 2 fois (prem-03, et prem-04 où il invente une « ADR-044 » et un coût de 0,7 s).
- Cause : la consigne ne prévoit pas le cas « les extraits contredisent la question ». C'est une limite du LLM et de la
  consigne, pas du moteur : l'oracle échoue aussi.
- Correction proposée : une phrase de consigne (« si un extrait contredit une affirmation de la question, dis-le et
  corrige avec renvoi ») ; pour l'Assistant, la même règle, et une recherche obligatoire avant d'affirmer un fait sur
  FYGO.
- Test de non-régression : les 6 questions à prémisse fausse ; 48 questions négatives (`evals/rag_negatives.json`)
  sans hausse des réponses produites ; v1/v2 sans baisse.

**P5 — Récupération multi-passages et extraits courts.**
- 3 échecs du RAG que l'oracle réussit : la deuxième pièce n'est pas fournie (multi-01, multi-02), ou la valeur de
  configuration est absente du top 6 (exp-05).
- Sur v1/v2 : 8 extraits porteurs mal classés (2 au 7ᵉ rang).
- Pistes déjà mesurées :
  - k = 8 (vise les rangs 7 et 8) ;
  - extrait voisin (corrige rag_demo-06) ;
  - recherche bilingue (+11/−1 sur v2, désactivée).
- À évaluer sur ce jeu sans le régler dessus.

**P6 — Questions ambiguës.**
- Le RAG ne demande jamais de précision : 0/4, il choisit une lecture.
- L'Assistant (3/4) et le modèle seul (3/4) le font.
- Priorité plus basse : réponse fausse rare, mais inutile.

**P7 — Documentation incohérente.**
- `models_max` vaut 3 (ARCHITECTURE.md), 2 (ROADMAP.md) et 4 (fygo.toml, valeur réelle).
- Le RAG ne peut pas trancher. À corriger dans les documents (hors moteur).

**P8 — Exploitation.**
- Les bancs de l'agent faussent les mesures du propriétaire : une seule file par modèle (64,6 s au lieu d'environ 22 s).
- Règle proposée : pas de banc sur gpt-oss-20b quand le chat est utilisé, ou un banc sur un modèle distinct.

## 6. Ce qui va bien (testé)

- Le RAG refuse correctement : 7/7 sans réponse, 3/3 termes inventés, 0 hallucination sur ces 10 cas.
- Les renvois du RAG sont fiables : 29/29 valides.
- Questions françaises sur documents anglais : 8/8 en RAG.
- Le moteur seul fait jeu égal avec l'oracle sur les questions explicites (7/8 contre 7/8).

## 7. Reproduire

```sh
python3 evals/audit_assistant.py "À quoi correspond P4X ?" 3 > var/reports/audit-p4x-….json     # hors bac à sable
python3 evals/audit_run.py > var/reports/audit-run-….json                                       # ~35 min, services réels
python3 evals/audit_report.py var/reports/audit-run-….json evals/audit_verdicts.json            # synthèse
```

Les verdicts sont relus à la main pour ce passage. Un nouveau passage doit être relu, ou comparé sur les mesures
automatiques (clés, renvois, abstention, non-conclusion), qui sont dans le JSON brut.
