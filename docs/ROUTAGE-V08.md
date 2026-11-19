# Performances réelles des modèles et routage adaptatif — mission V0.8 (19/11/2026)

**Mesures réelles** sur l'EVO-X3 (Ryzen AI Max+ 395, 128 Go), sur le serveur d'inférence de production (llama-server
b12418, Vulkan, mode routeur, `parallel = 1`). Rien n'a été téléchargé, installé ni reconfiguré. Les bancs ont tourné l'un
après l'autre, sans autre charge GPU. Aucune perturbation n'a été détectée.

Rapports bruts :
- `var/reports/jour19-banc-qwen.json` et `jour19-banc-120b.json` (bancs n° 6 et 7 de `var/intel.db`) ;
- `var/reports/jour19-concurrence.json`.

## 1. Les trois modèles de conversation (profil « complet » de `fygo intel bench`)

| | gpt-oss-20b (banc n° 4, 18/11) | qwen3.6-35b-a3b (n° 6) | gpt-oss-120b (n° 7) |
|---|---|---|---|
| Premier jeton | 0,12 s | 0,15 s | 0,21 s |
| Génération | **74,8 t/s** | 60,9 t/s | 52,9 t/s |
| Lecture de l'invite | 129 t/s | **240 t/s** | 140 t/s |
| Long contexte (≈ 3 000 jetons), génération | 128 t/s | 92 t/s | 82 t/s |
| Aiguille dans le long contexte | 5/5 | 2/3 | 3/3 |
| Qualité (33 questions vérifiées automatiquement) | **33/33** | 26/33 (code 6/10, extraction 3/6) | **33/33** |
| RAG : réponse fidèle (43) | non comparable* | **41/43** | 39/43 |
| RAG : document attendu cité (40) | non comparable* | 39/40 | 39/40 |
| Mémoire GPU : hausse pendant le banc / pic | 15,7 / 33,9 Gio | 24,9 / 26,8 Gio | 60,2 / 87,0 Gio |

\* Le banc n° 4 précède la correction du banc RAG (rag_demo était forcé sur une seule base) : sa partie RAG ne se compare
pas aux autres.

Lecture :
- **gpt-oss-20b est le plus rapide, et parfait sur ces 33 questions.**
- **qwen3.6 lit l'invite deux fois plus vite** : c'est un avantage pour le RAG (longs extraits en entrée), et c'est là
  qu'il est le plus fidèle (41/43). Ses 7 échecs de qualité, **relus un à un**, sont pour l'essentiel des artefacts du
  banc :
  - 4 réponses vides : le raisonnement a été coupé par la limite de jetons du banc (≈ 34 s) ;
  - 2 codes justes mais entourés de balises Markdown, que le contrôle exécute tels quels (erreur de syntaxe) ;
  - 1 seule vraie erreur : une adresse masquée « webmaster(at)ex.org » extraite comme adresse.

  Le score de qualité de qwen3.6 **sous-estime donc le modèle**. Il ne faut pas en tirer de règle de routage avant un
  banc qui laisse un budget de raisonnement suffisant et retire les balises de code.
- **gpt-oss-120b** :
  - il égale le 20b en qualité, sans le dépasser ;
  - il est 30 % plus lent ;
  - il occupe 60 Gio de plus.
  
  Cela confirme les mesures du 16/11 : pas de gain mesuré qui justifie son coût sur ces tâches.
- Limites :
  - 33 questions ne départagent pas 20b et 120b (plafond) ;
  - correction proposée du banc, non appliquée pour garder la comparabilité avec les bancs n° 1 à 7 : budget de jetons
    propre aux modèles qui raisonnent, et retrait des balises de code avant exécution. Elle ouvrirait une nouvelle série
    de bancs.

## 2. Concurrence (`evals/concurrency_bench.py`, N requêtes simultanées, 400 jetons, 2 vagues par niveau)

| Modèle | N | Premier jeton médian (max) | Durée d'une requête, médiane | Débit agrégé | Durée de la vague |
|---|---|---|---|---|---|
| gpt-oss-20b | 1 | 0,11 s (0,13) | 4,1 s | 73,8 t/s | 4,1 s |
| gpt-oss-20b | 2 | 2,0 s (4,7) | 6,2 s | 75,4 t/s | 8,6 s |
| gpt-oss-20b | 4 | **7,0 s (14,1)** | 11,6 s | 75,2 t/s | 18,5 s |
| qwen3.6-35b-a3b | 1 | 0,10 s (0,15) | 6,6 s | 61,0 t/s | 6,6 s |
| qwen3.6-35b-a3b | 2 | 3,3 s (6,7) | 9,8 s | 61,0 t/s | 13,1 s |
| qwen3.6-35b-a3b | 4 | **9,8 s (19,7)** | 16,3 s | 61,3 t/s | 26,1 s |

Ce qu'on attendait avec `parallel = 1` se vérifie :
- les requêtes vers un même modèle font la queue ;
- le débit agrégé reste celui d'une requête seule (75 et 61 t/s) ;
- le premier jeton de la k-ième requête vaut à peu près k fois la durée d'une requête.

Aucune erreur. Conséquence pratique : deux conversations simultanées sur l'Assistant (qui fait plusieurs appels par
réponse) se ralentissent mutuellement. Une mission qui tourne retarde le chat si les deux utilisent le même modèle.

## 3. Routage adaptatif : ce qui existe, ce que les mesures changent

`fygo route` (ADR-070, expérimental, décision seulement) choisit déjà selon :
- le profil de la demande ;
- la capacité requise ;
- la qualité et la latence mesurées ;
- le chargement nécessaire et la mémoire GPU libre ;
- la file d'attente.

Les mesures de ce soir montrent trois choses :
1. **La pénalité de file d'attente est justifiée et chiffrable.** Chaque requête en attente sur un modèle ajoute la durée
   d'une requête (4 à 7 s pour 400 jetons). Elle peut donc se calculer comme `requêtes en cours × durée médiane mesurée`,
   au lieu d'un poids fixe.
2. **Profils** :
   - « extraction » et « programmation » : gpt-oss-20b (33/33, le plus rapide), en attendant un banc corrigé pour qwen3.6 ;
   - réponses documentaires longues : qwen3.6 (lecture de l'invite ×2, fidélité RAG 41/43) ;
   - gpt-oss-120b à ne retenir que sur demande explicite. Cela confirme la configuration actuelle des rôles, sauf pour
     l'extraction.
3. **À mesurer avant de conclure** : deux modèles **différents** sollicités en même temps (deux processus llama-server
   distincts dans le routeur) se partagent-ils mieux le GPU qu'une file sur un seul modèle ? Si oui, le routage peut
   répartir le chat et les missions sur deux modèles. Il suffit d'étendre le banc (`--mix`) : c'est la prochaine mesure
   proposée.

Recommandations (rien n'est appliqué) :
- passer `fygo route` en mode « conseil » (journaliser ce qu'il aurait choisi à côté du choix réel), comme le propose
  déjà E4 (docs/VEILLE-EXPERIMENTATIONS.md) ;
- **ne pas** passer `parallel` à 2 sans mesure : les débordements de contexte partagé ont été mesurés en ADR-028. Un
  essai demanderait de redémarrer `fygo-llm` (décision du propriétaire).
