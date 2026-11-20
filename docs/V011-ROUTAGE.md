# FYGO OS V0.11 — routage des modèles (20/11/2026)

Rien n'a été chargé, déchargé ni réglé pour ce chantier : la production partage le GPU. Les chiffres viennent de mesures
**déjà faites** (docs/V010-BENCHMARKS.md § 5, jeu 4 de l'Assistant) et d'une mesure **passive** nouvelle : le coût réel de
chargement relu dans le journal de fygo-llm (`scripts/charge-modeles.py`, 109 chargements du 13 au 20/11).

## 1. Mesures

| Modèle | Mémoire | Débit | Premier jeton (seul) | Chargement (médiane, journal) | Assistant, jeu 4 |
|---|---|---|---|---|---|
| gpt-oss-20b | 11,6 Gio | 75,8 t/s | 0,09 s | **4,0 s** (37 fois, 1,2 à 5,7 s) | 28,0/32 (palier 5), médiane 15 à 20 s |
| qwen3.6-35b-a3b | 20,9 Gio | 61,7 t/s | 0,05 s | **8,0 s** (27 fois, 7,2 à 11,7 s) | 31,0/32 (+3, p = 0,11), médiane 21,5 s, p95 74 s |
| gpt-oss-120b | 60,0 Gio | 51,1 t/s | — | **21,1 s** (21 fois, 20,0 à 31,6 s) | non mesuré (ne cohabite pas avec les deux autres) |
| embeddings / reclassement 0,6B | < 1 Gio | — | — | 0,7 s / 1,0 s | — |

Concurrence (V0.10) : deux requêtes sur le **même** modèle font la queue (premier jeton 2,3 à 3,3 s) ; sur deux modèles
différents, elles partagent le GPU (chaque génération ≈ 30 % plus lente).

Évictions relevées : charger le 120b libère le 20b (5 fois), puis le 20b doit être rechargé (≈ 4 s) ; qwen3.6 → 20b, 3 fois.
Le coût réel d'un passage au 120b est donc ≈ 21 s **plus** ≈ 4 s pour revenir, et il bloque toute autre conversation.

## 2. Proposition : routeur explicable, forçage manuel

| Tâche | Modèle proposé | Raison mesurée |
|---|---|---|
| conversation rapide, culture générale | gpt-oss-20b | premier jeton 0,09 s, toujours chargé |
| recherche documentaire (Assistant) | gpt-oss-20b (palier 5) | 28/32 ; qwen3.6 fait +3 sans significativité pour une latence ×2 au p95 |
| raisonnement long, programmation | qwen3.6-35b-a3b **sur demande** | coût de chargement 8 s acceptable, cohabite avec le 20b |
| tâche très difficile, sans contrainte de temps | gpt-oss-120b **uniquement forcé** | 21 s de chargement + éviction du 20b ; jamais automatique |
| analyse de données | gpt-oss-20b + outil `data_analyse` | les calculs sont faits par le code, pas par le modèle |
| images | Z-Image Turbo (Creative) | contrôle d'admission mémoire existant |
| missions (agents) | gpt-oss-20b ; 120b seulement si la mission le demande et que le GPU est libre | une mission longue ne doit pas évincer le chat |

Forçage manuel : déjà possible. Dans Open WebUI, on choisit le modèle (`gpt-oss-120b`, `qwen3.6-35b-a3b`) ; en ligne de
commande, `--model`. Le routage **conseil** de la V0.9 (`fygo route`, journal seul) reste désactivé en décision automatique :
son accord avec le meilleur choix mesuré n'est que de 30 % (V0.10).

**Décision : aucun routage automatique en V0.11.** Le tableau ci-dessus sert de règle affichée dans `fygo_plan` et dans la
documentation. Un routage automatique ne serait justifié que si une mesure montrait un gain de qualité **significatif**
pour une catégorie de tâches. Ce n'est le cas pour aucune aujourd'hui.

## 3. Cache et mise en veille

- La mise en veille du routeur (déchargement après inactivité) explique les rechargements 20b → 20b (9 fois). Chacun coûte
  4 s au premier message après une pause : c'est acceptable, et cela libère 11,6 Gio.
- Le cache d'invites du 20b occupe de la mémoire libre (critère « mémoire libre ≥ 8 Gio » de `release-check` en échec
  pendant les évaluations). À étudier : plafonner ce cache (`--cache-ram`). Cela demande de redémarrer fygo-llm, donc
  l'accord du propriétaire.
- Le décodage spéculatif n-grammes (+13 à +41 % sur le documentaire, V0.10) reste la seule optimisation mesurée sans
  téléchargement. Son activation demande aussi un redémarrage de fygo-llm, sur accord.
