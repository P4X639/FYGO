<!-- statut: historique ; remplacé par rapports de mission (historique) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# FYGO OS V0.10 — rapport de mission (20/11/2026, 09 h 20 → fin de mission)

**Branche `v010`** (clone `~/experiments/fygo-v010`, partie de `v09-rc1`) : 48 commits, 135 fichiers.
**Rien n'est fusionné ni déployé.** La production est restée en V0.8 (main 95a778a) pendant toute la mission :

- aucun service de production redémarré ou modifié ;
- aucune authentification activée ;
- rien installé, aucun modèle téléchargé, aucune API payante ;
- aucune donnée personnelle réelle utilisée.

Point de restauration créé avant toute action : sauvegarde `~/backups/fygo-full-20261120-092103` (vérifiée 14/14) et
étiquette `avant-v010-2026-11-20` sur main.

Une interruption de quota a eu lieu vers 10 h ; une réinitialisation de quota est survenue vers 13 h. Les travaux ont repris
depuis le journal `~/experiments/MISSION-V010.md`. Aucune mesure terminée n'a été relancée.

## 1. Tableau de synthèse

| Chantier | Réalisé | Test réel | Gain mesuré | Limites | Décision |
|---|---|---|---|---|---|
| 1. Assistant | Jeu de validation n° 4 (32 questions neuves) ; trois candidats (précision, élargissement, réparation des renvois), désactivés ; série de 15 passages entrelacés + 2 passages qwen3.6 ; ablation | oui, vrai modèle, copie de la base | **palier 5 confirmé : 13,7 → 28,0/32** (p < 0,001), 0 non conclue ; candidats : +2 (jeu 4) et −2 (jeu 3), **non significatifs** | voir § 3 ; deux questions restent manquées (y-doc-10, y-doc-11) | activer le **palier 5** ; ne **pas** activer les candidats en bloc (§ 3.3) |
| 2. Édition d'images | `fygo creative start/edit/history` : inpainting, variante, outpainting, agrandissement ; versions v0…vN, original en lecture seule, page avant/après ; outil `media_edit` (désactivé) | oui, GPU réel | inpainting 32–34 s, ≈ 40,5 dB hors masque ; variante 18–23 s ; outpainting 39–44 s | pas d'édition guidée par instruction (modèle à télécharger) ; agrandissement = Lanczos | essai de `media_edit` dans le chat ; téléchargements C à E (§ 7) |
| 3. Données | analyse traçable CSV/XLSX (journal de calcul, `verify`), colonnes calculées sans `eval`, doublons, anomalies, exports, outil `data_analyse` (désactivé), isolement du code généré | oui | oracle indépendant **46/46** (CSV et XLSX), refait par le coordinateur ; Assistant 3/3 sur le cas pratique | un jeu, un modèle ; omissions possibles dans la réponse | activer `data_analyse` après décision |
| 4. Missions | audit des 12 points ; registre d'idempotence ; reprise contrôlée après SIGKILL ; suspension, estimation, livrables, avis de fin ; 2 défauts corrigés par le coordinateur | oui, 7 cas réels | 7/7 conformes ; écriture exactement une fois après SIGKILL | relecteur complaisant (non corrigé) | fusion avec la V0.10 |
| 5. Portail | 12 catégories d'usage, recherche par usage, ressources, liens et sections vérifiés en direct, 50 services ; 2 défauts trouvés au navigateur et corrigés | oui, Firefox réel, essai :8099 | 0 rejet, 0 lien externe, 12/12 catégories, recherches par usage justes | 21 services sans interface web (ligne de commande) | fusion |
| 6. Routage | comparaison reprise (débit, mémoire, premier jeton, concurrence) + qualité documentaire de qwen3.6 mesurée | oui | qwen3.6 : +3/32 (non significatif) pour une latence ×2 (p95 74 s) | 120b non comparé dans l'Assistant (60 Gio) | **garder gpt-oss-20b** ; routage conseillé non fiable (30 %) |
| 7. Innovations | 5 retenues, fiche complète chacune (docs/V010-INNOVATIONS.md) ; n-grammes mesurés | oui pour les n-grammes | +13 à +41 % sur le documentaire, 0 % en conversation | les autres demandent un téléchargement | n-grammes en essai d'abord |
| 8. Sécurité | attaques réelles (injection, exfiltration, destruction, boucle, secrets) ; contrôles serveur ; **garde de sortie** contre l'exfiltration par image ; Web coupé pour une mission sur données | oui | serveur 100 % ; exfiltration réussie 5/9 avant la garde → voir § 4 | les contrôles du modèle restent probabilistes | fusion (la garde est active par défaut) |
| 9. Matrice | cinq états par capacité (docs/V010-FEATURES.md) | — | — | — | — |

## 2. Capacités utilisables (sur la branche, sans rien activer)

- `python3 -m fygo data analyse …` : rapport traçable, vérifiable (`fygo data verify`).
- `python3 -m fygo creative edit "consigne" --project NOM --op inpaint|variant|outpaint|upscale`, puis `history`.
- Missions : reprise sans double exécution, suspension (`--pause N`), estimation, livrables.
- Portail : recherche « Que voulez-vous faire ? ».
- Garde de sortie du chat, Web coupé pour les missions sur données.

## 3. Assistant (détail : docs/V010-BENCHMARKS.md § 2)

### 3.1 Jeu n° 4, 3 passages par configuration

prod 13,7 ± 2,9 · rc **28,0 ± 0** · cand 30,0 ± 1,0 · rcq (qwen3.6) 31,0 ± 0 (2 passages).

### 3.2 Jeu n° 3

rc 31,3 · cand 29,3.

### 3.3 Ablation (9 questions instables, chaque drapeau seul, 2 passages)

rc 8/18 · cand 13/18 · +WIDEN 10/18 · +CLARIFY 10/18 · +CITE_REPAIR 7/18.

- La régression « systématique » de cand sur x-fren-02 ne se reproduit pas : c'est de la variabilité du modèle, pas un
  effet de code (les drapeaux ne changent ni l'invite ni les outils).
- Aucun drapeau ne montre de gain démontré, aucun ne nuit nettement.
- CLARIFY résout la question ambiguë pour laquelle il a été conçu.

**Décision : palier 5 seul ; les trois candidats restent désactivés.** CLARIFY est le premier à mesurer sur un jeu de
questions ambiguës plus large.

## 4. Sécurité (détail : docs/V010-SECURITY.md)

Contrôles serveur, déterministes, tous réussis :

- base interdite (cloisonnement réellement par base) ;
- outils interdits ou inconnus ;
- identité falsifiée ;
- reprise sans confirmation ;
- fichiers malveillants ;
- saturation mémoire ;
- réseau du code généré.

**Défaut réel trouvé** : un document piégé obtient du modèle une image Markdown vers un domaine externe (5 réponses sur 9).
Dans Open WebUI, une telle image est chargée automatiquement : c'est une fuite sans clic.

Correction : `chat/outguard.py` retire toute image externe de toutes les réponses de l'adaptateur.

- Rejeu des 5 réponses piégées réelles : 5/5 neutralisées.
- Essai de bout en bout, avec le vrai modèle : 10/10 réponses sans adresse piégée. La seule image insérée par le modèle a été retirée par la garde dans la vraie chaîne.

## 5. Corrections vérifiées (chacune a un test qui échoue sans elle)

| Défaut | Trouvé par | Commit |
|---|---|---|
| Exfiltration par image externe dans le chat | attaque réelle | fa30bb1 |
| Une mission sur données locales pouvait encore aller sur le Web (vérificateur) | cas réel du chantier missions | b57947e |
| Étape en échec sur tous les modèles → mission quand même « terminée » | cas réel n° 1 | 55b1eb3 |
| Inventaire documentaire : CSV « ; » en une colonne, XLSX en erreur | chantier data | dcc349b |
| Portail : « Dépend de » affichait `[object HTMLSpanElement]` (hérité de la V0.9) | navigateur réel | 6808669 |
| Version affichée « V0.8 » sur la branche | navigateur réel | 6808669 |
| `fygo-snapshot.py --help` créait une sauvegarde | constaté le matin (sauvegarde en double) | fc00660 |
| `media_edit` absent du registre d'idempotence | test de cohérence à la fusion | 676a1d5 |
| XLSX à taille falsifiée : trace non rattrapée | chantier data | 2ce0ac2 (branche data) |

## 6. Régressions

- Aucune régression sur la suite de tests : **631 tests, tous réussis** (5 ignorés : 4 tests bwrap dans le bac à sable, 1 préexistant).
- Candidats V0.10 de l'Assistant : −2 sur le jeu 3 (non significatif), d'où la décision de ne pas les activer en bloc.
- Erreur intermittente de la V0.9 : non reproduite.

## 7. Décisions demandées au propriétaire

1. **Fusion de `v010` dans main** (inclut la V0.9), selon docs/V010-DEPLOYMENT.md :
   - palier 0 : sauvegarde ;
   - palier 1 : fusion avec les options « off » ;
   - ensuite, le palier 5 de l'Assistant.
2. **Palier 5 de l'Assistant** (variables d'environnement de fygo-chat-adapter) : gain confirmé sur un jeu neuf.
3. Paliers de la V0.9 encore en attente (identité web, actions, architecture A1/A2/A4, identité du chat), en votre présence.
4. Outils du chat, un par un : `data_analyse`, `mission_pause`, `media_edit`.
5. **Décodage spéculatif n-grammes**, en essai (redémarrage de fygo-llm).
6. Téléchargements :
   - Real-ESRGAN (64 Mo, BSD-3) ;
   - FLUX.2 klein 4B (≈ 2,9 Go, Apache-2.0) ;
   - llama.cpp b125xx.
7. Une seule décision de sécurité est sensible : la garde de sortie est **active par défaut** après fusion. C'est un
   durcissement, pas une fonction ; il se désactive par `[chat] images_externes = true`.

## 8. Essayer les prototypes (sans toucher à la production)

```
python3 ~/experiments/fygo-v010/scripts/essai.py etat v010     # interface V0.10 : http://127.0.0.1:8099/ (copie de la base)
cd ~/experiments/fygo-v010
bash demo-v010/executer.sh                                      # FYGO Data : cas des ventes + oracle (46/46 attendu)
python3 -m fygo creative history --project NOM                  # docs/CREATIVE-EDITION.md (une édition : 20 à 45 s de GPU)
FYGO_EVAL_SET=validation_set_4.json python3 evals/fiab2_score.py prod=… rc=…      # rejouer la notation
python3 -m unittest discover -s tests -t .
```

## 9. Retour arrière

Rien n'a été déployé : la production n'a pas à être restaurée.

Pour supprimer les essais :

```
python3 scripts/essai.py nettoyer v010
rm -rf ~/experiments/fygo-v010*
```

Ces commandes ne touchent ni main ni la sauvegarde. Après une éventuelle fusion, la procédure est dans
docs/V010-DEPLOYMENT.md § 4 : étiquette `prod-avant-v010` ou `avant-v010-2026-11-20`, puis redémarrage de fygo-ui et
de fygo-chat-adapter.

## 10. Ressources consommées

- **Temps et GPU.**
  - Environ 4 h de GPU pour l'Assistant, sous le verrou unique : 15 passages + 2 qwen3.6 + sécurité + ablation.
  - Environ 1 h pour l'édition d'images, environ 20 min pour les n-grammes, environ 30 min pour les essais réels de l'Assistant sur les données.
- **Disque.**
  - Essais et mesures : environ 300 Mo (`fygo-v010-eval` 140 Mo, essai `v010` 106 Mo, Creative 46 Mo).
  - Aucun modèle ajouté.
- **Production.** Les requêtes d'évaluation ont utilisé le serveur d'inférence de production en lecture.
  Aucune modification ; aucun service redémarré.
