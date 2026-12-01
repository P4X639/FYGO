# INDEX — documents de FYGO OS, public et statut (créé par L0, 27/11/2026)

**Statuts :**
- **actif** : référence à jour ;
- **à réécrire** : référence périmée, prévue au lot L6 ;
- **figé** : rapport ou plan d'une mission, non mis à jour ;
- **historique** : remplacé, conservé dans `docs/archives/`.

**Publics :** U = utilisateur, A = administrateur, D = développeur ou agent, P = propriétaire.

**Règle de gouvernance :** une seule source par sujet (`docs/M8-DOCUMENTATION-PROFESSIONNELLE.md` § 6). Seuls les
documents **actifs** destinés au public concerné sont indexés dans fygo-docs (D4, lot L6).

## Démarrage et reprise

| Document | Public | Statut |
|---|---|---|
| `AGENTS.md` | D | actif (référentiel commun) |
| `ETAT.md` | D, P | actif (réécrit à chaque mission ; `release-check`, critère 10) |
| `CLAUDE.md` | D (Claude Code), P | actif (directives du propriétaire) |
| `HANDOVER.md` | D | actif (entrée seulement) |
| `README.md` | tous | actif |
| `docs/NEXT_STEPS.md` | D, P | actif (court) |
| `outils/dev/LISEZMOI.md` | D, A | actif |

## Registres et plans

| Document | Public | Statut |
|---|---|---|
| `docs/SYNTHESE-AUDITS-M1-M8.md` | P, D | actif : **registre unique des corrections** (L0 à L9) |
| `docs/V1.0-FEUILLE-DE-ROUTE.md` | P, D | actif : plan |
| `docs/DECISIONS.md` | P, D | actif (ADR) |
| `docs/CHANGELOG.md` | tous | actif |
| `docs/ROADMAP.md` | — | **à réécrire** : remplacée par la feuille de route V1.0 (D3). Elle reste en place parce que le tableau de bord la lit (lot L6) |
| `docs/V027-CONVERGENCE-V1.0.md` | P | figé (critères C1 à C9 toujours en vigueur ; son § 8 ter est remplacé par la synthèse) |
| `docs/RECETTE-REFERENTIEL.md` | P, D | actif : **référentiel permanent** des tests et anomalies (60 signalements figés) |
| `docs/RECETTE-PLAN-SEPARATION.md` | P, D | actif : plan de recette, préparé et **non exécuté** |
| `docs/ETUDE-SEPARATION-CHAT-DOCUMENTS.md` | P, D | figé : étude du 30/11 (architecture, 60 signalements classés, trajectoire) ; propositions non décidées |
| `docs/BETA1-RAPPORT.md` | P, D | figé : Bêta 1, jeu 14, Rapide / Approfondi, analyse des délais ; données `evals/beta1/` |
| `docs/INTEGRATION-V028-M1C.md` | P, D | figé : intégration du 28/11 (URL, tests manuels, limites, retour arrière) ; rapports `docs/V028-RAPPORT.md`, `docs/M1C-RAPPORT.md` |

## Utilisateur

| Document | Public | Statut |
|---|---|---|
| `docs/DEMARRAGE-RAPIDE.md` | U | **à réécrire** (contredit la production : M8-R3) → futur guide utilisateur d'une page (à créer en V0.28) |
| `docs/GUIDE.md` | U avancé | actif, technique (deviendra le guide avancé) |
| `docs/FAQ.md` | U | à revoir (V1.1) |

## Administration et exploitation

| Document | Public | Statut |
|---|---|---|
| `docs/ADMINISTRATION.md`, `docs/REFERENCE-CLI.md` | A | actif (à compléter, L6) |
| `docs/CLES-LOCALES.md` | A | actif : création, remplacement, révocation et restauration des clés (ADR-084) |
| `docs/ROLLBACK.md` | A | **à réécrire** (L6) ; procédure vérifiée : `docs/V024-SECURITE-RESILIENCE.md` § 3 |
| `docs/INSTALLATIONS.md`, `docs/LICENSES.md` | A | **à réécrire** (L6 ; absorbe `SYSTEM_CHANGES`) |
| `docs/SECURITY.md` | A | **à réécrire** (D3, L6) |
| `docs/ARCHITECTURE.md` | D, A | **à réécrire** (M8-R6, L6) |
| `docs/BENCHMARKS.md` | D | actif : référence des mesures (D3) |
| `docs/PROTOCOLE-EXPERIMENTAL.md`, `docs/ESSAIS.md` | D | actif |
| `docs/V023-IDENTITE.md`, `docs/PROTOCOLE-TEST-OPENWEBUI.md` | A | actif (procédure d'identité, jamais exécutée en production) |
| `docs/V026-BOITE-INSTRUCTIONS.md` | D | actif |

## Missions préparées (figés jusqu'à leur lancement)

- `docs/L0-MISSION-SOCLE-REPRISE.md` (fait ; rapport `docs/L0-RAPPORT.md`) ;
- `docs/V028-MISSION-ALPHA.md`.

## Rapports figés

| Famille | Exemples |
|---|---|
| Audits M1 à M8 | `docs/M1-…` à `docs/M8-…` |
| Rapports de version (81 documents `V0xx-*`, `V0.x`) | déploiements, bancs, sécurité, missions de chaque version |
| Audits et rapports thématiques | `AUDIT-*`, `RAPPORT-*`, `CORRECTIONS-P1-P4`, `FIABILITE-*`, `ROUTAGE*`, `VEILLE-*`, `CREATIVE*`, `CHAT`, `PORTAIL`, `MULTI-UTILISATEURS`, `INTELLIGENCE`… |
| `docs/NIGHT_REPORT-2026-11-18.md` | figé : reste dans `docs/`, car la page « À propos » liste les rapports de `docs/` |

## Archives (`docs/archives/`, historique intégral, `git log --follow` conservé)

| Fichier | Remplacé par |
|---|---|
| `archives/HANDOVER-2026-11.md` | `ETAT.md`, plus `HANDOVER.md` comme entrée |
| `archives/NEXT_STEPS-2026-11.md` | `ETAT.md` et `docs/NEXT_STEPS.md` |
| `archives/ACTIVITY_LOG.md` | Git et `CHANGELOG` (D3) |
| `archives/PROGRESS.md` | `ETAT.md` (D3) |
| `archives/SYSTEM_CHANGES.md` | `INSTALLATIONS.md` (fusion rédigée en L6, D3) |
| `archives/REGISTRE-CHANTIERS.md` | `ETAT.md` et la synthèse |
| `archives/V010-ROADMAP.md`, `archives/V012-ROADMAP.md` | la feuille de route V1.0 |
| `archives/NIGHT_PLAN.md`, 10 `archives/NIGHT_REPORT*.md` (de la racine) | rapports de mission (historique) |
