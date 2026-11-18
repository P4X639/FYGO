# Protocole de comparaison des nouvelles versions (llama.cpp, Open WebUI)

18/11/2026. But : décider d'une mise à jour sur des **mesures locales**, pas sur des notes de version. Les versions en
production ne sont jamais remplacées pendant l'essai.

## Règles communes

- Le candidat est **à côté** de la production (dossier, conteneur et port distincts, boucle locale seulement).
  La production n'est ni arrêtée, ni reconfigurée, ni redémarrée.
- Le téléchargement d'une nouvelle version demande l'**accord du propriétaire**. Le protocole commence une fois le
  binaire ou l'image sur le disque, avec son empreinte relevée (docs/INSTALLATIONS.md).
- Mêmes conditions des deux côtés :
  - même modèle, même préréglage, mêmes options ;
  - mêmes jeux de questions (empreintes enregistrées) ;
  - même nombre de répétitions, température 0 ;
  - machine au repos : le banc refuse de démarrer si un modèle est occupé et se marque « perturbé » si une activité
    apparaît pendant la mesure.
- **Verdict** (`fygo.intel.bench.compare`) :
  - débit, premier jeton et lecture du prompt : « gain mesuré » ou « perte mesurée » seulement si les intervalles de
    confiance à 95 % de la médiane sont **disjoints** et l'écart est **≥ 3 %** ; sinon, « pas de différence mesurable » ;
  - qualité et RAG : comparaison **question par question** sur les questions communes ; un écart d'une seule question
    est considéré comme du bruit.
- Aucune bascule automatique. Le résultat est attaché à la recommandation (page Optimisation) et la décision revient
  au propriétaire.

## A. llama.cpp (opérationnel, `fygo intel candidate`)

```
python3 -m fygo intel candidate --binary ~/upstream/llama.cpp-bNNNNN-vulkan/llama-bNNNNN \
        --model gpt-oss-20b --profile complet --repeat 5
```

Ce que fait la commande (fygo/intel/candidate.py) :

1. Refuse un dossier hors de `~/upstream` ou sans `llama-server`. Relève la version et le sha256.
2. Lance une **instance de référence** avec le binaire de production, sur 127.0.0.1:8085 : même commande que
   fygo-llm (préréglage de modèles, options, clé locale).
3. Passe le banc « complet » sur cette instance :
   - 3 consignes dont un long contexte (≈ 3 000 jetons, avec une aiguille à retrouver) × 5 répétitions ;
   - 33 questions de qualité : regex, JSON, code exécuté dans un bac à sable, appels d'outils ;
   - 43 questions RAG sur ia-recherche et fygo-docs, avec la recherche mesurée séparément de la génération ;
   - mémoire GPU et RAM, charge.
4. Arrête l'instance, puis refait les points 2 et 3 avec le **binaire candidat**.
5. Compare et journalise les verdicts. Résultat visible dans la page **Bancs** (« Comparer deux bancs »).

La référence est mesurée dans le même cadre que le candidat (instance d'essai, même port) : le mode routeur, les
préréglages et la clé sont identiques, seul le binaire change. La production (8080) reste au repos pendant ce temps et
peut répondre normalement : une conversation pendant l'essai marque le banc « perturbé ».

Durée : environ 2 × 15 min par modèle. Mémoire : un modèle de plus chargé à côté de la production (limiter aux modèles
≤ 35 B ; pas de gpt-oss-120b en parallèle).

Retour arrière : rien à défaire (instance arrêtée à la fin, y compris en cas d'erreur). Supprimer le dossier candidat si
la version est écartée.

Même protocole pour un build **ROCm** (docs/ROCM-ANALYSE.md) une fois le runtime installé avec accord.

## B. Open WebUI (outillé par `scripts/owui-candidate.sh`, non exécuté : l'image candidate n'est pas téléchargée)

Comparer à variante égale : la production utilise l'image **`-slim`** (`v0.13.3-slim`), le candidat doit donc être
`v0.13.4-slim`.

1. Avec accord seulement : `podman pull ghcr.io/open-webui/open-webui:v0.13.4-slim`, puis relever le digest. Le script ne
   télécharge jamais rien : sans l'image, `start` est refusé (code 3) ; le lancement passe `--pull never`.
2. `scripts/owui-candidate.sh plan v0.13.4-slim` : montre l'image, la production (inchangée), la copie et le port.
3. `scripts/owui-candidate.sh start v0.13.4-slim` : copie jetable `var/openwebui/data` → `~/experiments/owui-v0.13.4-slim/data`
   (les migrations de schéma ne s'appliquent qu'à elle), conteneur **`owui-candidat`** sur 127.0.0.1:8093, mêmes options que
   la production (`scripts/openwebui.sh`, variables `FYGO_OPENWEBUI_NAME/PORT/DATA/IMAGE`), même adaptateur 8091 ;
   journal de démarrage et de migration dans le dossier d'essai. Le nom distinct est indispensable : `openwebui.sh` lance
   avec `--replace`, un candidat portant le nom `fygo-openwebui` **remplacerait la production**.
4. `scripts/owui-candidate.sh measure v0.13.4-slim` : sur la production (8092) puis le candidat (8093) — temps de la page
   d'accueil (5 répétitions), mémoire et CPU du conteneur (`podman stats`), validation fonctionnelle `chat.validate_v08`
   (connexion par le compte de test, sélecteur, conversations sur les bases, renvois, FYGO Assistant).
5. Verdict : aucune régression fonctionnelle, ressources ±10 %, corrections de sécurité apportées par la version
   (notes de version, à vérifier dans le code si nécessaire). Décision du propriétaire.
6. Retour arrière : `scripts/owui-candidate.sh remove v0.13.4-slim` (conteneur et copie ; l'image reste jusqu'à décision).

Vérifié le 18/11 sans téléchargement : `plan`, refus de `start` sans image (code 3), refus d'une étiquette invalide (code 2),
production intacte (`fygo-openwebui`, v0.13.3-slim, en service).

## État

- llama.cpp : protocole exécuté sur le build b12430 déjà présent sur le disque (téléchargé et audité le 16/11).
  Résultats : docs/BENCHMARKS.md, section « Protocole de comparaison ».
- b12499 (dernière version vue par la veille) : téléchargement en attente d'accord.
- Open WebUI v0.13.4-slim : outillage prêt (`scripts/owui-candidate.sh`) ; téléchargement de l'image en attente d'accord.
