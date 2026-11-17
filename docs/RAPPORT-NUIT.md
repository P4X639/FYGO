# Rapport de la mission de nuit — FYGO Intelligence & Optimization (17 → 18/11/2026)

Légende : **opérationnel** (exécuté en réel sur cette machine) · **expérimental** (fonctionne, peu de recul) ·
**simulé / incomplet** · **en attente** (accord du propriétaire).

## 1. Préalable (22 h 25)

| Vérification | Résultat |
|---|---|
| Compte de test Open WebUI | **supprimé** (absent de la table des utilisateurs). **15 droits orphelins** restent sur les fiches FYGO (sans effet, le compte n'existe plus). Les retirer demande l'autorité d'administrateur : `python3 -I scripts/openwebui-test-account.py delete` dans le terminal du propriétaire. Non contourné. |
| Git | propre, `main` à d69be56 ; aucun dépôt distant |
| Services | fygo-llm, fygo-ui, fygo-chat, fygo-chat-adapter, fygo-search actifs ; minuteries backup et watch ; 0 mission en cours |
| Tests | 185 OK |
| Version | **0.7.0 stable conservée** (étiquette `v0.7.0` intacte) ; V0.8 en développement, **non publiée** |
| Travaux V0.8 déjà faits | lots A et B validés par Open WebUI ; documentation et base `fygo-docs` ; compte de test ; lot G préparé et désactivé (docs/V0.8.md) |
| Base de référence | inventaire n° 1 (sha c4b659f3) et banc n° 1 (gpt-oss-20b) |

## 2. Travaux réalisés

Le résultat se consulte **dans le navigateur** : http://127.0.0.1:8090/dashboard → section « Intelligence & Optimisation »
(premier lien de la navigation), et les pages `/dashboard/veille`, `/innovations`, `/optimisation`, `/inventaire`,
`/bancs`. Captures : `docs/img/intel/`.

| Lot | Statut | Ce qui marche (preuve) |
|---|---|---|
| A — inventaire et historique | **opérationnel** | Matériel (Ryzen AI Max+ 395, 32 fils, 30,5 Gio visibles, 96 Gio réservés au GPU, 1,8 To) ; 6 modèles avec quantification lue dans l'en-tête GGUF ; llama.cpp b12418 Vulkan (GPU vu) et ROCm (**aucun GPU vu**), sd.cpp ; 11 unités, 2 conteneurs, 2 environnements Python ; composants FYGO ; 45 capacités déclarées ; mesures disponibles. Instantanés datés et différences : vu en réel (commit, champ corrigé). 0,4 s. |
| C — collecte | **opérationnel** | 51 sources publiques (annonces officielles, presse, analyses indépendantes, réglementation ; versions de 13 briques suivies ; arXiv ; Daily Papers ; Hugging Face ; GitHub ; SearXNG). 1re collecte : 713 éléments, 700 nouveaux, 0 erreur. Dédoublonnage par URL normalisée et par titre (710 doublons reconnus à la 2e). Types : actualité / publication / nouvelle version / innovation / modèle ; 12 domaines. Aucun code des dépôts suivis téléchargé ni exécuté. |
| B — classement | **opérationnel** | 31 recommandations ; 6 critères pondérés 30 / 25 / 20 / 10 / 10 / 5, **modifiables depuis la page** ; chaque critère porte sa nature de preuve (affirmation des auteurs / hypothèse / fait vérifié / mesure locale / inconnu = 0, couverture affichée). « Gain non mesuré localement : rien n'est confirmé » affiché tant qu'aucun banc n'est lié. Décisions mémorisées. |
| E — interface | **opérationnel** | 5 pages, filtres (type, domaine, statut, période, tri, recherche), Garder / À analyser / Lu / Ignorer, « Demander à FYGO » (analyse approfondie, comparaison avec l'existant, banc isolé) → FYGO Assistant prérempli, non envoyé, droits inchangés. Pages existantes intactes. |
| D — banc | **opérationnel** | Débit, premier jeton, lecture du prompt, variation, mémoire GPU et RAM, charge, qualité, fidélité RAG ; conditions et brut conservés ; refus si le modèle est occupé. Deux modèles mesurés (section 4). |
| F — automatisation | **opérationnel, première exécution planifiée à observer** | Minuteries 6 h 15 (sans GPU) et 7 h / 9 h (résumés si libre, synthèse, reprise). Verrou, reprise par phase, journal d'erreurs, état des sources, historique des exécutions et des décisions, relance manuelle. Cycle complet exécuté **par systemd** à 22 h 45 : collecte 1 min 41, 25 résumés en 1 min 58, synthèse `var/reports/intel-2026-11-17.md`. Interruption réelle (redémarrage de fygo-ui pendant une collecte manuelle) : exécution marquée « interrompue », relancée. |

## 3. Simulé, incomplet, non fait

- **Aucun gain n'est confirmé** : les recommandations de mise à jour (llama.cpp b12418 → b12483, Open WebUI v0.13.3 →
  v0.13.4) reposent sur les notes de version ; les confirmer demande de télécharger la nouvelle version (accord requis).
- Base RAG `veille-ia` **non créée** (il faut d'abord l'exclure de la sélection automatique du chat, service stable).
- Résumés en français : modèle local, à vérifier à la source ; certains textes source sont vides (« Résumé indisponible »).
- Classement des modèles Hugging Face : encore beaucoup de variantes communautaires malgré la pondération (une mesure,
  réglage arrêté).
- Première exécution **planifiée** (18/11, 6 h 15) : pas encore observée.
- Build ROCm de llama.cpp : diagnostic **fait** en lecture seule — aucun GPU vu parce que le runtime ROCm n'est pas
  installé (`libamdhip64.so.7`, `librocblas.so.5`, `libhipblas.so.3` introuvables ; droits `/dev/kfd` corrects). La
  recommandation le dit désormais d'elle-même (ldd à chaque analyse). Installation en espace utilisateur : accord requis.

## 4. Performances et ressources (mesure locale, docs/BENCHMARKS.md)

| Modèle | Génération | Premier jeton | Qualité | RAG | GPU pic |
|---|---|---|---|---|---|
| gpt-oss-20b | 75,1 t/s | 0,14 s | 5/5 | 2/3 | 18,0 Gio |
| qwen3.6-35b-a3b | 61,5 t/s | 0,15 s | 5/5 | 3/3 | 39,6 Gio |

Coût de la veille : collecte ≈ 1 min 40, CPU négligeable, sans GPU, 48 à 51 requêtes ; résumés ≈ 2 min de GPU pour 25
éléments ; inventaire 0,4 s ; base `var/intel.db` < 5 Mo.

## 5. Tests

- Unitaires : **201 OK** (16 nouveaux dans `tests/test_intel.py` : en-tête GGUF, différences d'inventaire, flux et
  nettoyage, refus des entités XML, liste d'hôtes et termes interdits, dédoublonnage, score et couverture, pondérations,
  décisions conservées, reprise après échec, découpage 6 h 15 / 7 h, règles d'écriture de l'API). 0 KO.
- Réels : collecte, analyse, résumés, synthèse, deux bancs, 5 pages et 8 API sur le service réel (200), écritures refusées
  sans JSON (415) ou d'une autre origine (403), `fygo doctor` « Tout est en ordre », captures navigateur (bureau et mobile).

## 6. Commits (locaux, aucun envoi)

- `7a62260` lots A, C, B · `bd56282` lots E, D, F · un dernier commit pour la séparation manuel / planifié et ce rapport.

## 7. Incidents

- Mon redémarrage de `fygo-ui` (déploiement) a interrompu une collecte manuelle lancée depuis la page : marquée
  « interrompue », relancée. Défaut de logique trouvé à cette occasion et corrigé (un lancement manuel pouvait masquer
  l'exécution planifiée et faire sauter la synthèse de 7 h) ; test ajouté.
- Aucun blocage d'autorisation, aucune protection contournée, aucun secret écrit.

## 8. Décisions qui demandent votre accord (HANDOVER.md, « En attente du propriétaire », 15 et 16)

1. Retirer les 15 droits orphelins : `python3 -I scripts/openwebui-test-account.py delete`.
2. Retirer l'ancienne veille `fygo-watch.timer` (redondante) : `systemctl --user disable --now fygo-watch.timer`.
3. Créer la base `veille-ia` (modification de l'adaptateur du chat pour l'exclure de la sélection automatique).
4. Essais isolés de llama.cpp b12483 et d'Open WebUI v0.13.4 (téléchargement à côté de l'existant, banc avant / après).
5. Runtime ROCm en espace utilisateur (plusieurs Go) pour comparer ROCm à Vulkan.
6. Relire les sources et les pondérations.

## 9. Prochaines priorités

1. Observer l'exécution de 6 h 15 / 7 h et corriger ce qui échoue.
2. Mesurer l'utilité de la veille sur quelques jours (éléments gardés / ignorés) ; ajuster les intérêts.
3. Avec accord : essai de llama.cpp plus récent, banc lié à la recommandation (premier gain confirmé ou infirmé).
4. Base `veille-ia` à partir des éléments gardés, si acceptée.

Retour arrière du chantier : docs/ROLLBACK.md, « Retirer FYGO Intelligence & Optimization ».
