# Centre d'innovations (V0.9, nuit du 19 au 20/11) — EXPÉRIMENTAL, lecture seule

Proposition E de docs/PROPOSITIONS-V09.md. Une **fiche décisionnelle** par recommandation de la veille (FYGO Intelligence).
Section « Centre d'innovations » en bas de `/dashboard/innovations`, API `GET /api/intel/fiches`, commande
`python3 -m fygo intel fiches [--json]`. Code : `fygo/intel/fiches.py`.

## Critères d'acceptation (fixés au début du chantier)

1. Chaque fiche contient : synthèse, intérêt concret pour FYGO, prérequis, gains potentiels, risques, tests nécessaires,
   recommandation argumentée, statut (à évaluer / mesurée / adoptée / rejetée), source et date de l'élément de veille.
2. **ADR-064** : « adoptée » n'apparaît qu'avec un verdict « gain mesuré » d'un banc **lié à la fiche** ; une décision
   « adoptée » sans ce verdict est affichée « à évaluer » avec une anomalie (test).
3. **Contenu de veille = donnée non fiable** : cité tronqué, caractères de contrôle et de direction retirés, jamais
   interprété (test avec une consigne piégée : elle apparaît comme texte, la recommandation n'en dépend pas) ; la page
   construit le DOM par nœuds texte (pas d'`innerHTML`, test) et n'ouvre en lien que les adresses `http(s)`.
4. Lecture seule : `intel.db` ouverte en `mode=ro` (test : fichier inchangé octet pour octet) ; aucun téléchargement, aucun
   lien suivi, aucune exécution.
5. Recommandations produites par **règles lisibles** (pas par un modèle) : chacune se relit et se conteste.

## Résultat sur la veille de production (copie de `var/intel.db`, 20/11 vers 0 h)

42 recommandations dans la base ; 3 « remplacées » (anciennes versions de llama.cpp) écartées ; **39 fiches**.
Statuts : **39 à évaluer**, 0 mesurée, 0 adoptée, 0 rejetée (aucune décision du propriétaire enregistrée, aucun banc lié à
une recommandation). Texte intégral : `var/reports/innovations-fiches.txt`.

| Priorité | Nombre | Contenu |
|---|---|---|
| haute | 1 | **Qwen3.6-35B-A3B-MTP** (unsloth) : têtes de prédiction multi-jetons → décodage spéculatif possible, gain de vitesse à modèle inchangé. Premier test, sans téléchargement : vérifier la prise en charge MTP de l'architecture qwen35moe dans llama.cpp b12418. |
| moyenne | 11 | mise à jour de llama.cpp (b12418 → b12532) ; runtime ROCm ; 9 dépôts liés à Strix Halo à lire (étude documentaire) |
| basse | 17 | Open WebUI v0.13.4 ; 6 redistributions officielles des poids gpt-oss (utiles seulement pour vérifier l'empreinte du fichier en service) ; quantifications de l'embedding ; gpt-oss-120b élagué (REAP « unhealed ») ; 7 projets sans lien direct |
| aucune | 10 | rejet proposé : 2 variantes sans garde-fous (« abliterated », « antidoom »), 4 spécialisations de domaine (médical, juridique…), 3 miroirs et 1 adaptateur LoRA non documenté |

Fiche la plus étayée par une mesure : **llama.cpp**. La dernière comparaison de moteurs enregistrée (banc n° 4, b12418,
contre banc n° 5, b12430, protocole ADR-064) donne « pas de différence mesurable » (+0,5 % en génération, 33/33 de part et
d'autre). La fiche la cite comme **mesure apparentée** (autre version) : indicative, elle ne vaut pas verdict, d'où le statut
« à évaluer ». Recommandation : évaluer b12532 seulement pour un changement Vulkan/AMD annoncé (1 passage sur 39 versions).

### Premier test de la fiche « Qwen3.6 MTP » (fait cette nuit, lecture seule, sans téléchargement)

- **Le moteur en service sait l'exploiter** : `llama-server --help` de b12418 propose `--spec-type … draft-mtp …`, et
  `libllama` contient le graphe MTP de l'architecture `qwen35moe` (« QWEN35MOE MTP: missing LM head… »).
- **Le fichier en service n'a pas la tête MTP** : en-tête GGUF de `Qwen3.6-35B-A3B-UD-Q4_K_M.gguf` lu par
  `fygo.intel.inventory.gguf_header` — aucune clé `nextn` / `mtp`, 40 blocs. Il faut donc le fichier « MTP »
  (téléchargement : accord du propriétaire).
- Test suivant proposé, après accord : instance d'essai sur un port libre, banc complet qwen3.6 avec et sans
  `--spec-type draft-mtp`, verdict ADR-064 sur le débit et McNemar sur la qualité.
- Piste voisine **sans téléchargement** : le même moteur offre le décodage spéculatif par n-grammes (`ngram-simple`,
  `ngram-cache`…), sans modèle d'ébauche. Il demanderait une instance d'essai du llama-server (≈ 12 Gio GPU pour
  gpt-oss-20b) : non lancée cette nuit (GPU partagé avec le chantier fiabilité), proposée dans docs/ARCHITECTURE-V09.md.

## Règles de recommandation (fygo/intel/fiches.py)

| Type | Règle |
|---|---|
| `maj:llama.cpp` | essai isolé banc référence / candidat ; recommandation conditionnée par la dernière comparaison de moteurs |
| `maj:` autre | attendre une version corrective ou un besoin ; relire la nouveauté (surface d'attaque) |
| `modele:` MTP | priorité haute (seul gain de vitesse à modèle constant) |
| `modele:` sans garde-fous, domaine, miroir, LoRA | rejet proposé (motif affiché) |
| `modele:` éditeur reconnu (ggml-org, unsloth, lmstudio-community) | basse : mêmes poids, sauf quantification différente |
| `modele:` embedding | basse : déjà servi en Q8_0 (1,5 Gio) |
| `local:` ROCm | moyenne : seule une mesure locale tranchera |
| `etude:` | « lire » si le dépôt ou sa description parle de Strix Halo, sinon veille passive |

Le rejet reste une **proposition** : seul le propriétaire change un statut (bouton existant de `/dashboard/optimisation`).

## Limites

- La pertinence vient du score de la veille et de règles simples ; une fiche « lire » ne garantit pas l'intérêt du dépôt.
- La synthèse est celle de la veille (souvent les étiquettes Hugging Face) : pauvre pour les modèles.
- Aucun banc n'est encore lié à une recommandation (`benches.reco_id` vide) : le statut « mesurée » n'apparaîtra qu'après
  un banc lancé depuis une fiche (`/api/intel/bench` avec `reco`).
