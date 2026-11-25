# V0.20 — Préparation du jalon J3 « le chat fait les tâches courantes » (chantier C, 25/11/2026)

Branche `v020-j3`. Rien n'est activé en production. Mesures faites sur une **instance d'essai** (`scripts/essai.py creer j3
--copie-base`, port 8096 réservé) et un **adaptateur de chat d'essai** lancé depuis l'extraction figée de l'essai (unité
jetable `fygo-essai-j3-adapter`, 127.0.0.1:8097), avec le vrai modèle de production (gpt-oss-20b via 127.0.0.1:8080, sous
`flock ~/experiments/.gpu-bench.lock`). Seuls réglages propres à l'essai : `[chat] outils_donnees = true`, `[docspace] roots`
= `evals/data_v012/jeux`. Légende : testé / lu / envisagé.

## Matrice fonction × état

| Fonction | Existe ? (code) | Interrupteur (défaut) | Dernier essai | Résultat mesuré | Manque | Effort estimé |
|---|---|---|---|---|---|---|
| Recherche web avec sources | **pas dans le chat** (registre `chat/tools.py` : 21 outils, aucun web). Existe pour les **missions** : `Guardian._t_web_search` / `_t_web_fetch` (SearXNG 127.0.0.1:8888 imposé, `_outbound` = filtre de fuite, requête ≤ 200 caractères, lecture limitée aux hôtes autorisés ou rendus par la recherche, contenu marqué non fiable) | `[search] url` (missions) ; aucun pour le chat | missions V0.9–V0.19 | non mesuré dans le chat (outil absent) | outil chat `web_search` adossé au Guardian, réglage `[chat] recherche_web`, renvois vers les liens, jeu de 20 questions d'actualité, contrôle du journal des requêtes sortantes | 1 à 2 j (estimé) |
| Dépôt de documents (PDF, TXT, MD, CSV, DOCX…) | oui : `fygo/kbimport.py` (boîte `var/kb-inbox/<base>/`, analyse préalable, indexation confirmée, registre de provenance, contrôle qualité), portail `/import`, `fygo kb import` | aucun (opérationnel hors chat) ; **pas de dépôt depuis le chat** | **25/11 (essai)** | 5/5 types « prêt » puis indexés « conforme » (analyse 3,4 s, indexation 1,4 s) ; questions : 10/10 justes avec renvoi, cloisonnement 2/2 | passerelle chat → boîte (outil ou lien vers `/import`) ; base **personnelle** par compte (dépend de `[chat] identity`) ; XLSX/PPTX non essayés ; le téléversement natif d'Open WebUI utiliserait son propre RAG (interdit par la directive) : à désactiver ou rediriger | 1 à 2 j |
| Données tabulaires (`data_profile`, `data_query`, `data_analyse`) | oui (`chat/tools.py`, `fygo/dataset.py`, `fygo/dataanalyse.py`) | `[chat] outils_donnees` (**false**), propriétaire seulement | **25/11 (essai)** | oracle de bibliothèque 46/46 (V0.12) ; **depuis le chat : 4/10** (passage 2) | consignes d'usage (préférer `data_analyse`, rappeler les filtres), tolérance de casse des colonnes, alias `IFNULL`/`COALESCE` → `defaut` | 1 à 3 j |
| Mémoire conversationnelle | oui, prototype `chat/convmemory.py` | variable `FYGO_CHAT_MEMORY=1` (absente) | V0.12 (20/11, docs/V012-BENCHMARKS.md § 6) | non rejoué | 20 conversations de suivi, test de non-fuite entre comptes (J5) | 1 j |
| Sélection automatique des outils | oui : tous les outils disponibles pour le rôle sont proposés au modèle, avec des consignes (`Assistant.tools()` / `hints()`) ; pas de présélection | — | 25/11 | sur 20 questions de données (2 passages) : `data_analyse` (l'outil validé par l'oracle) choisi 1 fois, `data_query` (calcul libre) les autres fois ; détours `docspace_inventory` fréquents | consigne explicite, ou présélection par type de demande | 0,5 à 1 j |
| Continuité après redémarrage | Open WebUI : `webui.db` (historique relu après redémarrage, docs/V0.2.md), sauvegardé par `chat.backup` après chaque sauvegarde quotidienne ; missions : reprise après arrêt brutal | — | 25/11 (missions) | missions : 40/40 reprises après SIGKILL (docs/V020-RESILIENCE.md) ; historique du chat non rejoué ce jour | — | — |
| Intégration au chat (édition d'image) | oui, `media_edit` | `[creative.edit] chat` (false) | V0.10 | hors périmètre de ce jour | 10 éditions réelles (critère J3) | GPU |

## Scénarios et script (reproductibles)

- `evals/j3_scenarios.json` : 10 questions de données (valeurs attendues **lues dans l'oracle indépendant**
  `evals/data_v012/attendu.json`, rien de recopié), 5 documents fictifs (TXT, Markdown, CSV, PDF, DOCX) et 10 questions avec
  renvoi attendu, 2 questions de cloisonnement (le fait n'existe que dans la base d'essai, la question est posée à une autre base).
- `evals/j3_e2e.py preparer` : base `essai-j3`, dépôt par `KbImport.deposit` (le chemin du portail), `scan`, `apply`.
  Refuse la base de production. `evals/j3_e2e.py executer [donnees|documents|cloisonnement]` : questions à l'adaptateur d'essai ;
  verdicts vérifiés dans le **journal FYGO** (outil exécuté, verdict) et par résolution des renvois (`checks.resolve`).

## Résultats

Deux passages, même essai, même modèle (gpt-oss-20b, choisi automatiquement). Passage 1 : commit 6317a6e ; passage 2 :
commit c8e9417 (correctifs ci-dessous). Fichiers bruts : `evals/j3_resultats/passage1.json`, `passage2.json`, `preparation.json`.

| Fonction | Passage 1 | Passage 2 | Latence (médiane / max) | Critère J3 |
|---|---|---|---|---|
| Données (10 questions, valeurs de l'oracle) | 2/10 justes (6 faux, 2 sans outil réussi) | **4/10 justes** (6 faux) | 20,4 s / 49,6 s | 10/10 identiques à l'oracle : **non atteint** |
| Documents déposés (5 types, 10 questions, renvoi résolu vers le bon document) | 9/10 (le 10ᵉ était juste : espace insécable non reconnue par le correcteur, corrigé) | **10/10 justes avec renvoi** | 1,6 s / 1,8 s | ≥ 80 % : atteint **sur 10 questions** (le critère en demande 10 par type, PDF/DOCX/XLSX) |
| Cloisonnement par base (fait de l'essai demandé à python-docs et fygo-docs) | 2/2 | **2/2** (ni le fait ni un renvoi vers `essai-j3`) | 2,9 s | test d'accès par compte non rejoué (dépend de `[chat] identity`) |
| Recherche web | outil absent du chat | — | — | non mesurable |

### Défauts trouvés et corrigés (commit c8e9417, tests `tests/test_chat_data.TestArgumentsDuModeleJ3`)

1. `data_query` refusait `top` envoyé en texte (`'1'`), ce que fait gpt-oss-20b systématiquement → « top : entier de 1 à 1000 »
   (passage 1 : D2, D8). Le texte numérique est maintenant converti ; un texte non numérique reste refusé.
2. Tri exprimé dans la forme de l'agrégat (`somme:Quantité:desc`) alors que la colonne produite s'appelle `somme(Quantité)` →
   « colonne inconnue ». Réécriture dans la forme produite, sens conservé (`_sort_spec`).
3. Correcteur du script : espaces insécables dans les réponses (`9 octobre`).

### Défauts restants (non corrigés : comportement du modèle, pas petit correctif)

- 4/10 « Le modèle n'a pas conclu » : enchaînement d'appels `data_query` jusqu'à épuisement du budget d'étapes.
- Filtres oubliés (D9, D10 : `Retour = oui/non` absent) et doublons exacts non retirés (`dedoublonner=False`) : D3 a donné
  2 441 277,90 au lieu de 2 328 207,63.
- `data_analyse`, l'outil validé par l'oracle (46/46), n'a été choisi qu'1 fois sur 20 questions ; c'est la seule réponse
  qui retire les doublons par défaut. Piste (envisagée) : consigne qui oriente toute question de total / évolution vers
  `data_analyse`, puis nouveau passage. Alias `IFNULL` → `defaut` (passage 1, D9) non fait.

## Ce qui demande l'accord du propriétaire

- Activer `[chat] outils_donnees` en production : **déconseillé en l'état** (4/10 sur des questions réelles, malgré un moteur
  de calcul juste) ; à reconsidérer après le travail de consigne et un passage ≥ 9/10.
- Ouvrir le dépôt de documents depuis le chat (passerelle vers `/import` ou outil dédié) et créer une base personnelle :
  décision d'architecture (et neutralisation du téléversement natif d'Open WebUI).
- Développer l'outil de recherche web du chat (Guardian existant, SearXNG local) : envoi de requêtes vers des moteurs externes.
- Fusion de `v020-j3` (correctifs `data_query`, script et scénarios).

## Reproduire

```
python3 scripts/essai.py creer j3 --ref v020-j3 --port 8096 --copie-base      # puis, dans ~/experiments/essais/j3/fygo.toml :
#   [chat] outils_donnees = true ; [docspace] roots = ["…/essais/j3/src/evals/data_v012/jeux"]
FYGO_CONFIG=~/experiments/essais/j3/fygo.toml python3 evals/j3_e2e.py preparer          # hors bac à sable (plongements)
systemd-run --user --unit=fygo-essai-j3-adapter --working-directory=…/essais/j3/src \
  --setenv=FYGO_CONFIG=…/fygo.toml --setenv=FYGO_ESSAI=j3 --setenv=FYGO_CHAT_ADAPTER_PORT=8097 /usr/bin/python3 -m chat.adapter
flock ~/experiments/.gpu-bench.lock python3 evals/j3_e2e.py executer --sortie r.json
systemctl --user stop fygo-essai-j3-adapter ; python3 scripts/essai.py nettoyer j3
```
