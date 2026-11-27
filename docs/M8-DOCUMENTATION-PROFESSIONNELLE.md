# M8 — Audit de la documentation professionnelle de FYGO OS (27/11/2026)

**Nature :** audit **en lecture seule**. Seuls ont été écrits ce rapport, la synthèse `docs/SYNTHESE-AUDITS-M1-M8.md` et
les documents de suivi.
- Aucun document existant réorganisé, aucun index fygo-docs reconstruit.
- Aucune modification de production ni de configuration, aucun sous-agent.

Les orientations du propriétaire consécutives à M7 (§ 0 de la commande) sont **enregistrées, pas mises en œuvre**.

**Nature des constats :**
- **R** : relevé réel le 27/11 (fichiers, Git, base `fygo.db` en lecture seule) ;
- **E** : exécution réelle antérieure documentée ;
- **T** : estimation ;
- **NE** : procédure documentée mais **jamais exécutée réellement**.

M7 a déjà traité la documentation de reprise (HANDOVER, NEXT_STEPS, traçabilité, `AGENTS.md`) : ses constats (M7-R1 à
M7-R4, M7-R12) sont repris sans être refaits.

## 1. Cartographie documentaire (R)

**Volume :**
- 14 fichiers Markdown à la racine, dont 11 rapports de nuit ;
- 165 fichiers dans `docs/` (14 Mo avec les captures) ;
- environ 85 documents propres à une version (`V0xx-*`) ;
- 8 rapports d'audit (M1 à M8).

| Catégorie | Documents de référence (dernière modification) | Public | État | Valeur opérationnelle |
|---|---|---|---|---|
| Présentation | `README.md` (25/11), `VISION.md` (15/11) | tous | README : tableau de statut tenu ; **renvoie à `docs/PACKAGES.md`, qui n'existe pas** | moyenne |
| Architecture fonctionnelle et technique | `ARCHITECTURE.md` (17/11, « après la mission V0.7 »), `ARCHITECTURE-V09`, `V010-ARCHITECTURE`, `V022-ARCHITECTURE-J5` | développeur, administrateur | **aucune architecture à jour** : quatre versions partielles (M8-R6) | faible |
| Installation et configuration | `INSTALLATIONS.md` (17/11), `MISE-EN-SERVICE.md` (19/11), `scripts/install-services.sh` (6 unités sur 23) | administrateur | périmés (M5-R2, M7-R2) | faible |
| Administration | **`ADMINISTRATION.md`** (25/11 ; 14 procédures : bases, modèles, skills, MCP, pipelines, sauvegardes, comptes, diagnostic, images, surveillance, minuteurs, observatoire, `ubatch`) ; `REFERENCE-CLI.md` (861 lignes, 25/11) | administrateur | **bon socle**, à compléter | élevée |
| Utilisation quotidienne | `DEMARRAGE-RAPIDE.md` (26/11), `GUIDE.md` (207 lignes, orienté technique), `FAQ.md` (25/11), pages « Découvrir » et « À propos » du portail | utilisateur | **contradictoires avec la production** (M8-R3) | moyenne |
| Sécurité et confidentialité | `SECURITY.md` (19/11), `SECURITE-ADVERSARIALE`, `SECURITE-WEB`, `V010-`, `V012-`, `V022-SECURITE`, `V024-SECURITE-RESILIENCE` | administrateur | dispersée sur 7 documents ; référence périmée | moyenne |
| Identités | `MULTI-UTILISATEURS.md` (17/11), `V023-IDENTITE.md` (procédure), `PROTOCOLE-TEST-OPENWEBUI.md` | administrateur | procédure **NE** en production | moyenne |
| Modèles | `ADMINISTRATION` § 2, `LABO-MODELES`, `MODELES-V09`, `ROUTAGE*` (3 documents), `fygo.toml` commenté | administrateur | dispersée | moyenne |
| Bases documentaires et RAG | `ADMINISTRATION` § 1, `AUDIT-RAG`, `V011-RAG`, `RAG-BILINGUE`, `CONSOLE-ET-IMPORT`, `V020-FYGO-DOCS` | administrateur, utilisateur | correcte côté administrateur | moyenne |
| Skills, MCP, agents, pipelines | `ADMINISTRATION` § 3 à 5, `skills/*/SKILL.md`, `GUIDE` | avancé | correcte | moyenne |
| Missions et automatisations | `MISSIONS-V010`, `V012-`, `V019-`, `V022-`, `V023-MISSIONS`, `GUIDE` | avancé | dispersée sur 5 versions | moyenne |
| Documents et images | `V024-LIVRABLES`, `V025-LIVRABLES-CHAT`, `V022-DOCUMENTS`, `CREATIVE*` | administrateur | à jour (V0.25) ; **aucun texte utilisateur** sur les fichiers téléchargeables | moyenne |
| Veille et amélioration continue | `INTELLIGENCE`, `V013` à `V019-OBSERVATOIRE` (6 documents), M4 | administrateur | dispersée | faible (M4-R1) |
| Tests et bancs | `BENCHMARKS.md` (918 lignes, 19/11), `V0xx-BENCHMARKS`, `PROTOCOLE-EXPERIMENTAL` (27/11), `PROTOCOLE-COMPARAISON` | développeur | protocole à jour ; mesures dispersées | moyenne |
| Sauvegarde et restauration | `ROLLBACK.md` (19/11) ; **procédure vérifiée le 26/11 dans `V024-SECURITE-RESILIENCE.md` § 3** | administrateur | **deux sources**, la référence est la plus ancienne (M7-R2) | moyenne |
| Développement et maintenance | `AGENTS.md` (obsolète, M7-R4), `CLAUDE.md`, `PROTOCOLE-EXPERIMENTAL`, `scripts/essai.py` | agents, développeurs | voir M7 | moyenne |
| Historique et décisions | `DECISIONS.md` (ADR-079, 915 lignes), `CHANGELOG.md` (27/11), HANDOVER, 11 rapports de nuit, `ACTIVITY_LOG` (19/11) | tous | DECISIONS et CHANGELOG à jour ; reste : M7-R1, M7-R2 | élevée |
| Licences | `LICENSES.md` (17/11) | administrateur, propriétaire | **incomplet** : RapidOCR, ONNX Runtime, openpyxl, python-docx et python-pptx absents (M8-R8) | moyenne |
| Suivi et planification | NEXT_STEPS, `V1.0-FEUILLE-DE-ROUTE`, `V027-CONVERGENCE-V1.0`, `ROADMAP.md` (17/11), `V010-` et `V012-ROADMAP`, `REGISTRE-CHANTIERS.md` | propriétaire, agents | **5 feuilles de route, 3 documents « à lire en premier »** (M8-R4) | faible |

## 2. Matrice de couverture

Échelle : **✔** couvert et à jour · **◐** partiel, dispersé ou périmé · **✘** absent. La colonne « Exécution réelle »
indique si la procédure a été effectivement exécutée.

| Sujet | Utilisateur | Administrateur | Développeur | Exécution réelle |
|---|---|---|---|---|
| Présentation, capacités, limites | ◐ (README, Découvrir) | ✔ | ✔ | — |
| Démarrage rapide | ◐ (périmé : OCR, XLSX, PPTX) | — | — | — |
| Modes Rapide et Approfondi | ✘ (mode non nommé, M6-R1) | ◐ | ◐ | approfondi non mesuré (D2) |
| Documents joints, citations | ◐ | ✔ | ✔ | E |
| Bases documentaires | ◐ | ✔ | ✔ | E |
| Fichiers téléchargeables | **✘** | ◐ (V025) | ✔ | E (clic dans un navigateur NE) |
| Recherche web | ✔ (`/web`) | ✔ | ✔ | E (une utilisation) |
| Images | ◐ (« désactivé ») | ✔ (§ 9) | ✔ | expérimental |
| Missions | ◐ | ✔ | ✔ | E (aucune depuis le 19/11) |
| Erreurs et refus | ✘ | ◐ | ◐ | — |
| Confidentialité, données personnelles | ◐ | ◐ | ✔ | — |
| Signalement d'anomalies | ✘ (prévu en V0.28) | ✘ | — | — |
| Installation complète | — | ◐ (installateur obsolète) | ◐ | **NE** (aucune installation sur une machine neuve) |
| Configuration initiale | — | ◐ | ◐ | NE |
| Services | — | ◐ (pas de liste des 23 unités) | ◐ | E |
| Comptes et autorisations | — | ◐ (`V023-IDENTITE`) | ✔ | **NE en production** (essai en instance seulement) |
| Supervision et diagnostic | — | ✔ (`doctor`, `health-check`, Surveillance) | ✔ | E |
| Mise à jour (llama.cpp, Open WebUI, Python) | — | **✘** | ◐ | E au cas par cas, sans procédure générale |
| Sauvegarde | — | ✔ | ✔ | E (quotidienne et complète) |
| Restauration | — | ◐ (procédure dans V024 § 3) | ◐ | **E sur copie (26/11)** ; sur une machine neuve : NE |
| Retour arrière | — | ◐ (`DEPLOYMENT` de chaque version) | ◐ | E (paliers, étiquettes) ; général : NE (critère C7) |
| Incidents | — | **✘** (aucune procédure : qui, quoi, journal) | — | E improvisée (PID 429947) |
| Dépendances et vulnérabilités | — | ✘ (M4-R5) | ◐ | NE |
| Fichiers et données personnelles | ◐ (« supprime mes documents ») | ◐ | ✔ | E |
| Architecture, composants, flux | — | ◐ | **◐ (périmée)** | — |
| Interfaces et API | — | ◐ (REFERENCE-CLI) | ◐ (pas de référence des API HTTP) | — |
| Routage des modèles | — | ◐ (3 documents) | ◐ | E |
| Conventions, tests, protocole | — | — | ✔ | E |
| Déploiement et versions | — | ◐ (un document par version) | ◐ | E |
| Reprise des missions | — | — | ◐ (M7) | partiel (M7) |

## 3. Constats (M8-Rn, sans répéter M1 à M7)

| Réf. | Constat (preuve) | Criticité | Effort | Placement |
|---|---|---|---|---|
| **M8-R1** | **La base fygo-docs, qui permet au chat d'expliquer FYGO, sert des documents périmés.** Liste `INCLUDE` (`scripts/kb-fygo-docs.py:40-44`) : `ARCHITECTURE` (17/11, « après V0.7 »), `ROLLBACK`, `SECURITY`, `MULTI-UTILISATEURS`, `CHAT`, `INSTALLATIONS`, `ROADMAP`, `V0.8`, `RAPPORT-VALIDATION-V0.7`. Index du 25/11 à 23 h ; **3 fichiers en retard** (`DECISIONS`, `CHANGELOG`, `fygo.toml` : empreintes différentes, R) | **élevée** : réponses fausses sur FYGO lui-même | 0,5 j (liste = documents de référence V1.0 ; contrôle de fraîcheur) | **avant RC1**, après la réécriture des documents de référence |
| **M8-R2** | **fygo-docs n'est pas filtrée par rôle.** `[knowledge.access]` ne restreint que `planner` ; le rôle `chat` lit toutes les bases. Avec l'identité active (J5), tout utilisateur pourrait interroger `ADMINISTRATION`, `SECURITY`, `DECISIONS` et `fygo.toml` indexés (C, effet non essayé). Le contrôle de secrets à l'indexation existe (0 fichier écarté le 25/11) | **moyenne à élevée** pour J5 (confidentialité de l'administration, pas des secrets) | 0,5 j : deux bases, « fygo-aide » (utilisateurs) et « fygo-docs » (administrateur), par `[knowledge.access]` existant | **J5** |
| **M8-R3** | **Documentation utilisateur contraire à la production.** `DEMARRAGE-RAPIDE.md:32` : « XLSX, PPTX, PDF numérisés (pas d'OCR) non pris en charge », alors que le 26 et le 27/11 ont apporté les drop-ins `25-office.conf` et l'OCR. Aucune ligne sur les **fichiers téléchargeables** dans `DEMARRAGE-RAPIDE`, `GUIDE` et `FAQ` (R). `GUIDE` est technique | **élevée** pour C9 et la campagne | inclus dans le guide de V0.28 | **V0.28** |
| **M8-R4** | **Plusieurs points d'entrée « à lire en premier »** : HANDOVER, NEXT_STEPS, et `docs/REGISTRE-CHANTIERS.md` (« À lire en premier à chaque reprise », périmé : production `8cb992e`, « OCR désactivé »). **5 feuilles de route** : `ROADMAP`, `V010-ROADMAP`, `V012-ROADMAP`, `V1.0-FEUILLE-DE-ROUTE`, `V027` § 6 et § 8 bis | moyenne | avec M7-R1 | socle de reprise (§ 6) |
| **M8-R5** | **Aucun index ni statut des documents** : rien n'indique qu'un document est actif, remplacé ou historique. Le README cite `PACKAGES.md`, inexistant ; 11 rapports de nuit à la racine | moyenne | 0,5 j (en-tête de 3 lignes + `docs/INDEX.md` court ; archives) | socle (index) ; archives en V1.1 |
| **M8-R6** | **Pas d'architecture à jour** : 4 documents partiels, le plus récent centré sur J5. Manquent l'adaptateur et rc5, les livrables, l'OCR, la boîte, la surveillance, les 23 unités et les flux | **élevée** pour la maintenabilité par un tiers | 1 j | **avant RC1** |
| **M8-R7** | **Procédures documentées jamais exécutées** : installation sur machine neuve ; activation de l'identité en production ; mise à jour générale des composants (inexistante) ; gestion d'incident (inexistante) ; restauration hors copie. Une seule restauration réelle (26/11, sur copie, `V024-SECURITE-RESILIENCE` § 3, hors de `ROLLBACK.md`) | **élevée** pour C7 | 1 j (rédaction) + exécution sur copie | **avant RC1** (restauration, retour arrière, incident) ; J5 (identité) ; V1.1 (machine neuve, sauf panne réelle) |
| **M8-R8** | `LICENSES.md` incomplet : RapidOCR, ONNX Runtime, openpyxl, python-docx et python-pptx absents ; poids des modèles « à relire ». Clause de marque de la licence Open WebUI (« ne pas retirer la marque ») à respecter dans les recommandations de M6 (accueil, logo) : à relire (T) | moyenne (produit professionnel) | 2 h | **avant RC1** |
| **M8-R9** | Aucune séparation explicite entre documentation **publique, interne et sensible**. Tout est interne ; noms de compte et chemins de la machine dans `CLAUDE.md`, `HANDOVER` et 14 mentions dans `docs/` (R) ; aucun secret | faible (aucune publication prévue) | inclus dans l'en-tête de M8-R5 | V1.1 |

## 4. Documentation utilisateur (avec M6 et V0.28)

Le futur `docs/GUIDE-UTILISATEUR.md` (V0.28, A6) **part de `DEMARRAGE-RAPIDE.md`**, le plus proche du besoin, et non de
`GUIDE.md`. Il est corrigé de M8-R3. Contenu en une page, dans cet ordre :
1. Ce qu'est FYGO : local, aucun envoi hors de `/web`.
2. Les 4 actions.
3. **Rapide ou Approfondi**, avec la latence annoncée.
4. Document joint : formats réels, OCR.
5. Bases et `@mention`.
6. Fichiers Excel, Word, PowerPoint, PDF, CSV : lien d'une heure, conservés 24 h.
7. `/web`.
8. Missions : proposition, « oui », suivi.
9. Lire une citation.
10. Refus et erreurs : que faire.
11. Vos données.
12. **Limites connues**, en « disponible / en essai / indisponible » : images en essai ; graphiques avant la bêta : non ;
    smartphone : non (M6-R5) ; identité : à J5.
13. `/signaler`.

`GUIDE.md` devient le guide **avancé** (agents, skills, MCP, pipelines) ; `FAQ.md` est revue en V1.1.

## 5. Documentation intégrée à FYGO

- **Existant :** pages « Découvrir » et « À propos » du portail (sur données réelles) ; base fygo-docs ; aucune rubrique
  d'aide dans le portail (`portal.html` : 0 lien vers un guide, R).
- **Proposition :**
  - entrée **« Aide »** dans le bandeau de V0.28, qui sert `GUIDE-UTILISATEUR.md`, déjà prévu ;
  - **deux bases** (M8-R2) : « fygo-aide » pour tous (guide, FAQ, limites, nouveautés) et « fygo-docs » pour
    l'administrateur, filtrées par `[knowledge.access]` (mécanisme existant) ;
  - une aide contextuelle par page : V1.1.
- **Synchronisation et validation (mécanisme proposé, non développé)** :
  - un en-tête de 3 lignes dans chaque document de référence :

    ```
    statut: actif | remplacé par X | historique
    public: utilisateur | administrateur | interne
    revu: AAAA-MM-JJ, version
    ```

  - le script d'indexation n'indexe **que** `statut: actif`, et dirige chaque document vers la base de son public ;
  - il refuse un document `interne` ;
  - un critère de `release-check` compare les empreintes de l'index et du dépôt. La réindexation incrémentale et le
    contrôle de secrets existent déjà (`kb-fygo-docs.py`, `kbswap`) ; il ne manque que les champs et le contrôle de
    fraîcheur.
- **Risques :**
  - indexer un document obsolète (M8-R1) ou contradictoire : le chat répond juste « selon un document faux » ;
  - indexer l'administration pour tous (M8-R2) ;
  - un secret : risque déjà couvert par le contrôle.

## 6. Gouvernance documentaire

| Sujet | Source unique proposée | Remplace ou absorbe |
|---|---|---|
| État courant | `ETAT.md` (150 lignes au plus, orientation validée) | tête de HANDOVER, `PROGRESS`, `REGISTRE-CHANTIERS` |
| Règles des agents | `AGENTS.md` (+ `CLAUDE.md` pour le propre à Claude) | règles en mémoire |
| Plan et corrections | `V1.0-FEUILLE-DE-ROUTE.md` + **`SYNTHESE-AUDITS-M1-M8.md`** (registre unique) | `ROADMAP`, `V010-` et `V012-ROADMAP`, § 8 ter de V027 |
| Décisions | `DECISIONS.md` (+ index en tête) | — |
| Changements | `CHANGELOG.md` | `ACTIVITY_LOG` (→ archives) |
| Architecture | `ARCHITECTURE.md` réécrit | `ARCHITECTURE-V09`, `V010-`, `V022-ARCHITECTURE-J5` (→ historique) |
| Installation, dépendances, licences | `INSTALLATIONS.md` (versions, empreintes complètes, licences) + `LICENSES.md` | `SYSTEM_CHANGES` (→ archives) |
| Administration | `ADMINISTRATION.md` | `MISE-EN-SERVICE` (historique) |
| Sauvegarde, restauration, retour arrière | `ROLLBACK.md` | § 3 de `V024-SECURITE-RESILIENCE`, table des étiquettes (M7-R11) |
| Sécurité | `SECURITY.md` réécrit (modèle, cloisonnement, sorties) | les 6 documents de sécurité par version (→ historique) |
| Mesures | `BENCHMARKS.md` (référence) + rapports par version | — |
| Utilisateur | `GUIDE-UTILISATEUR.md`, `GUIDE.md` (avancé), `FAQ.md` | `DEMARRAGE-RAPIDE` (absorbé) |

**Obligations de mise à jour réduites.** À chaque fin de mission :
- `ETAT.md` ;
- `CHANGELOG.md` si le comportement change ;
- `DECISIONS.md` si une décision est prise ;
- le **document de référence du sujet touché**.

Les rapports de mission sont **figés** ; on ne les met pas à jour.

**Remplacements :** un document remplacé reçoit `statut: remplacé par …` puis rejoint `docs/archives/`. Git garde tout.
**Contexte des agents :** voir M7 § 7 (N0 à N4). Les documents de référence sont N3, chargés à la demande.

La liste des documents de traçabilité de `CLAUDE.md` est **la règle du propriétaire**. Sa révision lui est proposée,
pas appliquée.

## 7. Documentation minimale de la V1.0

| Document | Public | Contenu attendu | Base existante | Manque | Validation | Effort | Jalon |
|---|---|---|---|---|---|---|---|
| `README.md` | tous | présentation, statut réel des fonctions, accès, renvois | README | `PACKAGES` cassé, statut à vérifier | chaque statut contrôlé contre `release-check` et la configuration | 1 h | RC1 |
| `GUIDE-UTILISATEUR.md` | utilisateur | § 4 | DEMARRAGE-RAPIDE | M8-R3, M6 | recette U1–U16 sans terminal ; 0 fonction désactivée présentée comme disponible ; critère C9 | 0,5 j | **V0.28** |
| `ADMINISTRATION.md` | administrateur | + liste des 23 unités, mise à jour des composants, incidents, activation de l'identité, contrôle manuel des avis (M4-R5) | ADMINISTRATION | M8-R7 | chaque procédure marquée « exécutée le … » ou « non exécutée » | 1 j | RC1 (identité : J5) |
| `ROLLBACK.md` | administrateur | sauvegarde, restauration, retour arrière, points de restauration | ROLLBACK + V024 § 3 | M7-R2, M7-R11 | **restauration et retour arrière exécutés sur copie** (C7) | 0,5 j + essai | RC1 |
| `INSTALLATIONS.md` (+ `LICENSES.md`) | administrateur | versions, empreintes complètes, licences du code et des poids, installation | INSTALLATIONS, LICENSES, M5 § 6 | M5-R2 à R4, M8-R8 | contrôle par l'installateur complet sur copie | 0,5 j | RC1 |
| `SECURITY.md` | administrateur (+ résumé dans le guide) | modèle de sécurité, données, comptes, sorties réseau, Guardian | SECURITY + documents par version | réécriture | relu par le propriétaire ; cohérent avec C6 | 0,5 j | RC1 / J5 |
| `ARCHITECTURE.md` | développeur, administrateur | composants, services, flux, configuration, routage | 4 documents partiels | M8-R6 | chaque composant relié à son unité systemd et à son module | 1 j | RC1 |
| `AGENTS.md` + `ETAT.md` | agents, développeurs | règles neutres ; état courant | AGENTS, CLAUDE, HANDOVER | M7-R1, R4 | démarrage d'un agent neuf en moins de 10 000 jetons (T) ; aucune information perdue (déplacements visibles dans Git) | 0,5 j | **socle, avant V0.28** |
| `CHANGELOG.md` (notes de version V1.0) | tous | nouveautés, limites | CHANGELOG | section V1.0 | — | 1 h | V1.0 |
| Dossier de validation RC1 / V1.0 | propriétaire | C1 à C9 mesurés | V023-MATURITE (modèle) | à produire | chaque critère avec preuve | dans RC1 | RC1, V1.0 |

**Total :** environ 5 jours de rédaction et d'essais sur copie, dont 1 jour dans V0.28 et le socle.

**Reporté :**
- V1.1 : FAQ, aide contextuelle, référence des API HTTP, guide du contributeur humain, archives complètes, classification
  (M8-R9) ;
- après V1.1 : documentation de portage (M5).

## 8. Conclusion

La matière existe, souvent de bonne qualité (ADMINISTRATION, REFERENCE-CLI, DECISIONS, CHANGELOG, protocole). Le défaut
est de **gouvernance** :
- les sources se multiplient par version ;
- les références ne sont pas mises à jour ;
- aucun statut n'est affiché ;
- un index RAG est servi aux utilisateurs à partir de documents périmés.

La correction est surtout du **déplacement et de la réécriture ciblée de 7 documents de référence**, sans nouvelle
infrastructure.

Synthèse transversale et chemin critique : `docs/SYNTHESE-AUDITS-M1-M8.md`.
