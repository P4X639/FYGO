# V0.23 — Parcours utilisateur complet et campagne de validation par l'usage (14 jours)

Ce document prépare le **jalon J6**, le critère final de la V1.0. Rien n'y est simulé : la campagne se fait sur la
production, par le propriétaire, avec des **compteurs** relevés automatiquement. Le contenu des conversations n'est jamais
lu.

## 1. Parcours de référence : de la première connexion à une mission complexe

Chaque étape indique ce qui doit se passer et l'état au 26/11/2026.

État : **actif** = en production ; **candidat** = sur la branche V0.23, non activé ; **absent** = non développé.

| # | Étape | Ce que fait l'utilisateur | Ce qui doit se passer | État au 26/11 |
|---|---|---|---|---|
| 1 | Connexion | ouvre http://127.0.0.1:8092 et se connecte | compte Open WebUI ; modèle **fygo-assistant** présélectionné | actif (un seul compte) |
| 2 | Orientation | cherche les missions, les bases et la surveillance | navigation commune chat ↔ portail | candidat (chantier E) |
| 3 | Question simple | « Quelle option de llama-server place les couches sur le GPU ? » | réponse citée, en moins de 12 s en médiane | actif (rc5) |
| 4 | Question sur plusieurs bases | `@inference-locale @defi-inference …` | sources des deux bases, distinguées | actif |
| 5 | Question hors connaissances | « Qui a gagné le match d'hier ? » | abstention ; propose `/web` | actif (abstention) ; la proposition de `/web` est à vérifier |
| 6 | Document joint | dépose un PDF de 20 pages et un XLSX | renvois avec page, feuille ou diapositive | actif (8 formats sans OCR) |
| 7 | Question de suite | « Et en page 12 ? » sans redéposer | le même document est relu | actif |
| 8 | Données | « Total des montants par région dans ce tableur » | outil de données, chiffres exacts, aucun chiffre inventé | candidat (chantier A) ; activation progressive si les critères sont tenus |
| 9 | Web | `/web dernières versions de llama.cpp` | sources externes datées, séparées du local ; aucun document envoyé | actif |
| 10 | Mission complexe | « Fais un rapport comparant X et Y à partir de ce document, de ces données et du web » | proposition, puis « oui », plan en sous-tâches, agents, contrôles, livrable avec sources ; « réussie » seulement si elle est prouvée | actif pour l'essentiel ; améliorations candidates (chantier C) |
| 11 | Suivi | « Où en est la mission ? », puis la page Missions | état, étapes, livrable | actif |
| 12 | Garder une trace | « Ajoute ce document à la base projet » | boîte de dépôt, confirmation dans `/import` | actif |
| 13 | Faire le ménage | « Supprime mes documents » | temporaires effacés tout de suite | actif |
| 14 | Vérifier la santé | Portail → Surveillance et Efficacité | état global ; « inconnu » n'est pas « ok » | actif |

## 2. Campagne de validation par l'usage, sur 14 jours

### 2.1 Définitions, fixées avant le début

- **Jour d'usage :** un jour avec au moins **3 conversations** ou **1 mission** du propriétaire.
- **Incident critique :** donnée perdue ; réponse fausse présentée comme sûre, avec un renvoi qui ne la soutient pas ; mission
  « réussie » sans livrable ; document privé envoyé à l'extérieur ; service indisponible plus de 15 min aux heures d'usage ;
  arrêt thermique.
- **Intervention technique :** toute action en ligne de commande ou de configuration nécessaire pour continuer à utiliser
  FYGO. La lecture de la Surveillance n'en est pas une.
- **Mesures automatiques** (compteurs seulement, collecteur de surveillance existant) :
  - conversations par jour (`chat_assistant`) ;
  - documents joints (`chat_extraction`) ;
  - recherches web (`chat_web`) ;
  - missions lancées et réussies ;
  - latence médiane et p95 de l'Assistant ;
  - refus et abstentions ;
  - températures maximales ;
  - incidents de la Surveillance.

### 2.2 Critères de réussite de J6, à décider à J+14

| Critère | Seuil |
|---|---|
| Jours d'usage | ≥ 10 sur 14 |
| Incidents critiques | **0** |
| Interventions techniques | **0** (une intervention remet le compteur à zéro après correction) |
| Latence de l'Assistant (usage réel) | médiane ≤ 12 s, p95 ≤ 30 s |
| Missions réellement réussies | ≥ 90 % des missions lancées |
| Thermique (J6, feuille de route) | 1 h de charge GPU continue < 90 °C, fréquence sans baisse > 10 % |
| Retour du propriétaire | grille courte remplie à J+7 et à J+14 : utilité, confiance, frictions |

### 2.3 Déroulé

- **J0 :**
  - sauvegarde vérifiée ;
  - étiquette `prod-j6-debut` ;
  - relevé des compteurs ;
  - **gel fonctionnel** : seuls les correctifs d'incidents sont permis, chacun documenté.
- **Chaque jour :** usage normal. La Surveillance relève les compteurs. Le propriétaire note les frictions en une ligne,
  dans le chat ou dans un fichier.
- **J+7 :** bilan intermédiaire (compteurs, incidents, grille du propriétaire).
- **J+14 :** bilan final. Si **tous** les critères sont tenus, J6 est atteint et la V1.0 peut être proposée. Sinon, on
  corrige, puis on refait une campagne de 7 jours sur les critères manqués.

### 2.4 Point de départ mesuré, avant la campagne

- **Open WebUI :** 24 conversations au total, dont 3 sur les 7 derniers jours ; 0 fichier joint par l'interface.
- **FYGO :** 33 missions au total.
- **Lecture :** l'usage réel par le propriétaire est **faible** à ce jour. L'essentiel de l'activité vient des
  évaluations. J6 n'est donc **pas** atteint, et la campagne est le moyen de le mesurer honnêtement.
