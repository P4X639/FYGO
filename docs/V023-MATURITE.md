# FYGO OS — matrice de maturité fonctionnelle (V0.23 / V0.24, état au 26/11/2026 21 h, mise à jour en fin de mission)

## Échelle

L'échelle est celle du propriétaire, mission V0.24 § 11.

| Code | Niveau | Signification |
|---|---|---|
| 0 | Non développée | aucun code |
| 1 | Simulée | fonctionne seulement contre un faux composant (fournisseur simulé, faux moteur) |
| 2 | Expérimentale | code réel, essais ponctuels, pas de critère de validation tenu |
| 3 | Développée mais désactivée | testée et souvent validée en essai, **désactivée en production** |
| 4 | Opérationnelle, insuffisamment testée | **active en production**, sans validation chiffrée récente ou sur un échantillon trop petit |
| 5 | Opérationnelle et validée | active, et validée contre des critères fixés à l'avance sur un jeu indépendant |
| 6 | Validée par l'usage réel | niveau 5, plus un usage réel du propriétaire attesté par les compteurs (campagne J6) |

**Aucune fonction n'est au niveau 6.** L'usage réel attesté est faible : 24 conversations au total, dont 3 sur les 7 derniers
jours, et 0 fichier joint par l'interface. La campagne de 14 jours (docs/V023-PARCOURS-ET-CAMPAGNE-14J.md) sert à le
mesurer.

## Matrice

### Socle (V0.1 à V0.8)

| Fonction | Niveau | Preuve | Limites | Travail restant pour la V1.0 | Priorité |
|---|---|---|---|---|---|
| Serveur de modèles local (llama.cpp Vulkan, routeur, sommeil, éviction LRU) | 5 | release-check ; `ubatch` 2048 sans erreur en 20 h ; changements de modèle mesurés (V0.22) | modèles chargés en VRAM partagée | — | — |
| Bases RAG multiples, recherche hybride et reclassement | 5 | jeux 10 à 12 ; fygo-docs réindexée (517/517 vecteurs) | choix automatique de base imparfait | chantier A (sélection des bases) | P1 |
| Citations contrôlées (`claims.verify`, renvois signés) | 5 | renvois justificatifs 26/40 avec rc5 (jeu 12) | renvoi juste mais contenu faux possible (X3) | — | P2 |
| Skills (catalogue, tests, droits) | 4 | 10 skills, `fygo skills test` | sélection automatique « expérimentale » | revalidation | P3 |
| Pipelines de pré et post-traitement | 4 | V0.2 | non revalidé depuis | — | P3 |
| Client et serveur MCP | 4 | V0.2, client officiel | non revalidé depuis | — | P3 |
| Guardian (rôles, risques, journal) | 5 | tests ; audit V0.22 | — | durcissement (chantier G) | P1 |
| Gestionnaire de budgets | 1 | fournisseur simulé, budget 0 € | aucun fournisseur réel (voulu) | — | hors V1.0 |
| Modes hybride, cloud et fournisseurs distants | 1 | `simprovider` | budget zéro | — | hors V1.0 |
| Adaptation LoRA | 2 | entraînement CPU réel (V0.2) | QLoRA et GPU non essayés | — | hors V1.0 |
| Evolution (`discovery-score`, `tools-by-role`) | 3 | « eligible », non promues | — | — | hors V1.0 |
| Dashboard `/dashboard` | 5 | release-check, critère 9 | — | intégrer à la navigation commune | P2 |
| FYGO Creative (image Z-Image, vidéo Wan) | 2 | essais ponctuels (V0.2) | qualité vidéo limitée | — | hors V1.0 |

### Assistant et chat

| Fonction | Niveau | Preuve | Limites | Travail restant pour la V1.0 | Priorité |
|---|---|---|---|---|---|
| Chat Open WebUI et adaptateur FYGO | 5 | en service depuis le 17/11 ; scénarios quotidiens 31/32 en essai, 22/24 sur la production | interface testée par l'API seulement en production | campagne J6 | P0 |
| Assistant palier 5 (rc5) | 5 | jeux 11 et 12 : 37,5 et 35/40, 0 vide, p95 ≤ 28,6 s, 8 critères | 1 refus injustifié par passage | chantier A (jeu 13, routage) | P0 |
| Garder chaud (gpt-oss-20b, 8 h → 22 h) | 5 | 0,04 s contre 6,3 s ; n'empêche pas le 120b | — | — | — |
| Recherche web sur demande (`/web`) | 4 | essais 6/6 et 11/11 ; capture : seule la requête part | usage réel : 1 recherche | campagne J6 | P1 |
| Documents joints TXT, MD, CSV, PDF, DOCX | 5 | 19/20 parcours (V0.22) ; renvois avec page et section | pas d'OCR | — | — |
| Documents XLSX et PPTX | 4 | activés le 26/11 ; essai réel feuille et diapositive | formules sans cache → « NaN » | chantier B | P1 |
| OCR (images, PDF numérisés) | 3 | RapidOCR CPU, bwrap (v023-docs, f7e14a3) | qualité non mesurée sur des documents difficiles | chantier B | P1 |
| Outils de données (stratégie mixte) | 3 | 97,8 % sur 46 (V0.22) ; jeu V0.23 de 71 scénarios gelé | « 0 chiffre inventé » à confirmer | chantier C, puis activation si les critères sont tenus | P0 |
| Production de fichiers téléchargeables (CSV, XLSX, DOCX, PDF, PPTX) | 0 | — | — | chantier B (étude) | P2 |
| Historique des conversations | 5 | fonction d'Open WebUI | par compte : Open WebUI | — | — |

### Missions et agents

| Fonction | Niveau | Preuve | Limites | Travail restant pour la V1.0 | Priorité |
|---|---|---|---|---|---|
| Missions depuis le chat (proposition, puis « oui ») | 4 | 10 missions V0.22 : 8 réellement réussies | ce taux est sous l'objectif de 90 % | chantier D | P0 |
| Données collées jointes et contrôle « entrées » | 4 | correctif fusionné (V0.22) ; M04 juste après correction | pas encore rejoué en production | chantier D | P0 |
| Reprise de mission interrompue | 4 | M08 (V0.22) ; mission n° 23 | 429, coupure réseau et doublons non testés | chantier D | P1 |
| Outil git en lecture seule | 2 | v023-missions, 11 tests | non validé | chantier D | P1 |
| Multi-agents (rôles, panel, étapes parallèles) | 2 | V0.2 | — | chantier D | P2 |

### Plateforme et sécurité

| Fonction | Niveau | Preuve | Limites | Travail restant pour la V1.0 | Priorité |
|---|---|---|---|---|---|
| Surveillance (contrôles, état « inconnu », bilan) | 5 | collecte toutes les 5 min ; « inconnu » si données insuffisantes | — | compteurs d'usage (candidat) | P1 |
| Observatoire IA (veille, synthèse) | 4 | minuteurs quotidiens, attente DNS | produit peu de recommandations exploitables | chantier F | P2 |
| Onglet Efficacité | 5 | lit le dernier `docs/V0*-EFFICACITE.json` | — | — | — |
| Identité par compte (jwt) et cloisonnement | 3 | lot G, 11 tests ; 7/7 en essai (V0.22) ; pont vers le portail (v023-identite) | **désactivée : tout compte Open WebUI est le propriétaire** | chantier E, puis accord | P0 |
| Navigation commune | 0 | étude J5 | — | chantier E | P1 |
| `--help` et consultations sans écriture | 5 | 369 commandes, 0 écriture (rejoué le 26/11) | — | — | — |
| Secrets absents des journaux | 5 | 0 sur 3,3 millions de lignes (V0.22) | — | à revérifier | P2 |
| Durcissement systemd | 2 | notes 9,2 à 9,4 ; proposition V0.22 | non testé unité par unité | chantier G | P1 |
| Sauvegarde complète et vérification | 5 | `fygo-snapshot` 14/14 à chaque mission | **restauration réelle jamais rejouée** | chantier G | P1 |
| Garde thermique des bancs | 5 | jamais déclenchée ; seuils CPU 95 °C et NVMe ajoutés | — | — | — |

## Écarts majeurs avec les ambitions initiales

Ambitions issues des directives V1.1 à V1.4, de FYGO Creative et du chat.

1. **Usage réel quasi absent.** Le produit est validé par des bancs, pas encore par l'usage (J6).
2. **Multi-utilisateur non sûr en l'état.** L'identité est désactivée, donc un second compte égale le propriétaire.
3. **Données et fichiers.** Il manque des outils fiables et activés, ainsi que la production de livrables téléchargeables.
4. **Missions.** 80 % de réussite réelle, contre 90 % visés. Aucun outil git, et une résilience aux pannes de fournisseur non
   testée.
5. **Ambitions V1.4 restées simulées ou expérimentales**, explicitement reportées après la V1.0 : fournisseurs distants,
   LoRA GPU, GraphRAG, Creative avancé.
