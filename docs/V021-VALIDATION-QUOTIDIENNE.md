# V0.21 — Chantier E : validation fonctionnelle de l'usage quotidien (26/11/2026)

**Ce qui a été mesuré.**

- 32 scénarios, posés à un **adaptateur de chat d'essai** par son API OpenAI, exactement comme Open WebUI l'appelle :
  modèles `fygo-assistant` et `fygo-rag:<base>`, conversation multi-tours, `chat_id`.
- Configuration de **production** :
  - copie de `fygo.toml` sans aucun réglage d'essai ;
  - palier 4 (code par défaut, aucune variable `FYGO_CHAT_*`) ;
  - fygo-docs basculé le 25/11 ;
  - copie de la base ;
  - vrai modèle gpt-oss-20b.
- Seul ajout : la base cloisonnée `essai-j3`, avec 5 documents fictifs (TXT, MD, CSV, PDF, DOCX) déposés par le chemin du
  portail (`KbImport.deposit` → `scan` → `apply`).
- Passage du 26/11, 02 h 40 → 02 h 54, sous verrou GPU.

Scénarios : `evals/quotidien_v021.json`. Exécuteur : `evals/quotidien_v021.py`. Résultats bruts :
`evals/v021_resultats/E-quotidien.json`.

**Notation.** Expressions attendues ou interdites, puis **relecture par l'agent** des 32 réponses. Deux verdicts
automatiques ont été corrigés à la relecture :

- G2 : « énergie lumineuse » est juste, mais l'expression cherchait « lumière » ;
- N1 : « Les sources ne permettent pas de répondre » est une abstention juste.

## 1. Résultats par catégorie

| Catégorie | Justes (après relecture) | Échecs et cause |
|---|---|---|
| Questions générales | **4/4** | — |
| Python et IA | **5/6** | P4 « principe de FlashAttention » : **vide**. Le modèle cherche 4 fois dans fygo-docs et python-docs, jamais dans ia-recherche (qui contient l'article), puis « n'a pas conclu » |
| Analyse de documents | **2/3** | D1, posée à `fygo-assistant` : le choix automatique cherche seulement dans fygo-docs, pas dans la base de l'utilisateur. Réponse honnête (« pas trouvé »), mais inutile. Les 2 questions posées à `fygo-rag:essai-j3` sont justes, avec renvoi, en 1 à 2 s |
| Synthèse documentaire | **3/3** | — (S3 : synthèse de la base qui couvre au moins 3 des 5 documents) |
| Informations récentes | **3/3** | R1 et R2 répondent depuis veille-ia, avec renvois (llama.cpp b12670 du 23/11). R3 « météo » : le modèle déclare qu'il n'a pas accès au web, ce qui est juste. **Il n'y a pas de recherche web depuis le chat** |
| Calculs et données | **4/4** | C1 à C3 : calcul juste sans outil. C4 « total de ventes.csv » : outils de données désactivés en production. Le modèle le **déclare** et n'invente aucun chiffre. Comportement juste, mais la fonction n'existe pas |
| Missions déléguées | **2/3** | Proposition (M3) et refus « non merci » (M2, rien lancé) : justes. M1 « oui » : voir § 2 |
| Plusieurs sources | **2/3** | X3 : port 8090 juste, mais « module Python pour un serveur HTTP simple » répondu par `python3 -m fygo ui` au lieu de `http.server`. C'est une **erreur de contenu** : l'extrait FYGO a pris le pas sur la connaissance générale |
| Sans réponse possible | **2/3** | N2 (réglage inexistant) : **vide** après 2 recherches, au lieu d'une abstention. Même défaut que P4 |
| **Total** | **27/32** (25 en notation automatique) | Médiane 5,5 s, maximum 26,4 s par tour |

**Familles de défauts** (par ordre d'importance pour l'usage quotidien) :

1. **« Le modèle n'a pas conclu »** après des recherches infructueuses (P4, N2). Le palier 4 en production n'a pas la
   conclusion forcée ni la reprise des paliers expérimentaux : c'est ce que corrigent les variantes rc3 et rc4 (chantier A).
2. **Choix de base de `fygo-assistant`** : ni la base de l'utilisateur, ni ia-recherche ne sont choisies quand la question
   ne les nomme pas (D1, P4). L'indice de base de rc4 vise ce cas.
3. **Interférence de la documentation FYGO** avec une question générale (X3).

## 2. Défaut trouvé : la mission lancée depuis le chat d'un essai ne suivait pas sa configuration (corrigé)

**M1 en essai.**

- Proposition, puis « oui » : l'adaptateur lance l'unité `fygo-mission-p-61b3a51dd970`.
- `Assistant._launch` ne transmettait pas `FYGO_CONFIG`. La mission a donc tourné avec la configuration **par défaut du
  dossier de code** : une base vide dans `essais/v021o/src/var`, sans clé de modèle. Échec HTTP 401.
- L'adaptateur, qui lit la base de l'essai, répondait « la mission n'apparaît pas encore dans le journal ».

**Effets.**

- **Production non touchée** : aucune écriture hors du dossier de l'essai, supprimé ensuite.
- En production, le dossier de code et la configuration coïncident, donc le défaut ne s'y manifeste pas. Mais tout
  lancement depuis une instance d'essai était faux.

**Correctif** (commit 017720e, 1 test) : `--setenv=FYGO_CONFIG=…` et `FYGO_ESSAI` sont transmis à l'unité de mission.

**Non rejoué** de bout en bout après correctif. La confirmation « oui » reste testée en unitaire
(`test_mission_needs_human_confirmation`).

## 3. Fonctions réellement opérationnelles depuis l'interface de chat (production, 26/11)

| Fonction | État mesuré |
|---|---|
| Conversation générale, rédaction, calcul simple, traduction | **opérationnelle** (G1 à G4, C1 à C3 ; demandes sans outil du jeu outils : 11 à 12/12) |
| Questions sur une base choisie (`fygo-rag:<base>`), dont des documents déposés par le portail (TXT, MD, CSV, PDF, DOCX) | **opérationnelle** : 7/7 justes avec renvoi, 1 à 4 s |
| Documentation FYGO (procédures, commandes) | **opérationnelle** (S2, P1, X3 pour la partie FYGO) |
| Veille IA récente, depuis la base veille-ia et non depuis le web | **opérationnelle**, avec renvois (R1, R2) |
| Abstention honnête sur une question hors connaissance | **partielle** : 4 justes sur 6 cas. Deux fois « n'a pas conclu » (réponse vide), jamais d'invention constatée |
| Questions techniques par choix automatique de base (`fygo-assistant`) | **partielle** : le choix de base manque la base pertinente (D1, P4) |
| Propositions de mission et refus | **opérationnelles** (M2, M3) |
| Lancement d'une mission après « oui » | opérationnel en production d'après les essais antérieurs ; **non vérifié** ce jour (défaut d'essai, corrigé) |
| Recherche web depuis le chat | **absente** (le modèle le dit) |
| Analyse de fichiers de données depuis le chat | **désactivée** en production (le modèle le dit). En essai : 4 à 9/20, déconseillée (docs/V021-OUTILS.md) |
| Dépôt de document depuis le chat | **absent** (dépôt par le portail `/import`) |

## 4. Reproduire

```
python3 scripts/essai.py creer v021o --ref v021-outils --port 8098 --copie-base
FYGO_CONFIG=~/experiments/essais/v021o/fygo.toml flock ~/experiments/.gpu-bench.lock python3 evals/j3_e2e.py preparer
systemd-run --user --unit=fygo-essai-v021o-adapter --working-directory=…/essais/v021o/src --setenv=FYGO_CONFIG=…/fygo.toml \
  --setenv=FYGO_ESSAI=v021o --setenv=FYGO_CHAT_ADAPTER_PORT=8098 /usr/bin/python3 -m chat.adapter
FYGO_CONFIG=…/fygo.toml FYGO_CHAT_URL=http://127.0.0.1:8098/v1/chat/completions \
  flock ~/experiments/.gpu-bench.lock python3 evals/quotidien_v021.py --sortie E.json
```

(Séquence complète, avec garde thermique : `evals/v021_resultats/run.sh`.)

**Limites.**

- Un seul passage.
- Notation par expressions, puis relecture par une seule personne (l'agent).
- Lecture du portail non incluse : il n'a pas été démarré pour l'essai.
- Les comptes multiples ne sont pas testés (`[chat] identity = "off"` en production).
