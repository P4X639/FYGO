# V0.18 — Fiabilisation de l'Observatoire IA

Branche `v018-obs` (clone `~/experiments/fygo-v018-obs`), 23/11/2026. Mesures faites sur une **copie** de
`var/intel.db` (sauvegarde SQLite en lecture seule, non commitée), sans aucune requête réseau, avec une horloge simulée
pour les échéances. Tests : `tests/test_v018_observatoire.py` (11 tests). Statut : **testé** (tests unitaires et mesures
sur la copie) ; **non validé** en production : rien n'est déployé, aucun service n'a été redémarré.

## 1. Comparateur : correspondance exacte prioritaire — corrigé

- Constat (copie) : `compare("qwen")` renvoyait 52 positions de modèles distincts sans le signaler ; une requête précise
  comme `qwen2.5 72b instruct` (sans « Qwen/ ») ne trouvait rien.
- Correction : `Observatoire.nom_normalise()` (casse ignorée, préfixe `org/` retiré, espaces, `_ - . : ( ) [ ]` unifiés).
  Si au moins un système ou modèle correspond exactement, seuls ceux-là sont rendus ; sinon repli par sous-chaîne. Nouveau
  champ `correspondance` = `exacte` | `partielle` | `aucune` (+ `note`), affiché dans l'onglet Benchmarks (« Comparer un
  modèle ») par une étiquette verte (exacte) ou orange (repli).
- Après (copie) : `qwen` → partielle, 51 positions (signalé) ; `qwen2.5 72b instruct` → exacte, 3 positions, un seul
  modèle ; `Claude Opus 5.5 (High)` → exacte, 5 ; `claude opus 5.5` → partielle (variantes High / Max).
- Tests : `Comparateur.test_correspondance_exacte_prioritaire`, `test_repli_par_sous_chaine_signale`.
- Limite : pas de correspondance « famille » intermédiaire (ex. `claude opus 5.5` sans le qualificatif d'effort).

## 2. Indicateur de collecte — rendu informatif

- Constat : les 3 collectes complètes (21/11 14 h 22, 21/11 15 h 55, 22/11 11 h 33) sont « partiel », chacune pour une
  cause **différente et passagère** : (1) quota GitHub « search » presque épuisé (4 requêtes) et JSON SWE-bench tronqué ;
  (2) HTTP 500 de `datasets-server.huggingface.co` (Open LLM Leaderboard MMLU-PRO) ; (3) délai dépassé sur LMArena
  `text/coding`. Aucune source n'est durablement en échec ; table `sources` : une seule source en échec
  (`obs:benchmarks:lmarena:text/coding`, sans `last_ok` alors que ses données existent : ses lignes `sources` ont
  probablement été effacées avant la correction V0.15 de la veille — hypothèse **non vérifiée**). Problème : « partiel »
  ne distinguait pas ces pannes passagères d'une nouvelle panne réelle.
- Correction : chaque collecte calcule un `diagnostic` (stocké dans la nouvelle colonne `obs_collects.diagnostic`,
  ajoutée automatiquement aux bases existantes) : `nouvelles_pannes` (la source avait réussi la fois précédente),
  `pannes_persistantes` (déjà en échec avant), `jamais_reussies`, `autres_erreurs` (détails GitHub, exceptions), et par
  rubrique `interrogees` / `en_echec`. Champ `etat_detail`, ex. « partiel : 1 nouvelle(s) panne(s) — sources en échec :
  tarifs 1/1 ». Le résumé de la page affiche ce détail. Les états `terminé` / `partiel` / `échec` sont **inchangés**.
- Tests : `DiagnosticCollecte.*` (nouvelle puis persistante, échec total conservé, migration de colonne).
- Limite : les collectes passées n'ont pas de diagnostic (`{}`) ; le classement repose sur la table `sources`.

## 3. Échéances quotidiennes — un jour pouvait être sauté, corrigé

- Constat : l'âge part de `sources.last_ok`, c'est-à-dire de la **fin** de la collecte de chaque source (le maximum de
  la rubrique). En régime établi (minuteur seul, 7 h 40 + 0–10 min, collecte 1–7 min), la règle V0.17 « âge ≥ 23 h »
  ne saute aucun jour (écart minimal ≈ 23 h 43). Mais une collecte **tardive** fait sauter le lendemain : 22/11 11 h 38
  (manuelle) → 23/11 7 h 44 : âge 20,1 h → « rien à collecter » ; ce comportement était celui prévu par la règle V0.17,
  et le même saut se produit après un rattrapage `Persistent=true` (machine démarrée tard). Mesure sur la copie au 23/11
  7 h 44 : ancienne règle `[]`, nouvelle règle `github, modeles, tarifs`.
- Correction : `due_sections()` rend aussi une rubrique à échéance si le **jour calendaire local** a changé depuis au moins
  « fréquence » jours et que l'âge atteint fréquence − 12 h (12 h pour le quotidien, 156 h pour l'hebdomadaire). Pas de
  double collecte le même jour ; une collecte manuelle après ~19 h 40 fait encore attendre le surlendemain (donnée de
  moins de 12 h : jugé acceptable).
- Tests : `Echeances.test_regime_etabli_aucun_jour_saute` (60 jours simulés + pire cas d'aléa : 60/60 jours, benchmarks
  tous les 7 jours), `test_collecte_tardive_ne_fait_plus_sauter_le_lendemain`, `test_pas_de_double_collecte_...`.

## 4. Suivi GitHub et tendances — corrigé (J+8 → J+7)

- Constat (copie) : 205 dépôts suivis, tous « valide » ; 37 / 95 / 73 dépôts ont 1 / 2 / 3 instantanés datés ; 2 dépôts
  absents de la dernière recherche restent conservés (aucun perdu) ; tendance « non disponible » pour les 205 (premier
  instantané : 21/11), ce qui est normal. Défaut trouvé : `at(now − 7 j)` exige un instantané antérieur à la même minute ;
  si la collecte de J+7 démarre quelques minutes plus tôt que celle de J (aléa du minuteur), la tendance n'apparaissait
  qu'à J+8 (idem 30 j / 90 j).
- Correction : `_croissance()` (collecte et affichage) avec une tolérance de 3 h (`INSTANTANE_TOLERANCE`) ; l'intervalle
  réel est noté dans `croissance_{7,30,90}j_intervalle_jours`.
- Test : `TendancesGitHub.test_tendance_disponible_a_j7_malgre_l_alea` (8 collectes simulées : non disponible de J0 à J6,
  disponible à J7 avec +700 étoiles sur 6,996 j ; un instantané par collecte ; dépôt disparu de la recherche conservé).
- Limite : la « croissance 7 j » peut porter sur 6 j 21 h à 7 j ; la valeur exacte de l'intervalle est fournie.

## 5. Classements et qualité des sources — un défaut corrigé

- Constat (copie) : `controle()` : 1 406 enregistrements, 0 anomalie, 0 doublon de version, aucune date invalide ou
  future. `matrix()` : aucun tableau vide hors « contexte long » et « rapidité » (sans source, déclarés comme tels) ; Open
  LLM Leaderboard (janvier 2025) et SWE-bench Verified (26/02/2026) marqués « ancien » à juste titre. **Défaut** : un
  même système occupait plusieurs rangs (variantes de précision ou soumissions successives) : `microsoft/phi-4` ×2 en
  GPQA (rangs 3 et 4), deux modèles Tulu ×2 en IFEval, `devlo` ×3 dans SWE-bench, ce qui décalait les rangs suivants.
- Correction : `ranking()` garde la meilleure entrée par nom normalisé et compte les autres (`variantes_masquees`).
  Après : raisonnement 15 → 14 entrées, suivi des consignes 15 → 13, code 180 → 173, open weights 35 → 34.
- Test : `Comparateur.test_un_systeme_un_rang`.
- Limite : deux systèmes réellement différents portant exactement le même nom seraient fusionnés.

## 6. Tarifs — aucun défaut constaté

- Mesures (copie) : 476 modèles, aucun prix négatif (les prix négatifs/variables donnent `None`, jamais 0), devise
  unique USD, aucun doublon de clé, 0/0 hors offre gratuite traité « non publié en jetons » (2 Lyria). 13 modèles ont deux
  observations ; les fortes variations (ex. z-ai/glm-5.3-flash +276 % / +538 %, openai/gpt-oss-20b +341 %) sont des
  changements réels de la source, déjà signalés par un événement (15 événements tarifaires). Deux modèles `scaledown/*`
  ont une sortie à 0 avec une entrée payante : conservé tel que publié (rien ne prouve une erreur).
- Pas de correction ; pas de nouveau test.

## 7. Registre des services — corrigé

- Constat : `fygo/services.toml`, entrée `observatoire` : « Collecte quotidienne NON activée » alors que le minuteur est
  installé depuis le 22/11.
- Correction : « Collecte quotidienne active depuis le 22/11 (fygo-observatoire.timer, vers 7 h 40, --dues : sections à
  échéance) » (≤ 300 caractères, limite du portail). Maturité laissée à `experimental` (aucun test ne justifie mieux).
- Test : `Registre.test_observatoire_collecte_quotidienne_activee` ; `tests.test_portal_v012` et `tests.test_labo` OK.

## Retour arrière

Branche locale non fusionnée : ne rien fusionner suffit. Après fusion : `git revert` des commits V0.18 ; la colonne
`obs_collects.diagnostic` ajoutée est ignorée par le code antérieur (sans effet).
