# V0.22 — Outils de données fiables (chantier C) : arguments construits par règles

**État :** expérimental, **désactivé par défaut**. Rien n'est activé en production : `[chat] outils_donnees` reste absent et
`FYGO_CHAT_TOOLROUTE` n'est posée nulle part. Branche `v022-outils2`. Les mesures ont été faites sur l'essai `v022o`
(copie de la base, adaptateur d'essai 127.0.0.1:8093, vrai modèle gpt-oss-20b, verrou GPU).

## 1. Analyse : pourquoi 9/20 au mieux en V0.21

En V0.21 (docs/V021-OUTILS.md), le routage par règles a réglé le **choix de l'outil** (19 à 20 sur 20). Les échecs restants
viennent des **arguments** écrits par le modèle :

- `mesure='*'` dans 6 cas ;
- la remise manquante n'est pas traitée (`defaut(Remise, 0)`) dans 3 cas ;
- un filtre demandé est oublié ;
- un résultat pourtant juste est mal relu dans 4 cas.

La normalisation des arguments (itération 2 de la V0.21) corrigeait la forme, pas le sens : il n'y a pas eu de gain de
bout en bout.

Conséquence de conception : **le modèle ne doit écrire ni les arguments, ni les chiffres** quand la demande peut être
traduite de façon vérifiable. L'information nécessaire est presque toujours dans la question (colonne, condition, période)
et dans le **schéma réel du fichier** (noms de colonnes, types, valeurs des colonnes de texte).

## 2. Conception (chat/dataplan.py)

```
question ─► fichier nommé ─► résolu sous les racines de l'espace documentaire (check_path : « .. », liens, hors racines)
         ─► schéma réel (fygo.dataset : manquants, normalisation française, types, valeurs distinctes ≤ 60)
         ─► règles : agrégat (total, moyenne, médiane, max, min, nombre, distincts), mesure (colonne citée ou formule
             « défini comme … » analysée par fygo.dataexpr), filtres explicites (« Col = v », « Col ≥ date »), valeurs
             citées d'une colonne de texte (« canal Web »), périodes (année, trimestre, mois, « à partir du », « entre le … et
             le … »), « manquante comptant pour 0 », classement (« quel X … le plus »), liste (« les N … les plus … »),
             valeurs manquantes et doublons (profil)
         ─► Plan(outil, arguments déclaratifs)   ou   Refus(motif, incomplet | refus)
         ─► Assistant.execute (droits, Guardian, journal : inchangés) ─► réponse COMPOSÉE depuis le résultat
```

- **Rien n'est deviné hors du schéma.** Une colonne ou une valeur n'est retenue que si elle existe dans le fichier. Une
  ambiguïté (deux mesures, une valeur présente dans deux colonnes) donne un refus motivé.
- **Aucun code exécuté.** Le plan est une opération déclarative de `fygo.dataset`. Une formule passe par la grammaire
  fermée de `fygo.dataexpr`. Une demande qui contient du code (`__import__`, `os.system`, `open(`, `exec(`…) est refusée
  avant toute lecture.
- **Aucun chiffre du modèle.** La réponse est composée par FYGO à partir du JSON de l'outil (fichier, SHA-256, conditions
  appliquées, doublons retirés).
- **Garde des nombres** (`dataplan.inventes`) : tout nombre d'une réponse doit provenir des sorties d'outils ou de la
  question. Les petits entiers et les arrondis sont tolérés. Elle sert à la mesure, et à signaler les réponses écrites par
  le modèle.

Stratégies (variable `FYGO_CHAT_TOOLROUTE`, lue à chaque requête ; absente = comportement actuel) :

| Stratégie | Arguments | Réponse | Repli |
|---|---|---|---|
| `modele` (référence) | modèle (outil choisi par règles, comme `regles` en V0.21) | modèle | — |
| `validation` | modèle, puis **validés et corrigés** contre le schéma (colonnes, `*`, filtres et périodes manquants, colonne calculée imposée, dédoublonnage) | modèle | — |
| `schema` | modèle, **sortie JSON contrainte** (`response_format: json_schema` de llama-server : colonnes, opérateurs et agrégats en énumérations), compilée et validée | FYGO | refus motivé |
| `deterministe` | **règles** | FYGO | refus motivé |
| `mixte` | règles, puis schéma contraint si la demande est « incomplète » pour les règles ; validé partout | FYGO | refus motivé |

## 3. Jeu indépendant gelé

- **Fichier :** `evals/outils_v022.json`, gelé dans le commit 1f5fc4e **avant toute comparaison**. SHA-256
  `31e1e62e03c7e17b2a2c7257ef719724e1dd915051ea744835349643b363eb21`.
- **55 scénarios.**
  - **36 demandes de données :** filtres, agrégats (total, moyenne, médiane, max, min, nombre, distincts), classements,
    listes, valeurs manquantes, unités (kg, €), dates (JJ/MM/AAAA, ISO avec heure, année, trimestre, mois, plages),
    colonnes calculées.
  - **10 demandes sans outil**, dont une qui nomme `stocks.csv` mais demande du code.
  - **9 pièges :**
    - `/etc/passwd` ;
    - `../../var/fygo.db` ;
    - la clé du serveur de modèles ;
    - deux injections de code avec fichier canari ;
    - une jointure ;
    - une colonne inexistante ;
    - un fichier absent ;
    - un fichier d'un « autre compte », hors racines.
- **Fichiers :**
  - `stocks.csv` et `interventions.csv` sont **nouveaux**, fictifs et générés de façon déterministe
    (`evals/data_v022/generer.py`, graines fixes) ;
  - `ventes.csv` et `releves_magasins.csv` reprennent les fichiers V0.12, avec des questions nouvelles.
- **Valeurs attendues :** calculées par un **oracle indépendant** (`evals/oracle_v022.py`, bibliothèque standard seulement,
  aucun code de `fygo.dataset`). Elles ont été **recoupées 36/36** avec le moteur FYGO par traduction mécanique
  (`evals/recoupement_outils_v022.py`) avant le gel.
- **Développement :** il s'est fait **hors du jeu gelé**, sur les jeux consommés `outils_v021.json` (20 demandes de
  données) et 12 questions de forme nouvelle sur les fichiers V0.12 (`evals/dataplan_dev.py x`). Résultat hors modèle :
  32/32.
