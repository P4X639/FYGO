# FYGO OS V0.10 — plan de déploiement proposé (rien n'est déployé)

La production reste en V0.8 (main 95a778a, code b61e11a). La branche `v010` contient la V0.9 (release candidate
`v09-rc1`, non fusionnée) **et** les ajouts de la V0.10. **Toute étape ci-dessous demande l'accord du propriétaire** :
l'agent ne fusionne pas, ne redémarre aucun service de production, n'active aucune option.

## 1. Ce qui change dès la fusion (sans option)

Ces changements prennent effet au redémarrage du service concerné, parce qu'ils corrigent un défaut ou durcissent un contrôle.
Chacun a un test qui échoue sans lui.

| Changement | Service à redémarrer | Effet visible | Retour arrière ciblé |
|---|---|---|---|
| Garde de sortie : images externes retirées des réponses (`chat/outguard.py`) | fygo-chat-adapter | une image `https://…` dans une réponse devient « [image externe retirée par FYGO : domaine] » | `[chat] images_externes = true` |
| Mission sur données locales : Web refusé | (missions lancées après) | `web_search`/`web_fetch` refusés quand `--data` est fourni | `[guardian] net_avec_donnees = true` |
| Étape en échec sur tous les modèles → mission « à relire », jamais « terminée » | (missions lancées après) | statut `needs_review` + événement `failed_steps` | revenir au commit précédent |
| Reprise : actions déjà réalisées non réexécutées (registre d'idempotence) | (missions reprises après) | verdict `deja_fait` dans le journal | idem |
| Inventaire documentaire : CSV « ; » et XLSX lus par les lecteurs de `fygo/dataset.py` | fygo-ui, adaptateur | colonnes justes, plus d'erreur XLSX | idem |
| Portail : 12 catégories d'usage, recherche par usage, liens vérifiés ; correction « Dépend de » | fygo-ui | voir docs/V010-FEATURES.md § 7 | idem |

## 2. Ce qui reste désactivé (option à activer une par une)

| Option | Où | Pré-requis avant activation |
|---|---|---|
| Palier 5 de l'Assistant (`FYGO_CHAT_EXPERIMENTAL`, `FYGO_CHAT_CITE_LABELS`, `FYGO_CHAT_FINAL_RETRY`) | environnement de fygo-chat-adapter | déjà mesuré (V0.9 et V0.10) : voir docs/V010-BENCHMARKS.md |
| Candidats V0.10 (`FYGO_CHAT_CLARIFY`, `FYGO_CHAT_WIDEN`, `FYGO_CHAT_CITE_REPAIR`) | idem | **non retenus** : aucun gain démontré (§ 2.3–2.4) ; CLARIFY à mesurer sur plus de questions ambiguës |
| Outil `mission_pause` | `[chat] outil_suspension = true` | essai réel dans le chat |
| Outil `media_edit` | `[creative.edit] chat = true` | essai réel dans le chat, avec le vrai modèle |
| Outil `data_analyse` | `[chat] outils_donnees = true` | fait (3/3), mais un seul jeu et un seul modèle |
| Décodage spéculatif n-grammes | `[llm_server]` (nouvelle option à écrire), redémarrage de fygo-llm | banc sur la charge réelle de l'Assistant |

## 3. Paliers proposés

Les paliers 1 à 6 de la V0.9 (NIGHT_REPORT_V09.md § 13) restent valables. La V0.10 s'insère ainsi :

| Palier | Contenu | Redémarrage | Critère pour passer au suivant | Retour arrière |
|---|---|---|---|---|
| 0 | Sauvegarde complète vérifiée ; étiquette `prod-avant-v010` sur main | aucun | `python3 -I scripts/fygo-snapshot.py --verify DOSSIER` : 14/14 (sans option, le script crée une sauvegarde ; en production, `--help` en crée une aussi : corrigé sur v010) | — |
| 1 | Fusion `v010` → `main` (inclut la V0.9), options « off » | fygo-ui, fygo-chat-adapter | santé VERT ; suite de tests ; `release-check` ; 24 h sans `ui_error` ; une question avec image piégée → image retirée | `git checkout prod-avant-v010`, redémarrer les deux services |
| 2 | Assistant : palier 5 seul (les candidats V0.10 ne sont pas retenus : V010-BENCHMARKS.md § 2.3–2.4) | fygo-chat-adapter | 3 passages en production sur le jeu 4 ≥ 26/32, 0 réponse vide | retirer les variables d'environnement |
| 3 | Paliers V0.9 2, 3, 5, 6 (identité web, actions, architecture A1/A2/A4, identité du chat), **dans leur ordre et en présence du propriétaire** | voir V0.9 | voir V0.9 | voir V0.9 |
| 4 | Outils du chat un par un (`data_analyse`, puis `mission_pause`, puis `media_edit`) | fygo-chat-adapter | essai réel de chacun dans le chat | option à `false` |

## 4. Retour arrière complet

1. `git -C ~/workspace/fygo-os checkout prod-avant-v010` (ou `avant-v010-2026-11-20`, posée le 20/11 avant la mission).
2. `systemctl --user restart fygo-ui fygo-chat-adapter` (fygo-llm seulement si le palier n-grammes a été activé).
3. La base n'est modifiée par la V0.10 que par des **ajouts** (événements `failed_steps`, `tool_intent`, `mission_paused`…) :
   le code V0.8 les ignore. Sauvegarde de référence : `~/backups/fygo-full-20261120-092103` (vérifiée 14/14).

## 5. Essayer sans déployer

```
python3 scripts/essai.py etat v010                  # aperçu de l'interface V0.10 : http://127.0.0.1:8099/ (copie de la base)
cd ~/experiments/fygo-v010
python3 -m fygo data analyse demo-v010/entrees/ventes.csv --mesure "ca = quantite * prix_unitaire * (1 - remise)" \
    --dimension region --periode date --dedoublonner --out /tmp/analyse      # ou : bash demo-v010/executer.sh
python3 -m fygo creative history --project NOM      # voir docs/CREATIVE-EDITION.md (une édition mobilise le GPU 20 à 45 s)
python3 -m unittest discover -s tests -t .
```
