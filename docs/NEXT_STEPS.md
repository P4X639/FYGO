# NEXT_STEPS — mis à jour le 2026-11-18 (nuit, mission Intelligence & Optimization)

## Propriétaire
1. Ouvrir http://127.0.0.1:8090/dashboard → « Intelligence & Optimisation » ; parcourir Veille IA, Innovations,
   Optimisation (pondérations), Inventaire, Bancs. Garder / ignorer des éléments ; adopter / rejeter des recommandations.
2. Retirer les 15 droits orphelins : `python3 -I scripts/openwebui-test-account.py delete`.
3. Décisions en attente : HANDOVER.md, « En attente du propriétaire », points 15 et 16 (ancienne veille, base `veille-ia`,
   essais de mise à jour llama.cpp / Open WebUI, sources).

## Prochain agent (dans l'ordre)
1. Observer la première exécution planifiée (18/11, 6 h 15 puis 7 h) : `python3 -m fygo intel status`, page Bancs et
   exécutions, `journalctl --user -u fygo-intel-collect -u fygo-intel-synthesis`. Corriger ce qui a échoué.
2. Mesurer l'utilité de la veille sur quelques jours : part d'éléments gardés / ignorés ; ajuster les intérêts par défaut
   (une mesure, une décision).
3. Si le propriétaire l'accepte : exclusion de `veille-ia` dans l'adaptateur du chat, puis création de la base à partir des
   éléments gardés (pas de toute la collecte).
4. Avec accord : essai isolé de llama.cpp plus récent (dossier à côté, `[backends]` d'un profil d'essai), banc avant /
   après lié à la recommandation (champ `measured`) — c'est ce qui confirmera ou non un gain.
5. Reste de la V0.8 : docs/V0.8.md (lot G désactivé, attente des décisions du propriétaire) ; docs/ROADMAP.md.

## Questions ouvertes pour le propriétaire
- Voir HANDOVER.md, « En attente du propriétaire ».
