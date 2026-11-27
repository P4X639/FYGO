# V0.24 — Chantier F : de l'Observatoire à des décisions (5 pistes au plus)

**Sources :** les données **existantes**, lues le 26/11/2026 vers 21 h et sans aucune collecte :
`fygo intel observatoire --recommandations` et `--pistes`, le dernier passage de `fygo watch` (26/11, 10 h 55) et les
mesures internes des missions V0.20 à V0.22.

**Garde-fous :** rien n'a été installé ni téléchargé, et aucun code tiers n'a été exécuté.

## 1. Diagnostic : l'Observatoire agrège plus qu'il ne recommande

| Constat (mesuré le 26/11) | Effet |
|---|---|
| Recommandations : **15 sur 15** portent le score de légitimité 50, qui signifie « données insuffisantes » | le classement repose sur l'intérêt déclaré, pas sur une émergence confirmée |
| Pistes : **8 projets sur 10** à « pertinence FYGO 100/100 » | la pertinence, calculée par mots-clés, **sature** et ne discrimine plus |
| Compatibilité matérielle : « non déterminée » ou « favorable a priori » (mentions de mots comme *vulkan*, *gguf*) | aucune vérification Strix Halo, aucune taille mémoire |
| Modèles : **7 sur 7** sont des modèles de très grande taille, classés sur LMArena (MiMo-V2.6-Pro, GLM-5.3, Kimi K3, DeepSeek-V4.1…), avec la réserve « taille, quantification » non résolue | aucun ne peut être déclaré exécutable sur 128 Go unifiés sans vérification |
| Briques réellement utilisées (`fygo watch`) : **llama.cpp en retard** (v1.1.0 publiée ; b12418 en service) | c'est le signal le plus directement exploitable, et il n'apparaît pas dans les recommandations |

**Conséquence :** la piste 5 corrige l'Observatoire lui-même. Les pistes 1 à 4 s'appuient sur les signaux fiables : les
briques suivies et les mesures internes.

## 2. Pistes prioritaires

### Piste 1 — Mettre à jour le moteur d'inférence llama.cpp (Vulkan)

- **Source et date :** `fygo watch` du 26/11/2026, 10 h 55 (`behind: ggml-org/llama.cpp`, dernière version v1.1.0).
  **b12430 Vulkan est déjà présent** dans `~/upstream/llama.cpp-b12430-vulkan` (téléchargé lors d'une mission antérieure,
  jamais mesuré).
- **Compatibilité :** binaire Vulkan, comme b12418, qui est validé sur la Radeon 8060S.
- **Maturité :** version publiée ; changements à lire dans les notes de version (à vérifier).
- **Bénéfice attendu :** débit et lecture d'invite. Le gain est inconnu ; c'est l'objet du protocole.
- **Risques :** régression de compatibilité des préréglages (`ubatch`, `spec-type`), du format de réponse, du mode routeur.
- **Coût :** nul pour b12430. v1.1.0 demande un téléchargement d'environ 30 Mo, **soumis à accord**.
- **Protocole :**
  1. Routeur d'essai sur :8085 avec le binaire b12430 et le même préréglage.
  2. Sous verrou GPU, `docs/mesures-v020/ubprod.py` (invite de 5 500 jetons ; lecture, génération, VRAM) sur gpt-oss-20b
     et qwen3.6.
  3. Un passage de rc5 sur un jeu consommé, pour la latence de bout en bout.
  4. Garde thermique active.
- **Adoption :** lecture d'invite ou génération +5 % au moins, aucune régression de justesse (même nombre de réponses justes
  à ±1 sur 40), 0 erreur en 1 h. **Rejet :** sinon.

### Piste 2 — Routage par complexité entre les modèles locaux (Assistant)

- **Source et date :** mesures internes (V0.22, `docs/V022-RESSOURCES.md`) :
  - gpt-oss-20b : 0,04 s à chaud, 12 Gio ;
  - qwen3.6 : chargement en 12 s, 21 Gio ;
  - gpt-oss-120b : chargement en 41,7 s, 82 Gio.

  Le chantier A de la V0.24 les compare sur des tâches représentatives.
- **Compatibilité :** les trois modèles sont déjà installés et servis par le routeur.
- **Bénéfice attendu :** meilleure justesse sur les questions complexes sans dégrader la médiane. **Hypothèse à vérifier,
  pas un acquis :** un plus grand modèle n'est pas forcément meilleur.
- **Risques :** le chargement du 120b (42 s) et l'éviction du 20b font exploser la latence ; VRAM et températures.
- **Coût :** temps GPU seulement.
- **Protocole :** chantier A (jeu n° 13 gelé, 2 passages par configuration, 8 critères).
- **Adoption :** gain de justesse significatif (borne basse de l'IC > 0) **et** p95 ≤ 30 s.

### Piste 3 — Moteur ONNX pour l'OCR

- **Source et date :** `docs/V022-DOCUMENTS.md` (26/11). RapidOCR fonctionne avec le moteur torch CPU : 0,9 à 1,7 s par
  page et 1,1 Gio de RAM. Le moteur ONNX n'est pas installé (`onnxruntime` absent).
- **Compatibilité :** CPU x86-64, Zen 5.
- **Maturité :** onnxruntime est mûr (Microsoft, MIT).
- **Bénéfice attendu :** une RAM et une latence plus faibles. **Non mesuré.**
- **Risques :** une dépendance de plus dans venv-docling ; licence des modèles inchangée (Apache-2.0).
- **Coût :** téléchargement d'environ 20 Mo, **soumis à accord**.
- **Protocole :** le même corpus de difficulté croissante que le chantier B, avec CER et WER, temps et RAM, torch contre
  ONNX.
- **Adoption :** −30 % de temps ou de RAM, à qualité égale (CER ±0,5 point).

### Piste 4 — Outils de données déterministes plutôt que des modèles d'agents spécialisés

- **Source et date :** `docs/V022-OUTILS.md` (26/11). Arguments construits par le modèle : 21,7 % de bout en bout ;
  stratégie mixte (règles, puis modèle en repli) : 97,8 %, avec une médiane de 0,1 s.
- **Lecture :** pour les données, la fiabilité vient d'un **calcul déterministe**, pas d'un modèle plus gros ni d'un modèle
  d'agent spécialisé.
- **Bénéfice :** fiabilité et latence divisée par 100.
- **Risques :** couverture des formulations, à mesurer sur jeu neuf (chantier C).
- **Coût :** nul.
- **Protocole et adoption :** chantier C (jeu gelé de 71 scénarios, critères fixés).

### Piste 5 — Rendre l'Observatoire décisionnel (amélioration de l'existant, sans nouvelle infrastructure)

- **Source :** le diagnostic du § 1.
- **Changements proposés (envisagés, non développés), dans `fygo/intel` :**
  1. **Filtre de compatibilité matérielle des modèles :** taille quantifiée estimée (paramètres × bits) ≤ 100 Gio, sinon
     « non exécutable ici ». Quand la taille est inconnue, la mention est « à vérifier », jamais « recommandé ».
  2. **Dé-saturation de la pertinence :** pondérer par la présence de **briques utilisées par FYGO** (llama.cpp, Vulkan,
     GGUF, Open WebUI, SearXNG, MarkItDown, RapidOCR) et non par de simples mots-clés de domaine.
  3. **Remonter `fygo watch` en tête :** les versions en retard des briques en service sont le premier signal à traiter.
  4. Chaque recommandation porte un **protocole de bench** (`fygo intel bench`) et des **critères d'adoption ou de rejet**
     écrits avant la mesure.
- **Coût :** quelques heures de développement et des tests.
- **Risques :** faibles, lecture seule.
- **Adoption :** sur le même jeu de données, les recommandations du dessus ne sont plus à légitimité 50, et aucun modèle de
  plus de 100 Gio n'est recommandé.

## 3. Décisions à prendre par le propriétaire

| Piste | Décision | Coût |
|---|---|---|
| 1 | essai de b12430 (déjà présent) : **à engager pendant cette mission** si le verrou GPU le permet ; v1.1.0 : accord de téléchargement | nul / environ 30 Mo |
| 2 | aucune : le chantier A de la V0.24 l'évalue | GPU |
| 3 | accord pour installer onnxruntime dans venv-docling | environ 20 Mo |
| 4 | activation des outils si le chantier C tient ses critères (déjà autorisée) | — |
| 5 | accord pour développer les 4 changements de l'Observatoire | quelques heures |
