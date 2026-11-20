# FYGO OS V0.10 — architecture proposée (branche `v010`, NON déployée)

Base : release candidate V0.9 (`v09-rc1`). La production reste en V0.8 (main 95a778a). Ce document décrit ce que la V0.10
ajoute et comment chaque ajout s'insère dans l'existant. **Aucun nouveau service, aucune nouvelle dépendance tierce,
aucun nouveau modèle téléchargé.** Toutes les nouveautés sont désactivées par défaut ou n'ont d'effet que sur demande.

## 1. Vue d'ensemble

```
             Open WebUI (:8092)                 fygo-ui (:8090) — portail, console des missions, documents, labo
                  │                                   │
        adaptateur de chat (:8091)                    ├── /api/portal ── registre fygo/services.toml (49 services)
   ┌──────────────┴──────────────┐                    │      └── V0.10 : chaque lien « page » réellement demandé à
   │ Assistant (outils)          │                    │          l'instance, section (#ancre) vérifiée
   │  + V0.10 expérimental :     │                    ├── /api/missions/… ── V0.10 : estimation, suspension,
   │   CLARIFY  WIDEN  CITE_REPAIR│                    │      notifications, livrables, reprise contrôlée
   │   media_edit  mission_pause │                    │
   └──────────────┬──────────────┘                    │
                  │                                   │
             Guardian ── rôles, permissions, filtre de fuite ── V0.10 : Web coupé si la mission a des données locales
                  │                                       registre d'idempotence des outils (fygo/idempotence.py)
     ┌────────────┼──────────────┬─────────────────┬──────────────────┐
  Knowledge    Missions       Creative          Data (fygo data)    llama-server (:8080, routeur)
  (RAG,        (agents,       (sd-cli Vulkan,   (CSV/XLSX, stdlib,  gpt-oss-20b, qwen3.6-35b-a3b,
   6 bases)     reprise)       bwrap sans        rapport tracé)      gpt-oss-120b, embed, rerank
                               réseau) + V0.10
                               édition d'images
```

## 2. Ajouts de la V0.10 et leur place

| Domaine | Ajout | Où | Activation |
|---|---|---|---|
| Assistant | Demande de précision quand la question n'a pas de sujet | `chat/clarify.py`, appelé au début de `AssistantExp.answer` | `FYGO_CHAT_CLARIFY=1` (essai) |
| Assistant | Élargissement automatique de `kb_search` vers les autres bases (seuils étalonnés sur le jeu de développement) | `chat/experimental.py` (`widen_pick`, `_widen`) | `FYGO_CHAT_WIDEN=1` |
| Assistant | Réparation des renvois mal écrits, seulement vers un extrait réellement reçu et sans ambiguïté | `chat/experimental.py` (`received_cites`, `fix_cites`) | `FYGO_CHAT_CITE_REPAIR=1` |
| Assistant | Outils `media_edit` (modifier l'image précédente) et `mission_pause` | `chat/tools.py` | `[creative.edit] chat`, `[chat] outil_suspension` (faux) |
| Missions | Registre d'idempotence, déduplication des actions déjà faites, décision explicite sur une action interrompue | `fygo/idempotence.py`, `fygo/agents.py` | toujours (comportement plus strict) |
| Missions | Suspension entre deux étapes, estimation avant lancement, livrables, notification locale de fin | `fygo/agents.py`, `fygo/missionestim.py`, `fygo/webmissions.py`, `fygo/missions.html` | permission `missions.suspendre` (mode session) |
| Sécurité | Une mission qui a reçu `--data` n'a plus accès au Web | `fygo/guardian.py` | toujours ; `[guardian] net_avec_donnees` pour l'autoriser |
| Creative | Édition d'images (inpainting, variante, outpainting, agrandissement), versions v0…vN, original en lecture seule, page avant/après | `fygo/creative_edit.py`, `fygo/creative.py` | commande `fygo creative edit` |
| Données | Lecteur XLSX en bibliothèque standard, rapport avec journal de calcul (voir docs/DATA-V010.md) | `fygo/dataset.py` et suivants | commande `fygo data` |
| Portail | Douze catégories d'usage, champs `usages` et `ressources`, recherche par usage, liens et sections vérifiés | `fygo/portal.py`, `fygo/portal.html`, `fygo/services.toml` | immédiat après fusion |

## 3. Principes conservés

- **Le portail reste extensible par déclaration** : une entrée `[[service]]` (ou un fichier `fygo/services.d/*.toml`)
  suffit ; le code de la page ne change pas. Une fonction prévue n'a pas d'adresse et s'affiche « Prévu ».
- **Les permissions restent côté serveur** : Guardian pour les outils, `webauth` pour fygo-ui. L'interface n'est
  jamais la seule barrière (vérifié par les tests du chantier 8, docs/V010-SECURITY.md).
- **Rien n'est déployé par l'agent** : chaque fonction expérimentale est derrière un drapeau, et le plan de
  déploiement (docs/V010-DEPLOYMENT.md) les active une à une, avec mesure et retour arrière.
- **Un seul banc GPU à la fois** : verrou `~/experiments/.gpu-bench.lock`, respecté par les trois chantiers parallèles.

## 4. Ressources (mesurées)

| Composant | Mémoire | Latence | Source |
|---|---|---|---|
| gpt-oss-20b | 11,6 Gio GPU | 72–76 jetons/s ; premier jeton 0,09 s | LABO-MODELES.md |
| qwen3.6-35b-a3b | 20,9 Gio GPU | 58–61 jetons/s | LABO-MODELES.md |
| gpt-oss-120b | ≈ 60 Gio GPU | 51 jetons/s ; chargement 21 s | LABO-MODELES.md |
| Édition d'image (sd-cli) | +4 à 5 Gio VRAM, +6 Gio GTT | 18 à 44 s par opération | CREATIVE-EDITION.md |
| Élargissement de recherche | deux recherches de plus par `kb_search` | voir V010-BENCHMARKS.md | V010-BENCHMARKS.md |

## 5. Pistes d'architecture mesurées mais non intégrées

- **Décodage spéculatif par n-grammes** (`--spec-type ngram-simple`, déjà dans le llama.cpp installé) : +13 à +41 % de
  débit sur les réponses documentaires, 0 % en conversation. Mesuré sur une instance isolée (docs/V010-BENCHMARKS.md § 4).
  Intégration possible : une option par modèle dans `[llm_server]`, qui demande un redémarrage de fygo-llm. **Décision du
  propriétaire.**
- Réduction du cache d'invites (`--cache-ram`), mise en veille plus longue : mesurées en V0.9 (ARCHITECTURE-V09.md),
  toujours en attente.
