"""Version de FYGO OS : une seule source, relue à chaque appel (ADR-057).

- Numéros : `fygo/__init__.py` — `__version__` (dernière version **stable**, publiée) et `__development__` (version en
  cours de développement, non publiée). C'est le seul endroit où on les écrit.
- Publication : une étiquette Git `v<version>` sur le commit publié (`git tag -a v0.7.0 -m …`). Les anciennes étiquettes
  `fygo-os-v0.1` (0.5.0) et `fygo-os-v0.2-pre` (0.6.0) restent valables.
- Canal : « stable » si le commit en service porte l'étiquette de la version stable et que l'arbre est propre ;
  sinon « développement », avec le nombre de commits non publiés depuis la version stable.

Le fichier et Git sont relus à chaque appel : après un commit, une étiquette ou un changement de numéro, le dashboard,
l'API, le chat et le serveur MCP affichent la nouvelle valeur sans redémarrage ni second fichier à modifier.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT = Path(__file__).resolve().parent / "__init__.py"
LEGACY_TAGS = {"0.5.0": "fygo-os-v0.1", "0.6.0": "fygo-os-v0.2-pre"}


def _git(*args: str, root: Path | None = None) -> str | None:
    try:
        p = subprocess.run(["git", "-C", str(root or ROOT), *args], capture_output=True, text=True, timeout=5)
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def declared(root: Path | None = None) -> tuple[str, str | None]:
    """(version stable, version en développement) lues dans fygo/__init__.py au moment de l'appel."""
    text = ((root / "fygo" / "__init__.py") if root else INIT).read_text()
    stable = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.M)
    dev = re.search(r'^__development__\s*=\s*"([^"]*)"', text, re.M)
    return (stable.group(1) if stable else "0.0.0"), (dev.group(1) or None) if dev else None


def stable_tag(version: str, root: Path | None = None) -> str | None:
    for tag in (f"v{version}", LEGACY_TAGS.get(version)):
        if tag and _git("rev-parse", "-q", "--verify", f"refs/tags/{tag}", root=root):
            return tag
    return None


def info(root: Path | None = None) -> dict:
    stable, dev = declared(root)
    commit = _git("rev-parse", "--short", "HEAD", root=root)
    tag = stable_tag(stable, root)
    ahead = int(_git("rev-list", "--count", f"{tag}..HEAD", root=root) or 0) if tag and commit else None
    dirty = bool(_git("status", "--porcelain", "--untracked-files=no", root=root)) if commit else None
    at_release = bool(tag) and ahead == 0 and not dirty
    channel = "stable" if at_release else "développement"
    problems = []
    if not tag:
        problems.append(f"aucune étiquette Git pour la version stable {stable} (attendu : v{stable})")
    if channel == "développement" and not dev:
        problems.append("commits non publiés mais aucune version en développement déclarée (__development__)")
    label = f"FYGO OS {stable} (stable)"
    if channel == "développement":
        label += f" · Développement V{dev or '?'}"
        if ahead:
            label += f" — {ahead} commit{'s' if ahead > 1 else ''} non publié{'s' if ahead > 1 else ''}"
        if dirty:
            label += " — modifications non commitées"
    return {"stable": stable, "development": dev if channel == "développement" else None, "channel": channel, "stable_tag": tag,
            "commits_since_stable": ahead, "dirty": dirty, "commit": commit,
            "commit_date": _git("log", "-1", "--format=%cd", "--date=format:%Y-%m-%d %H:%M", root=root) if commit else None,
            "label": label + (f" · commit {commit}" if commit else ""), "problems": problems}
