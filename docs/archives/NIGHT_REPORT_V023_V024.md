<!-- statut: historique ; remplacé par rapports de mission (historique) ; archivé le 2026-11-27 (mission L0, ADR-082) ; contenu d'origine intact ci-dessous -->

# FYGO OS — rapport de la mission nocturne V0.23 / V0.24 (26/11 20 h 40 → 27/11)

## En bref

- **Production :** inchangée depuis la V0.23 section 2 (main 8cb992e) et saine. **Aucune activation ni fusion cette nuit.**
- **Candidate :** `v023-rc1`, sur la branche `v023` (`~/experiments/fygo-v023-integ`). Elle intègre les chantiers A, B, C, D et
  E, **tout désactivé par défaut**. Suite complète, chantier A compris : 1 241 tests OK (6 ignorés).
- **Version V0.24 :** non créée. Les développements de la nuit consolident la V0.23 ; une V0.24 n'aurait servi qu'à
  afficher un numéro de version.
- **Interruption de quota :** la limite de 5 h a arrêté les 3 sous-agents vers 23 h 30. Ils ont été repris par message à
  1 h 40, à partir du registre et de leurs commits. Rien n'a été perdu ni refait.

## Résultats par chantier

Tous les chiffres ci-dessous sont mesurés. Le détail se trouve dans `docs/V023-EFFICACITE.json`, qui alimente l'onglet
Efficacité quand le fichier est en production.

| Chantier | Résultat | Verdict |
|---|---|---|
| **A — Assistant** | Jeu n° 13 gelé avant toute mesure. gpt-oss-20b (production) : **88,3 %** sur 6 passages (32 à 37/40), 0 vide, 0 absence inventée, médiane 10,5 s, p95 29,97 s. qwen3.6 : **96,3 %**, mais médiane 24 s et p95 107 s. gpt-oss-120b : 85 %. | **Objectifs non tenus** par aucune configuration. Production inchangée. Un plus grand modèle n'est pas meilleur. |
| **B — Documents** | OCR : CER 1,1 % sur un PDF numérisé propre (seuil 5 %), tableau incliné corrigé (de 44 % à 0 %). Livrables CSV, XLSX, DOCX, PPTX et PDF : 20 cas sur 20, 463 valeurs sur 463, 0 accès croisé, 0,2 s. Le modèle était simulé pendant l'essai des livrables. | candidat (désactivé) |
| **C — Outils de données** | 3 jeux neufs gelés : 57,1 %, 97,0 % (37 scénarios), puis **91,4 % sur 65 scénarios** (seuil 95 %). 1 chiffre inventé, 4 réponses non prouvées. Défaut bloquant trouvé et corrigé : rc5 contournait les outils déterministes. | **Activation non autorisée**. Arrêt pour la nuit après 3 itérations. |
| **D — Missions** | 27 missions réellement réussies sur 30 (90 %), 0 fabrication. Rejeu des missions V0.22 : 10/10, contre 8/10. 6 pannes sur 6 récupérées (429, quota, coupure, SIGKILL), 0 action répétée, reprise en 0,2 s. 2 failles de `git_read` corrigées. | candidat |
| **E — Identité et interface** | Essai réel à deux comptes : 70/70. 11 usurpations sur 11 refusées. 3 failles corrigées. Navigation commune à 8 entrées avec état, captures Firefox à largeur ordinateur et mobile. | candidat. L'activation demande votre accord. |
| **F — Observatoire** | Diagnostic : 15 recommandations sur 15 à légitimité « données insuffisantes », pertinence saturée. 5 pistes avec protocoles et critères (`docs/V024-OBSERVATOIRE-PISTES.md`). | étude |
| **G — Sécurité** | Restauration réelle sur copie : 8 tables sur 8, recherche identique à la production. 0 secret dans 381 342 lignes. Ports en boucle locale. | validé (`docs/V024-SECURITE-RESILIENCE.md`) |
| **H — Convergence** | Matrice de maturité mise à jour (`docs/V023-MATURITE.md`), feuille de route V1.0 en 6 jalons (`docs/V1.0-FEUILLE-DE-ROUTE.md`), parcours et campagne de 14 jours. | — |

## Erreurs et incidents (signalés, non masqués)

1. **Le premier banc de modèles était invalide.** Le forçage du modèle n'agissait pas sur le parcours rc5 : les 240 réponses
   venaient du 20b. C'est détecté par le journal d'évènements et corrigé. Les 6 passages sont réutilisés comme passages du
   20b, et le second banc a vérifié le modèle servi.
2. **Erreur de calcul, puis correction.** Un premier calcul des scores, fait sans désigner la base d'évaluation, donnait des
   chiffres faux (30,5/40). Ils n'ont été ni retenus ni publiés.
3. **Deux tests du portail cassés par la navigation commune.** Le sous-agent avait annoncé la suite complète réussie. Les
   tests ont été alignés sur la nouvelle navigation, en vérifiant que les pages retirées de l'en-tête restent dans le registre.
4. **Erreur de mon étude des livrables.** J'y affirmais qu'aucune bibliothèque PDF n'était disponible. En réalité,
   `fygo/datalivrable.py` écrit déjà du PDF avec la bibliothèque standard depuis la V0.12. C'est corrigé dans le document.
5. **Mesure de mémoire de l'OCR fausse en V0.23.** Elle affichait 28 Mio, en ne mesurant que bwrap ; la valeur réelle est
   d'environ 1 Gio.
6. **Tests instables :** aucun observé. Sur les 6 exécutions de la suite complète, seuls les 2 tests du point 3
   ont échoué, de façon déterministe (deux fois de suite, à l'identique) ; les 4 exécutions suivantes ont donné 0 échec.

## Vérification Firefox de la candidate (27/11, vers 5 h 15)

Firefox sans tête (Selenium et geckodriver déjà installés), sur l'essai `v023rc1` (copie de base, port 8097, supprimé ensuite).
Largeurs : ordinateur 1366 px et mobile 390 px.

- **Pages :** les 9 pages s'affichent, avec 0 défilement horizontal aux deux largeurs. Pages vérifiées : portail,
  surveillance, tableau de bord, missions, import, observatoire, labo, À propos, supervision.
- **Navigation commune :** les 8 entrées affichent leur état. Le portail garde un lien vers le tableau de bord.
- **Surveillance de l'essai :** elle affiche « aucune mesure », ce qui est normal sur une copie sans collecte, et le dit.
- **Limite :** l'étiquette de version de l'essai indique « 0.23 en production (v023-rc1) ». Elle est déduite des étiquettes
  de l'extraction et n'a aucun effet sur la production. À revoir avant la fusion.
- **Fichiers :** captures et résultats bruts dans `docs/captures-v024/firefox-rc1/`.

## Parcours quotidiens sur la candidate (27/11, 4 h 34 → 4 h 38)

**Protocole :**
- 32 scénarios quotidiens (`evals/quotidien_v021.json`) : générale, Python et IA, documents, synthèse, informations récentes,
  données, missions déléguées, plusieurs sources, sans réponse possible ;
- adaptateur d'essai de `v023-rc1`, configuré comme la production (rc5, documents, web) ;
- copie de la base, plus la base `essai-j3` (5 documents fictifs, de TXT à DOCX).

La production n'est **pas** sollicitée : le trafic de test fausserait les compteurs de la campagne J6.

**Résultat brut :** 27/32 juste selon le contrôle automatique, médiane 5,3 s, maximum 49,6 s.

**Après relecture humaine : 31/32 juste**, identique à la V0.22 (31/32), donc **aucune régression**.
- 4 faux négatifs du contrôle automatique :
  - G2 : « lumineuse » et « CO₂ » en indice ;
  - D1 : trait d'union insécable dans « Orme‑Bleu » ;
  - N1 et N2 : abstentions justes, non reconnues par le motif.
- Seul échec réel : X3. Le module cité, `fygo/portal.py` au lieu de `http.server`, est un défaut connu, et le vérificateur de
  renvois l'a signalé dans la réponse.

**Limite :** les étapes 1, 2 et 12 du parcours (connexion, navigation, historique) ont été vérifiées par Firefox (§ précédent)
et par l'essai d'identité du chantier E, pas par ce harnais.

**Résultats bruts :** `evals/v024_quotidien/`.

## Ressources et thermique

| Mesure | Valeur |
|---|---|
| Pics de température | GPU 91 °C, CPU 94,4 °C ; aucun déclenchement de la garde (95 / 95 / 85 °C, inchangée) |
| Puissance maximale du GPU | 132 W |
| Temps GPU | bancs sérialisés sous verrou |
| Attente au verrou | en partie partagée avec les sous-agents, ce qui explique les trous du journal du banc |

## Décisions qui demandent votre accord

1. **Fusion de `v023-rc1` dans main.** Tout y est désactivé par défaut. Il faut d'abord vérifier la candidate dans Firefox, sur
   ordinateur et sur mobile, avec une instance d'essai.
2. **Activation de l'identité par compte**, seulement si un second compte est prévu. Procédure : `docs/V023-IDENTITE.md` § 6.
3. **Missions :** déclarer des dépôts dans `git_repos`, et lancer `fygo mission --recover` au démarrage de la machine.
4. **Livrables téléchargeables :** essai avec le vrai modèle et Open WebUI, puis activation (`[chat] livrables`).
5. **OCR :** activation (`[chat] documents_ocr`).
6. **Outils de données :** appliquer les correctifs proposés (couverture complète de la demande, pas de regroupement par une
   colonne d'identifiants), puis un 4e jeu neuf, **ou** abandonner le planificateur par règles.
7. **Assistant :** valider un mode « approfondi » choisi par l'utilisateur (qwen3.6) sur un jeu n° 14 neuf.
8. **Observatoire :**
   - essai du binaire llama.cpp b12430, déjà présent (piste 1) ;
   - installation d'onnxruntime (piste 3, environ 20 Mo) ;
   - refonte de l'Observatoire (piste 5).
9. **Droits de `var/` en 700**, en défense en profondeur. Le répertoire personnel est déjà en 700.
10. **Campagne J6 de 14 jours :** à démarrer quand vous le déciderez. Elle seule mesurera l'usage réel.

## Reprise

Commencer par `~/experiments/REGISTRE-CHANTIERS.md` (copie versionnée dans `docs/REGISTRE-CHANTIERS.md`), puis `HANDOVER.md`.
