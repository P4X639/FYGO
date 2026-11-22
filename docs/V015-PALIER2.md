# V0.15 — Palier 2 : collecte quotidienne de l'Observatoire (préparé, NON activé)

**Préalable rempli : `v015-rc2` a été fusionné le 22/11 à 11 h 33.**

- **Défaut :** la veille de 6 h 15 efface chaque jour l'état des sources de l'Observatoire (`obs:*`) dans la table
  `sources` (`fygo/intel/core.py`).
- **Conséquences sans le correctif :**
  - la page affiche « jamais collecté » pour les 4 rubriques, ce qui est le cas en production depuis le 22/11 à 6 h 15 ;
  - `--dues` recollecterait chaque jour les benchmarks, au lieu d'une fois par semaine ;
  - l'audit oublierait les échecs de l'Observatoire.
- **Fusion :** palier 1 habituel. Seul fygo-ui est à redémarrer ; la veille prend le code à son passage suivant.

## 1. Ce qui sera activé

| Élément | Valeur |
|---|---|
| Unités | `deploy/fygo-observatoire.service` et `.timer`, copiées dans `~/.config/systemd/user/` |
| Horaire | chaque jour à 7 h 40, avec un décalage aléatoire de 10 min au plus. `Persistent=true` : un passage manqué (machine éteinte) est rattrapé au démarrage |
| Commande | `python3 -m fygo intel observatoire --dues`, depuis `~/workspace/fygo-os` |
| Rythme incrémental | GitHub, modèles et tarifs : 1 jour ; benchmarks : 7 jours. Rien à faire → sortie immédiate, aucune requête |

**Décalage avec les autres tâches :**

- 1 h 25 après la veille et fygo-watch (6 h 15), qui partagent le quota GitHub sans jeton ;
- 40 min après la synthèse de 7 h.

## 2. Garanties vérifiées le 22/11

- **Aucune dépendance à Claude ni à un LLM :**
  - le module importe seulement la bibliothèque standard et `fygo.intel` (base et lecteur de flux) ;
  - il n'appelle ni fygo-llm (:8080), ni le GPU, ni aucune API payante.
- **Réseau :** liste fermée de 5 hôtes en https :
  - api.github.com ;
  - huggingface.co ;
  - datasets-server.huggingface.co ;
  - openrouter.ai ;
  - raw.githubusercontent.com.
- **Limites de requêtes :**
  - GitHub search : 7 s entre deux recherches ;
  - GitHub core : 1 s entre deux requêtes, enrichissement limité à 12 dépôts par collecte ;
  - arrêt avant d'épuiser un quota (réserve core 5, search 1) ;
  - attente d'une réinitialisation proche (75 s au plus), une seule reprise sur 403 ou 429 ;
  - réponses de 3 Mo au plus (6 à 8 Mo pour les catalogues) ;
  - requêtes conditionnelles (ETag) ;
  - coût mesuré : 55 à 80 requêtes et environ 7 Mo par collecte complète.
- **Ressources :** `Nice=10`, `CPUQuota=50%`, `MemoryMax=512M`, `TimeoutStartSec=20min`.
- **Exécutions concurrentes :** verrou exclusif (`observatoire.lock`). Une collecte manuelle simultanée répond « déjà en
  cours ».
- **Gestion des erreurs :**
  - une source en échec n'arrête ni sa rubrique, ni les autres ;
  - la dernière donnée valide est conservée ;
  - l'état « partiel » et les erreurs sont enregistrés dans `obs_collects`, dans la table `sources` et dans le journal
    de veille ;
  - ils sont visibles dans l'onglet « Sources et fiabilité » et dans `fygo intel sources`.
- **Journalisation :**
  - le résumé JSON de chaque passage va dans journald (`journalctl --user -u fygo-observatoire`) ;
  - l'historique des collectes se trouve dans `obs_collects`.
- **Notifications :** aucune. Les événements (changement de tête de classement, prix variant de plus de 10 %) restent
  préparés, jamais envoyés.
- **Vérification des unités :** `systemd-analyze --user verify` ne signale aucune erreur.

**Limite connue :** la commande sort avec le code 0 même si la collecte est « partielle ». systemd ne marque donc pas le
service en échec ; il faut lire l'état dans `obs_collects` ou dans la page. Un code de sortie non nul quand aucune
rubrique n'aboutit est proposé pour une version suivante.

## 3. Commandes d'activation (sur accord explicite seulement)

```sh
cp deploy/fygo-observatoire.service deploy/fygo-observatoire.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now fygo-observatoire.timer
systemctl --user list-timers fygo-observatoire.timer      # prochain passage : 7 h 40
```

**Contrôle après le premier passage :**

```sh
journalctl --user -u fygo-observatoire --since today
python3 -m fygo intel observatoire --resume
python3 -m fygo intel sources
```

## 4. Retour arrière

```sh
systemctl --user disable --now fygo-observatoire.timer
rm ~/.config/systemd/user/fygo-observatoire.{service,timer}
systemctl --user daemon-reload
```

Les données collectées restent dans `var/intel.db` ; l'Observatoire reste consultable en lecture.

## 5. Mesures du 22/11 (production, collecte manuelle `--dues`, avant activation)

**Premier passage, sans état en table `sources` (effacé par l'ancienne veille) :**

- les 4 sections étaient dues et ont été collectées ;
- état « partiel » : un délai dépassé sur LMArena text/coding, dernières données conservées ;
- 270 s, 75 requêtes (1 servie par le cache), 3,1 Mo téléchargés ;
- 0,57 s de CPU, 53 Mo de mémoire résidente maximale ;
- la base a grossi de 0,97 Mo.

**Second passage, immédiat :** « rien à collecter », **0 requête**.

**Requêtes par jour et par fournisseur :**

| Fournisseur | Requêtes | Fréquence |
|---|---|---|
| api.github.com | 52 : 16 recherches et 36 « core » (12 dépôts × 3) | quotidienne |
| huggingface.co | 12 (organisations des fournisseurs) | quotidienne |
| openrouter.ai | 1 (catalogue) | quotidienne |
| datasets-server.huggingface.co | 10 (4 Open LLM Leaderboard et 6 LMArena) | hebdomadaire |
| raw.githubusercontent.com | 1 (SWE-bench) | hebdomadaire |

Cela fait environ 65 requêtes par jour, et 76 le jour des benchmarks.

**Disque :**

- environ 1 Mo par jour au plus : une nouvelle version n'est créée que si la donnée change ;
- le cache HTTP (`obs_http`) est remplacé et non cumulé, soit environ 7 Mo.
