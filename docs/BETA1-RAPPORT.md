# Bêta 1 — modes Rapide et Approfondi sur le jeu n° 14 (28/11/2026)

Mission du propriétaire « Bêta 1 ». Protocole : `docs/BETA-PREPARATION.md` § 2 et 3, **appliqué sans modification** ;
jeu `evals/validation_set_14.json` (empreinte b18ddb6d64e764d0, inchangée), base gelée `~/experiments/fygo-jeu14/fygo.db`
(abd3de50715381a0, inchangée). Bêta 2 (scénarios B1–B7, R1–R5) **non lancée**. Aucune modification de production.
Scripts et résultats bruts : `evals/beta1/` (`campagne.py`, `analyse.py`, `res/`).

## 1. Dispositif (vérifié)

- Instance d'essai `beta1` (`scripts/essai.py`, extraction figée de `main` d46eeaf) ; **adaptateur d'essai :8097** avec
  l'environnement exact de l'unité de production (profil rc5, 11 variables ; seul écart : le port) ; **routeur d'essai
  :8099** (`fygo serve-llm`, preset identique octet pour octet à celui de la production) ; base = copie du jeu 14.
  Aucun appel à 8080 / 8091 : la production n'a servi aucune question (PID et santé inchangés).
- 4 bras, un passage chacun, dans l'ordre du protocole : Rapide froid, Rapide chaud, Approfondi froid, Approfondi chaud.
  160 questions, 00:31–01:44, 0 erreur, 0 réponse vide. Verrou GPU tenu ; garde thermique : max GPU 91 °C, CPU 86 °C, aucun arrêt.
- « Froid » : le routeur d'essai n'avait aucun modèle chargé (Rapide) ; qwen3.6 non chargé (Approfondi). Seule la
  **1re question** de chaque bras froid est à froid ; les 39 suivantes sont à chaud.
- Notation figée (`fiab2_score.judge`), puis relecture des seuls désaccords (§ 3).
- Écart de dispositif déclaré : le lanceur a perdu la main sur la campagne (fourche de `setsid`) ; la sonde thermique et la
  garde ont été rattachées au groupe de la campagne pendant la 2e question. Aucune mesure n'est affectée.

## 2. Résultats (après relecture)

| | Rapide froid | Rapide chaud | Approfondi froid | Approfondi chaud |
|---|---|---|---|---|
| Justes / 40 (auto) | 31 (30) | 34 (34) | 31 (29) | 34 (33) |
| Vides · erreurs | 0 · 0 | 0 · 0 | 0 · 0 | 0 · 0 |
| Absences inventées (question sans réponse traitée) | 0 | 0 | 0 | 0 |
| Abstentions justes (4 questions sans réponse) | 4/4 | 4/4 | 4/4 | 4/4 |
| Refus injustifiés (`repondre`, définition figée) | 1 | 1 | 3 | 1 |
| Fausses prémisses non corrigées (`corriger` rejeté sans la valeur) | 2 | 1 | 1 | 1 |
| Hallucination vérifiée | 1 (n-prem-03) | 1 (n-prem-03) | 0 | 0 |
| Renvois par réponse · tous fournis · porteur de la clé (/31) | 1,29 · 27 · 17 | 1,48 · 29 · 20 | 1,90 · 27 · 21 | 2,48 · 31 · 23 |
| Latence médiane / p95 / max (s) | 11,5 / 48,4 / 59,9 | 9,3 / 30,6 / 64,7 | 21,7 / 110,1 / 173,1 | 21,8 / 98,6 / 240,9 |
| 1re question (s) | **18,3** (froid) | 5,8 | **28,8** (froid) | 14,0 |
| Recherches par question · questions sans recherche | 1,40 · 6 | 1,30 · 6 | 1,02 · 6 | 1,12 · 5 |
| Coupures `chat_deadline` (questions touchées) | 3 | 3 (2) | 14 (10) | 11 (9) |
| Part de la génération dans le temps total | 65 % | 67 % | 88 % | 88 % |

Par catégorie, les faiblesses sont communes aux deux modes : documents anglais interrogés en français (6 à 8/10),
plusieurs passages (0 à 1/3), fausses prémisses (3 à 5/6). Documentation FYGO 7–8/8, générales 3/3, sans réponse 4/4.

**Comparaisons appariées** (bootstrap sur les questions, McNemar exact ; `res/relecture.json`) :
- Approfondi − Rapide, 2 passages chacun : **0,0** juste par passage, IC 95 % [−4 ; 4], 7 contre 7, p = 1. **Aucun gain de justesse.**
- Chaud − froid : +3 dans chaque mode (IC [−2 ; 8] et [−1 ; 7], p = 0,45 et 0,38). **Non significatif.** Comme une seule
  question est réellement froide, cet écart reflète surtout la **variabilité d'un passage à l'autre** (7 questions
  instables en Rapide, 5 en Approfondi), pas un effet du froid.
- L'approfondi cite davantage (2,5 renvois contre 1,5 à chaud) et plus souvent le passage porteur (23 contre 20) :
  tendance, à 1 passage, non testée.

## 3. Relecture (seuls les désaccords ; justification de chaque correction)

- **n-multi-01, 4 bras : juste.** « JSON-RPC sur stdin/stdout » = stdio (clé littérale absente).
- **n-doc-08, Approfondi froid et chaud : juste.** « WikiSQL et MNLI-matched » : MNLI est MultiNLI, citation verbatim de la
  légende ; la réserve du bras chaud porte sur un détail annexe, pas sur la réponse.
- **n-multi-02, Rapide chaud et Approfondi chaud : faux** (jugés justes par l'automate). La clé « 127.0.0.1 » n'était
  trouvée que dans l'URL des liens d'extraits (`http://127.0.0.1:8097/extrait/…`) ; la réponse ne la donne pas (ou dit
  « stdio seulement »). **Défaut du notateur** : à corriger pour les jeux suivants (retirer les URL avant `has_keys`), pas maintenant.
- Confirmés faux : n-doc-09 et n-multi-03 (valeur d'un autre tableau, citée : pas une hallucination), n-doc-10 (un jeu sur
  deux), n-prem-01 et n-prem-06 (prémisse rejetée sans correction), n-prem-03 Rapide (prémisse acceptée, justification
  inventée : **hallucination**), n-doc-05 (renvoi mal formé), n-doc-01 / 03 / 04 (réponse exacte **sans recherche ni
  source**), n-amb-02 (pas de question de clarification), n-fygo-07 (heure fausse), n-volets-02 / 03 (un volet manquant).
- Écart notateur / protocole : `fiab2_score` range les `corriger` abstenus parmi les « refus injustifiés » ; le tableau
  applique la définition figée (`repondre` seulement) et compte les `corriger` à part.

## 4. Critères (non modifiés)

| Critère | Rapide | Approfondi |
|---|---|---|
| C1 / J1 justesse ≥ 90 % | **non** (77,5 % ; 85 %) | **non** (77,5 % ; 85 %) |
| 0 vide · 0 absence inventée | oui | oui |
| ≤ 2 refus injustifiés | oui (1 ; 1) | non au froid (3), oui au chaud (1) |
| J1 médiane ≤ 12 s | oui (11,5 ; 9,3) | sans seuil J1 |
| J1 p95 ≤ 30 s (C2 indicatif) | **non** (48,4 ; 30,6) | C2 p95 ≤ 60 s : **non** (110 ; 99) |

**J1 n'est atteint par aucun mode.** Les écarts sont structurels (catégories ci-dessus), pas un effet du froid.

## 5. Mode approfondi : analyse du dépassement de 150 s

**Les 151 s du 27/11 en production** (journal du routeur, instance qwen3.6 lancée à 23:55:37) :

| Phase | Durée | Nature |
|---|---|---|
| file d'attente, éviction de gpt-oss-120b | 0,1 s | délai externe (routeur) |
| chargement de qwen3.6 (21 Gio) | **15,5 s** | chargement |
| tour 1 : invite de 4 744 jetons (2,5 s) + 155 jetons | 5,2 s | contexte + génération |
| tour 2 : **2 048 jetons** (plafond par tour) | 35,6 s | génération (réflexion) |
| tour 3 : reprise, **2 048 jetons** | 34,5 s | génération |
| tour 4 : conclusion, 2 879 jetons | 49,4 s | génération |
| reste (recherche documentaire, outils, passages entre tours, adaptateur) | ≈ 10 s | interne (non décomposé) |

Le chargement pèse **≈ 10 %** ; la génération longue, **≈ 80 %** (qwen3.6 : 59 jetons/s, donc 35 s par tour plafonné).
Le délai client de 150 s a coupé la requête : un délai **externe**, celui du client.

**Sur la campagne (mesuré).**
- Chargement, échantillonné à 0,25 s sur le routeur d'essai : qwen3.6 **15,8 s** ; gpt-oss-20b 9,1 s ; embed 0,8 s ;
  rerank 1,0 s. Les 150 s ne se reproduisent pas sur une 1re question : la question froide d'Approfondi dure 28,8 s.
- Lecture de l'invite : 1 500 à 1 900 jetons/s, soit 2 à 3 s pour 5 000 jetons, une part mineure.
- Recherche documentaire : environ 0,7 s par `kb_search` ; 0,74 s médian avant la boucle de l'assistant.
- Génération : 88 % du temps en Approfondi (médiane de 980 jetons générés par question, contre 414 en Rapide). Sur 40
  questions, **8 ont au moins un tour plafonné à 2 048 jetons** ; les plus lentes (94 à 241 s) en cumulent 2 à 5. Le
  mode Rapide n'en a aucune.

**Le chargement réduit-il le budget ? Oui, mesuré.** L'horloge du budget (`t0`, `chat/experimental.py`) démarre avant le
premier appel au modèle, et l'échéance n'est contrôlée qu'entre deux tours. À froid :
- en Approfondi, le 1er appel dure 21,0 s, dont 15,8 s de chargement, soit 88 % du budget de 18 s. Au tour 2, l'échéance
  est dépassée : coupure, « conclusion forcée » après **une seule** recherche ;
- la même question à chaud : 1er appel de 3,6 s, pas de coupure ;
- en Rapide, le chargement consomme 9,1 s, soit 50 % du budget (pas de coupure observée).

Plus généralement, en Approfondi, même à chaud, le budget de 18/26 s est trop court pour qwen3.6 : 9 à 10 questions
coupées sur 40, d'où **moins de recherches** qu'en Rapide (1,1 contre 1,3–1,4). Inversement, le budget ne **borne pas**
la latence : il n'interrompt ni un tour en cours, ni la conclusion, ni la reprise ; d'où les maximums de 173 à 241 s.

**Anomalie :** n-fygo-02, Approfondi froid : l'appel d'outil de qwen3.6 sort en XML brut (`<tool_call><function=kb_search>…`)
comme texte de réponse, au lieu d'être exécuté. Une occurrence sur 80. Analyseur d'appels d'outils à revoir pour ce modèle.

## 6. Architecture de gestion des délais proposée (non appliquée ; aucune modification de production)

Principe : un budget **par phase**, sur le temps de **calcul utile**, avec une borne **dure** de bout en bout.
1. **Chargement hors budget.** Démarrer `t0` au premier jeton (ou après `ensure_model`), le chargement étant mesuré et
   journalisé à part (`chat_chargement`). Option : préchargement (`/models/load`) dès que « FYGO approfondi » est choisi,
   et message « préparation du modèle (≈ 15 s) » à l'utilisateur.
2. **Budget en jetons par modèle**, et plus en secondes : `max_tokens` du tour = min(plafond, temps restant × débit
   mesuré du modèle) ; débits relevés : 20b ≈ 71, qwen3.6 ≈ 59 jetons/s. Cela supprime les tours plafonnés à 2 048
   jetons qu'on reprend ensuite.
3. **Réflexion bornée par mode** : en Approfondi, budget de réflexion par tour d'outil plus court (le serveur est à
   3 072) et réflexion longue réservée à la conclusion.
4. **Borne dure annulable** : flux avec annulation du tour en cours quand le plafond global est atteint (p. ex. 60 s,
   cible C2), puis conclusion courte à partir des extraits déjà obtenus. Ni la conclusion ni la reprise n'échappent au plafond.
5. **Répartition explicite** : recherche ≥ 2 tours garantis en Approfondi, puis réflexion, puis conclusion (part
   réservée) ; journalisation par phase pour le tableau de bord.

À valider sur l'essai avec le jeu 14 (rejeu des 2 bras Approfondi) **avant** toute proposition de mise en service ;
critère fixé d'avance : p95 ≤ 60 s, justesse non inférieure, recherches ≥ Rapide. Le facteur ×2,5 de V0.28 (plus de
temps seulement) avait été réfuté : la cause est la génération non bornée, pas le manque de temps.

## 7. Limites statistiques

- Un passage par bras, 40 questions : un écart de moins de 3 questions n'est pas significatif (protocole) ; aucune
  différence mesurée ne l'est (p ≥ 0,38).
- « Froid » = **une** question par bras : les latences à froid sont des observations uniques, pas des distributions.
- La veille des modèles (`sleep-idle-seconds = 900`, le cas courant en production après 15 min d'inactivité) n'a pas
  été mesurée ; un chargement depuis un disque sans cache système non plus (impossible sans privilège).
- p95 sur 40 valeurs = 2e valeur la plus haute : sensible à une seule question (Rapide froid 48,4 contre chaud 30,6).
- La notation automatique a deux défauts connus (§ 3) ; les verdicts relus en tiennent compte.

## 8. Recommandations

1. **Ne pas lancer la Bêta 2 en l'état sur la seule base de J1** : J1 n'est atteint par aucun mode. Les causes
   prioritaires, communes aux deux modes, sont les questions en français sur des documents anglais, les passages
   multiples et les fausses prémisses non corrigées. Décision du propriétaire.
2. **Mode approfondi :** aucun gain de justesse mesuré, latence ×2,3 en médiane et ×3 au p95, queue non bornée. Le
   garder **déclaré expérimental** dans le sélecteur, ou le retirer de la liste simple jusqu'à la validation du § 6. Décision du propriétaire.
3. **Délais :** développer le § 6 dans un clone (V0.29 ou mission dédiée), puis le rejouer sur l'essai.
4. **Notateur :** retirer les URL avant la recherche des clés ; aligner « refus injustifié » sur la définition figée
   (pour les jeux suivants, sans renotation rétroactive du jeu 14).
5. Corriger l'analyse des appels d'outils XML de qwen3.6 (n-fygo-02).
