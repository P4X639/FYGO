# Routage en mode conseil (V0.9, nuit du 19 au 20/11) — EXPÉRIMENTAL, désactivé par défaut

## Critères d'acceptation (écrits avant le développement)

1. **Le modèle effectivement utilisé ne change jamais.** `Brain.chat` choisit comme avant (`Brain.pick` ou modèle imposé par
   l'appelant). Le conseil se calcule **après** ce choix. Une erreur du conseil est absorbée et n'interrompt pas l'appel.
   Un test le vérifie : même modèle avec et sans conseil, sur le faux serveur.
2. **Désactivé par défaut.** Sans `[routing] advisory = true`, aucun calcul et aucun évènement.
3. **Journal lisible**, un évènement `route_advice` par appel local : choix réel et sa raison, conseil de `fygo route`,
   accord ou désaccord, profil de la demande et ce qui l'a déterminé, et pour chaque candidat : capacité, qualité mesurée
   (et sa source), latence mesurée, chargé ou non, mémoire GPU libre, requêtes en cours, durée médiane mesurée, pénalité de
   file. **Aucun texte de la demande n'est journalisé** (seulement le mot-clé reconnu, issu d'une liste fermée).
4. **Pénalité de file = requêtes en cours × durée médiane mesurée**, la durée venant du journal `llm` (médiane des 300
   derniers appels du modèle) ; à défaut, la latence du registre, et la source est indiquée.
5. `fygo route --explain "demande"` donne l'explication en texte lisible ; `fygo route --advisory-report` donne le taux
   d'accord, les désaccords par paire (réel → conseil) et par profil, et le surcoût du calcul.
6. Tests unitaires ; suite complète verte. Coût du conseil mesuré en conditions réelles (millisecondes par appel).

## Fonctionnement

| Élément | Où |
|---|---|
| Activation | `fygo.toml`, section `[routing]`, `advisory = false` (défaut) |
| Calcul | `fygo/advisory.py` — appelé par `Brain.chat` après le choix réel (appels locaux seulement) et par la passerelle en flux de fygo-ui (`gateway_stream`, qui choisit son modèle sans passer par `Brain.chat`) |
| Décision conseillée | `fygo/route.py` (`route()`), inchangé dans sa politique ; la pénalité de file est désormais chiffrée |
| Journal | table `events`, `kind = 'route_advice'` |
| Rapport | `python3 -m fygo route --advisory-report [--days 7]` |
| Explication | `python3 -m fygo route --explain "demande"` |

Profil retenu pour l'appel : la catégorie de l'appel prime quand elle est explicite (`code` → programmation, `extraction`,
`agent`), sinon les règles lexicales de `fygo route` s'appliquent au dernier message de l'utilisateur. Si l'appel transmet
des outils, la capacité `tools` est exigée.

Requêtes en cours sur un modèle = le plus grand de : appels en cours dans le processus (compteur de `Brain.chat`), et 1 si le
routeur signale l'emplacement occupé (`GET /slots`). Limite : avec `parallel = 1`, `/slots` ne montre pas les requêtes **en
attente** d'un autre processus ; il faudrait l'option `--metrics` du llama-server (redémarrage de `fygo-llm` : décision du
propriétaire, non fait).

## Mesure réelle (19/11, vers 23 h) — `scripts/demo-route-conseil.py`

Conditions : copie de `var/fygo.db` de production (scores mesurés, journal `llm`), état réel du llama-server de production
(`GET /models`, `GET /slots`) et mémoire GPU réelle ; **aucune génération** (le conseil se calcule avant l'appel). Un autre
chantier occupait alors gpt-oss-20b (évaluation longue). 10 demandes types × 3 tours, à 20 s d'intervalle.
Rapport brut : `docs/mesures-v09/conseil-demo-1.json`.

| Mesure | Valeur |
|---|---|
| Évènements `route_advice` | 30, 0 erreur |
| Accord choix réel / conseil | **9 / 30 (30 %)** |
| Désaccords | 21, tous « gpt-oss-20b → qwen3.6-35b-a3b » |
| Profils en accord | programmation 6/6, agent 3/3 |
| Profils en désaccord | conversation 0/6, raisonnement 0/9, extraction 0/3, synthèse 0/3 |
| Coût du conseil | médiane **4,7 ms**, maximum 511 ms (premier appel : cache des durées médianes à froid) |
| Mémoire GPU libre vue | 59,3 Gio → gpt-oss-120b exclu (≈ 61 Gio à charger : il faudrait décharger) |

Explication journalisée type (désaccord) :

```
profil « conversation simple » (aucun indice de tâche particulière) : préférence vitesse à qualité proche
qwen3.6-35b-a3b : qualité 1.0 (mesurée), latence 9.0 s, chargé → score 0.9
écarté : gpt-oss-20b (score 0.885, −0.015 ; pénalité principale : file 0.115)
```

Lecture :
- Le désaccord vient **uniquement de la file** : gpt-oss-20b était occupé (1 requête en cours × 2,29 s de durée médiane
  mesurée sur 300 appels). Sans file, les deux modèles sont ex æquo en qualité (1,0) et gpt-oss-20b l'emporte par la
  latence ; c'est aussi le choix réel de `Brain.pick`.
- L'écart de score est faible (0,015) : la décision bascule sur une seule requête en cours. Ce n'est pas un défaut du
  calcul, mais cela montre qu'une semaine de journal est nécessaire avant toute conclusion (recommandation E4).
- **Biais connu de la durée médiane** : elle reflète l'usage réel de chaque modèle (qwen3.6 sert surtout les missions :
  21,45 s de médiane ; gpt-oss-20b le chat et l'Assistant : 2,29 s). Pour estimer l'attente derrière une requête en
  cours, c'est bien la grandeur pertinente (la durée typique d'une requête **sur ce modèle**) ; pour comparer deux
  modèles sur une même tâche, ce serait faux — la comparaison de vitesse passe par la latence du plan de calcul.
- Le surcoût est négligeable devant un appel (≈ 5 ms contre plusieurs secondes) ; le pire cas (511 ms) correspond au
  premier calcul des médianes sur une base de 64 Mo (requête `json_extract` sur le journal), mis en cache 60 s ensuite.

## Appels réels de bout en bout (20/11 vers 0 h 25, sous verrou GPU)

`scripts/demo-route-conseil.py --tours 0 --generer 4` : 4 appels réels `Brain.chat` (64 jetons) avec `advisory = true`
sur la copie des données. Rapport : `docs/mesures-v09/conseil-demo-2.json`.

| Appel | Modèle utilisé (Brain.pick) | Conseil | Coût du conseil |
|---|---|---|---|
| conversation | gpt-oss-20b | gpt-oss-20b (accord) | 31 ms (premier appel, cache froid) |
| raisonnement ×2 | gpt-oss-20b | gpt-oss-20b (accord) | 7,5 et 6,3 ms |
| programmation | gpt-oss-20b | gpt-oss-20b (accord) | 6,2 ms |

Le modèle utilisé est celui de `Brain.pick` dans les 4 cas (journal `llm`) ; un évènement `route_advice` par appel. Cette
fois gpt-oss-20b était libre : sans file, conseil et choix réel concordent (4/4), ce qui confirme que les 21 désaccords de
la première mesure venaient de la seule file d'attente.

## Limites et suites

- `/slots` ne montre pas les requêtes en attente d'un autre processus (`parallel = 1`) : la file est sous-estimée quand
  plusieurs processus (chat, missions, Assistant) visent le même modèle. Correctif possible : `--metrics` sur le
  llama-server (`llamacpp:requests_deferred`), qui demande un redémarrage de `fygo-llm` — **décision du propriétaire**.
- Le conseil ne tient pas compte de la requête qu'il précède : quand le choix réel est servi, sa propre requête n'est pas
  encore en file (calcul fait juste avant l'appel). C'est voulu.
- Activation proposée (non faite) : `[routing] advisory = true` en production pendant une semaine, puis
  `fygo route --advisory-report --days 7` ; ne changer la règle de `Brain.pick` qu'au vu d'un désaccord récurrent **et**
  d'une mesure de qualité qui le justifie.
