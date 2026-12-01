# V0.24 — Chantier G : résilience et sécurité de la plateforme (dossier de sécurité)

Contrôles exécutés le 26/11/2026 entre 20 h 50 et 21 h 15, en **lecture seule** sur la production, ou sur une **copie isolée**
(`~/experiments/restauration-v024`) pour la restauration.

**Garde-fous :** aucune protection de l'hôte modifiée, aucun `sudo`, aucun droit changé sur la production.

## 1. Résultats

| Contrôle | Méthode | Résultat | Verdict |
|---|---|---|---|
| Restauration réelle d'une sauvegarde | Sauvegarde complète du 26/11 16 h 29. `git clone repo.bundle`, extraction de `var.tar.gz`, `fygo.db` et `webui.db`, puis **démarrage de l'interface restaurée** sur :8098. | Restauration en 0,5 s (179 Mo). Intégrité SQLite `ok`. Tables : **8/8** conformes au manifeste. Interface : 0,6 s. `/`, `/dashboard`, `/surveillance` et `/api/missions` : 200. `code_non_charge` : []. `fygo kb list` : 6 bases. Recherche hybride identique à la production : mêmes 6 extraits, même ordre, empreinte de texte `95aa1de56e4e` des deux côtés. Instance arrêtée ensuite. | **validé (réel, sur copie)** |
| Secrets dans les journaux | Valeurs réelles des clés locales (`chat-adapter-key`, `llm-api-key`), comparées en mémoire et jamais affichées. Lieux examinés : 127 fichiers de journaux (`var/**/*.log`, `~/logs`), soit 41 727 lignes ; journal systemd utilisateur sur 24 h, soit 339 615 lignes. | **0 occurrence** | validé |
| Droits des secrets | `stat` | `chat-adapter-key`, `llm-api-key`, `openwebui/admin-credentials` et `surveillance.db` : **600**. Sauvegardes : dossier en 700, fichiers en 600. | validé |
| Droits des bases | `stat` | `var/fygo.db` et `var/intel.db` en **644**, `var/` en 755. Mais `/home/compte-dev` est en **700** : aucun autre compte ne peut y entrer. | **non exploitable** ; correctif de défense en profondeur proposé (§ 2) |
| Ports en écoute | `ss -ltnp` | Tous les ports FYGO sont sur **127.0.0.1** : 8080, 8090, 8091, 8092, 8888, plus 8094 et 8096 pour les essais des sous-agents. `0.0.0.0:24800` : aucun processus de `compte-dev` (service d'un autre compte, hors périmètre, non touché). | validé |
| `--help` et consultations | Audit de la ligne de commande rejoué le 26/11 sur le code fusionné | 369 commandes, **0 écriture** | validé (V0.23) |
| Instances d'essai et orphelins | `scripts/essai.py`, `ss`, unités `fygo-mission-*` | Essais présents : `v010`, `v022o`, `v023o`. Aucune unité de mission orpheline. | à nettoyer à la clôture (§ 3) |
| Injections de prompt (documents et web) | Pas de nouveau test cette nuit. Acquis V0.20 à V0.22 : contenu externe balisé « non fiable », outils non déclenchés par un document. | — | **non retesté** : à inclure dans les parcours du chantier H |
| Transactions interrompues | Bascule des bases (`kbswap`) en une transaction, testée en V0.20. Non rejoué cette nuit. | — | non retesté |
| Durcissement systemd unité par unité | Proposition V0.22 (notes 9,2 à 9,4) | — | **non fait cette nuit** : demande des redémarrages de production, donc un accord (§ 2) |

## 2. Décisions qui demandent l'accord du propriétaire

1. **Droits de `var/` en 700 et des bases en 600.** C'est de la défense en profondeur : le répertoire personnel en 700
   protège déjà ces fichiers.
   - Risque à vérifier sur copie avant tout : le conteneur Open WebUI rootless, si son identifiant ne correspond pas à
     `compte-dev`, pourrait perdre l'accès à ses données.
   - Retour arrière : `chmod 755 var ; chmod 644 var/fygo.db var/intel.db`.
2. **Durcissement systemd, unité par unité, avec redémarrage.** Il se fait sur copie (unités d'essai), puis en production
   avec accord.

## 3. Procédure de restauration (vérifiée le 26/11)

**Depuis le 01/12/2026 (ADR-084) :** remplacer l'étape `tar -xzf` par `scripts/cles-revoquees.py extraire`, puis créer une clé :
`docs/CLES-LOCALES.md`. Le bloc ci-dessous reste la trace de l'essai du 26/11.

```bash
B=~/backups/fygo-full-AAAAMMJJ-HHMMSS ; R=~/experiments/restauration ; mkdir -p $R ; cd $R
git clone -q $B/repo.bundle fygo-os && cd fygo-os
tar -xzf $B/var.tar.gz && cp $B/fygo.db var/fygo.db && mkdir -p var/openwebui && cp $B/webui.db var/openwebui/webui.db
sed -i 's/^port = 8090/port = 8098/' fygo.toml          # sur une copie : jamais le port de la production
FYGO_CONFIG=$PWD/fygo.toml python3 -m fygo ui            # puis /api/version, fygo kb list, une recherche témoin
```

En production, après un sinistre, on remplace le dépôt et `var/` par la copie restaurée (port 8090 inchangé), on décompresse
`systemd.tar.gz` dans `~/.config/systemd/user`, puis `systemctl --user daemon-reload` et un redémarrage des 5 services.
