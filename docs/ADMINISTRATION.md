# Administrer FYGO OS — procédures

Guide pratique des opérations courantes. Toutes les commandes se lancent depuis le dossier du projet
(`~/workspace/fygo-os`). Les blocs marqués `sh` ont été **exécutés tels quels** par `scripts/check-admin-guide.py` (date
et résultat : `var/admin-guide-check.json`) ; les blocs marqués `bash` (redémarrages, modifications de `fygo.toml`) sont
donnés sans avoir été exécutés par le vérificateur. Référence complète des commandes, générée depuis le code :
docs/REFERENCE-CLI.md.

## 1. Ajouter une nouvelle base documentaire (RAG)

Une base est un ensemble de documents indexés (recherche lexicale + sémantique, reclassement). Nom : minuscules,
chiffres, tirets, 40 caractères au plus. Formats : texte et Markdown (`.md`, `.txt`, `.rst`, `.csv`, `.json`, `.toml`…) lus
directement ; PDF, DOCX, XLSX, PPTX par le convertisseur isolé (`[ingest] converter_python`, sans réseau) ; PDF à
structure complexe : option `--quality` (Docling, s'il est installé).

**Procédure** — créer la base, l'alimenter, vérifier, interroger. Remplacer `essai-procedure` par le nom de la nouvelle
base et `docs/ROLLBACK.md` par ses propres fichiers (exemple exécuté tel quel par le vérificateur) :

```sh
python3 -m fygo kb create essai-procedure "Base d'essai du guide d'administration"
python3 -m fygo kb add essai-procedure docs/ROLLBACK.md --license "interne FYGO"
python3 -m fygo kb docs essai-procedure
python3 -m fygo kb search essai-procedure "revenir à la version 0.6.0" -k 2 --mode lexical --no-rerank
```

- `kb add BASE FICHIER…` accepte plusieurs fichiers ; `--license` et `--url` sont enregistrés avec chaque document et
  repris dans les sources citées. Un document déjà indexé et inchangé (même empreinte SHA-256) n'est pas réindexé ; s'il a
  changé, `kb add` le réindexe ; un document identique à un autre de la même base est signalé « doublon » et ignoré.
- `kb ask BASE "question"` répond avec sources (base `all` = toutes les bases).

**Retirer un document, supprimer une base** — à ne faire que si c'est voulu : **irréversible** dans l'index (les extraits
sont effacés de `var/fygo.db` ; les fichiers d'origine ne sont pas touchés ; restauration : sauvegarde, section 6). Ici, le
nettoyage de la base d'essai créée ci-dessus :

```sh
python3 -m fygo kb remove essai-procedure ROLLBACK.md
python3 -m fygo kb drop essai-procedure
```

La base est alors utilisable **aussitôt** dans FYGO Chat, **sans redémarrage ni modification de configuration**
(l'adaptateur relit la liste des bases à chaque requête) : `@ma-base votre question`, ou la recherche automatique de
FYGO RAG et de FYGO Assistant. Vérifier ce qui est indexé, depuis le chat : « Quels documents sont disponibles ? ».
Facultatif : donner une fiche (nom, description) à son entrée « FYGO RAG · ma-base » du sélecteur :
`python3 -I scripts/openwebui-models.py` (demande le mot de passe administrateur, sans écho).

### Facultatif — restreindre les bases visibles par un rôle (pas nécessaire pour ajouter une base)

À ne faire que pour **limiter** l'accès : par défaut le rôle `chat` voit toutes les bases. Section `[knowledge.access]`
de `fygo.toml` (« * » = toutes), puis redémarrage de l'adaptateur pour relire la configuration :

```bash
# fygo.toml — seulement pour restreindre
[knowledge.access]
chat = ["python-docs", "ma-base"]
```

`systemctl --user restart fygo-chat-adapter` — après cette modification de `fygo.toml` uniquement.

## 2. Modèles de langage

Les modèles locaux sont déclarés dans `fygo.toml`, section `[models."nom"]` (fichier GGUF dans `~/models`, contexte,
capacités, licence, source). Exemple réel : `[models."gpt-oss-20b"]`.

```sh
python3 -m fygo status
```

Ajouter un modèle : déposer le fichier `.gguf` dans `~/models`, ajouter sa section, puis :

```bash
systemctl --user restart fygo-llm            # recharge le registre du serveur de modèles
python3 -m fygo eval nom-du-modele           # mesure sa qualité : le routage s'appuie sur ces scores
python3 -m fygo autotune                     # facultatif : CPU / Vulkan / ROCm (long, hors bac à sable)
```

Le choix automatique des modèles s'appuie sur les scores mesurés (`fygo plan "demande"` explique un choix sans rien
exécuter). Les fournisseurs distants sont **simulés** (`sim-expert`) ; aucun fournisseur payant n'est branché.

## 3. Skills

Un skill est un dossier `skills/<nom>/` avec un `SKILL.md` (format Agent Skills), éventuellement un script et des cas de
test (`tests/cases.json`).

**Vérifier qu'un skill fonctionne** : `python3 -m fygo skills test NOM` exécute ses cas de test et indique, pour chacun,
réussi ou non (`"ok": true` quand tous passent). `skills list` montre les skills installés, leur version et leur état.
Depuis FYGO Chat, FYGO Assistant peut lancer les mêmes cas de test (outil `skill_test`).

```sh
python3 -m fygo skills list
python3 -m fygo skills test anonymisation
```

Activer ou désactiver : `python3 -m fygo skills enable NOM` / `disable NOM`. Appliquer à un texte :
`python3 -m fygo skills run NOM "texte"`. Les droits d'un skill sont contrôlés par Guardian (rôle `--role`).

## 4. Outils MCP

Les serveurs MCP externes sont déclarés dans `fygo.toml`, section `[mcp.servers.<nom>]` : `command`, `roles` autorisés,
`allow_tools` facultatif, `sandbox = "bwrap"` (isolation, sans réseau). Exemples réels : `time`, `git`.

```sh
python3 -m fygo mcp-client list
```

Après ajout d'un serveur : `python3 -m fygo mcp-client discover NOM` liste ses outils et enregistre leur description
(approuvée à la première découverte). Si le serveur modifie ensuite la description d'un outil, l'outil est **bloqué**
(risque d'injection) jusqu'à ce que le propriétaire la réapprouve : `python3 -m fygo mcp-client pin NOM`. Une description
qui contient des signaux d'injection est bloquée dans tous les cas. FYGO est aussi un serveur MCP : `python3 -m fygo mcp` (stdio).

## 5. Pipelines

Un pipeline est un fichier `pipelines/<nom>.toml` : prétraitement (`[[pre]]`), RAG (`[rag] kbs = […]`), modèle
(`[exec]`), post-traitement (`[[post]]`), validation (`[[validate]]`). Exemple réel : `pipelines/reponse-sourcee.toml`.

```sh
python3 -m fygo pipeline list
```

Exécuter : `python3 -m fygo pipeline run NOM "texte"` (ou `--file FICHIER`) ; choisir automatiquement :
`python3 -m fygo pipeline auto "texte"`.

## 6. Sauvegardes et retour arrière

```sh
python3 -m fygo backup
```

Sauvegarde de la base FYGO seule (rotation : `[backup] keep`). Sauvegarde **complète** (dépôt, bases RAG, conversations,
configuration, unités systemd, secrets locaux en 600 ; hors modèles) et sa vérification par restauration :

```bash
python3 -I scripts/fygo-snapshot.py                         # → ~/backups/fygo-full-AAAAMMJJ-HHMMSS/
python3 -I scripts/fygo-snapshot.py --verify ~/backups/fygo-full-…
```

Revenir à une version publiée (par exemple la 0.6.0) : docs/ROLLBACK.md.

## 7. Comptes utilisateurs de FYGO Chat

FYGO Chat (Open WebUI, http://127.0.0.1:8092) a aujourd'hui **un seul compte**, administrateur ; l'inscription est fermée.

- Changer le mot de passe : Open WebUI, Réglages → Compte. Le mot de passe de l'administrateur **n'est enregistré nulle
  part** : les commandes qui exigent l'autorité d'administrateur le demandent sans écho et ne le gardent que le temps de
  la commande (`var/openwebui/admin-credentials` ne sert plus qu'à proposer le courriel).
- Révoquer toutes les sessions du compte (jeton exposé, poste perdu) et vérifier le refus de l'ancien jeton :
  `python3 -I scripts/openwebui-revoke-sessions.py` (demande le mot de passe).

**Compte technique de test** — pour valider FYGO Chat par l'interface sans le mot de passe du propriétaire. Rôle
Open WebUI « user » (aucune administration), droit de lecture sur les seules entrées FYGO, mot de passe aléatoire dans
`var/openwebui/test-account` (600), valable 24 h :

```bash
python3 -I scripts/openwebui-test-account.py create    # propriétaire, dans son terminal : demande le mot de passe administrateur
python3 -I scripts/openwebui-test-account.py status
python3 -m chat.validate_v08                            # validations par Open WebUI avec ce compte (aussi chat.validate, chat.validate_images)
python3 -I scripts/openwebui-test-account.py close     # révocation, sans droit d'administrateur : conversations supprimées, mot de passe jeté, jetons invalidés
python3 -I scripts/openwebui-test-account.py delete    # propriétaire : suppression définitive des comptes essai-*@fygo.local et de leurs droits
```

`create` applique aussi les fiches du sélecteur (FYGO Assistant modèle par défaut et premier de la liste).
- Plusieurs comptes, chacun avec ses bases et ses outils : préparé, **non activé** — procédure et décisions :
  docs/MULTI-UTILISATEURS.md.

## 8. Version, état, diagnostic

```sh
python3 -m fygo version
python3 -m fygo release-check
```

`python3 -m fygo doctor` vérifie moteur, GPU, isolation et services (hors bac à sable). Supervision :
http://127.0.0.1:8090/dashboard. Publier une version : numéro dans `fygo/__init__.py`, section dans docs/CHANGELOG.md,
étiquette `git tag -a vX.Y.Z` (ADR-057).

## 9. Images depuis le chat

Droit `media` du rôle `chat` (`[guardian.roles]` de `fygo.toml`) ; génération seulement après « oui », contrôle de la
mémoire GPU au moment de générer. Désactiver : retirer `"media"` puis `systemctl --user restart fygo-chat-adapter`.
Détail : docs/CHAT.md section 12.
