<!-- statut: historique ; remplacé par rapports de mission (historique) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# FYGO OS V0.12 — rapport de mission (20/11 21 h 28 → 21/11)

**Branche `v012`** : clone `~/experiments/fygo-v012`, partie de `v011-rc1`. Version candidate **`v012-rc1`**.

**Rien n'est fusionné dans main, rien n'est activé, aucun service de production n'a été redémarré ni reconfiguré, aucun
modèle n'a été téléchargé.**

**Organisation.**

- Cinq chantiers ont été confiés à des sous-agents, chacun dans son clone :
  - ressources GPU ;
  - missions et sécurité ;
  - import documentaire ;
  - portail ;
  - données.
- Le coordinateur a mené :
  - la validation de l'Assistant ;
  - les candidats documentaires ;
  - la mémoire de conversation ;
  - les images ;
  - la veille ;
  - les essais réels ;
  - les fusions.
- La mission a été interrompue de 22 h 30 à 2 h 20 par la limite d'utilisation de Claude Code. Les sous-agents ont repris
  là où ils s'étaient arrêtés ; aucun travail n'a été perdu.

## 1. Ce qui fonctionne réellement

Testé avec les vrais modèles et le vrai GPU, sur des copies.

1. **Palier 5 de l'Assistant : validation indépendante réussie.**
   - Jeu n° 6, neuf, gelé avant toute mesure :
     - gpt-oss-20b : 12,7 → **29,0/32** ;
     - qwen3.6 : 16,0 → **30,0/32**.
   - Trois jeux neufs cumulés (95 questions) : **+47,7 réponses justes** ; IC 95 % [40 ; 55], p < 0,001.
   - **0 réponse vide** (production : 5 par passage) et **0 absence inventée**.
   - Renvois réellement justificatifs : 5,3 → **20,3 sur 24**.
   - Latence médiane inchangée (8,7 s contre 7,8 s).
2. **Défaut de production trouvé et corrigé.** gpt-oss ignore tout message système qui n'est pas le premier.
   - Le bloc « Documentation FYGO pertinente », ajouté d'office depuis le 17/11, n'a **jamais été vu par le modèle**.
   - C'est prouvé sur le gabarit embarqué et sur le vrai modèle.
   - Corrigé pour tous les appelants (`fold_system`). Au palier 5, le bloc rendu visible coûtait 2,5 questions sur 63
     (n.s.) : il y est mis derrière `FYGO_CHAT_DOCS_BLOCK=1`, pour garder la configuration validée (§ 4 bis).
3. **Modèles qui ne s'endormaient pas : cause trouvée et corrigée.**
   - Le portail interrogeait `/slots` toutes les 15 s, ce qui remet à zéro le délai de veille de llama.cpp. Exemple :
     qwen3.6 est resté éveillé 8 h 35 sans requête.
   - C'est la cause des refus d'image de la V0.11.
   - Mémoire immobilisée **÷ 6,3** en simulation sur la trace réelle de la semaine.
   - Gestionnaire de ressources en lecture seule : inventaire réel, prévision, propositions de déchargement **jamais
     exécutées**, file d'attente.
4. **Import documentaire guidé, de bout en bout.**
   - Verdicts : **18/18** sur un corpus piégé (9/18 avant ; 5 pièges étaient indexés).
   - Rien n'est indexé sans confirmation ; une nouvelle version est conservée à côté de l'ancienne.
   - Contrôle qualité 8/8.
   - Chat sur les documents importés : 6/6 réponses justes avec le bon renvoi.
   - **Firefox : parcours complet 10 étapes sur 10.**
5. **Données.**
   - **880/880** valeurs justes contre 637/880.
   - Comparaison N / N−1 ajoutée.
   - Valeurs aberrantes triées.
   - 520 000 lignes en 27 s et 720 Mo (contre 43 s et 1,7 Go).
   - Livrables XLSX / PDF traçables et revérifiables.
   - Dans le chat : les outils aboutissent maintenant (3/3), mais les chiffres sont faux sans le dire (lignes sans remise
     exclues, non signalées) → palier 3 **non recommandé** (§ 4 bis).
6. **Missions.**
   - Plan présenté et approuvé avant exécution.
   - **SIGKILL 180/180** aux 9 moments demandés : avant action, pendant écriture, entre l'action et son enregistrement,
     pendant l'exécution de code, pendant une opération kb, pendant une confirmation…
   - Vue des missions vérifiée au navigateur (19/19).
   - Une mission réelle a été jouée : plan, approbation, 9 outils, terminée.
7. **Sécurité.** **7 défauts serveur corrigés** dans la campagne V0.12, chacun avec un test qui échoue sans sa
   correction :
   - confirmations contournables (3 : réserve, proposition ancienne ou recopiée, double « oui ») ;
   - verdict injecté dans le relecteur ;
   - liens d'exfiltration ;
   - fuite de missions entre comptes de la console web ;
   - intégrité de `kb add` après un arrêt brutal.
   Les fuites entre comptes ne sont **pas exploitables en production aujourd'hui** (un seul compte), mais leurs correctifs
   sont un **préalable à l'activation de l'identité**.
8. **Portail.**
   - 15 sections.
   - États réels (57 services, aucun faux « opérationnel »).
   - 51 chiffres lus sur le système.
   - Retour au portail depuis chaque page.
   - Firefox 71/71 au bureau et à 390 px (sans téléphone réel).

## 2. Échecs, rejets et régressions

- **Rejetés sur mesure.** Ces améliorations documentaires ne gagnent rien sur 63 à 95 questions et ajoutent jusqu'à 8 s
  au p95 :
  - second regard ;
  - garde anti-boucle ;
  - élargissement ;
  - réparation des renvois ;
  - précision automatique.
- **Décodage n-grammes.** Mesuré de bout en bout pour la première fois : **aucun gain** de latence de l'Assistant. Ne pas
  activer.
- **Édition d'images** (banc reproductible, 12 cas) :
  - zones non sélectionnées parfaitement conservées ;
  - remplacement d'une zone pleine réussi (3/3) ;
  - **ajout dans le ciel ou la mer, retrait d'objet, changement de style : échec** (0/6) ;
  - extension avec raccord visible ;
  - agrandissement à peine meilleur qu'un Lanczos.
- **Mémoire de conversation** : 7/8 contre 3,5/8 sur un banc fabriqué. La valeur donnée par l'utilisateur n'est toujours
  pas reprise : le modèle cherche dans la documentation.
- **Aucune régression mesurée** :
  - suite complète verte à chaque fusion ;
  - jeux 5 et 6 remesurés après la correction des messages système (§ 4).

## 3. Développé mais non terminé

- Exécution réelle des déchargements de modèles : non implémentée, une décision est requise.
- OCR des PDF scannés : détectés, OCR seulement proposé.
- Mémoire de conversation : prototype désactivé.
- Constat d'effet à la reprise : limité à `fs_write` et `fs_edit`.
- Livrables : non ouverts dans un tableur ni une visionneuse de bureau (absents de la machine).

## 4. Gains chiffrés et essais complémentaires

Le détail est dans docs/V012-BENCHMARKS.md.

| Mesure | Avant | Après |
|---|---|---|
| Assistant, jeu 6 neuf (gpt-oss) | 12,7/32 | 29,0/32 (palier 5) |
| Assistant, jeu 6 neuf (qwen3.6) | 16,0/32 | 30,0/32 |
| Assistant, 95 questions neuves | — | +47,7 justes, IC [40 ; 55] |
| Renvois justificatifs | 5,3/24 | 20,3/24 |
| Réponses vides | 5 par passage | 0 |
| Mémoire GPU immobilisée (simulation, trace réelle) | 1 | ÷ 6,3 |
| Import : verdicts justes (corpus piégé) | 9/18 | 18/18 |
| Données : valeurs justes | 637/880 | 880/880 |
| Données : 520 000 lignes | 43 s, 1,7 Go | 27 s, 720 Mo |
| Arrêt brutal pendant `kb add` | 0/20 intègre | 20/20 |
| Défauts de sécurité serveur | — | 7 corrigés |

### 4 bis. Remesures de fin de mission

- **Correction des messages système** (BENCHMARKS § 1 bis) :
  - palier 4 : +3 sur 32, non significatif, sans perte → conservée ;
  - palier 5 : −2,5 sur 63, non significatif → bloc désactivé au palier 5 ;
  - vérification sur la branche finale (BENCHMARKS § 1 ter) : 29 et 27 sur 32 contre 29 et 30 (−1,5, p = 0,45, n.s.) ;
    toujours +17 sur la production (p < 0,001).
- **Données dans le chat** (§ 7 bis) :
  - outils appelés sans erreur : 0/3 → 3/3, grâce à des réécritures d'expressions déclarées ;
  - chiffres : 0/3 justes. Les lignes sans remise sont exclues selon la règle déclarée, sans que la réponse le dise.
  - Correction suivante : mention serveur des lignes exclues.

## 5. Décisions qui demandent l'accord du propriétaire

1. **Fusionner `v012-rc1`** (palier 1 de docs/V012-DEPLOYMENT.md) : redémarrage de fygo-ui et de fygo-chat-adapter, et
   **pas** de fygo-llm.
2. **Activer le palier 5 de l'Assistant** (palier 2) : trois variables d'environnement de l'adaptateur.
3. `[missions] plan_confirmation = true` : toutes les missions passent par une approbation du plan.
4. Réglage `[chat] liens_externes`. La neutralisation des liens porteurs de données est active par défaut et retire aussi
   des liens légitimes à paramètres.
5. Outils de données dans le chat (palier 3) : **non recommandé en l'état** (§ 4 bis).
6. Téléchargements :
   - FLUX.2 klein (édition guidée, ≈ 2,9 Go) ;
   - Real-ESRGAN (64 Mo) ;
   - llama.cpp récent (≈ 50 Mo, pour banc isolé).
7. Un moteur OCR (aucun installé).
8. Une étiquette distincte par code d'accès web, avant toute ouverture de comptes : le cloisonnement des missions en
   dépend.
9. Bannière de retour au portail dans Open WebUI : une ligne, puis redémarrage de fygo-chat.

## 6. Déploiement et retour arrière

Voir docs/V012-DEPLOYMENT.md : paliers 0 à 5, critères d'acceptation, retour arrière par palier.

- Aucune migration irréversible : une table ajoutée, `kb_import_files`, en `CREATE TABLE IF NOT EXISTS`.
- Sauvegarde vérifiée : `~/backups/fygo-full-20261120-212818` (14/14).
- Étiquette : `avant-v012-2026-11-20`.

## 7. Les trois améliorations prioritaires suivantes

Voir docs/V012-ROADMAP.md.

1. Mettre en service ce qui est prouvé : fusion, puis palier 5.
2. Fausses prémisses et questions à deux volets : contrôle serveur des chiffres de la question, un renvoi par volet.
3. Mémoire GPU pilotée : file d'attente des images, puis déchargements réels après accord.

## 8. État Git et processus

- **Branche `v012`**, étiquette `v012-rc1`, rapatriée dans le dépôt de production **sans fusion**.
- Suite complète : **855 tests OK** (5 ignorés).
- **main** : production intacte, notes de documentation seulement.
- **Processus expérimentaux** : inventaire de fin de mission au § 9.

## 9. Inventaire des processus en fin de mission (21/11, vers 4 h)

- **Aucun processus expérimental en cours :**
  - aucun adaptateur sur 8094 ni 8095 ;
  - aucun llama-server d'essai sur 8086 ;
  - aucun banc ni sous-agent actif ;
  - ports d'aperçu 8096 à 8099 libres.
- **Aperçu restant :** `v010` (8099), arrêté, antérieur à la mission.
- **Production :**
  - fygo-ui et fygo-chat-adapter tournent depuis le 20/11 14 h 09, sans variable `FYGO_CHAT_*` ;
  - fygo-llm, fygo-chat et fygo-search tournent depuis le 18/11 ;
  - santé **VERTE** ;
  - main 34f8ef5, propre : notes de reprise seulement.
- **llama-server :** 4 instances, toutes enfants du routeur de production (fygo-llm). L'une est éveillée depuis plus de
  9 h : c'est l'effet de la lecture de `/slots` par le portail, corrigé sur la branche.
