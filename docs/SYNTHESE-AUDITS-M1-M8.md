# Synthèse des audits complémentaires M1 à M8 et registre unique des corrections (27/11/2026)

**Statut :** ce document est le **registre unique** des corrections issues des audits. Il **remplace** le § 8 ter de
`docs/V027-CONVERGENCE-V1.0.md`, conservé comme historique. Les anomalies restent décrites dans leur rapport d'origine
(M1-Rn … M8-Rn) ; ici, elles sont seulement **regroupées en lots de réalisation**, sans être recopiées.

**Phase d'audits M1 à M8 : terminée** à la restitution de M8. Aucune correction n'est engagée.

## 1. Les huit audits en une ligne

| Mission | Rapport | Conclusion |
|---|---|---|
| M1 dette technique | `M1-AUDIT-DETTE-TECHNIQUE.md` | la production utilise un parcours de l'assistant que la plupart des tests ne couvrent pas ; configuration de production partiellement hors dépôt ; 12 anomalies |
| M2 performances | `M2-AUDIT-PERFORMANCES-RESSOURCES.md` | aucune urgence de performance ; gaspillages ciblés (veille réindexée, tableau de bord sans cache) ; processus résiduel arrêté ; M2-R8 clos |
| M3 délégation locale | `M3-DELEGATION-LLM-LOCAUX.md` | faisable par étapes **après la V1.0** ; aucune anomalie ; rien activé |
| M4 veille | `M4-EXPLOITATION-VEILLE-TECHNOLOGIQUE.md` | collecte efficace, **exploitation nulle** (0 décision sur 1 941 éléments) ; aucun suivi des avis de sécurité |
| M5 portabilité | `M5-PORTABILITE-MATERIELLE-LOGICIELLE.md` | portable sans nouvelle couche ; **restauration de la machine actuelle non reproductible** (installateur, verrouillage, WAL) |
| M6 expérience utilisateur | `M6-EXPERIENCE-UTILISATEUR.md` | bon fond, première impression de « développeur » ; portail sans session ; pas de smartphone |
| M7 résilience | `M7-RESILIENCE-DEVELOPPEMENTS.md` | production indépendante de l'IA distante ; **aucune copie hors machine** ; documents de reprise périmés ; double exécution non empêchée |
| M8 documentation | `M8-DOCUMENTATION-PROFESSIONNELLE.md` | matière abondante, gouvernance absente ; **fygo-docs sert des documents périmés** ; architecture non à jour ; procédures jamais exécutées |

**Causes communes :**
1. **Ce qui est en service s'écarte de ce qui est versionné, testé ou documenté.** Exemples : M1-R1, M1-R2, M5-R2, M7-R6,
   M8-R1, M8-R3.
2. **Accumulation par version sans consolidation**, qu'il s'agisse des documents, des feuilles de route ou des registres.
   Exemples : M7-R1, M8-R4, M8-R5.
3. **Exploitation et restauration jamais éprouvées de bout en bout.** Exemples : M5-R2 à R4, M7-R7, M8-R7.

## 2. Registre consolidé, par lot de réalisation

**Criticité :** **B** = blocage réel de la V1.0, rattaché à un critère C1–C9 ou à une décision D1–D5 ; **S** = souhaitable.
**Statut :** à faire, sauf mention contraire.

| Lot | Références d'origine | Crit. | Dépend de | Effort | Risque principal | Critère de réussite | Cible | Réalisation |
|---|---|---|---|---|---|---|---|---|
| **L0 Socle de reprise et indépendance des agents** | M7-R1, M7-R3, M7-R4, M7-R12, M1-R7, M8-R4, M8-R5 (index) ; versionnement des outils de reprise (M1-R6 / M7-R5, partie « versionner ») | **B** depuis D7 (indépendance dès la V1.0) | **validé (D2)** | 0,5 à 1 j ; 60 à 80 appels | perte d'information en déplaçant | `ETAT.md` ≤ 150 lignes ; `AGENTS.md` neutre ; historique déplacé (diff Git sans suppression nette) ; démarrage < 10 000 jetons (T) | avant V0.28 | **FAIT et clôturé le 27/11** (validé par le propriétaire, pas de L0-C) : 11/11 critères ; validation documentaire 13/13 ; contexte −77,5 % (`docs/L0-RAPPORT.md`). **Réserves :** essai réel de reprise par Codex ou Gemini CLI **avant la V1.0** (à placer dans la préparation de RC1) ; la réduction du contexte documentaire n'équivaut pas à une économie de quota équivalente |
| **L1 Alpha** | M6-R1 à R5 (libellé), R9, R11, R13, R14 ; **D5** : identité visuelle propre à FYGO, Open WebUI traité comme un composant, **licence et marque d'Open WebUI vérifiées avant toute personnalisation** (texte de licence lu dans l'image locale), mentions obligatoires conservées (M8-R8) ; M2-R2 ; M8-R3 ; M1-R9 (en partie) ; recette U13–U16 | **B** (C9) | L0 souhaitable | prévu (environ 120 appels) + 0,5 j | régression du parcours de production (atténuée par A7) | critères A1 à A7 de `V028-MISSION-ALPHA.md` | V0.28 | **V0.28** |
| **L2 Fiabilité des preuves** | M1-R1, M1-R2 (avec les drop-ins de `fygo-chat`, voir l'erratum), M1-R3, M1-R4 | **B** (crédibilité de C1 à C5) | — | 1 à 1,5 j | changer les critères pour « passer » (interdit) | tests sur le parcours réel ; 0 test silencieusement ignoré ; aucune base de production implicite ; profil de production versionné sans secret, avec contrôle de dérive | V1.0 | **M1-C** |
| **L3 Bêta fonctionnelle** | D2 + M2-R4 (jeu 14, froid et chaud) ; D3 (outils de données) ; D4 (graphiques, documents structurés) ; J4 (30 missions + 8 pannes) | **B** (C1 à C5) | L2 | 3 à 4 missions | mesures non comparables | critères J1 à J4 | bêta | missions bêta |
| **L4 Multi-utilisateur** | D1/J5 ; **M6-R6** (`[ui] auth = "session"`) ; **M8-R2** (base d'aide pour tous et base d'administration réservée, **D4** : contrôle côté serveur ; essais de contournement par le chat, le RAG, les API, les outils et les citations ; documents actifs, validés et adaptés au public seulement ; jamais de secret) | **B** (C6) | L3 en partie | 1 mission | accès croisé | 0 accès croisé ; essai réel à deux comptes ; portail sous session ; documentation d'administration invisible aux utilisateurs | J5 | mission J5 |
| **L5 Exploitation et restauration** | M1-R5, M2-R5, M5-R2, M5-R3, M5-R4, M1-R6 = M7-R5, M7-R6 (contrôle), M2-R1 = M4-R4, M2-R3 (harnais), M4-R5 (contrôle manuel) | **B** (C7) | — (faisable sur CPU pendant les bancs GPU) | 2 j | restauration qui échoue au moment d'une panne réelle | installateur complet ; environnements verrouillés ; bases WAL par l'API ; rotation qui préserve `prod-avant-*` ; outils versionnés ; **restauration complète et retour arrière exécutés sur copie** | avant RC1 | mission « préparation RC1 » |
| **L6 Documentation de référence V1.0** | M7-R2, M7-R11, M8-R1, M8-R6, M8-R7, M8-R8 ; README (`PACKAGES` cassé) | **B** pour `ROLLBACK`, `INSTALLATIONS` et `ADMINISTRATION` (C7) ; S pour le reste | L5 (procédures à exécuter), L0 | 3 j | documenter ce qui n'a pas été exécuté | § 7 de M8 : chaque procédure « exécutée le … » ; fygo-docs n'indexe que des documents `actif` et à jour | avant RC1 | mission « préparation RC1 » |
| **L7 Copie hors machine** | M7-R7 ; **D1** : support externe chiffré (LUKS de préférence), hebdomadaire et avant chaque changement majeur, intégrité vérifiée, restauration testée, points importants conservés, aucune propagation de suppression ou de corruption (copies datées, jamais de miroir avec suppression), support déconnecté après usage ; modèles publics exclus si version, source et empreinte **complète** connues (dépend de M5-R4) ; modèles personnalisés et données non reproductibles inclus | S, pas un critère C1–C9 ; **risque majeur** | **validation du support physique et de la procédure par le propriétaire** ; l'agent n'a ni `sudo` ni `udisksctl` (interdit) : le déverrouillage LUKS et le montage sont faits par le propriétaire | 15 min par copie | perte totale | copie chiffrée vérifiée par une restauration sur copie | dès la décision | propriétaire (procédure préparée par l'agent) |
| **L8 V1.1** | **D6** : accès smartphone depuis le réseau local sécurisé (jamais Internet ; aucun changement réseau avant décision) ; **D7** : plusieurs agents simultanés seulement après les conditions du § 3 ; M1-R8, R10 à R12 ; M2-R6, R7, R9 ; M4-R1 à R3, R6, R7, R5 (automatisé) ; M5-R5 ; M6-R5 (étude), R7, R8, R10, R12, R14 (page) ; M7-R6 (séparation), R8, R9, R10 ; M8-R5 (archives), R9 ; FAQ, aide contextuelle | S | V1.0 | environ 8 à 10 j | — | à définir à l'ouverture de V1.1 | V1.1 | M4-C, M6-C, M7-C éventuelles |
| **L9 Après V1.1** | M5-R1, R6, R7, R9 ; GPU NVIDIA OCuLink (possibilité seulement) ; M3 étapes 0 à 3 | S | — | à évaluer | — | — | V1.2 et suivantes | — |
| **Clos** | M2-R3 (processus arrêté) ; M2-R8 (déjà mesuré) ; M5-R8 (errata appliqués) | — | — | — | — | — | — | fait |

**Blocages réels de la V1.0 :** L1, L2, L3, L4, L5, et dans L6 `ROLLBACK`, `INSTALLATIONS` et `ADMINISTRATION`.

**Souhaitables avant la V1.0, sans être bloquants :**
- L0, à cause du quota ;
- L7, à cause du risque de perte totale ;
- le reste de L6.

Aucun critère C1–C9 n'est modifié.

## 3. Conditions pour exclure la double exécution (orientation du propriétaire, M7-R8)

Avant toute utilisation simultanée de plusieurs agents, ces conditions doivent être réunies **et démontrées** :
1. **Verrou d'exécution tenu par le processus qui travaille** (`flock`, comme le verrou GPU), et non un bail dans un
   journal. `reprendre` est refusé tant que le verrou est tenu, et il est libéré automatiquement à la mort du processus.
2. **Étapes idempotentes et marquées** : une étape terminée est enregistrée avant la suivante, et une reprise saute les
   étapes déjà faites. C'est le modèle des missions FYGO, déjà démontré après un SIGKILL.
3. **Un agent, un espace de travail** : clone ou branche propre à chaque agent. Un seul acteur désigné écrit sur `main`
   et déploie en production (M7-R6).
4. **Contrôle des processus à la reprise** : liste par utilisateur, verrou GPU, unités temporaires.
5. **Essais réels** avant mise en service : V5 (quota), V6 (deux sessions réelles, et pas simulées), plus un essai
   d'opération longue de plus de 10 minutes avec tentative de reprise concurrente.

Aujourd'hui, **seule la condition 2 est réunie** (pour les missions FYGO, pas pour la boîte). Utiliser plusieurs agents
en même temps n'est donc **pas** recommandé avant V1.1.

## 4. Ordre des missions réexaminé

**Ordre convenu :** V0.28 → M1-C → bêta → RC1 → campagne de 14 jours → V1.0.

**Proposition :** le même ordre, avec deux ajustements justifiés par les audits.
1. **Socle de reprise (L0) en ouverture de V0.28.** Environ 0,5 jour, documentation seulement.
   - Chaque session lit aujourd'hui environ 35 000 jetons de reprise contre environ 9 000 visés (M7-R12, T).
   - Le quota est la contrainte du calendrier : le gain bénéficie à toutes les missions suivantes.
2. **Une mission explicite « préparation RC1 »** (L5 + L6, environ 5 jours de travail), **menée sur le CPU pendant les
   bancs GPU de la bêta**, conformément à la directive V1.4. Elle ne doit pas s'ajouter en série à la fin. Elle était
   jusqu'ici implicite (« avant RC1 »), sans responsable ni critère.

**Ce qui ne change pas :**
- **M1-C reste après V0.28.** Le risque de régression de V0.28 sur le parcours de production est couvert par sa propre
  non-régression (A7 : 32 parcours réels).
- **L4 (J5)** reste dans la bêta.
- **L7** ne dépend que de votre décision et peut se faire à tout moment.

**Chemin critique :**

```
L0 socle (0,5 j) → V0.28 (L1) → M1-C (L2) → bêta : jeu 14 / outils de données / documents / missions (L3) → J5 (L4)
                                                └── en parallèle, sur CPU : préparation RC1 (L5 + L6) ──┘
→ RC1 (gel ; dossier C1–C9 sauf C8 et C2 réel) → J6 : 14 jours d'usage (C8, C9, C2) → V1.0
L7 (copie hors machine) : à tout moment, sur décision.
```

## 5. Calendrier réévalué (T, sans garantie)

**Hypothèses :**
- environ 2 missions significatives par semaine de quota (réinitialisation le mardi à 17 h) ;
- aucune itération supplémentaire sur J1 et J2 ;
- disponibilité du propriétaire pour J5, C4 et la campagne.

| Étape | Missions | Fenêtre estimée |
|---|---|---|
| L0 + V0.28 | 1 | semaine du 1/12 |
| M1-C | 1 | semaine du 1/12 ou du 8/12 |
| Bêta L3 + J5 L4 (+ L5 et L6 en parallèle) | 5 à 6 | du 8/12 à fin décembre |
| RC1 | 1 | fin décembre ou début janvier |
| Campagne J6 | 14 jours | janvier |

**Total :** environ 9 à 10 missions, contre 7 à 8 estimées le 27/11 au matin. **La V1.0 n'est pas possible avant la
seconde quinzaine de janvier 2027**, au lieu de « pas avant le 27/12 ».

**Causes du glissement :**
- les lots L5 et L6 (environ 5 jours) ;
- la campagne de 14 jours, qui ne commence qu'après RC1.

Un échec de J1 ou J2 (D3 : autre architecture ou report argumenté) décalerait d'une à deux semaines de plus.

## 6. Décisions du propriétaire

> **Prises le 27/11 (ADR-081)** : D1 sauvegarde hors machine (principe et exigences ; mise en œuvre après validation du
> support et de la procédure) · D2 L0 avant V0.28 et préparation de RC1 pendant les bancs, sans exécution concurrente non
> maîtrisée · D3 consolidation documentaire validée · D4 deux bases documentaires à J5, contrôle côté serveur · D5 identité
> visuelle propre, licence vérifiée · D6 smartphone en V1.1 par le réseau local, aucun changement réseau maintenant · D7
> indépendance de Claude Code dès la V1.0, pas d'agents simultanés avant validation (V1.1). Pas de mission d'audit M9.
> Restent à décider : la proposition de L0 sur le critère 10 de `release-check` (ETAT.md au lieu de HANDOVER.md), et
> l'option d'un sous-agent à contexte vierge pour le contrôle L0-9.

Texte initial des questions (historique) :

1. **Copie hors machine (L7)** : support (disque externe ou autre), chiffrement, fréquence, qui la fait. Le principe est
   validé ; la solution ne l'est pas.
2. **Ordre :** accepter ou non le socle L0 en ouverture de V0.28, et la mission « préparation RC1 » menée en parallèle.
3. **Les six documents de traçabilité et la liste de `CLAUDE.md` :** valider le sort proposé.

   | Document | Sort proposé |
   |---|---|
   | `ACTIVITY_LOG` | archives ; remplacé par Git et `CHANGELOG` |
   | `PROGRESS` | remplacé par `ETAT.md` |
   | `SYSTEM_CHANGES` | fusionné dans `INSTALLATIONS` |
   | `ROADMAP` | remplacé par la feuille de route V1.0 |
   | `SECURITY` | réécrit comme référence |
   | `BENCHMARKS` | conservé comme référence des mesures |

   La liste de `CLAUDE.md` est votre texte.
4. **fygo-docs :** séparer une base d'aide (utilisateurs) et une base d'administration (M8-R2), à J5.
5. **Licence Open WebUI :** confirmer que l'accueil et le nom « FYGO Chat » de V0.28 conservent la marque Open WebUI
   (clause 4, à relire ; M8-R8).
6. **Accès depuis un smartphone (M6-R5) :** étude en V1.1 ou abandon. C'est une décision de sécurité.
7. **Utilisation simultanée de plusieurs agents :** pas avant que les conditions du § 3 soient démontrées (V1.1).
8. Déjà prises, rappelées pour mémoire :
   - J5 obligatoire ;
   - modes mesurés séparément ;
   - dernière tentative pour les outils de données ;
   - graphiques en V1.0 ;
   - aucun dépôt distant ;
   - GPU NVIDIA OCuLink : possibilité seulement.
