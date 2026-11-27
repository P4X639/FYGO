<!-- statut: historique ; remplacé par rapports de mission (historique) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# NIGHT_REPORT_12H — mission exceptionnelle FYGO OS, 23/11 22 h 37 → 24/11 01 h 30

Branche candidate : `v019` (clone d'intégration `~/experiments/fygo-v019-integ`), étiquette **`v019-rc2`**.
**Rien n'a été fusionné ni redémarré en production.** La production reste en V0.18 (main 64dbc12), Assistant au palier 4.
Bilan chiffré machine-lisible : `docs/V019-EFFICACITE.json`, affiché dans l'onglet « Efficacité » de la Surveillance.

Légende utilisée partout : **mesuré** (réel, sur la machine), **simulé** (faux modèle ou instance jetable), **estimé**,
**indisponible**.

---

## Synthèse exécutive (une page)

**Ce qui est prêt à déployer (candidat `v019-rc2`, palier 1 : fusion et redémarrage de fygo-ui) :**

| Chantier | Résultat mesuré | Verdict |
|---|---|---|
| D — Missions | scénarios d'incident **17/17** réussis (7/17 sur main) ; 4 missions historiques sur 33 auraient changé de statut (« terminées » sans preuve) ; doublon refusé en démonstration réelle | **candidat** |
| B — Observatoire | méthodologie lisible pour 13/13 classements, lien direct 12/13 ; 40 entrées reclassées « non qualifié » ; 476 prix marqués non vérifiés ; état « en retard » | **candidat** |
| C — Surveillance | chaque contrôle porte sa nature (réelle / déduite / ancienne / indisponible), sa date et sa courbe ; récurrences et faux positifs probables ; renvois RAG sur 24 h ; mission bloquée | **candidat** |
| F — Cohérence | Firefox 1 280 et 390 px : 12 onglets et 10 pages, **0 erreur JavaScript**, aucun débordement | **candidat** |
| E — Performances | option `ubatch = 2048` : premier jeton **−9,8 %** sur une invite RAG de 5 187 jetons (2 503 → 2 258 ms) | **candidat séparé** (désactivé par défaut, redémarrage de fygo-llm, VRAM non mesurée) |

**Ce qui n'est pas recommandé (protocole palier 5 appliqué strictement) :**

- **Assistant palier 5 (rc)** : +22 justes sur 40 (jeu 7) et +18 (jeu 8), mais **refus injustifiés trop nombreux** (critère 5)
  sur deux jeux neufs successifs.
- **Palier 5 + revérification avant abstention (rc2)**, développé cette nuit : **7 critères sur 8**, +20 justes sur 40 contre la
  production (IC 95 % [13,0 ; 26,5], p < 0,001), 1,5 refus injustifié, 0 vide ; échoue **au seul p95 de latence : +5,8 s pour
  +5 s permis** (médiane : −3,7 s). Décision qui vous revient (§ 12).

**Production pendant la mission :** 5 services actifs du début à la fin ; seuls incidents ouverts : les 3 avertissements de
fraîcheur de l'Observatoire (vrais positifs, collecte du 23/11 manquée, retour attendu après la collecte du 24/11 vers 7 h 41).

**À surveiller :** pendant les séries GPU, CPU 82,8 °C et GPU 85 °C, proches du seuil d'avertissement de 90 °C.

**Vos décisions (détail § 12) :** 1. fusion de `v019-rc2` (palier 1) ; 2. sort de rc2 (accepter le p95 ou demander un jeu
n° 9) ; 3. `ubatch = 2048` ; 4. vérification réseau des liens LMArena ; 5. grille tarifaire officielle ; 6. veille thermique.

---

## 1. Version et état initial (mesuré, 23/11 22 h 37 ; `~/experiments/fygo-12h/etat-initial/`)

- FYGO OS **0.18 en production** (`v018-rc1`, main 64dbc12, code chargé 994ac2f) ; dernière version publiée 0.7.0.
- 5 services actifs (fygo-llm, fygo-ui, fygo-chat-adapter, fygo-chat, fygo-search), santé VERT.
- Surveillance : état « avertissement », 3 incidents de fraîcheur de l'Observatoire (35 h sans collecte réussie). Vrais
  positifs : la collecte du 23/11 n'a pas eu lieu.
- Missions : 18 terminées, 10 à relire, 3 échouées, 2 annulées.
- Assistant au palier 4 ; minuteur de surveillance actif toutes les 5 min ; bilan d'observation programmé le 24/11 à 16 h.

## 2. Chronologie réelle

| Heure | Travaux |
|---|---|
| 22 h 37 | Notification de début ; audit et état initial ; clones isolés `fygo-v019-{rag,obs,missions,integ}` |
| 22 h 40 → 23 h 00 | 3 sous-agents en parallèle (A, B, D) ; le coordinateur développe C, E et F dans le clone d'intégration |
| 22 h 43 → 22 h 50 | E : llama-bench (binaire de production) puis premier jeton réel sur instance d'essai :8085 |
| 22 h 52 / 23 h 00 | Intégration de B puis de D ; contrôle « mission bloquée » branché sur le code de D |
| 23 h 00 → 23 h 37 | A : jeu n° 7 gelé, série GPU (≈ 50 min au total), rapport ; intégration de A |
| 23 h 37 → 23 h 50 | Bilan d'efficacité, onglet Efficacité, suite complète (1 012 tests), vérification Firefox, étiquette `v019-rc1` |
| 24/11 00 h 00 → 01 h 21 | Sous-agent A2 : correctif contre les refus, jeu n° 8 gelé, série GPU de 77 min |
| 01 h 21 → 01 h 35 | Intégration de A2, tests ciblés, rapport, étiquette `v019-rc2`, documentation sur main |

## 3. Fonctionnalités développées (toutes sur `v019`, rien en production)

- **Surveillance** : nature et date de chaque information ; lien contrôle → courbe ; incidents récurrents (≥ 3 en 7 jours) ;
  faux positifs probables ; onglet Efficacité ; routes `/api/surveillance/faux-positifs` et `/efficacite` ; contrôle
  `rag:renvois_invalides` (compteurs seulement, jamais le texte des questions) ; contrôle `mission:N:bloquee` ; le bilan
  d'observation ne propose un seuil de latence propre que s'il est nettement plus bas (≤ 60 % du seuil commun).
- **Missions** : porte déterministe des critères de sortie (`fygo/sortie.py`), livrables énumérés tous exigés, livrable vide
  refusé, doublon refusé (120 s côté web), PID réel du processus, audit historique en lecture seule
  (`scripts/missions-audit.py`).
- **Observatoire** : audit chiffré de la qualité (`--audit`, `/api/observatoire/qualite`), émergence GitHub confirmée seulement
  par une croissance soutenue (≥ 3 jours d'observation sur ≥ 7 jours), statut « non qualifié », méthodologie et lien direct
  des classements, origine et vérification des prix, changements de conditions tarifaires conservés, état « en retard ».
- **Performances** : option `llm_server.ubatch` dans `fygo/compute.py` (inactive par défaut, ligne commentée dans fygo.toml).
- **Assistant** : jeux n° 7 et n° 8 gelés ; revérification avant abstention `FYGO_CHAT_ABSTAIN_RECHECK` (inactive par défaut).
- **Cohérence** : Observatoire IA dans la navigation commune ; Surveillance dans le portail, le tableau de bord, À propos,
  Découvrir et la veille ; « Missions » ne désigne plus la page de supervision. À propos reste l'explication du produit ;
  aucun renommage.

## 4. Résultats par chantier

- **A — Assistant, jeu n° 7** (docs/V019-ASSISTANT-PALIER5.md) : prod 10/40, rc 32/40 (+22, IC [16,5 ; 27,5], p < 0,001) ;
  critère 5 en échec (4 refus injustifiés, 6 sur 8 dus au modèle qui restreint sa recherche à fygo-docs) ; critère 6 en
  échec de peu (médiane +2,3 s pour +2 s, p95 +5,4 s pour +5 s). Sélection automatique des bases : même rappel que la base
  imposée, sauf veille-ia (exclue par conception).
- **A2 — Revérification, jeu n° 8** (docs/V019-ASSISTANT-JEU8.md) : voir § 6. Le correctif s'est déclenché 19 fois, a fait
  9 reprises : 8 justes, 1 fausse ; aucune absence inventée.
- **B — Observatoire** (docs/V019-OBSERVATOIRE.md) : résultats dans la synthèse ; 134/134 tests ciblés.
- **C — Surveillance** : 23 contrôles reliés à leur courbe ; aperçu isolé vérifié dans Firefox.
- **D — Missions** (docs/V019-MISSIONS-FIABILITE.md) : 5 défauts trouvés et corrigés ; 17/17 scénarios ; 298/298 tests ciblés ;
  démonstration réelle sur instance isolée (mission 34, doublon refusé).
- **E — Performances** (docs/V019-PERFORMANCES.md) : avec flash attention, micro-lot 2048 contre 512 : pp4096 +9,5 %
  (gpt-oss-20b) et +29 % (Qwen3.6) ; premier jeton réel −9,8 %.
- **F — Cohérence** : parcours dans Firefox headless, captures dans `~/experiments/fygo-12h/coherence/`.

## 5. Tests et benchmarks

- Suite complète, **une seule fois** (23/11 23 h 45, 419 s) : 1 012 tests, 1 échec (`test_webauth`, conséquence attendue du
  refus des doublons) corrigé, module repassé OK. Après A2 : tests ciblés A2, surveillance, Observatoire, Assistant
  expérimental OK (35 + 39 tests, 1 ignoré préexistant).
- `release-check` sur `v019-rc2` (24/11 vers 1 h 30, clone d'intégration, bac à sable) : **1 021 tests OK** (critère 1),
  sauvegarde, documentation et cohérence de version OK. Les 7 autres critères échouent pour des raisons d'environnement, non
  de code : services, GPU et passerelle injoignables depuis le bac à sable, remote `origin` propre au clone, base de missions
  et de scores absente du clone. Ils sont à revérifier sur main après la fusion (commande § 9).
- Le nombre de tests n'est pas présenté comme un gain de qualité : les gains ci-dessous sont des mesures de comportement.
- Benchmarks : llama-bench et premier jeton (`docs/mesures-v019/`, JSON bruts) ; Assistant : 2 passages par configuration
  sur chaque jeu, sous verrou GPU, instance d'essai :8094.

## 6. Comparatifs avant / après (mesuré)

| Mesure | Avant | Après | Gain |
|---|---|---|---|
| Missions : scénarios d'incident réussis | 7/17 | 17/17 | +10 |
| Observatoire : classements avec méthodologie | — | 13/13 | — |
| Premier jeton, invite 5 187 jetons (médiane) | 2 503 ms | 2 258 ms | −9,8 % |
| Firefox : erreurs JavaScript (12 onglets, 10 pages) | — | 0 | — |

Assistant, jeu n° 8 (40 questions, 2 passages) :

| Mesure | prod (palier 4) | rc (palier 5) | rc2 (palier 5 + revérification) |
|---|---|---|---|
| Justes /40 | 12 | 30 | **32** |
| Fausses | 8 | 3 | 4,5 |
| Vides | 6 | 0 | 0 |
| Refus injustifiés (critère ≤ 2) | 4 | 5 ✗ | **1,5 ✓** |
| Sans fondement | 15 | 3,5 | 3 |
| Fausses prémisses corrigées /6 | 1 | 4,5 | 5,5 |
| Abstentions justes /4 | 2 | 4 | 4 |
| Latence médiane | 17,6 s | 13,7 s | 13,9 s |
| Latence p95 (critère ≤ +5 s) | 35,9 s | 40,6 s ✓ | 41,7 s ✗ (+5,8 s) |

prod → rc2 : +20, IC 95 % [13,0 ; 26,5], p < 0,001 ; rc → rc2 : +2, p = 0,42 (non significatif).

## 7. Régressions et anomalies

- rc2 : 1 régression (h-multi-03, clé « HMAC » omise). rc : 1 régression (h-fygo-04).
- `test_webauth` : 1 test cassé par le refus des doublons, adapté (objectifs distincts).
- Aucune régression de production : aucun service touché.
- Anomalie connue, non corrigée : /supervision (page historique) n'a pas la navigation commune.
- Températures élevées pendant les séries GPU (CPU 82,8 °C, GPU 85 °C).

## 8. Ressources consommées

| Poste | Valeur | Nature |
|---|---|---|
| Temps GPU | ≈ 142 min (A 50, A2 ≈ 85, E 6, D < 1) | mesuré |
| Suite complète | 419 s, une fois | mesuré |
| Sous-agents (4) | 257 appels d'outils, 798 476 jetons | mesuré |
| Coordinateur | appels et jetons non exposés à la session ; estimé à environ 150 appels | estimé |

## 9. Candidats prêts à déployer

1. **`v019-rc2`, palier 1** : fusion dans main, redémarrage de fygo-ui (et de fygo-chat-adapter pour charger le code, sans
   changement de comportement : toutes les nouveautés de l'Assistant sont désactivées par défaut). Aucune migration de
   données : les nouveaux champs et événements sont ignorés par l'ancien code.
2. **`ubatch = 2048`** (palier séparé) : une ligne dans fygo.toml, redémarrage de fygo-llm.

### Commandes — préparées, NON exécutées

Validation avant fusion :

```
cd ~/workspace/fygo-os
python3 -I scripts/fygo-snapshot.py                      # sauvegarde complète, puis --verify DOSSIER
git tag prod-avant-v019 main
git -C ~/experiments/fygo-v019-integ status --short     # doit être vide
cd ~/experiments/fygo-v019-integ && python3 -m unittest discover -s tests -t . && python3 -m fygo release-check
```

Fusion (palier 1) :

```
cd ~/workspace/fygo-os
git merge --no-ff v019-rc2 -m "fusion de v019-rc2 — palier 1"
systemctl --user restart fygo-ui fygo-chat-adapter
python3 -m fygo surveillance etat
curl -s 127.0.0.1:8090/api/surveillance/efficacite | head -c 300
curl -s 127.0.0.1:8090/api/observatoire/qualite | head -c 300
```

Retour arrière (quelques secondes) :

```
cd ~/workspace/fygo-os
git reset --hard prod-avant-v019
systemctl --user restart fygo-ui fygo-chat-adapter
```

`ubatch = 2048` (après la fusion) :

```
# fygo.toml, section [llm_server] : décommenter « ubatch = 2048 »
systemctl --user restart fygo-llm
# mesurer la VRAM (fygo doctor) ; retour arrière : recommenter la ligne, puis le même redémarrage
```

rc2, si vous l'acceptez malgré le p95 (après la fusion) : docs/V019-ASSISTANT-JEU8.md § 8 (surcharge de l'unité
fygo-chat-adapter, retour arrière par `systemctl --user revert fygo-chat-adapter`).

## 10. Actions rejetées et justification

- **Palier 5 (rc)** : critère 5 en échec sur les jeux 7 et 8.
- **rc2** : critère 6 (p95) en échec de 0,8 s ; aucun réglage fait après lecture des résultats, conformément au protocole.
- **Troisième passage sur le jeu 8** : inutile, les écarts avec prod sont significatifs et rc → rc2 reste sous le seuil.
- **Vérification des liens LMArena** : non faite, elle exige un accès réseau hors des collectes autorisées.
- **Mesure de la VRAM avec ubatch 2048 en production** : exigerait un redémarrage de fygo-llm.

## 11. Travaux restants

- Réduire la latence de rc2 (ne pas enchaîner revérification et révision P3, délai maximal de reprise), développer sur les
  jeux 1 à 8 consommés, valider sur un **jeu n° 9**.
- Navigation commune sur /supervision.
- Mesure de la VRAM avec ubatch 2048.
- Lecture du bilan d'observation de 24 h (24/11 à 16 h, `var/reports/surveillance-bilan-*.md`) pour les seuils.
- Vérifier la levée des 3 incidents de fraîcheur après la collecte du 24/11.

## 12. Décisions nécessitant votre accord

1. **Fusionner `v019-rc2`** (palier 1, commandes § 9). Recommandé : gains mesurés sur les missions, l'Observatoire et la
   Surveillance, aucun changement de comportement de l'Assistant.
2. **rc2** : refuser (protocole) ou accepter en connaissance de cause (+20 justes, p95 +5,8 s) ; autre voie : demander un
   jeu n° 9 après réduction de la latence.
3. **`ubatch = 2048`** avec redémarrage de fygo-llm et mesure de la VRAM.
4. **Vérification réseau** des liens de catégories LMArena.
5. **Grille tarifaire officielle** pour vérifier les 476 prix marqués non vérifiés.
6. **Veille thermique** : le seuil d'avertissement de 90 °C a été approché pendant les séries GPU.

L'aperçu isolé `essai v019` (port 8098, copie des bases) reste disponible pour consulter la candidate ; pour l'arrêter :
`python3 scripts/essai.py nettoyer v019`.
