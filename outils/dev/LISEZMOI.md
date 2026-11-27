# Outils de reprise et d'exploitation du développement (versionnés depuis L0, 27/11/2026)

| Fichier | Rôle | Installé dans |
|---|---|---|
| `fygo-boite` | boîte d'instructions du propriétaire : `deposer`, `accepter`, `etape`, `terminer`, `reconcilier`… (`docs/V026-BOITE-INSTRUCTIONS.md`) | `~/.local/bin/` |
| `claude-ntfy` | notifications ntfy : `mission debut` / `fin`, `status`, `on` / `off`, crochets | `~/.local/bin/` |
| `claude-hooks.json` | copie de référence de la section `hooks` de `~/.claude/settings.json` (Claude Code seulement) | — |

**Aucun secret ici.** Le canal ntfy est lu dans `~/.local/share/claude-ntfy/config`, qui n'est **pas versionné** :

```
NTFY_TOPIC="…"
```

Droits 600. Sans ce fichier, rien n'est envoyé ; l'évènement reste journalisé.

**Installation ou restauration :**

```
install -m 755 outils/dev/fygo-boite outils/dev/claude-ntfy ~/.local/bin/
umask 077; printf 'NTFY_TOPIC="%s"\n' "<canal fourni par le propriétaire>" > ~/.local/share/claude-ntfy/config
fygo-boite reconcilier ; claude-ntfy status
```

**Crochets Claude Code :** recopier la section `hooks` de `claude-hooks.json` dans `~/.claude/settings.json`, ou utiliser
les commandes d'installation de `fygo-boite`. C'est un réglage de l'outil, à faire par le propriétaire ou avec son accord.
Les autres agents (Codex, Gemini CLI, humain) utilisent les mêmes commandes **à la main** : les crochets ne sont qu'un
confort.

**Retour arrière :** copies d'avant L0 dans `~/backups/outils-avant-l0/`.

**Règle :** toute modification se fait ici, puis est réinstallée par `install`. Ne jamais éditer seulement la copie de
`~/.local/bin`.
