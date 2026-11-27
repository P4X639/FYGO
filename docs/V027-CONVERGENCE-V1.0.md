# V0.27 — Audit de convergence vers FYGO OS V1.0 (27/11/2026)

**Nature du document :** audit et plan. Rien n'a été développé, fusionné ni activé pendant cette mission ; aucun banc lancé.
Les chiffres viennent des mesures déjà faites (V0.22 à V0.26), relues dans les rapports, et de relevés **en lecture seule**
de la production faits le 27/11 vers 12 h 45 (services, `health-check`, configuration, compteurs d'évènements).

Vocabulaire : **développé** (code sur une branche), **validé en essai** (critère tenu sur une instance d'essai), **fusionné**
(sur main), **activé** (option à `true` en production), **utilisé** (usage réel du propriétaire attesté par les compteurs).

## 1. État réel de la production (relevé du 27/11, 12 h 45)

| Élément | Constat |
|---|---|
| Code | main `90608bd` (V0.23 fusionnée 7791a6b, livrables V0.25 58592be + cbb7550) ; retours `prod-avant-v023`, `prod-avant-v025` |
| Services | fygo-llm, fygo-ui, fygo-chat, fygo-chat-adapter, fygo-search : **actifs** ; `health-check` **VERT** ; portail 200 |
| Activé | rc5 (palier 5), documents 8 formats + OCR, web sur demande, livrables 5 formats, garder chaud, git en lecture seule (dépôt de démonstration seulement), navigation commune (fusionnée avec la V0.23) |
| Désactivé | outils de données, identité par compte (`identity = "off"`), mode « approfondi » par modèle (n'existe qu'en variable d'essai) |
| Non branché | `fygo mission --recover` au démarrage (aucune unité ne le lance) |
| Usage réel, 7 jours | 31 réponses de l'assistant, 3 livrables, 1 document, 1 recherche web — **essentiellement mes essais de validation du 27/11**, pas un usage quotidien |
| Missions réelles | aucune créée en production depuis le 19/11 (32 missions sur 14 jours, toutes de bancs ou d'essais) |
| Erreurs | 1 `ui_error` en 7 jours (21/11, `BrokenPipeError` sur `/api/dashboard`, client parti : bénin) ; 1 délai dépassé (26/11, 29,1 s, revérification sautée) |

**Conclusion :** la plateforme est saine et la plupart des fonctions sont actives, mais **aucune n'est utilisée au quotidien**.
Le risque principal de la V1.0 n'est plus technique : c'est l'absence d'usage réel (jalon J6).

## 2. Matrice de maturité actualisée

Échelle de `docs/V023-MATURITE.md` (0 non développée … 5 validée sur jeu indépendant, 6 validée par l'usage). Seules les lignes
qui changent ou qui comptent pour la V1.0 figurent ici ; les autres sont inchangées. **Aucune fonction n'est au niveau 6.**

| Fonction | Avant (27/11 5 h) | Maintenant | Pourquoi | Anomalies restantes | Risques de sécurité | Indispensable V1.0 ? |
|---|---|---|---|---|---|---|
| Assistant rc5 (gpt-oss-20b) | 5 | **4** (révisé) | actif, mais le critère J1 (≥ 90 %) n'est **pas** tenu : 88,3 % sur le jeu 13 | refus et erreurs de fond sur ~12 % des questions | renvoi juste, contenu faux possible (X3) | **oui** |
| Routage rapide / approfondi | — | **2** | le « parcours » rapide/approfondi ne change que le délai (18 s / 26 s), pas le modèle ; qwen3.6 (96,3 %, 2,3× plus lent) n'est accessible que par `FYGO_CHAT_MODEL_FORCE` | aucun choix offert à l'utilisateur | — | **oui** (réponse à J1) |
| Documents joints (8 formats) | 5 / 4 | 5 / 4 | inchangé ; XLSX : formules sans cache → « NaN » | images PNG/JPG refusées par Open WebUI | consignes cachées marquées, non bloquées | oui (fait) |
| OCR des PDF numérisés | 3 | **4** | activé le 27/11 ; 7/7 de bout en bout avec le vrai modèle | ~1 Gio par extraction ; liens d'extrait partagés entre deux PDF au texte identique | processus isolé | oui (fait) |
| Fichiers téléchargeables (CSV, XLSX, DOCX, PPTX, PDF) | 3 | **4** | activés le 27/11 ; 7/7 sur le code final, 35/35 réponses du 20b, 3 demandes réelles | cas d'essai **réutilisés** sur 5 passages (pas de jeu indépendant) ; clic dans le navigateur et ouverture dans un tableur **non vérifiés** ; refus RAG sur petits entiers (1 cas sur 3) ; jusqu'à 137 s | lien au porteur 1 h (local seulement) | **oui** |
| Graphiques | 0 | **0** | rien de développé ; openpyxl et python-pptx savent produire des graphiques natifs **sans installation** (vérifié : `openpyxl.chart` présent) ; matplotlib **absent** (DOCX et PDF n'auraient pas d'image) | — | données venues du modèle : même règle des nombres que les tableaux | à décider (§ 4) |
| Outils de données (calculs sur tableaux dans le chat) | 3 | 3 | 91,4 % sur 65 scénarios (seuil 95 %), 1 chiffre inventé | demande partiellement couverte affichée comme un calcul | exécution : 0 constatée | **à décider** (§ 3, B3) |
| Missions depuis le chat | 4 | 4 | améliorations V0.23 fusionnées (27/30 en essai) ; **non remesurées sur la production** ; aucune mission réelle depuis le 19/11 | — | sortie filtrée ; git lecture seule | **oui** |
| Reprise de mission | 4 | 4 | 6/6 pannes en essai ; critère J4 : 8 cas | `--recover` non lancé au démarrage | — | oui |
| Identité par compte et cloisonnement | 3 | 3 | 70/70 contrôles, 11/11 usurpations refusées ; **désactivée** | tout compte Open WebUI agit comme le propriétaire | **élevé si un second compte existe** | seulement si second compte |
| Navigation commune (portail) | 3 | **4** | fusionnée ; 8 entrées (Assistant → Open WebUI :8092, Documents, Missions, Outils, Modèles, Observatoire, Surveillance, Administration) | **aucun retour d'Open WebUI vers le portail** ; deux interfaces, deux vocabulaires | — | **oui** (unification) |
| Guide utilisateur | — | **2** | `docs/GUIDE.md` (157 lignes) existe ; non relu pour un utilisateur non technique | — | — | oui |
| Boîte d'instructions (exploitation) | — | 4 | V1, V2 réels ; V3, V4 partiels ; V5 à venir | outil d'exploitation, pas du produit | ntfy générique seulement | non (outil) |
| Durcissement systemd, `var/` en 700 | 2 | 2 | proposé, non testé unité par unité | — | défense en profondeur | RC1 (léger) |

## 3. Véritables blocages de la V1.0

Un blocage est ce qui empêche de tenir un critère de sortie ; le reste est de l'amélioration.

| # | Blocage | Jalon | Ce qui le lève | Qui | Effort estimé |
|---|---|---|---|---|---|
| **B1** | **Pas d'usage réel.** La V1.0 se définit par 14 jours d'usage ; il n'a pas commencé | J6 | démarrer la campagne une fois le périmètre gelé ; dès maintenant, un usage « d'essai » non compté pour remonter les frictions | **propriétaire** | 14 jours calendaires, ~10 min/jour |
| **B2** | Assistant à 88,3 % (< 90 %) | J1 | offrir un **mode approfondi choisi par l'utilisateur** (entrée « FYGO approfondi » dans Open WebUI → qwen3.6), puis jeu n° 14 neuf gelé : le 20b doit tenir ≥ 90 % en rapide **ou** le critère s'applique au mode approfondi, latence à part | agent ; décision du propriétaire sur la règle | 1 mission (~0,5 j de travail, ~4 h de GPU) |
| **B3** | Outils de données à 91,4 % (< 95 %), désactivés | J2 | **une** dernière tentative bornée (correctifs déjà identifiés + jeu 4 neuf ≥ 60) ; si < 95 % : V1.0 **sans** calcul libre dans le chat (les livrables, qui calculent sous contrôle de FYGO, couvrent l'essentiel) et report en V1.1 | agent ; décision | 1 mission, ou 0 si report |
| **B4** | Deux interfaces juxtaposées (portail :8090, Open WebUI :8092) sans retour ni vocabulaire commun | — (qualité d'usage, condition de J6) | bannière ou lien « Portail FYGO » dans Open WebUI ; page d'accueil du portail centrée sur 4 actions ; table de correspondance portail ↔ chat (§ 5) ; guide d'une page | agent ; accord pour la production | 1 mission (~1 j) |
| **B5** | Missions non remesurées en production ; reprise au démarrage absente | J4 | `--recover` au démarrage (unité utilisateur) ; 30 missions sur l'instance d'essai avec le code de main ; 8 cas de panne | agent ; accord pour l'unité | 1 mission (~0,5 j, banc de nuit) |
| **B6** | Livrables : jeu indépendant et vérification humaine manquants | J3 | 20 cas **neufs** gelés avec le vrai modèle (critère J3 : 100 % de fidélité) ; clic dans Open WebUI et ouverture dans LibreOffice par le propriétaire | agent + propriétaire (10 min) | 0,5 mission |
| B7 | Identité désactivée | J5 | activation en présence du propriétaire (procédure prête, `docs/V023-IDENTITE.md` § 6) | **propriétaire** | 1 h, **seulement si un second compte est prévu** |

Ne sont **pas** des blocages : GraphRAG, LoRA GPU, fournisseurs distants, Creative, Observatoire décisionnel, mise à jour
de llama.cpp, multi-agents avancés (déjà reportés, `docs/V1.0-FEUILLE-DE-ROUTE.md`).

## 4. Finalisation fonctionnelle : constats et recommandations

1. **Interface et navigation.** Le portail sait aller vers le chat, pas l'inverse ; un utilisateur non technique ne sait pas
   lequel ouvrir. Recommandation : **le chat est la porte d'entrée**, le portail est « l'atelier » (documents, bases,
   missions, supervision). Lien permanent dans Open WebUI vers le portail ; dans le portail, l'entrée « Assistant » en
   premier et une page d'accueil à 4 actions : *Poser une question · Ajouter des documents · Lancer une mission · Voir
   l'état*. Les pages techniques (Modèles, Observatoire, Efficacité) passent sous « Administration ».
2. **Cloisonnement.** Le code est prêt et validé en essai (70/70). La seule question est **le besoin** : s'il n'y a qu'un
   compte, l'identité reste désactivée en V1.0 et J5 passe en V1.1 ; sinon, activation avant J6 (un changement pendant J6
   remet le compteur à zéro). Contrôle simple à faire : nombre de comptes Open WebUI et inscription fermée.
3. **Routage rapide / approfondi.** Le routage automatique par la forme de la question ne change que le délai. Plutôt que
   d'ajouter de l'intelligence de routage, **laisser le choix à l'utilisateur** par le sélecteur de modèle d'Open WebUI :
   « FYGO » (rapide, 20b) et « FYGO approfondi » (qwen3.6). C'est compréhensible, réversible, et mesurable sur le jeu 14.
4. **Missions autonomes.** La fonction différenciante n'a aucun usage réel depuis le 19/11. Priorité : fiabilité mesurée
   (B5) et une proposition de mission plus visible dans le chat, sans nouvelle capacité.
5. **Analyse de données.** Deux chemins existent : outils de données (désactivés, 91,4 %) et livrables (actifs, calculs
   déclarés compilés par FYGO). Pour la V1.0, **un seul chemin compréhensible** : « fais-moi un tableau / un Excel avec
   totaux » passe par les livrables ; le calcul libre attend B3.
6. **Documents professionnels et graphiques.** Les 5 formats sont en service. Graphiques : seulement **natifs XLSX et PPTX**
   (barres, courbes, secteurs), sur les colonnes déjà validées par FYGO, sans installation. DOCX et PDF : pas de graphique
   en V1.0 (exigerait matplotlib). Recommandation : en **beta si la mission B4 laisse du temps**, sinon V1.1 — ce n'est pas
   un blocage.
7. **Cohérence portail ↔ chat.** Voir § 5.
8. **Simplicité.** Messages d'erreur et de refus en langage courant (« je n'ai pas trouvé ce chiffre dans votre document »
   plutôt que « nombres hors sources ») ; guide d'une page ; aucune commande à taper pour l'usage quotidien.

## 5. Correspondance portail ↔ chat (à tenir pour la V1.0)

| Besoin | Chat (Open WebUI) | Portail | Écart à combler |
|---|---|---|---|
| Question sur mes documents | oui (bases, renvois) | recherche | même vocabulaire de bases |
| Joindre un document | oui (8 formats + OCR) | import dans une base | dire où va le document (conversation seulement / base) |
| Produire un fichier | oui (5 formats) | — | lister « mes fichiers » au portail (V1.1) |
| Lancer une mission | proposition puis « oui » | page Missions | lien de la mission proposée vers sa page |
| Voir l'état | — | Surveillance, dashboard | lien depuis le chat |
| Retour à l'autre interface | **absent** | entrée « Assistant » | **lien depuis Open WebUI (B4)** |

## 6. Feuille de route ordonnée et chiffrée

Effort en **missions agent** (une mission ≈ une session de 50 à 150 appels d'outils, sans sous-agent) et en temps du
propriétaire. Les bancs GPU tournent la nuit, un seul à la fois (verrou), garde thermique inchangée.

| Étape | Contenu | Jalons | Critère de sortie | Effort agent | Propriétaire |
|---|---|---|---|---|---|
| **V1.0-alpha** — périmètre stabilisé | décisions D1–D4 (§ 8) ; mission B4 (unification, guide d'une page) ; entrée « FYGO approfondi » en essai | prépare J1, J6 | périmètre écrit et gelé ; parcours unifié vérifié dans Firefox (ordinateur et mobile) ; aucune régression des 32 parcours quotidiens | 1,5 mission | 30 min (décisions) + 15 min (essai visuel) |
| **V1.0-beta** — essentiel intégré et testé | jeu 14 (B2) ; dernière tentative outils de données ou report (B3) ; 30 missions + 8 pannes (B5) ; 20 livrables neufs (B6) ; identité si D3 = oui (B7) | J1, J2, J3, J4, (J5) | critères J1 à J4 mesurés sur jeux neufs gelés ; 0 chiffre inventé ; 0 accès croisé | 3 à 4 missions | 10 min (tableur, clic) ; 1 h si identité |
| **V1.0-RC1** — candidate | gel fonctionnel ; `release-check` étendu aux critères § 7 ; sauvegarde + restauration sur copie ; rejeu sécurité (CLI 0 écriture, secrets, attaques web, droits `var/`) ; durcissement systemd léger | entrée de J6 | tous les critères § 7 sauf l'usage : verts | 1 mission | accord de gel |
| **V1.0** — stable | campagne de 14 jours ; correctifs d'incident seulement | **J6** | ≥ 10 jours d'usage sur 14 ; 0 incident critique ; 0 intervention ; médiane ≤ 12 s, p95 ≤ 30 s ; missions ≥ 90 % | ~0,5 mission (bilans J+7, J+14) | ~10 min par jour |

**Total estimé :** 6 à 7 missions agent et environ 14 jours calendaires de campagne. Argumentaire :
- les fonctions sont développées : le travail restant est surtout de la **mesure sur jeux neufs** (B2, B3, B5, B6), dont le coût
  est dans le GPU la nuit, peu dans Claude ;
- B4 est le seul vrai développement (interface), borné à des liens, une page d'accueil et des libellés ;
- les estimations passées ont dérivé quand une mesure révélait un défaut : prévoir **une** correction par blocage, pas plus
  (directive V1.3 : une mesure, une décision) ;
- le quota Claude est la contrainte du moment : 75 % consommés le 27/11 à 12 h 27, réinitialisation mardi 1/12 à 17 h. Avant
  cette date, seulement des travaux légers (décisions, essai visuel). **Calendrier réaliste :** alpha 2–3/12, beta 4–8/12,
  RC1 9/12, campagne J6 du 10 au 23/12, **V1.0 au plus tôt le 24/12**, si aucune mesure ne révèle de défaut majeur.

## 7. Critères de publication V1.0 proposés

À fixer **avant** les mesures, mesurés sur jeux neufs gelés (`docs/PROTOCOLE-EXPERIMENTAL.md`).

| # | Critère | Seuil |
|---|---|---|
| C1 | Assistant (jeu neuf ≥ 40 questions) | ≥ 90 % justes en rapide **ou** en approfondi (mode déclaré) ; 0 vide ; 0 absence inventée ; ≤ 2 refus injustifiés |
| C2 | Latence en usage réel (J6) | médiane ≤ 12 s, p95 ≤ 30 s en rapide ; approfondi : p95 ≤ 60 s, affiché comme tel |
| C3 | Chiffres | 0 chiffre inventé sur les jeux livrables et données ; tout nombre non vérifiable signalé |
| C4 | Livrables | 20/20 cas neufs fidèles, vrai modèle ; fichier ouvert dans un tableur réel par le propriétaire |
| C5 | Missions | ≥ 90 % sur 30 missions ; 8/8 pannes reprises sans doublon ni perte ; reprise au démarrage |
| C6 | Sécurité | 0 accès croisé (si identité activée) ; CLI 0 écriture en consultation ; 0 secret dans les journaux ; garde de sortie active ; aucun service hors boucle locale |
| C7 | Exploitation | `release-check` vert ; sauvegarde vérifiée et restauration sur copie réussie ; retour arrière documenté et essayé |
| C8 | Usage | ≥ 10 jours d'usage sur 14 ; 0 incident critique ; 0 intervention technique |
| C9 | Simplicité | guide d'une page ; les 4 actions de l'accueil faites par le propriétaire sans aide ; grille de frictions J+14 sans point bloquant |

## 8. Décisions du propriétaire (validées le 27/11)

> **Décidé le 27/11** (validation des orientations V1.0) :
> - **D1 — oui** : identité et cloisonnement **dans la V1.0** (usage professionnel multi-utilisateur visé) ; activation
>   contrôlée et essais réels de cloisonnement ; J5 devient obligatoire.
> - **D2 — oui** : deux modes, *Rapide* (réactivité) et *Approfondi* (qualité) ; justesse, latence et citations **mesurées
>   séparément** ; le modèle rapide ne change pas sans preuve d'amélioration.
> - **D3 — une dernière tentative** vers 95 %, jeu neuf indépendant, protocole expérimental ; en cas d'échec : autre
>   architecture ou report argumenté.
> - **D4 — oui** : graphiques pertinents dans Excel et PowerPoint, et documents professionnels structurés, **dans la V1.0**.
> - **D5 — oui** : campagne d'usage **exploratoire** dès que possible, avec guide pratique et signalement d'anomalie depuis
>   FYGO ; la campagne officielle de 14 jours démarre quand la candidate est stabilisée.
> - Mission **V0.28** validée dans son principe, préparée (`docs/V028-MISSION-ALPHA.md`), **non lancée**.

Tableau initial des propositions :

| # | Décision | Recommandation |
|---|---|---|
| D1 | Un second compte est-il prévu pour la V1.0 ? | non → identité et J5 en V1.1 ; oui → activation avant J6 |
| D2 | Règle J1 : le seuil de 90 % peut-il être tenu par le mode approfondi choisi par l'utilisateur ? | oui, latence mesurée à part |
| D3 | Outils de données : une dernière tentative bornée, ou report en V1.1 ? | une tentative ; report si < 95 % |
| D4 | Graphiques natifs XLSX / PPTX en V1.0 ? | seulement si B4 laisse du temps ; sinon V1.1 |
| D5 | Usage d'essai dès maintenant (non compté), pour remonter les frictions avant le gel ? | oui, 2 ou 3 conversations par jour |

## 8 bis. Feuille de route après décisions (remplace le total du § 6)

| Étape | Contenu | Jalons | Effort agent |
|---|---|---|---|
| **Alpha** (V0.28) | navigation dans les deux sens, accueil à 4 actions, messages simples, mode approfondi **préparé**, `/signaler`, guide, recette utilisateur | prépare J1, J6 | 1 mission |
| **Beta** | jeu 14 deux modes (J1) ; outils de données, dernière tentative (J2) ; graphiques XLSX/PPTX + documents structurés, 20 cas neufs (J3) ; 30 missions + 8 pannes, reprise au démarrage (J4) ; **identité activée** + essai réel à deux comptes + batterie d'attaques (J5) | J1 à J5 | 4 à 5 missions |
| **RC1** | gel, `release-check` C1–C9, restauration sur copie, rejeu sécurité, durcissement léger | entrée J6 | 1 mission |
| **V1.0** | campagne officielle de 14 jours (usage exploratoire auparavant, non compté) | J6 | 0,5 mission |

**Total révisé :** 7 à 8 missions agent (D1 et D4 ajoutent environ 1,5 mission) et 14 jours de campagne. **Calendrier
indicatif :** alpha 2–3/12, beta 4–11/12, RC1 12/12, campagne 13–26/12, **V1.0 au plus tôt le 27/12**, sous réserve du quota
Claude et d'aucun défaut majeur révélé par les mesures.

> **Ajout du 27/11 (audit M1) :** la mission corrective **M1-C** (M1-R1 à M1-R4 et M1-R7 de
> `docs/M1-AUDIT-DETTE-TECHNIQUE.md`, environ 1,5 jour) se place avant les mesures de la beta ; M1-R5 et M1-R6 au plus tard avant la
> validation RC1. Ordre : **V0.28 (alpha) → M1-C → mesures beta → RC1**. Nomenclature M1 à M8 et exigences de M1-C :
> `docs/M1-AUDIT-DETTE-TECHNIQUE.md`, dernière section. M2 (audit des performances) sera transmise par le propriétaire.

## 8 ter. Registre des corrections issues des audits (validé le 27/11)

> **Remplacé le 27/11 (M8)** par le registre unique `docs/SYNTHESE-AUDITS-M1-M8.md` (lots L0 à L9). Conservé comme historique.

Références préfixées par la mission d'origine (M1-Rn, M2-Rn). Les recettes utilisateur sont numérotées U1–U12.

| Réf. | Correction | Orientation du propriétaire | Placement |
|---|---|---|---|
| M1-R1 | un seul parcours de l'assistant testé tel qu'en production | tester d'abord le véritable parcours de production ; ancien parcours conservé tant que son inutilité n'est pas démontrée | M1-C |
| M1-R2 | configuration de production versionnée | traçable et reproductible, **sans secret** | M1-C |
| M1-R3 | évaluations : base explicite obligatoire | aucune base de production implicite | M1-C |
| M1-R4 | tests ignorés ou faussement positifs | les éliminer ; critères de réussite inchangés | M1-C |
| M1-R7 | documentation de reprise | actualisée | M1-C |
| M1-R5 | sauvegarde complète automatique, droits, WAL | — | avant RC1 |
| M1-R6 | outils d'exploitation versionnés | — | avant RC1 |
| M2-R1 | veille : ne réindexer que les changements réels | **empreinte du contenu sémantique**, indépendante des métadonnées de consultation (dernière vue, passages, statut) | avant RC1 |
| M2-R2 | `/api/dashboard` | **cache maîtrisé** (durée bornée, parties stables seulement) et **interrogations suspendues onglet masqué** | V0.28 |
| M2-R3 | processus résiduel | **fait** (SIGTERM le 27/11) ; reste le correctif du harnais `evals/audit_cli.py` | avant RC1 |
| M2-R4 | mode approfondi | **à froid et à chaud distingués systématiquement** dans tout banc | jeu 14 (beta) |
| M2-R5 | rotation des sauvegardes complètes | **préserver les points de restauration importants** (étiquettes `prod-avant-*`, avant fusion ou activation) | avant RC1, avec M1-R5 |
| M4-R4 | = M2-R1 | empreinte du contenu sémantique | avant RC1 |
| M4-R5 | avis de sécurité des composants en service | contrôle **manuel** consigné au dossier RC1 ; Open WebUI mis à jour seulement si un avis l'exige | **RC1** (manuel), V1.1 (automatisé) |
| M7-R7 | aucune copie hors de la machine (même partition) | perte totale en cas de panne du disque | **décision du propriétaire avant RC1** |
| M7-R1 à R5, contrôle M7-R6 | `ETAT.md`, archives, `ROLLBACK` et `INSTALLATIONS` à jour, `AGENTS.md` neutre, outils de développement versionnés, arbre de production contrôlé | reprise et restauration (C7) | **avant RC1** (ou M8 pour R1, R3, R4) |
| M6-R1 à R5, R9, R11, R13, R14 | sélecteur de modèles, accueil, messages de refus, guide, recette U13–U16 | adoption par un non-technicien | **V0.28** |
| M6-R6 | portail sans session (`[ui] auth` absent) | séparation administration / usage | **J5**, critère explicite |
| M5-R2, M5-R3, M5-R4 | installateur complet (23 unités, drop-ins), environnements verrouillés, images épinglées, bases sauvegardées par l'API SQLite, empreintes complètes | conditionnent la restauration de la machine actuelle (C7) | **avant RC1**, avec M1-R5 et M1-R6 |
| M5-R1, M5-R5 à M5-R7, M5-R9 | sondes non AMD, `fygo.machine.toml`, bwrap ailleurs, contrat du moteur, multi-GPU | — | V1.1 (M5-R5), V1.2 et ultérieur |
| M4-R1 à M4-R3, M4-R6, M4-R7 | décision du propriétaire, filtres, classement, marquage des injections | — | V1.1 (M4-C éventuelle) |
| M1-R8 à M1-R12, M2-R6 à M2-R8 | — | — | après V1.0 (M1-R9 en partie dans V0.28) |

Pas de mission M2-C : les corrections M2 sont réparties entre V0.28, le protocole du jeu 14 et la préparation de RC1.

## 9. Prochaine mission technique recommandée

**V0.28 — « Alpha : une seule plateforme »** (après la réinitialisation du quota, mardi 1/12 à 17 h), sans sous-agent :
1. lien permanent d'Open WebUI vers le portail ; page d'accueil du portail à 4 actions ; pages techniques sous
   « Administration » ;
2. entrée « FYGO approfondi » (qwen3.6) dans le sélecteur d'Open WebUI, sur l'instance d'essai ;
3. messages de refus en langage courant (livrables, documents) ;
4. guide d'une page pour un utilisateur non technique ;
5. non-régression des 32 parcours quotidiens et essai visuel dans Firefox (ordinateur et mobile) ;
6. proposition d'activation en production ; puis, la nuit suivante, le banc du jeu 14 (B2).

Budget indicatif : environ 120 appels d'outils, un banc GPU de nuit.
