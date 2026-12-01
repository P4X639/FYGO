# NEXT_STEPS — prochaines actions (court ; l'état complet est dans `ETAT.md`)

Mis à jour le 2026-12-01 (protections des clés, préparation de la publication). Ancienne version : `docs/archives/NEXT_STEPS-2026-11.md`.

**Aucune mission ne démarre sans instruction du propriétaire.**

1. **V0.28** et **M1-C** : intégrées en production le 28/11 (`docs/INTEGRATION-V028-M1C.md`) ; reste les tests manuels
   du propriétaire (§ 4 de ce document).
2. **Bêta 1 faite** (`docs/BETA1-RAPPORT.md`) : J1 non atteint ; décision du propriétaire sur la suite (Bêta 2, causes de
   J1, mode approfondi, architecture de délais).
3. **Bêta** J1 à J5 (protocole et jeu n° 14 figés : `docs/BETA-PREPARATION.md`, branche `m1c`) (L3, L4), et **préparation de RC1** (L5, L6) sur CPU pendant les bancs GPU, sans agents simultanés (D2,
   D7).
4. **RC1**, puis la campagne **J6** de 14 jours, puis la **V1.0**.

**Clés locales (01/12) :** LS-6 et LS-7 **développées, testées, fusionnées et activées** (ADR-084, `docs/CLES-LOCALES.md`). Autres
anomalies de sécurité : registre privé, hors du dépôt ; aucune n'est développée sans autorisation.

**Publication GitHub :** aucun push. Dans l'ordre : relecture humaine, droits sur les contenus externes, choix du dépôt
(privé d'abord recommandé), licence, derniers contrôles, autorisation explicite.

**Étude du 30/11** (`docs/ETUDE-SEPARATION-CHAT-DOCUMENTS.md`) : 60 signalements classés, aucun corrigé. Proposé, non décidé :
préalables → séparation logique → anomalies communes → Bêta 2, puis J5, RC1 et J6 ; séparation technique en V1.1.

**Chantier de séparation : suspendu, inachevé, non livré** (clone `~/experiments/fygo-separation`, détail dans `ETAT.md`).
**Recette : préparée, non exécutée** (`docs/RECETTE-PLAN-SEPARATION.md`) ; elle attend la livraison et une autorisation explicite.

**En attente du propriétaire :**
- reprise ou non du chantier ; décisions de recette (plan § 11) ;
- les 8 décisions du § 12 de l'étude ;
- L7 : support LUKS et procédure de sauvegarde hors machine (D1) ;
- un essai réel de reprise par Codex ou Gemini CLI (plus tard) ;
- proposition ntfy (identifiant de mission dans le message de fin) ;
- essais V5 (quota) et V6 (deux sessions) de la boîte, lors d'une interruption naturelle seulement ;
- estimation du 27/11, sans garantie : V1.0 pas avant la seconde quinzaine de janvier 2027.
