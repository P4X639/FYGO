"""Version de FYGO OS : une seule source de vérité, les étiquettes Git, relues à chaque appel (ADR-057, révisé V0.16).

Quatre notions, jamais confondues :
- **version publiée** (stable) : la plus récente étiquette `vX.Y.Z` (ou ancienne étiquette `fygo-os-v0.1` /
  `fygo-os-v0.2-pre`) contenue dans le dépôt. Rien n'est écrit à la main : `fygo/__init__.py` n'est plus qu'un miroir
  contrôlé (`__version__` doit égaler cette étiquette, sinon un problème est signalé).
- **version en production** : la plus récente étiquette candidate `vNNN-rcN` (ex. `v015-rc2` → 0.15) contenue dans le
  commit **chargé par le processus** (noté à l'import de ce module, c'est-à-dire au démarrage du service), et non dans
  le HEAD du dépôt.
- **version candidate** : une étiquette `vNNN-rcN` plus récente que la production et pas encore fusionnée dans le dépôt.
- **synchronisation Git** : HEAD du dépôt, commit chargé, fichiers de code (`fygo/`, `chat/`) qui diffèrent entre les
  deux, arbre modifié ou non.

Origine (22/11) : `__development__ = "0.10"` était écrit à la main et n'a jamais été remis à jour après les fusions
V0.11 à V0.15 ; le portail affichait « Développement V0.10 » avec le HEAD du dépôt au lieu du commit en service.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT = Path(__file__).resolve().parent / "__init__.py"
LEGACY_TAGS = {"fygo-os-v0.1": "0.5.0", "fygo-os-v0.2-pre": "0.6.0"}
STABLE_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
RC_RE = re.compile(r"^v(\d)(\d+)-rc(\d+)$")              # v015-rc2 → (0, 15, 2) ; v09-rc1 → (0, 9, 1)
CODE_PATHS = ("fygo", "chat")


def _git(*args: str, root: Path | None = None) -> str | None:
    try:
        p = subprocess.run(["git", "-C", str(root or ROOT), *args], capture_output=True, text=True, timeout=5)
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


# Commit réellement chargé par CE processus : noté une fois, à l'import (au démarrage du service).
LOADED = _git("rev-parse", "--short", "HEAD")


def declared(root: Path | None = None) -> tuple[str, None]:
    """Miroir `__version__` de fygo/__init__.py (compatibilité). La version en développement n'est plus déclarée à la
    main : elle se déduit des étiquettes candidates."""
    text = ((root / "fygo" / "__init__.py") if root else INIT).read_text()
    m = re.search(r'^__version__\s*=\s*"([^"]+)"', text, re.M)
    return (m.group(1) if m else "0.0.0"), None


def _tags(ref: str, root: Path | None) -> list[str]:
    return (_git("tag", "--merged", ref, root=root) or "").split()


def stable_of(tags: list[str]) -> tuple[str | None, str | None]:
    best = None
    for t in tags:
        m = STABLE_RE.match(t)
        key = tuple(int(x) for x in m.groups()) if m else tuple(int(x) for x in LEGACY_TAGS[t].split(".")) if t in LEGACY_TAGS else None
        if key and (best is None or key > best[0]):
            best = (key, t)
    return (".".join(map(str, best[0])), best[1]) if best else (None, None)


def rc_key(tag: str) -> tuple[int, int, int] | None:
    m = RC_RE.match(tag)
    return tuple(int(x) for x in m.groups()) if m else None


def rc_version(tag: str) -> str:
    k = rc_key(tag)
    return f"{k[0]}.{k[1]}"


def latest_rc(tags: list[str]) -> str | None:
    rcs = [t for t in tags if rc_key(t)]
    return max(rcs, key=rc_key) if rcs else None


def stable_tag(version: str, root: Path | None = None) -> str | None:
    """Étiquette Git de la version publiée `version` (compatibilité)."""
    for tag in [f"v{version}"] + [t for t, v in LEGACY_TAGS.items() if v == version]:
        if _git("rev-parse", "-q", "--verify", f"refs/tags/{tag}", root=root):
            return tag
    return None


def _code_diff(a: str, b: str, root: Path | None) -> list[str] | None:
    out = _git("diff", "--name-only", a, b, "--", *CODE_PATHS, root=root)
    return None if out is None else [x for x in out.splitlines() if x]


def info(root: Path | None = None, loaded: str | None = None) -> dict:
    """État des versions. `loaded` : commit chargé par le processus (défaut : noté à l'import ; HEAD pour un autre
    dépôt passé en `root`)."""
    head = _git("rev-parse", "--short", "HEAD", root=root)
    loaded = loaded or (LOADED if root is None else head) or head
    head_tags = _tags("HEAD", root) if head else []
    stable, stag = stable_of(head_tags)
    mirror = declared(root)[0]
    problems = []
    if not stag:
        problems.append(f"aucune étiquette Git de version publiée (vX.Y.Z) ; fygo/__init__.py déclare {mirror}")
        stable = mirror
    elif mirror != stable:
        problems.append(f"fygo/__init__.py déclare {mirror} mais la dernière étiquette publiée est {stag} ({stable})")
    prod_tag = latest_rc(_tags(loaded, root)) if loaded else None
    newest = latest_rc((_git("tag", "--list", "v*-rc*", root=root) or "").split())
    cand = newest if newest and newest not in head_tags and (not prod_tag or rc_key(newest) > rc_key(prod_tag)) else None
    ahead = int(_git("rev-list", "--count", f"{stag}..HEAD", root=root) or 0) if stag and head else None
    dirty = bool(_git("status", "--porcelain", "--untracked-files=no", root=root)) if head else None
    not_loaded = _code_diff(loaded, "HEAD", root) if loaded and head and loaded != head else []
    since_prod = _code_diff(prod_tag, loaded, root) if prod_tag and loaded else None
    at_release = bool(stag) and ahead == 0 and not dirty
    channel = "stable" if at_release else "production" if prod_tag else "développement"
    prod = rc_version(prod_tag) if prod_tag else None

    if channel == "stable":
        label = f"FYGO OS {stable} (version publiée)"
    elif prod:
        label = f"FYGO OS {prod} en production ({prod_tag}) · dernière version publiée {stable}"
    else:
        label = f"FYGO OS {stable} (version publiée) · développement"
    label += f" · commit en service {loaded}" if loaded else ""
    if head and loaded and head != loaded:
        label += f" · dépôt {head} : " + (f"{len(not_loaded)} fichier(s) de code non chargé(s), redémarrage nécessaire"
                                          if not_loaded else "code identique (documentation seulement)")
    if since_prod:
        label += f" · {len(since_prod)} fichier(s) de code modifié(s) depuis {prod_tag}"
    if dirty:
        label += " · modifications non commitées"
    if cand:
        label += f" · candidate {rc_version(cand)} ({cand}) non fusionnée"
    return {"stable": stable, "stable_tag": stag, "channel": channel,
            "production": prod, "production_tag": prod_tag,
            "development": rc_version(cand) if cand else None, "candidate_tag": cand,
            "commit": loaded, "head": head,
            "commit_date": _git("log", "-1", "--format=%cd", "--date=format:%Y-%m-%d %H:%M", loaded or "HEAD", root=root) if head else None,
            "commits_since_stable": ahead, "dirty": dirty,
            "code_non_charge": not_loaded, "code_depuis_production": since_prod,
            "label": label, "problems": problems,
            "source": "étiquettes Git (vX.Y.Z publiées, vNNN-rcN candidates) ; commit chargé noté au démarrage du processus"}
