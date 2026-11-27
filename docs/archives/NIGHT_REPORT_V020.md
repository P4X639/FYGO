<!-- statut: historique ; remplacé par rapports de mission (historique) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# Rapport de mission V0.20 — efficacité et utilisation quotidienne (25/11/2026, 20 h 05 → 22 h 40)

Candidate : branche **`v020`**, étiquette **`v020-rc1`**, rapatriée dans le dépôt de production **sans fusion**. La production
est main, avec les seuls changements autorisés au § 1. L'Assistant reste au palier 4.

Distinction : **mesuré** = chiffre issu d'une exécution réelle ; **simulé** = modèle factice ou copie ; **envisagé** = non
développé.

## 1. Changements de production autorisés (faits, mesurés)

| Action | Résultat |
|---|---|
| Fusion de `v020-obs` (palier 1) | 36bbc47. Sauvegarde fygo-full-20261125-201158 vérifiée 14/14, étiquette `prod-avant-v020obs`, 1 022 tests, routes 200 |
| `ubatch = 2048` | gpt-oss-20b : lecture d'invite 2 554 → 2 329 ms (−8,8 %) ; qwen3.6 : 3 981 → 3 013 ms (−24 %). Génération inchangée (72,7 → 74,7 et 60,4 → 60,3 t/s). VRAM +0,5 à +0,6 Gio par modèle. GPU 80 °C au plus. Gardé |
| Attente du DNS avant les collectes | `fygo.reseau --exec`, délai maximal 300 s, code 75 → 3 relances bornées. Vérifié sur une unité jetable et sur un passage réel de l'Observatoire |
| Bilan de surveillance sur les périodes sans mesure | Bords de période, couverture, avertissement sous 90 %, arrêt machine distingué d'une panne. 10 tests |
| Retrait de `fygo-surveillance-bilan.timer` | Fait. 5 minuteurs permanents actifs |
| Test V0.19 dépendant de la production | Corrigé (6f4327b) : il exigeait `ubatch` absent |

## 2. Chantier A — Assistant juste et rapide (docs/V020-ASSISTANT-JEU10.md)

**Causes des refus injustifiés** (24 cas, jeux 7 à 9) :

- 14 échecs de récupération « mauvaise base » ;
- 10 abstentions excessives, avec l'oracle reçu ou un volet sur deux ;
- 0 connaissance absente.

Une recherche serveur sans base retrouve l'oracle dans 18 cas. La même boucle (4 recherches dans la mauvaise base, puis
une conclusion forcée) fait aussi la queue de latence.

**rc4 = rc3 + indice de base + revérification v2 par volet**, reprise gardée seulement si elle est entièrement soutenue.
Désactivé par défaut. Jeu n° 10 gelé avant tout développement : SHA-256 1ec0baa7…, indépendance code 0.

| Jeu 10, 2 passages | prod | rc3 | rc4 |
|---|---|---|---|
| Justes /40 | 12,5 | 34,5 | **35** |
| Refus injustifiés par passage | 2 et 3 | 4 et 3 | **2 et 1** |
| Vides | 9,5 | 0 | 0 |
| Absences inventées | 0 | 0 | 0 |
| Renvois justificatifs | 5,5 | 25 | 26 |
| Citations exactes / réponses citées | 6,5 / 7,5 | 28,5 / 28,5 | 28 / 28,5 |
| Médiane / p95 | 14,2 / 31,7 s | 12,0 / 37,2 s* | 13,2 / **44,7 s** |

\* Le passage rc3-a a été chevauché par la suite de tests de l'agent.

- **rc4 remplit 7 critères sur 8. Le critère 6 échoue** (p95 +13 s pour +5 s permis) : il n'est donc pas recommandé.
- Gain sur prod : +22,5, IC [17 ; 28], p < 0,001, 0 régression.
- **n-grammes** : génération +3,6 % (19 % d'ébauche acceptée), justesse inchangée. Non retenu, J2 exige +10 %.
- **Garder chaud** : `fygo.garder_chaud` et ses unités sont prêts. Désactivé et non installé.

## 3. Chantier B — Documentation et connaissance (docs/V020-FYGO-DOCS.md, branche v020-docs intégrée)

- GUIDE, FAQ et ADMINISTRATION sont à jour jusqu'à la V0.20. Tableau des options désactivées.
- Nouveau vérificateur statique `check-admin-guide.py --statique`. Écarts corrigés : REFERENCE-CLI (11 commandes sur 40
  manquaient), lien mort du README, CHANGELOG.
- **Réindexation parallèle incrémentale et réversible** (`fygo/kbswap.py`, `kb-fygo-docs.py --parallele / --basculer /
  --retour`). Sur copie : 25 documents réutilisés sans réembarquement, 11 réembarqués, 516 extraits. Retour arrière réel
  vérifié.
- Jeu `fygo_docs_20.json`, gelé (SHA-256 e11ab59d…), Assistant palier 4 :

  | | Ancienne indexation | Nouvelle indexation |
  |---|---|---|
  | Justes avec renvoi pertinent | 1/20 | **16/20** |
  | Notation stricte | 1/20 | 9/20 |
  | Vides | 10 | 0 |
  | Médiane | 20,2 s | 8,2 s |

  L'écart entre les deux notations vient du format de renvoi du palier 4, qui cite la section.

## 4. Chantier C — Préparation de J3 (docs/V020-J3-PREPARATION.md, branche v020-j3 intégrée)

Essai isolé (adaptateur :8097, copie de la base, vrai modèle) :

| Fonction | État | Mesure en essai |
|---|---|---|
| Documents TXT, MD, CSV, PDF, DOCX | Dépôt par le portail `/import` et `fygo kb import`, pas depuis le chat | 10/10 justes avec renvoi, médiane 1,6 s ; cloisonnement 2/2 |
| Outils de données dans le chat | Désactivés | **4/10** (2/10 au premier passage). Le modèle choisit mal l'outil (`data_analyse` 1 fois sur 20) et oublie des filtres. Deux défauts d'arguments corrigés. Activation déconseillée |
| Recherche web | Absente du chat (missions seulement) | — |
| Mémoire conversationnelle | Désactivée, non rejouée | — |
| Sélection des outils | Le modèle choisit seul | — |

Scénarios reproductibles : `evals/j3_scenarios.json` et `evals/j3_e2e.py`.

## 5. Chantier D — Résilience (docs/V020-RESILIENCE.md)

- **Unités** : `systemd-analyze verify`, 0 erreur sur les 18 unités.
- **SQLite** : SIGKILL sur des copies, 60/60 `quick_check` OK, 0 transaction validée perdue. Ce n'est pas une coupure
  d'alimentation.
- **Missions** : modèle simulé, 40/40 reprises, reprise en 4,74 s au plus. 3 fichiers temporaires restent.
- **Défaut corrigé** : la Surveillance affichait « ok » avec trop peu de contrôles mesurés. Elle affiche désormais
  « inconnu », avec un motif. 8 tests, dont 4 échouaient avant le correctif.
- **Défaut corrigé** : `fygo-watch.service` passe aussi par `fygo.reseau`. Non installé.
- **Point ouvert** : la synthèse en mode reprise peut relancer une collecte sans attendre le DNS.

## 6. Tests

- Suite complète sur `v020` : 1 067 tests, 1 échec dû au minutage (`test_mission_needs_human_confirmation`, la machine
  était chargée). Le test relancé seul passe 3 fois sur 3, et passe aussi sur main.
- Tests ciblés nouveaux :
  - rc4 : 9 ;
  - réseau et bilan : 10 ;
  - garder chaud : 5 ;
  - fygo-docs : 13 ;
  - résilience : 8 ;
  - données : `TestArgumentsDuModeleJ3`.
- Tests de bout en bout : jeu 10 (6 passages + n-grammes), fygo_docs_20 (2 passages), scénarios J3 (2 passages).

## 7. Ressources et températures (mesurées)

- Temps GPU de la mission : environ 115 min. Développement 21 min, jeu 10 71 min, n-grammes 11 min, fygo-docs 10 min,
  le reste pour J3.
- VRAM : 33,9 Gio utilisés sur 96, avec gpt-oss-20b et qwen3.6 chargés.
- GPU au plus 89 à 90 °C (médiane 76 °C), CPU au plus 93,5 °C, 131 W au plus. Pas d'étranglement soutenu observé.

## 8. Consommation du quota Claude (estimée)

- Coordinateur : environ 190 appels d'outils.
- 2 sous-agents : environ 75 et 64 appels, sur des contextes d'environ 200 000 jetons chacun.
- Total : environ 330 appels, légèrement au-dessus du plafond indicatif de 300.
- Aucune boucle de surveillance : 4 attentes, toutes sur notification de fin.

## 9. Jalons (mesuré)

| Jalon | État |
|---|---|
| J1 | Justesse atteinte (rc4 : 35/40, ≤ 2 refus), **latence non atteinte**. fygo-docs : 16/20 avec renvoi sur la nouvelle indexation, bascule non faite |
| J2 | Premier jeton ≤ 2,3 s **atteint** avec `ubatch` (7 jours d'observation à faire). Garder chaud prêt. n-grammes : non. p95 ≤ 30 s : non |
| J3 | Préparé (documents 10/10 en essai), données 4/10, web absent |
| J4 à J6 | Non commencés |

## 10. Décisions qui demandent l'accord du propriétaire

1. **Fusionner `v020-rc1`**, palier 1 : redémarrage de fygo-ui et de fygo-chat-adapter. Tout le nouveau code est
   désactivé par défaut. La fusion apporte :
   - l'état « inconnu » de la Surveillance (visible) ;
   - la documentation à jour ;
   - les outils de réindexation ;
   - les correctifs des outils de données ;
   - rc4 inactif.
2. **Basculer fygo-docs** vers la nouvelle indexation (docs/V020-FYGO-DOCS.md § 6, retour arrière par `--retour`).
3. **Installer `fygo-garder-chaud`** (`[llm_server.garder_charge] actif = true`, puis `enable --now` du minuteur) et
   l'unité `fygo-watch` corrigée.
4. **Palier 5 : aucune activation recommandée.** Si vous acceptez rc4 malgré le p95, le gain est de +22,5 justes et les
   refus restent dans la limite. Commande ci-dessous.
5. Accord pour le chantier suivant : budget de bout en bout de la revérification, indice de base précoce, validation sur un
   jeu n° 11.
6. J3 : ouvrir le dépôt de documents depuis le chat ; développer la recherche web dans le chat (requêtes sortantes vers
   SearXNG, puis vers des moteurs publics).

## 11. Déploiement et retour arrière

```
# Avant : sauvegarde
python3 -I scripts/fygo-snapshot.py && python3 -I scripts/fygo-snapshot.py --verify ~/backups/fygo-full-…
git tag prod-avant-v020 main
# Palier 1 : fusion
git merge --no-ff v020-rc1 -m "fusion de v020-rc1 — palier 1"
systemctl --user restart fygo-ui fygo-chat-adapter
python3 -m fygo release-check ; python3 scripts/health-check.py
# Retour arrière (quelques secondes)
git reset --hard prod-avant-v020 && systemctl --user restart fygo-ui fygo-chat-adapter

# rc4 (palier 5, NON recommandé ; seulement sur accord explicite)
systemctl --user edit fygo-chat-adapter
#   [Service]
#   Environment=FYGO_CHAT_EXPERIMENTAL=1 FYGO_CITE_LABELS=1 FYGO_CHAT_FINAL_RETRY=1 FYGO_CHAT_FAST_REVISE=1 FYGO_CHAT_BASE_HINT=1 FYGO_CHAT_RECHECK_V2=1
systemctl --user restart fygo-chat-adapter
# retour : systemctl --user revert fygo-chat-adapter && systemctl --user restart fygo-chat-adapter
```

Retour arrière des changements déjà en production : HANDOVER, « Mission V0.20 » (étiquettes `prod-avant-v020obs` et
`prod-avant-v020ops`, préréglage et unités sauvegardés).

## 12. Régressions et limites

- Aucune régression mesurée en production.
- Le p95 de rc4 est en régression par rapport à prod.
- Un test dépend du minutage.
- La notation stricte de fygo-docs est pénalisée par le format de renvoi du palier 4.
- Les jeux 9 et 10 sont consommés.
- Les mesures SQLite sont des arrêts de processus, pas des coupures de courant.
- Le chevauchement de rc3-a avec la suite de tests est documenté.
