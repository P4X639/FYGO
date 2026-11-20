# Exploitation des modèles : mesures du 19/11 au soir (EVO-X3, llama-server de production, `parallel = 1`)

Banc : `evals/concurrency_bench.py --models gpt-oss-20b qwen3.6-35b-a3b --levels 1 2 --repeat 2 --mix`,
rapport `var/reports/jour19-concurrence-mix.json`. Consigne de 400 jetons, 2 vagues par cas. Aucune erreur.
Aucun modèle ni moteur installé ; aucun réglage modifié.

| Cas | Premier jeton médian (max) | Débit par requête | Débit agrégé | Durée de la vague |
|---|---|---|---|---|
| gpt-oss-20b seul | 0,11 s (0,13) | 75 t/s | 74 t/s | 4,6 s |
| gpt-oss-20b ×2 (même modèle) | **2,3 s (4,6)** | 76 t/s | 75 t/s | 8,9 s |
| qwen3.6 seul | 0,11 s (0,15) | 61 t/s | 60 t/s | 6,6 s |
| qwen3.6 ×2 (même modèle) | **3,3 s (6,6)** | 61 t/s | 61 t/s | 13,1 s |
| **20b + qwen3.6 en même temps** | **0,14 s (0,29)** | 54 et 40 t/s | 71 t/s | 10,1 s |

Les niveaux 1 et 2 reproduisent la mesure de 15 h 45 à moins de 10 % près.

## Lecture

- Sur un seul modèle, les requêtes **font la queue** : la seconde attend la fin de la première.
- Sur deux modèles différents (deux processus du routeur), elles **partagent le GPU** :
  - plus d'attente du premier jeton ;
  - chaque génération ralentit d'environ 30 % (20b : 75 → 54 t/s ; qwen3.6 : 61 → 40 t/s) ;
  - le débit total reste du même ordre (71 t/s).
- Conséquence pratique : servir le chat et les missions par **deux modèles différents** supprime l'attente du chat
  pendant qu'une mission tourne, au prix d'une génération plus lente pour chacun. Pour un usage interactif, l'attente de
  plusieurs secondes avant le premier mot se remarque davantage que 30 % de débit en moins.

## Recommandation (rien n'est appliqué)

1. Routage selon la charge : pénalité de file = requêtes en cours sur le modèle × durée médiane mesurée (4,6 s pour 20b,
   6,6 s pour qwen3.6, à 400 jetons). Quand le modèle préféré est occupé et qu'un autre modèle de qualité acceptable est
   **déjà chargé**, le choisir.
2. D'abord en mode conseil : journaliser ce que le routeur aurait choisi à côté du choix réel (E4), une semaine, puis décider.
3. Ne pas passer `parallel` à 2 sans nouvelle mesure (débordements de contexte partagé, ADR-028).
4. Limites :
   - une seule consigne de 400 jetons, deux vagues : à confirmer sur des invites longues (RAG) ;
   - la qualité de qwen3.6 sur l'extraction et le code reste à re-mesurer avec le banc corrigé (docs/ROUTAGE-V08.md) ;
   - aucune mesure du rechargement d'un modèle évincé (`models_max = 4`).
