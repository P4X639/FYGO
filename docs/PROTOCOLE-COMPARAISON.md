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

## B. Open WebUI (protocole écrit, non exécuté : l'image candidate n'est pas téléchargée)

1. Avec accord : `podman pull ghcr.io/open-webui/open-webui:v0.13.4`, puis relever le digest de l'image. L'image de
   production reste en place, conteneur inchangé.
2. Copier la base : `cp -a var/openwebui/data ~/experiments/owui-v0.13.4/data`. La copie est jetable, la production
   n'est pas touchée et les migrations de schéma de la nouvelle version ne s'appliquent qu'à la copie.
3. Lancer un **second conteneur** sur 127.0.0.1:8093 (mêmes options que `scripts/openwebui.sh`, volume = la copie,
   même adaptateur 8091 en lecture). Aucun port public.
4. Mesures, identiques sur la production (8092) et sur le candidat (8093) :
   - fonctionnelles : `chat/validate_v08.py` et `chat/validate_assistant.py` pointés sur chaque instance (connexion,
     sélecteur, conversations sur les bases, renvois, FYGO Assistant) ;
   - ressources : RAM et CPU du conteneur au repos et pendant 10 questions (`podman stats`) ;
   - latence de l'interface : temps de la page d'accueil et d'une réponse complète par l'API d'Open WebUI,
     5 répétitions ;
   - migrations : journal de démarrage, erreurs.
5. Verdict : aucune régression fonctionnelle, ressources ±10 %, corrections de sécurité apportées par la version
   (notes de version, à vérifier dans le code si nécessaire). Décision du propriétaire.
6. Retour arrière : `podman rm -f owui-candidat && rm -rf ~/experiments/owui-v0.13.4` (et l'image, si elle est
   écartée).

## État

- llama.cpp : protocole exécuté sur le build b12430 déjà présent sur le disque (téléchargé et audité le 16/11).
  Résultats : docs/BENCHMARKS.md, section « Protocole de comparaison ».
- b12499 (dernière version vue par la veille) : téléchargement en attente d'accord.
- Open WebUI v0.13.4 : en attente d'accord pour le téléchargement de l'image.
