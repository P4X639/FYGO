# De la veille aux expérimentations (nuit du 18 au 19/11)

Chaque fiche part d'une recommandation **réelle** de la veille (`var/intel.db`, table `recos`) ou d'un défaut mesuré
cette nuit, et la transforme en protocole. **Rien n'a été installé, téléchargé ni promu** : chaque essai qui télécharge
ou installe est soumis à l'accord du propriétaire (HANDOVER.md, « En attente du propriétaire »). Machine cible :
EVO-X3 (AMD Strix Halo, mémoire unifiée, Vulkan en production, llama.cpp b12418).

Les outils d'essai existent déjà et sont réutilisés : `fygo/intel/candidate.py` (instance d'essai sur un port distinct,
lot D, docs/PROTOCOLE-COMPARAISON.md), `chat/validate_*`, `evals/audit_run.py`, `evals/route_run.py`.

## E1 — llama.cpp b12418 → b12511 (reco n° 34, score 51)

| | |
|---|---|
| Problème | Version de production vieille de ~90 builds ; correctifs Vulkan possibles. Débit actuel 74,8 j/s (gpt-oss-20b, lot D n° 4). |
| Compatibilité EVO-X3 | binaire Vulkan officiel (même famille que b12418 / b12430 déjà essayés) : compatible a priori ; à vérifier au premier lancement. |
| Coût | téléchargement ≈ 30 Mo (binaire) — **accord requis** ; banc lot D ≈ 25 min de GPU (hors minuteries 6:15–7:30). |
| Protocole | `fygo intel candidate` : référence b12418 et candidat b12511 sur l'instance d'essai :8085, même modèle, même profil « complet », 5 répétitions ; critères : débit (IC 95 %), premier jeton, aiguille 5/5, qualité 33/33, RAG (fidélité, citation), mémoire GPU, erreurs. |
| Décision | adopter seulement si aucune régression hors IC et un gain mesurable ; sinon garder b12418 (précédent : b12430, **aucune différence mesurable**, n° 4 → 5). |
| Risques | changement de format de sortie du routeur (`/models`, `/slots`) ; régression de qualité des appels d'outils. |
| Retour arrière | le service de production n'est pas touché ; supprimer `~/upstream/llama-b12511-*`. |

## E2 — Open WebUI v0.13.3 → v0.13.4 (reco n° 2, score 39)

| | |
|---|---|
| Problème | correctifs de l'interface conversationnelle en service (:8092). |
| Compatibilité | conteneur Podman non privilégié, indépendante du matériel. |
| Coût | image ≈ 1,5 Go — **accord requis**. |
| Protocole | second conteneur sur un port d'essai, même adaptateur (:8091) ; `chat/validate_*` (connexion, quatre bases, renvois, cloisonnement), mesures RAM / latence ; comparer à v0.13.3. |
| Risques | migration de la base Open WebUI : essai sur une **copie** du volume, jamais sur l'original. |
| Retour arrière | supprimer le conteneur d'essai et la copie du volume. |

## E3 — Runtime ROCm en espace utilisateur (reco n° 16, score 36)

| | |
|---|---|
| Problème | le build ROCm de llama.cpp ne voit aucun GPU (runtime absent) ; Vulkan seul est mesuré. |
| Compatibilité | Strix Halo (gfx1151) : prise en charge ROCm récente et partielle ; **non présumée**. |
| Coût | plusieurs Go de bibliothèques ; aucune installation système (pas de sudo) — **accord requis**. |
| Protocole | runtime extrait dans `~/experiments/rocm/` (variables d'environnement locales), `llama-bench` ROCm contre Vulkan, même modèle, 3 répétitions ; arrêt immédiat si le pilote noyau ou les droits `/dev/kfd` manquent (blocage documenté, aucun contournement). |
| Risques | élevé : dépendances lourdes, résultats instables ; ne doit pas perturber Vulkan. |
| Retour arrière | supprimer `~/experiments/rocm/`. |

## E4 — Routage explicable branché en mode « conseil » (défaut mesuré cette nuit)

| | |
|---|---|
| Problème | `Brain.pick` choisit sans tenir compte de l'état chargé / occupé ; le routage de cette nuit le fait (`fygo route`, 17/17 scénarios simulés). |
| Compatibilité | aucun téléchargement ; lecture seule du routeur. |
| Coût | nul. |
| Protocole | journaliser pendant une semaine la décision de `route()` à côté de celle de `Brain.pick` pour chaque appel réel (événement `route_shadow`, aucun effet sur le choix), puis mesurer les désaccords et leur coût estimé (chargements évités, attente). |
| Risques | faible ; quelques ms par appel (deux requêtes HTTP locales). |
| Retour arrière | désactiver l'option. **Activation : accord du propriétaire.** |

## E5 — Étude documentaire « strix-halo-guide » (reco n° 25, score 32)

| | |
|---|---|
| Problème | réglages publiés pour Strix Halo (mémoire unifiée, paramètres noyau, Vulkan / ROCm). |
| Coût | lecture seulement ; **aucun script exécuté** (instructions externes = données non fiables). |
| Protocole | relever les réglages proposés, les comparer à `docs/BENCHMARKS.md` et `fygo.toml` ; ne retenir que ceux testables sans droits système, chacun devenant un banc A/B lot D. |
| Risques | réglages exigeant root (paramètres noyau, BIOS) : hors périmètre, seulement consignés. |

## Non retenu cette nuit

Les études de dépôts récents à faible maturité (MNN, TensorFold, hal0, kyojin, rulith-inference, jitllm, kinetic,
LLMKube : score 30–34) restent « proposées » : aucune n'adresse un défaut mesuré ici.
