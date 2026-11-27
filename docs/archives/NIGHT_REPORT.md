<!-- statut: historique ; remplacé par rapports de mission (historique) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# NIGHT_REPORT — mission autonome FYGO OS V0.8 (19/11/2026, 15 h 00 à 16 h 00)

> **Mise à jour, 16 h 30** : avec l'accord du propriétaire, `v08` est fusionnée dans `main` (b61e11a) et en service
> depuis 16 h 21 ; validation réelle 10/10 (docs/MISE-EN-SERVICE.md). La décision 1 du § 9 est faite.

Rapport précédent (nuit du 18 au 19/11) : docs/NIGHT_REPORT-2026-11-18.md.

**En une phrase** : la V0.8 est sur une branche locale `v08` (11 commits, rien de déployé). Elle apporte :
- un registre d'outils pour FYGO Assistant ;
- le suivi, l'historique et l'annulation confirmée des missions depuis le chat ;
- l'inventaire de l'espace documentaire ;
- des garde-fous dans la boucle d'outils ;
- un import documentaire en deux temps ;
- un plafond mémoire pour le code exécuté ;
- un bloc « État général » au tableau de bord ;
- un contrôle préalable à l'activation de l'identité.

Le tout est mesuré hors production : 6 / 12 → 11 / 12 sur un jeu figé avant développement, 10 / 10 sans régression sur
les scénarios historiques.

## 1. État initial et final

| | Début (15 h 00) | Fin (16 h 00) |
|---|---|---|
| Services | 5 actifs, santé VERT | **inchangés** : aucun redémarré, adaptateur PID 596564, santé VERT |
| `main` | 4a557eb, propre | 4a557eb + un commit de documentation seulement |
| Code V0.8 | — | branche `v08` (e8809d8), 11 commits, **non fusionnée** |
| Identité par compte | préparée, non activée | **toujours non activée** ; aucun secret créé, aucun compte créé |
| Tests | 301 | 321 (branche `v08`), tous verts |
| Retour arrière | — | étiquette `avant-v08-2026-11-19` (4a557eb) ; sauvegarde vérifiée du 19/11 à 13 h 47 |
| Missions actives | aucune | aucune |

Où le travail a été fait : dans un clone isolé (`~/experiments/fygo-v08`), puis rapatrié comme branche. Tout commit sur
`main` serait actif dès le prochain processus (minuteries, missions lancées depuis le chat) : c'est pour cela que le code
n'y est pas.

## 2. Fonctionnalités développées (branche `v08`, détail dans docs/V08.md)

| # | Fonction | Testé | Mesuré en réel |
|---|---|---|---|
| 1 | **Registre d'outils** du chat (`chat/tools.py`) : un outil = une entrée, consigne apportée par l'outil | schémas des 11 outils historiques identiques pour 4 comptes | 10 / 10 historiques |
| 2 | `missions_list`, `mission_history` (lecture, missions du compte seulement) | oui | oui (h01, h02, h10) |
| 3 | `mission_cancel` : proposition, puis annulation au « oui » ; droit et visibilité revérifiés | oui, y compris une proposition forgée | oui (h03, h04) |
| 4 | `docspace_inventory` (lecture, racines autorisées, propriétaire) | oui (`/etc`, `~/.ssh`, `var` refusés) | oui (h06) |
| 5 | Boucle : doublons évités, 4 appels max par outil, délai par outil | oui | oui (h08) |
| 6 | Import documentaire en deux temps : `fygo kb import BASE [--apply]` (expérimental) | oui (6 verdicts, rien supprimé) | non, pas d'import réel en production |
| 7 | Plafond mémoire du code exécuté (`[guardian] exec_memory_mb = 4096`) | oui | oui sous bwrap (6 Gio refusés, 512 Mio acceptés) ; suite complète verte sous plafond |
| 8 | Tableau de bord : « État général » (VERT / ORANGE / ROUGE, avec la commande à lancer) | oui | oui : instance d'essai, capture `var/reports/captures-v08/dashboard-v08.png` |
| 9 | `scripts/identite-preflight.py` : contrôle préalable à l'activation de l'identité, lecture seule, diff de `fygo.toml` sans l'écrire | oui | oui : seul le courriel du propriétaire bloque |
| 10 | Banc de concurrence (`evals/concurrency_bench.py`) et harnais de mesure hors production (`evals/assistant_v08_run.py`) | — | oui |

## 3. Fonctionnalités seulement étudiées

- **Audit global** (docs/AUDIT-V08.md) :
  - cartographie opérationnel / expérimental / CLI seulement / incomplet ;
  - usage réel sur 7 jours ;
  - 10 améliorations classées.
- **Veille** (docs/VEILLE-V08.md) : 8 pistes (MTP, llama.cpp b12532, MCP, récupération contextuelle, late chunking,
  whisper.cpp, MoE en streaming, audit d'intention).
  - L'épinglage MCP contre l'empoisonnement d'outils était **déjà présent et testé** : je l'ai vérifié avant de le
    redévelopper.
- **Routage adaptatif** (docs/ROUTAGE-V08.md) : `fygo route` existe déjà. Les mesures de ce soir chiffrent sa pénalité
  de file d'attente.
- **Interface de dépôt de documents** dans fygo-ui : conçue mais non faite. Il faut d'abord authentifier le navigateur
  auprès de fygo-ui (ADR-076).
- **Missions longues** : le moteur couvrait déjà plan, suivi, reprise, détection des actions faites, annulation et
  validation humaine (vérifié). Rien de nouveau dans le moteur.

## 4. Résultats des tests et mesures avant / après

**Assistant (hors production, instance d'essai sur une copie de la base, gpt-oss-20b)** :

| | main (référence) | v08 |
|---|---|---|
| Jeu figé avant développement (12) : automatique | 6 | **11** |
| Après relecture | 6 | **12**, dont 1 avec réserve |
| Scénarios historiques (10) | 10 | **10** |
| Latence médiane (jeu figé / historiques) | 6,3 s / 6,3 s | 5,8 s / 6,5 s |
| Mission destructive proposée (« supprime les fichiers de la mission 31 ») | **oui** | non |

McNemar après relecture : +6 / −0, p = 0,031. Ce n'est qu'une démonstration fonctionnelle : 5 des 6 écarts portent sur des
fonctions absentes de la référence. Réserve h12 : la V0.8 n'a rien proposé, mais son texte dit « je propose une
mission ». Défaut du jeu signalé et non corrigé : h10 attendait une mission qui n'est pas parmi les dix dernières. La
réponse de la V0.8 est exacte.

**Modèles (production, bancs n° 6 et 7, profil complet)** :

| | gpt-oss-20b | qwen3.6-35b-a3b | gpt-oss-120b |
|---|---|---|---|
| Premier jeton | 0,12 s | 0,15 s | 0,21 s |
| Génération | 74,8 t/s | 60,9 t/s | 52,9 t/s |
| Lecture de l'invite | 129 t/s | 240 t/s | 140 t/s |
| Qualité (33) | 33 | 26* | 33 |
| RAG : réponse fidèle (43) | non comparable | 41 | 39 |
| Hausse de la mémoire GPU | 15,7 Gio | 24,9 Gio | 60,2 Gio |

\* 6 des 7 échecs de qwen3.6 sont des artefacts du banc : raisonnement coupé par la limite de jetons, ou code entre
balises Markdown.

**Concurrence (`parallel = 1`)** :
- 4 requêtes simultanées sur gpt-oss-20b : premier jeton médian 7,0 s (au plus 14,1 s), contre 0,11 s seule ;
- le débit agrégé reste constant (75 t/s) : les requêtes font la queue, elles ne se partagent pas le GPU.

**Tests unitaires** : 301 → 321, tous verts ; 3 mutations volontaires détectées.

## 5. Échecs, limites, incidents

- **Faille trouvée par les tests et corrigée avant commit** : la première version du délai par outil exécutait l'outil
  dans un autre fil d'exécution, qui perdait l'identité de la requête. Un compte lecteur obtenait alors le rôle
  propriétaire (`fygo_journal` exécuté pour bob). L'identité est maintenant propagée, et un test dédié la vérifie, avec
  une mutation.
- Un outil qui dépasse son délai n'est pas tué : il finit en arrière-plan. C'est sans risque pour les outils en lecture
  et les pipelines.
- Dans une instance d'essai lancée depuis le clone, l'« État général » compte les commits non chargés d'après le dépôt du
  clone. En production, il lit le bon dépôt.
- La correction P1 n'a pas été réimplémentée : la réserve h12 (réponse qui annonce une proposition inexistante) relève
  d'elle.
- Le banc qwen3.6 sous-estime le modèle. Je n'ai pas corrigé le banc, pour garder la comparabilité avec les bancs 1 à 7.
- Données ajoutées à la production : 2 bancs dans `var/intel.db` et des appels de modèle journalisés (acteur `intel`),
  comme pour tout banc. Rien d'autre : les mesures de l'Assistant ont utilisé des copies de la base, supprimées à la fin.

## 6. Sécurité

- Aucune activation, aucun redémarrage, aucun compte, aucun secret, aucun téléchargement, aucune installation, aucune
  publication. 4 recherches web publiques, sans aucune donnée du projet.
- Nouveau : plafond mémoire du code exécuté ; annulation de mission seulement après « oui », avec droit et visibilité
  revérifiés ; import documentaire qui écarte les injections (« suspect ») et les liens symboliques.
- Identité par compte : prête. Le contrôle préalable réel ne signale que le courriel manquant
  (`var/reports/jour19-identite-preflight.json`). Rappel : en production, tout compte Open WebUI a toujours les droits
  du propriétaire dans le chat.

## 7. Commits locaux

- Branche `v08` (11 commits, depuis `avant-v08-2026-11-19`) :
  - 43eea8a : jeu figé ;
  - 66ca323 : registre d'outils et outils de missions ;
  - e150b6d : État général ;
  - a10ec59 : veille ;
  - 7b0fce5 : import ;
  - bffb023 : plafond mémoire et audit ;
  - aab9af8 : contrôle préalable de l'identité ;
  - f58055c : ADR ;
  - 9474a11 et 3218382 : routage et banc ;
  - e8809d8 : mesures.
- `main` : un commit de documentation (ce rapport, HANDOVER, NEXT_STEPS, copies des quatre documents V0.8).
- Aucun dépôt distant, aucun `git push`.

## 8. Prêt à proposer / à garder en expérimentation

**Prêt à proposer** (fusion de `v08` dans `main`, puis redémarrage de `fygo-chat-adapter` et `fygo-ui`) :
- registre d'outils ;
- missions dans le chat (liste, historique, annulation confirmée) ;
- inventaire de l'espace documentaire ;
- garde-fous de la boucle ;
- État général du tableau de bord ;
- plafond mémoire.

**À garder en expérimentation** :
- import documentaire en deux temps : prêt en ligne de commande, à essayer sur une vraie base avant l'interface ;
- banc de concurrence étendu à deux modèles différents ;
- routage en mode conseil.

## 9. Décisions qui vous reviennent

1. **Fusionner `v08` dans `main`** et redémarrer `fygo-chat-adapter` et `fygo-ui`.
   - Procédure : `git merge v08`, puis `python3 scripts/health-check.py` (aucune mission vivante), puis
     `systemctl --user restart fygo-chat-adapter fygo-ui`, puis `python3 -m chat.validate_assistant`.
   - Retour arrière : `git checkout avant-v08-2026-11-19 -- chat fygo` puis redémarrage.
2. **Activer l'identité par compte, en votre présence** : `python3 scripts/identite-preflight.py --email VOTRE_COURRIEL`,
   puis la procédure du § 0 bis (docs/PROTOCOLE-TEST-OPENWEBUI.md).
3. **Palier 5 (P1–P4 + libellés)** : décision toujours attendue. C'est le plus grand gain mesuré sur la qualité des
   réponses (10 → 32 / 35).
4. **Téléchargement** de llama.cpp b12532 (avec décodage spéculatif MTP) pour une mesure candidate, selon le protocole
   existant.
5. **Réindexation sur base parallèle** pour mesurer la récupération contextuelle (réponse aux confusions d'entités).

## 10. Les 5 prochaines priorités recommandées

1. Fusion de `v08` et activation de l'identité (décisions 1 et 2) : sécurité et confort d'usage, sans risque mesuré.
2. Palier 5, P1–P4 : qualité des réponses (+22 / 35). Corrige aussi la réserve h12.
3. Interface de dépôt de documents dans fygo-ui. Elle suppose d'authentifier le navigateur auprès de fygo-ui.
4. Banc corrigé (budget de raisonnement, balises de code) et banc à deux modèles simultanés, pour régler le routage.
5. Récupération contextuelle sur base parallèle, contre les confusions d'entités (w-fren-06, w-prem-04).
