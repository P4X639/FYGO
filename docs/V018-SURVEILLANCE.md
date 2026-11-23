# V0.18 — Centre de surveillance : rapport de la release candidate `v018-rc1` (23/11/2026)

Branche `v018`, partie de `main` b96db16. **Fusionnée le 23/11 (17d6dfc, palier 1) ; minuteur installé le 23/11 à 15 h 43
(palier 2) ; ntfy non activé.** Bilan d'observation : `scripts/surveillance-bilan.py`.

## 1. Architecture

```
 systemd --user (5 services, 5 minuteurs) ─┐            ┌─ /proc, /sys (CPU, RAM, swap, GPU amdgpu, hwmon, disque)
 GET /health, /healthz, /api/version ──────┤            ├─ GET /models du routeur (jamais /v1, jamais /slots)
 journald (--grep, reprise par horodatage) ┼─ collecteur ┼─ fygo.db et intel.db en LECTURE SEULE (mode=ro)
 sauvegardes ~/backups, étiquettes Git ────┘  (1 passage)└─ Observatoire.controle() sur connexion en lecture seule
                                                  │
                               var/surveillance.db (seule écriture)
          runs · mesures (brutes 8 j) · mesures_h (heures, 35 j) · controles · incidents · evenements · deploiements · etat
                                                  │
                    API en lecture seule /api/surveillance/* ── page /surveillance (portail → Vue générale)
```

- **Réutilisation** : lectures de `fygo/resources.py` (routeur, processus, activité des modèles), logique de
  `scripts/health-check.py` (code chargé d'après le démarrage du processus), verrous de mission de l'orchestrateur,
  contrôles de cohérence de l'Observatoire, format des sauvegardes de `scripts/fygo-snapshot.py`. Pas de seconde
  infrastructure (ni Prometheus, ni agent) : un module Python de la bibliothèque standard, une base SQLite.
- **Collecteur** (`fygo/surveillance/collector.py`) : un passage lit, mesure, contrôle, regroupe, corrèle, puis s'arrête.
  Prévu pour `deploy/fygo-surveillance.timer` (toutes les 5 min, `Nice=15`, `CPUQuota=20%`, `MemoryMax=256M`) ou un appel
  manuel `python3 -m fygo surveillance collecte`. Aucun LLM, aucun appel Claude, aucune API payante, aucun réseau hors
  boucle locale, aucun chargement de modèle, aucune réparation.
- **Contrôles configurables** : section `[surveillance]` de `fygo.toml` (toutes les clés sont facultatives) — `seuils`,
  `services`, `minuteurs`, `journaux`, `confirmations`, `retour_normal`, `retention`, `ntfy`, `sauvegardes`, `depot`.
- **Stockage** (`store.py`) : métadonnées et événements regroupés seulement, jamais une copie de journald ; chaque
  événement garde une référence (`journalctl --user -u … --since @… --until @…`, `fygo.db events id=…`).
- **Expurgation** (`redact.py`) : en-têtes d'autorisation, cookies, clés nommées (`api_key`, `token`, `password`,
  `secret`, `csrf`…), formats de jetons connus (sk-, ghp_, github_pat_, hf_, xox, AKIA, JWT, clés privées), identifiants
  dans les URL, paramètres sensibles, adresses électroniques, longues chaînes hexadécimales ou base64. Appliquée avant
  stockage et de nouveau à l'export.

## 2. Inventaire des contrôles réellement opérationnels

Testés sur la machine réelle (lecture seule de la production) et par les tests automatisés.

| Rubrique | Contrôle (identifiant) | Niveau | Seuil par défaut |
|---|---|---|---|
| Services (×5) | `service:U:systemd` état systemd | critique si arrêté / en échec, avertissement en transition | active (running) |
| | `service:U:api` disponibilité et latence HTTP | critique injoignable ou 5xx ; avertissement 4xx ou lent | 200 en < 2 s (délai 5 s) |
| | `service:U:redemarrages` redémarrages automatiques | avertissement | < 3 en 24 h |
| | PID, démarrage, mémoire, code chargé, version (fygo-ui), erreurs 24 h | affichage | — |
| Minuteurs (×5) | `minuteur:T` actif, dernière exécution réussie, retard | avertissement ; « information » si non installé | déclenché depuis < 26 h |
| Ressources | `ressources:ram`, `:swap`, `:disque`, `:temp_cpu_c`, `:temp_gpu_c`, `:vram` | avertissement / critique | RAM ≥ 4 Gio (2), swap ≤ 8 Gio, disque ≥ 50 Gio (15), < 90 °C (100), VRAM < 92 % |
| | CPU % (écart entre deux passages), charge, GTT, activité GPU, SSD, puissance déclarée | mesures | — |
| Modèles | `modele:M:inactif` modèle chargé inutilement | avertissement ; « inconnu » si activité hors journal | ≤ max(1 800 s, 2 × veille automatique) |
| | `llm:erreurs` erreurs d'inférence | avertissement | < 1 par heure |
| | état, mémoire GPU mesurée et estimée, dernière activité, veille, latence médiane, débit, bancs | affichage | — |
| RAG | `rag:B:vecteurs` extraits sans vecteur | avertissement | 0 |
| | `rag:eval:F` régression d'une évaluation enregistrée | avertissement (levé par l'évaluation suivante) | baisse ≤ 5 points |
| Observatoire | `observatoire:S:fraicheur` collecte attendue manquée | avertissement | ≤ 24 h × fréquence + 6 h (30 h ; 174 h pour les benchmarks) — l'Observatoire n'affiche « ancien » qu'à 48 h × fréquence |
| | `observatoire:S:sources` sources en échec | information | 0 |
| | `observatoire:derniere_collecte` | critique si « échec » | — |
| | cohérence (`Observatoire.controle()`, au plus une fois par heure), quotas, enregistrements | affichage | — |
| Missions | `mission:N:orpheline` en cours sans processus | avertissement | — |
| | `mission:N:duree` | avertissement | ≤ 6 h |
| | `mission:N:confirmation` actions à confirmer | information | — |
| Sécurité | `securite:refus` refus d'accès de l'interface | avertissement | < 30 par heure |
| Sauvegardes | `sauvegarde:quotidienne` | avertissement / critique | ≤ 30 h (54) |
| | `sauvegarde:complete` | avertissement | ≤ 8 jours |
| | `retour_arriere:etiquette` dernière `prod-avant-*` ancêtre de HEAD | avertissement | — |
| | dernier contrôle d'intégrité (`surveillance integrite DOSSIER`) | affichage | — |
| Surveillance | `horloge:recul` horloge qui recule (mesures du passage non enregistrées) | critique | — |
| | `horloge:journaux` entrées datées dans le futur | avertissement | > 5 min |
| | `collecteur:SECTION` section illisible | inconnu (aucun incident ouvert ni clos) | — |

Une mesure indisponible n'est jamais 0 : pas de ligne dans `mesures`, contrôle « inconnu », courbe interrompue.

## 3. Alertes, anti-doublons, corrélation

- **Niveaux** : information (journal unifié seulement), avertissement, critique.
- **Contenu d'une alerte** : anomalie, depuis quand, mesure observée, seuil attendu, source, impact probable, démarche de
  diagnostic (commande à lancer), corrélation.
- **Anti-doublons** : un seul incident ouvert par contrôle ; ouverture après 2 passages anormaux consécutifs pour un
  avertissement, 1 pour un critique ; chaque passage anormal suivant incrémente `occurrences` (le niveau suit la mesure).
- **Retour à la normale** : clôture après 2 passages normaux consécutifs, ou quand le contrôle disparaît (mission
  terminée, modèle retiré) ; une rechute ouvre un nouvel incident distinct ; un événement « incident résolu » est journalisé.
- **Corrélation** : à l'ouverture, l'incident garde les redémarrages et déploiements des 30 min précédentes (PID ou date de
  démarrage changés, automatique si `NRestarts` augmente ; HEAD du dépôt ; commit servi par fygo-ui), les incidents
  ouverts à ± 15 min et les événements les plus fréquents de la période.
- **ntfy** : préparé (`[surveillance.ntfy] actif = false`, `niveau_min = "critique"`, `commande`) ; aucun envoi tant que le
  propriétaire ne l'active. `python3 -m fygo surveillance notifier --essai` montre les messages (niveau et titre expurgé).
- **Aucune réparation automatique.**

## 4. Journaux et incidents consultables

- **Sources** : journald des 5 services et des services des minuteurs (`fygo-backup`, `fygo-intel-collect`,
  `fygo-intel-synthesis`, `fygo-observatoire`, `fygo-chat-mission`) filtré par motif ; `fygo.db` (`ui_error`, `llm_error`,
  `ui_refused`, `mcp_error`, `budget_refused`, `tool_call_cut`, `resume_blocked`, fins de mission en échec, outils refusés
  ou en erreur) ; collectes de l'Observatoire (`intel.db`) ; redémarrages, résolutions d'incident, périodes sans mesure.
- **Regroupement** : empreinte du message (nombres, adresses, identifiants neutralisés), occurrences, première et dernière
  apparition, statut « actif » (vu dans l'heure) ou « ancien ». Les cadres de trace Python et les compteurs à zéro
  (`"erreurs": 0`) sont écartés ; la ligne finale de l'exception est gardée.
- **Filtres** : période (24 h, 7 j, 30 j), service, gravité, recherche. **Export** JSON ou CSV expurgé (cellules commençant
  par `= + - @` neutralisées pour les tableurs).

## 5. Historiques et graphiques

- 24 h : mesures brutes ; 7 et 30 jours : moyennes horaires (min, moyenne, max conservés).
- Périodes sans mesure listées et matérialisées par une rupture de la courbe ; état global « inconnu » et bandeau « données
  périmées » si le dernier passage date de plus de 3 intervalles.
- Évolution anormale : dernière valeur à plus de 4 écarts robustes (MAD) de la médiane de la période (au moins 12 mesures).
- Avant / après : moyenne 6 h avant et 6 h après chaque redémarrage ou déploiement de la période.
- Graphiques SVG sans bibliothèque externe, survol avec info-bulle, tableau des valeurs en alternative.

## 6. Résultats des tests

Aucune panne n'a été provoquée en production : scénarios simulés (tests) ou réels sur serveurs jetables (script).

| Vérification | Résultat |
|---|---|
| `tests/test_v018_surveillance.py` (FakeEnv : machine simulée) | 28 tests OK |
| ↳ service arrêté · service lent · API indisponible (503) · collecte de l'Observatoire échouée · minuteur en échec · erreur applicative regroupée · modèle chargé inutilement (sans aucun appel d'inférence) · activité inconnue ≠ 0 · absence de mesures (rupture, état « inconnu », données périmées) · journaux avec secrets fictifs (base et exports sans aucun des 8 secrets) · incident résolu puis rechute · redémarrage détecté et corrélé · 3 redémarrages en 24 h · sauvegarde ancienne (avertissement puis critique) · horloge qui recule (mesures non enregistrées) · journal daté du futur · contrôle disparu · régression d'évaluation posée puis levée · rétention et agrégats · API en lecture seule · ntfy inactif | OK |
| `scripts/surveillance-scenarios.py` : vrais serveurs HTTP jetables, vrai collecteur | 6 / 6 : lent → avertissement après 2 passages ; 503 → critique immédiat ; port fermé → critique ; encore ouvert après 1 passage normal ; résolus après 2 ; un incident par contrôle |
| `tests/test_v018_observatoire.py` (fiabilisation, voir docs/V018-OBSERVATOIRE-FIABILISATION.md) | 11 tests OK |
| 25 passages réels dans l'aperçu isolé (lecture seule de la production) | 55 contrôles, 0 anomalie, 0 incident, 46 mesures par passage |
| `surveillance integrite` sur `fygo-full-20261123-141506` | 14/14, enregistré et affiché |
| Firefox (aperçu isolé, port 8098), 1 280 et 390 px | 11 onglets chargés, aucune erreur JavaScript, aucun débordement horizontal, 4 courbes réelles, export JSON expurgé ; lien sur le portail et dans la navigation ; Observatoire sans erreur |
| Suite complète, **une seule fois**, sur le code final (568fb94) | **968 tests OK** (1 ignoré), 409 s |

Constats réels faits pendant le développement et corrigés : les curseurs de journald combinés à `--grep` renvoyaient des
entrées anciennes (reprise par horodatage) ; le motif `oom` attrapait « room » (`\boom\b`) ; les cadres de trace Python
étaient comptés comme erreurs distinctes (écartés) ; `Observatoire.controle()` écrivait à l'ouverture (adaptateur en
lecture seule).

## 7. Consommation de la surveillance

Mesuré sur la machine réelle : 25 passages du vrai collecteur, un par minute, dans l'aperçu isolé `essai v018`, lisant
la production en lecture seule.

| Mesure | Valeur |
|---|---|
| Durée d'un passage | 0,28 s en moyenne, 0,36 s au plus (premier passage : lecture de 24 h de journaux) |
| CPU par passage | 0,068 s en moyenne, 0,095 s au plus |
| Mémoire résidente maximale | 43 à 48 Mio |
| Écritures | ≈ 131 lignes par passage, en **une** transaction SQLite (une validation par passage) |
| Disque | 164 Kio après 25 passages, soit ≈ 6,6 Kio par passage ; à 5 min : ≈ 1,9 Mo par jour, plafond estimé 15 à 20 Mo avec la rétention (8 j bruts + 35 j horaires) ; plafond dur 64 Mio |
| Par jour (minuteur à 5 min) | 288 passages ≈ 20 s de CPU, ≈ 38 000 lignes écrites |
| GPU, LLM, réseau externe | aucun |

Répartition moyenne d'un passage : ressources 0,077 s ; services 0,069 s ; journaux 0,050 s ; minuteurs 0,030 s ;
modèles 0,025 s ; sécurité 0,013 s ; RAG, Observatoire, missions, événements applicatifs ≤ 0,006 s chacun.
Le contrôle de cohérence de l'Observatoire (une fois par heure) ajoute ≈ 0,05 s.

## 8. Limites et anomalies

- Le minuteur n'est **pas installé** : sans lui, aucune mesure n'est prise en production et la page l'annonce.
- Un service qui ne répond pas allonge le passage de 5 s au plus (contrôles HTTP en parallèle).
- `Observatoire.controle()` en lecture seule s'appuie sur un adaptateur qui neutralise les écritures du constructeur ; si
  une version future en ajoute ailleurs, le contrôle passe « erreur » (affichée) sans jamais écrire.
- Les quotas GitHub ne sont connus que pendant une collecte de l'Observatoire (non conservés) : seule la trace d'un quota
  atteint est visible.
- La puissance (`power1_average` d'amdgpu) a un périmètre non documenté sur un APU : affichée comme indicative, sans seuil.
- Les journaux des conteneurs (Open WebUI, SearXNG) émettent sur la sortie d'erreur : leurs avertissements de démarrage
  (CORS, variables) apparaissent comme avertissements regroupés.
- Les erreurs de recherche RAG ne sont visibles que si l'appelant les a journalisées (`error` / `erreur` dans l'événement).
- Les scores d'évaluation sont lus dans les fichiers `var/*-validation.json` existants : formats hétérogènes, certains non
  lisibles (« score non lisible dans ce format »).
- Une collecte manuelle de l'Observatoire après ~19 h 40 fait encore attendre le surlendemain (voir le rapport de
  fiabilisation).

## 9. Déploiement et retour arrière

**Palier 1 (fusion, sur accord)** :
1. `python3 -I scripts/fygo-snapshot.py` puis `--verify` sur le dossier créé ; `python3 scripts/health-check.py`.
2. `git tag prod-avant-v018 && git merge --no-ff v018-rc1` ; `python3 -m fygo release-check`.
3. `systemctl --user restart fygo-ui` (seul service redémarré : la page et l'API). Le minuteur de l'Observatoire prendra
   le nouveau code à son passage suivant.
4. Un passage manuel : `python3 -m fygo surveillance collecte`, puis `/surveillance` dans le navigateur.

**Palier 2 (minuteur, sur accord distinct)** : `cp deploy/fygo-surveillance.{service,timer} ~/.config/systemd/user/ &&
systemctl --user daemon-reload && systemctl --user enable --now fygo-surveillance.timer`.

**Palier 3 (notifications, sur accord distinct)** : dans `fygo.toml`, `[surveillance.ntfy] actif = true`,
`commande = "…"` (commande qui reçoit le message en dernier argument), `niveau_min = "critique"`.

**Retour arrière** :
- minuteur : `systemctl --user disable --now fygo-surveillance.timer` et suppression des deux fichiers ;
- code : `git reset --hard prod-avant-v018` puis `systemctl --user restart fygo-ui` ;
- données : `var/surveillance.db*` peut être supprimée sans effet sur le reste de FYGO.

## 10. Propositions d'amélioration

1. Installer le minuteur (palier 2) après une journée d'observation de la page alimentée à la main.
2. Mesurer une semaine la latence réelle pour fixer le seuil « lent » par service (2 s pour tous aujourd'hui).
3. Faire écrire par l'adaptateur de chat un événement à chaque erreur de recherche RAG (aujourd'hui non journalisée).
4. Enregistrer automatiquement le résultat de `fygo-snapshot.py --verify` dans la surveillance (sans passer par la CLI).
5. Après une semaine de mesures, ajuster les seuils (latence, RAM) aux valeurs réelles plutôt qu'aux valeurs par défaut.
6. Activer ntfy pour le seul niveau critique, avec un délai de silence après envoi.
