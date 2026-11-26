# Registre central des chantiers — missions V0.23 / V0.24

**À lire en premier à chaque reprise.** Ce registre est hors dépôt pour rester modifiable sans commit de production ; une
copie est versionnée dans la branche d'intégration (`docs/REGISTRE-CHANTIERS.md`).

## 0. Repères

- **Production :** main `8cb992e`.
  - Actif : V0.22 fusionnée ; rc5 au palier 5 ; documents joints (8 formats, dont XLSX et PPTX activés le 26/11) ; web sur
    demande ; fygo-watch ; garder chaud.
  - Désactivé : outils de données, identité par compte, OCR.
- **Intégration :** `~/experiments/fygo-v023-integ`, branche `v023`.
- **Verrou GPU :** `~/experiments/.gpu-bench.lock`. Un seul banc lourd à la fois. Vérifier qu'aucune `fygo-mission-*` ne
  tourne avant une mesure.
- **Garde thermique :** `~/experiments/fygo-v023-integ/evals/garde_thermique.py`. Arrêt à GPU ≥ 95 °C, CPU ≥ 95 °C ou
  NVMe ≥ 85 °C. Aucun seuil ne doit être relevé.
- **Quota Claude :** non mesurable depuis la machine. Le dernier relevé du propriétaire était de 48 % consommé sur la
  semaine. Objectif : garder 20 % de réserve.

## 1. Chantiers

Format de chaque fiche : objectif · branche et commit · dernière action · résultats · tests · non intégré · prochaine
action · risques.

### A — Assistant et routage intelligent (mission V0.24 § 4)

- **Branche :** à créer (`v024-assistant`, depuis main).
- **Point de départ :** rc5 ; jeu 12 : 35/40, médiane 9,1 s, p95 25,4 s.
- **Prochaine action :**
  1. Geler le jeu n° 13.
  2. Comparer les modèles gpt-oss-20b, qwen3.6 et gpt-oss-120b sur des tâches représentatives.
  3. Étudier le choix de base et de modèle selon la complexité.
- **Risques :** charge GPU, en particulier avec le 120b (82 Gio).

### B — Documents et données (mission V0.24 § 5) — reprise de l'ancien B+F

- **Branche :** `v023-docs`, `~/experiments/fygo-v023-docs`, commit f7e14a3.
- **Fait :** OCR expérimental (RapidOCR torch CPU, bwrap, plafonds), désactivé par défaut (`[chat] documents_ocr`) ;
  ordre de lecture ; mesures. Tests v023 OK.
- **Non fait :**
  - essai de bout en bout dans Open WebUI ;
  - qualité OCR sur des documents de difficulté croissante ;
  - génération de fichiers téléchargeables ;
  - durcissement systemd (passé au chantier G).
- **Prochaine action :** essai réel des 8 formats et de l'OCR, puis production de fichiers (CSV, XLSX, DOCX, PDF, PPTX).

### C — Outils de données (mission V0.24 § 6) — reprise de l'ancien A

- **Branche :** `v023-outils`, `~/experiments/fygo-v023-outils`, commits b7426b4 (gel), 03045e9 et 0ef9d2a.
- **Fait :**
  - jeu `evals/outils_v023.json` **GELÉ**, SHA-256 0b00e41f… : 71 scénarios, dont 45 de données (4 multi-outils,
    5 comparaisons), 5 ambigus, 5 invalides, 8 sans outil et 8 pièges ;
  - données fictives, oracle indépendant (recoupé 45/45 avec le moteur) ;
  - harnais écrit, **non exécuté**.
- **Prochaine action :** exécuter le jeu gelé sur la stratégie « mixte », en essai, et rendre un verdict strict. Critères :
  bout en bout ≥ 95 %, bon outil ≥ 95 %, 0 chiffre inventé, 0 accès, 0 exécution.
- **Décision :** l'activation progressive est autorisée par le propriétaire si **tous** les critères sont tenus.

### D — Missions et architecture multi-agents résiliente (mission V0.24 § 7) — reprise de l'ancien C

- **Branche :** `v023-missions`, `~/experiments/fygo-v023-missions`, commit 0cd8eed (travail interrompu, **non validé**).
- **Fait :** outil `git_read` en lecture seule (guardian, dépôts autorisés dans fygo.toml), 11 tests OK.
- **Non fait :**
  - rejeu des 10 missions V0.22 (dont M04) ;
  - filtre de sortie « fygo » ;
  - 20 nouvelles missions ;
  - résilience (429, coupure, redémarrage, doublons).
- **Prochaine action :** valider `git_read` (tests d'évasion), corriger le filtre, puis rejouer les 10 missions.

### E — Identité et interface unifiée (mission V0.24 § 8) — reprise de l'ancien D+E

- **Branche :** `v023-identite`, `~/experiments/fygo-v023-identite`, commit cda94ed.
- **Fait :** pont chat → portail (`/portail`, code à usage unique, identité vérifiée) ; bases et missions par compte dans le
  portail ; 12 tests, désactivé sans `identity = "jwt"` et `ui.auth = "session"`.
- **Non fait :**
  - essai réel à deux comptes (Open WebUI d'essai) ;
  - tests d'usurpation et d'accès croisés ;
  - révocation ;
  - navigation commune.
- **Prochaine action :** essai à deux comptes, puis navigation commune.

### F — Observatoire et optimisation (mission V0.24 § 9) — reprise de l'ancien G

- **État :** non commencé (aucun fichier).
- **Prochaine action :** au plus 5 pistes argumentées, tirées des données existantes de l'Observatoire.

### G — Résilience et sécurité de la plateforme (mission V0.24 § 10) — reprise de l'ancien F

- **Fait :** audit de la ligne de commande rejoué sur le code fusionné : 369 commandes, 0 écriture
  (`~/experiments/fygo-v023-audit-res.json`). Secrets : 0 en V0.22. Garde thermique ajustée (intégration, fbd510e).
- **Non fait :** durcissement systemd testé unité par unité ; restauration réelle ; transactions interrompues ; nettoyage des
  orphelins.

### H — Parcours utilisateur et convergence V1.0 (coordinateur)

- **Branche :** `v023` (intégration).
- **Fait :**
  - compteurs d'usage dans la Surveillance (b5d5bd6) ;
  - parcours en 14 étapes et campagne de 14 jours (`docs/V023-PARCOURS-ET-CAMPAGNE-14J.md`) ;
  - relevé d'usage réel : 24 conversations, dont 3 sur 7 jours ; 0 fichier.
- **Non fait :** matrice de maturité, feuille de route V1.0, essais des parcours.
- **Limite connue :** les compteurs d'usage incluent le trafic de test sur la production. La campagne doit geler les tests
  sur la production.

## 2. Journal de reprise

| Date et heure | Évènement |
|---|---|
| 26/11 16 h 29 | Début de la V0.23. Fusion de `v022-rc1` ; XLSX et PPTX activés. 4 sous-agents lancés |
| 26/11 ≈ 18 h | Limite de 5 h atteinte : les 4 sous-agents sont arrêtés |
| 26/11 20 h 40 | Début de la mission V0.23/V0.24. Production saine, aucun orphelin. Travaux interrompus commités en « travail interrompu » (0cd8eed, 0ef9d2a). Tests des 4 branches OK |
