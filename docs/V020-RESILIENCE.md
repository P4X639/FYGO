# V0.20 — Résilience à un redémarrage (chantier D, 25/11/2026)

Branche `v020-j3` (clone `~/experiments/fygo-v020-j3`). **Aucun redémarrage** de la machine ni des services de production ;
toutes les simulations portent sur des copies ou des dossiers jetables. Légende : **testé** = exécuté et mesuré ce jour ;
**lu** = vérifié à la lecture du code ou des unités, non rejoué ; **envisagé** = non fait.

## Résultats

| Sujet | Méthode | Résultat | Nature |
|---|---|---|---|
| Unités `deploy/*` | `systemd-analyze --user verify deploy/*.service deploy/*.timer` (hors bac à sable) | 0 erreur, 0 avertissement sur les 18 unités FYGO (seul message : une unité système étrangère, spice-vdagent) | testé |
| Reprise des services permanents | lecture des unités | fygo-llm, fygo-ui, fygo-chat-adapter, fygo-chat, fygo-search : `Restart=on-failure`, `RestartSec` 5 à 10 s, `WantedBy=default.target` ; ordre `After=fygo-llm` (ui, adaptateur), `After/Wants=fygo-chat-adapter` (Open WebUI). Pas de `StartLimit*` explicite : défaut systemd (5 démarrages en 10 s) jamais atteint avec `RestartSec ≥ 5` | lu |
| Minuteurs `Persistent` | lecture | backup 3 h 30, intel-collect 6 h 15, watch 6 h 15, intel-synthesis 7 h / 9 h, observatoire 7 h 40 : `Persistent=true` (rattrapage au démarrage). Surveillance : `OnBootSec=2min` puis périodique | lu |
| Unités qui font du réseau au rattrapage | lecture du code appelé | intel-collect et observatoire : déjà sous `fygo.reseau` (82c08e5). **fygo-watch** (api.github.com, huggingface.co via `fygo/discovery.py`) : **non couverte** → **corrigé** (voir Défauts). Open WebUI : `OFFLINE_MODE`, `HF_HUB_OFFLINE`. backup, surveillance, llm : sans réseau externe | lu + corrigé |
| SQLite, arrêt brutal pendant écriture | `scripts/resilience_sqlite.py --essais 20` : copie (API de sauvegarde) de fygo.db, surveillance.db, intel.db ; un fils écrit des transactions de 2 Kio en boucle ; SIGKILL à un instant aléatoire (0,3 à 1,5 s) ; réouverture | **60/60 `quick_check` = ok**, **0 transaction validée perdue**, WAL non vide laissé 60/60 fois et rejoué à l'ouverture, écriture reprise 60/60. Médiane 56 000 à 92 000 validations par essai. Les 3 bases sont en WAL, `synchronous` par défaut | testé |
| Missions interrompues | `scripts/sigkill_missions.py --repetitions 10` (modèle simulé, 4 moments × 10 SIGKILL réels) | **40/40 missions terminées après reprise**, 40/40 tailles de fichier justes, reprise ≤ 4,74 s ; confirmation exigée pour les 30 reprises après effet de bord. Restant : **3 fichiers temporaires laissés** sur 10 arrêts « pendant une écriture » (aucun fichier final corrompu) | testé |
| Collectes interrompues | lecture : `Intel.mark_stale()` en `ExecStartPre` (exécution « en cours » sans verrou → « interrompu »), puis `intel run --trigger reprise` à 7 h / 9 h | mécanisme présent ; non rejoué ce jour | lu |
| Surveillance : absence de données | `tests/test_v020_resilience.py` (8 tests) sur base vide, bases synthétiques et **copie** de `var/surveillance.db` | voir ci-dessous : **1 défaut trouvé et corrigé** | testé |

### Surveillance — scénarios mesurés

| Scénario | Avant correctif | Après |
|---|---|---|
| Base vide (collecteur jamais exécuté) | inconnu | inconnu |
| Copie de production, horloge = dernier passage + 30 h (arrêt machine) | inconnu (« données périmées ») | inconnu, motif affiché |
| Copie de production, dernier passage + 60 s | ok (54/56 contrôles mesurés) | ok, inchangé |
| Passage récent mais **aucun contrôle** enregistré | **ok** (faux sain) | inconnu, « aucun contrôle enregistré » |
| Passage récent, 6 contrôles inconnus et 4 non rafraîchis depuis 2 h | **ok** (faux sain) | inconnu, « couverture insuffisante : 0 mesuré sur 10 » |
| Idem avec un incident critique ouvert | critique | critique (jamais masqué) |
| Interruption volontaire (trou de 30 h puis reprise) | événement « information » « période sans mesure », pas d'incident (test existant `test_v018_surveillance`, l. 426) ; le bilan distingue l'arrêt machine d'une panne (82c08e5) | inchangé |

## Défauts trouvés et corrigés (commits sur `v020-j3`)

1. **Faux état sain de la Surveillance** (`fygo/surveillance/api.py`, `View.overview`) : l'état global ne dépendait que des
   incidents ouverts et de l'âge du dernier passage. Un passage récent dont les sections ont échoué (contrôles absents ou
   majoritairement « indisponible » / « ancienne ») s'affichait **« ok »**. Désormais : moins de la moitié des contrôles
   mesurés au dernier passage → « inconnu » (sauf incident critique ouvert) ; nouveau champ `motif_etat`, affiché sur la page
   `/surveillance`. `fygo surveillance etat` sort alors en code 1 (comme pour des données périmées).
2. **fygo-watch sans attente du réseau** (`deploy/fygo-watch.service`) : même cause que la veille perdue le 25/11. Ajout de
   `fygo.reseau --delai 300` (hôtes api.github.com, huggingface.co), `RestartForceExitStatus=75`, `RestartSec=10min`,
   `StartLimitBurst=3` sur 2 h — calqué sur `fygo-intel-collect.service`. `systemd-analyze verify` : ok.

## Restant / limites

- Le test SQLite est un **arrêt de processus** (SIGKILL), pas une coupure d'alimentation : il ne prouve rien sur les données
  encore en cache disque ; copies sur un système de fichiers temporaire. Une coupure réelle n'a pas été simulée (envisagé :
  machine virtuelle, hors périmètre).
- 3 fichiers temporaires laissés par des missions tuées pendant une écriture : sans effet sur le livrable, à nettoyer à la reprise
  (envisagé).
- `fygo-intel-synthesis` peut reprendre une collecte interrompue (`--trigger reprise`) sans attente DNS si seule la synthèse est
  rattrapée ; non modifié (une attente sans réseau ferait échouer une synthèse qui n'en a pas besoin) — à trancher.
- Test préexistant en échec, sans lien : `tests/test_v019_surveillance.Ubatch.test_option_absente_preset_inchange_puis_present`
  (attend `ubatch` absent de `fygo.toml`, activé en production le 25/11 sur accord) — à mettre à jour par le coordinateur.

## Demande l'accord du propriétaire

- Installer `deploy/fygo-watch.service` corrigé dans `~/.config/systemd/user` (puis `daemon-reload`) — non fait.
- Fusion du correctif de la Surveillance dans `main` (le portail affichera « inconnu » au lieu d'un faux « ok »).
