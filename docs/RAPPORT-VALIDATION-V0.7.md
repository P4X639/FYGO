# Rapport de validation — FYGO OS V0.7.0 (17/11/2026 ; publiée à 17 h)

**Publiée le 17/11 sur décision du propriétaire** : `__version__ = "0.7.0"`, étiquette annotée `v0.7.0` ; la version
précédente reste disponible (`v0.6.0`, retour : docs/ROLLBACK.md). Tout est local ; aucune API payante ; aucune protection du système modifiée ; aucun service exposé hors
127.0.0.1. Les preuves sont reproductibles : la commande ou le fichier de résultats est donné à chaque ligne.

Légende — **opérationnel** : exécuté en réel ici, avec les vrais modèles et services, de façon répétée ·
**expérimental** : fonctionne en réel, peu éprouvé (peu d'exécutions, pas d'usage humain prolongé) · **simulé** : démontré
avec un faux service, aucune fonction réelle derrière · **planifié** : conçu, pas développé.

## 0. Contrôles avant publication (17/11, 16 h 15 → 17 h)

| Contrôle | Résultat |
|---|---|
| Tests unitaires | 152 / 152 |
| FYGO Assistant par Open WebUI (catalogue, skill, pipeline, MCP, RAG cité, test de skill, journal, routage, refus, proposition) | 10 / 10 |
| FYGO RAG par Open WebUI, 31 questions | 28 / 28 exactes ; 3 / 3 abstentions attendues ; 41 / 41 liens fidèles ; 0 renvoi invalide ; 0 fuite (6 / 6) ; modèle choisi 3 / 3 ; plusieurs bases 3 / 3. Noyau seul : 27 / 28 (Mixture-of-Agents : « 65,8 % » au lieu de 65,1 %, erreur de lecture du modèle, non reproduite par l'interface) |
| Images par Open WebUI | 7 / 7 (carré PNG, paysage WebP, portrait JPEG avec modèle choisi, « non », 1000 × 777, mesure en cours, historique) |
| Compte administrateur | seul compte ; inscription fermée (403) ; mauvais mot de passe refusé ; jeton forgé refusé (401) ; révocation des sessions : jeton antérieur refusé (401), nouvelle connexion 200 ; jetons valables 4 semaines, clé de signature renouvelée à chaque redémarrage du conteneur ; mot de passe de 24 caractères (3 classes) |
| Secrets | 3 fichiers locaux en 600, ignorés par Git ; 0 secret dans tout l'historique Git ; aucun dépôt distant |
| Exposition réseau | services FYGO sur 127.0.0.1 seulement (8080, 8090, 8091, 8092, 8888) ; le seul port ouvert hors boucle locale (24800) appartient à un autre utilisateur, hors FYGO |
| Retour à la 0.6.0 | exercé dans un clone avec les données actuelles : 82 / 82 tests, bases RAG lisibles (aucun changement de schéma) |
| Sauvegarde complète | `scripts/fygo-snapshot.py` puis `--verify` : voir section 5 |

## 1. Validation du jour (17/11, après-midi)

| Domaine | Résultat | Preuve |
|---|---|---|
| Tests unitaires | 152 / 152 | `python3 -m unittest discover -s tests -t .` |
| Critères de livraison | 11 / 11 (dont version cohérente) | `python3 -m fygo release-check` |
| RAG par Open WebUI, 31 questions | 27 / 28 exactes par l'interface, 28 / 28 par le noyau ; 3 / 3 abstentions attendues ; 45 / 45 liens fidèles ; 0 renvoi invalide ; 0 fuite entre bases (6 / 6) ; modèle choisi servi 3 / 3 ; plusieurs bases 3 / 3 | `var/chat-validation.json` ; l'écart 27 / 28 : réponse juste écrite « Wikipédia » quand le barème attend « Wikipedia » (artefact de notation, non corrigé) |
| FYGO Assistant, 10 scénarios (catalogue, skill, pipeline, MCP, RAG, test de skill, journal, routage, refus, proposition) | 10 / 10, quatrième passage consécutif | `python3 -m chat.validate_assistant` |
| Robustesse (redémarrage, interruption et reprise, erreur d'outil) | 3 / 3 | `python3 -m chat.validate_resilience` (missions n°22, 23) |
| **Images depuis le chat**, par Open WebUI | 7 / 7 | `python3 -I chat/validate_images.py` → `var/images-validation.json` |
| Image affichée dans la conversation (navigateur réel) | image chargée 1216 × 832, lien « Télécharger » | captures `docs/img/chat/14-image-proposition.png`, `15-image-generee.png` |
| Consignes de forme retirées de la recherche | 140 / 140 avant et après ; question large 0 / 3 → 3 / 3 | `python3 -m chat.eval_form [--answers]` |
| Révocation des sessions Open WebUI | jeton exposé 200 → 401 | `python3 -I scripts/openwebui-revoke-sessions.py` |

### Images depuis le chat — détail (activées le 17/11 à la demande du propriétaire, ADR-059)

| Cas réel (Open WebUI → adaptateur → Guardian → stable-diffusion.cpp) | Résultat |
|---|---|
| Carré PNG | proposée en 4,4 s ; rien avant « oui » ; générée 1024 × 1024 en 34,1 s ; servie `image/png` ; second « oui » : rien de plus |
| Paysage WebP | 1216 × 832, 33,1 s, `image/webp` |
| Portrait JPEG, modèle choisi (`z-image-turbo`) | 832 × 1216, 33,1 s, `image/jpeg` |
| « non » à la proposition | rien généré |
| 1000 × 777 demandé | refusé à la proposition (multiples de 16), le modèle propose 992 × 768 ou 1008 × 784 ; rien généré |
| Mesure GPU en cours (unité `fygo-bench-*` active) | « Image non générée : mesure en cours sur le GPU » ; rien généré |
| Historique | dates, descriptions, modèles, liens signés ; aucun chemin interne ni secret |

Garde-fous : droit `media` du rôle `chat` = le seul outil `media_generate` (vérifié dans `fygo/guardian.py`) ; le modèle du
chat ne voit que `image_propose` ; confirmation explicite à chaque image, une proposition ne sert qu'une fois ; au « oui »,
contrôle d'admission (mémoire GPU libre et RAM ≥ besoin du modèle + 4 Gio, aucune mesure en cours, aucune autre
génération) ; exécution sous bwrap sans réseau ; lien signé, nom de fichier contrôlé (404 sinon) ; journal
`media_generated` (modèle, licence, graine, durée, empreinte). Cinq images générées depuis le chat : 25,9 à 34,1 s
(moyenne 31,8 s) ; mémoire GPU libre avant : 58 à 79 Gio sur 96.

## 2. État des fonctions

### Opérationnel
- Noyau : configuration, journal SQLite, routage mesuré des modèles locaux (llama-server, 3 modèles), budgets (0 €).
- RAG : 4 bases cloisonnées (148 documents, 7 352 extraits), recherche hybride + reclassement, réponses citées et
  contrôlées, liens vers les extraits ; inventaire des bases et documents.
- Skills (10, Agent Skills), pipelines (3), client MCP (`time`, `git`) et serveur MCP de FYGO.
- Contrôles indépendants des livrables de mission (bloquants) ; reclassement tracé (`--reclassify`).
- Supervision : dashboard lu sur le système (RAG, chat, missions et contrôles, ressources, version) ; version unique
  stable / développement / commit (dashboard, API, CLI, chat, MCP).
- Historique des conversations (Open WebUI) ; sauvegardes ; révocation des sessions.

### Expérimental
- FYGO Chat : RAG, aide, choix des bases (`@base`), sources « citées sur fournies » — validé en réel, peu d'usage humain.
- FYGO Assistant : catalogue, skills, pipelines, MCP, journal, routage expliqué, missions sur confirmation (unité systemd,
  reprise sur « oui »), **images sur confirmation** (activées aujourd'hui).
- Agents : rôles dynamiques, étapes parallèles, panel ; routage expliqué (`fygo plan`) ; modes d'orchestration.
- FYGO Creative : texte → image (z-image-turbo), texte → vidéo courte (Wan 2.1, qualité limitée) ; LoRA sur CPU.
- Consignes de forme retirées de la requête de recherche ; anonymisation (courriels, téléphones, IBAN ; pas les noms).

### Simulé
- Fournisseurs distants (OpenAI, Anthropic, Gemini, Mistral…) : `fygo/simprovider.py`, réponses « [SIMULATION] » ;
  aucun fournisseur réel branché. Coûts d'API : fictifs. Escalade vers un modèle distant : simulée.

### Planifié (docs/V0.8.md, ROADMAP)
- Cases à cocher de bases dans l'interface ; ajout de documents depuis le chat ; recherche Web depuis le chat.
- Images : retouche, image → image, agrandissement, déchargement des modèles LLM quand la mémoire manque.
- GraphRAG, QLoRA, surveillance thermique.

## 3. Limites connues
- La qualité des réponses dépend du modèle local : le choix d'outil de l'assistant et la forme des renvois varient
  (validations répétées : 10 / 10 sur quatre passages).
- Une question très large (« tous les modèles de ma base ») reçoit 6 extraits : réponse partielle ; préférer `@base`.
- Une génération d'image occupe le GPU environ 30 s ; une seule à la fois ; refus si une mesure tourne.
- Correction du rapport précédent : il annonçait 152 tests au commit `0405edb` ; recompté dans un clone de ce commit :
  **149**. Les 152 d'aujourd'hui incluent les 3 tests ajoutés pour les choix d'image et l'historique.

## 4. Décisions du propriétaire
1. Publication de la V0.7.0 : **faite** le 17/11.
2. Changer le mot de passe administrateur de FYGO Chat : conseillé (le mot de passe n'a pas fuité ; le jeton exposé est
   révoqué et refusé).
3. V0.8 : docs/V0.8.md (lots indépendants, décisions par lot).

## 5. Publication vérifiée (17/11, 16 h 36 → 16 h 45)

| Vérification | Résultat |
|---|---|
| Étiquette | `v0.7.0` annotée (`git cat-file -t` : tag) sur le commit `083ac74` ; `v0.6.0` conservée |
| `python3 -m fygo release-check` sur le commit étiqueté, arbre propre | tous les critères satisfaits ; critère 11 : « FYGO OS 0.7.0 (stable) · commit 083ac74 » |
| CLI `fygo version` · API `/api/version` et `/api/status` · adaptateur `/version` · serveur MCP `serverInfo` | 0.7.0 (stable) partout, canal `stable`, étiquette `v0.7.0` |
| Dashboard dans Firefox | « FYGO OS 0.7.0 (stable) · commit 083ac74 », plus aucune mention de 0.6.0 (capture `docs/img/dashboard-v0.7.0.png`) |
| Sauvegarde complète `~/backups/fygo-full-20261117-164023` (62 Mio, dossier 700, fichiers 600, hors Git) | `--verify` : 14 / 14 — empreintes, dépôt et étiquettes, intégrité et comptes des deux bases (4 bases RAG, 148 documents, 7 352 extraits ; 1 compte, 19 conversations), secrets restaurés en 600, `fygo kb list` et recherche RAG dans l'instance restaurée, unités systemd |

Après ce commit, `main` repasse en « 0.7.0 (stable) · Développement V0.8 » : c'est voulu (plan V0.8 commité ensuite).
