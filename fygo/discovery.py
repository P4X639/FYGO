"""FYGO Discovery : veille open source (GitHub + Hugging Face), notation et capitalisation.

Seuls des termes de recherche génériques sortent de la machine ; aucun contenu du projet.
Les descriptions récupérées sont des données non fiables : elles sont stockées et
notées par heuristique, jamais exécutées ni interprétées comme des instructions.
"""
from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request

from .memory import Memory
from .store import Store

PERMISSIVE = {"mit", "apache-2.0", "bsd-3-clause", "bsd-2-clause", "isc", "unlicense", "mpl-2.0"}
COPYLEFT = {"gpl-3.0", "agpl-3.0", "gpl-2.0", "lgpl-3.0"}


def _get(url: str, timeout: float = 20) -> object:
    req = urllib.request.Request(url, headers={"User-Agent": "fygo-os/0.1", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def score(stars: int, days_since_push: float, license_id: str) -> float:
    """0..1 : popularité (log), fraîcheur, licence compatible avec un usage commercial."""
    pop = min(1.0, math.log10(max(stars, 1)) / 5)            # 100k étoiles -> 1.0
    fresh = max(0.0, 1 - days_since_push / 365)              # rien depuis un an -> 0
    lic = 1.0 if license_id in PERMISSIVE else 0.4 if license_id in COPYLEFT else 0.2
    return round(0.4 * pop + 0.35 * fresh + 0.25 * lic, 3)


def github(query: str, n: int = 8) -> list[dict]:
    q = urllib.parse.urlencode({"q": query, "sort": "stars", "order": "desc", "per_page": n})
    out = []
    for it in _get(f"https://api.github.com/search/repositories?{q}").get("items", []):
        lic = ((it.get("license") or {}).get("spdx_id") or "").lower()
        days = (time.time() - time.mktime(time.strptime(it["pushed_at"], "%Y-%m-%dT%H:%M:%SZ"))) / 86400
        out.append({"source": "github", "name": it["full_name"], "url": it["html_url"],
                    "description": (it.get("description") or "")[:300], "stars": it["stargazers_count"],
                    "license": lic or "inconnue", "days_since_push": round(days),
                    "score": score(it["stargazers_count"], days, lic)})
    return out


def huggingface(query: str, n: int = 8) -> list[dict]:
    q = urllib.parse.urlencode({"search": query, "sort": "downloads", "limit": n})
    return [{"source": "huggingface", "name": it["id"], "url": f"https://huggingface.co/{it['id']}",
             "downloads": it.get("downloads", 0), "likes": it.get("likes", 0)}
            for it in _get(f"https://huggingface.co/api/models?{q}")]


def discover(query: str, store: Store, memory: Memory | None = None, n: int = 8, models: bool = False) -> list[dict]:
    found, errors = [], []
    for fn in ([github] + ([huggingface] if models else [])):
        try:
            found += fn(query, n)
        except Exception as e:
            errors.append(f"{fn.__name__}: {type(e).__name__}: {e}")
    found.sort(key=lambda r: -r.get("score", 0))
    store.event("discovery", {"query": query, "count": len(found), "errors": errors,
                              "top": [r["name"] for r in found[:5]]}, actor="discovery")
    if memory:
        for r in found[:5]:
            if r["source"] == "github" and not store.rows(     # un dépôt déjà noté n'est pas noté deux fois
                    "SELECT 1 FROM memories WHERE kind='discovery' AND json_extract(meta,'$.url')=? LIMIT 1", (r["url"],)):
                r["new"] = True
                memory.add("discovery", f"{r['name']} — {r['description']} (licence {r['license']}, "
                           f"{r['stars']} étoiles, score {r['score']}, requête « {query} »)", {"url": r["url"]})
    return found


def latest_release(repo: str) -> dict:
    """Publication la plus récente d'un dépôt GitHub, préversions comprises (llama.cpp ne publie ses
    constructions `bNNNNN` qu'en préversion) ; à défaut de publication, dernière étiquette."""
    rels = _get(f"https://api.github.com/repos/{repo}/releases?per_page=1")
    if rels:
        r = rels[0]
        return {"repo": repo, "tag": r.get("tag_name", ""), "date": (r.get("published_at") or "")[:10], "url": r.get("html_url", "")}
    tags = _get(f"https://api.github.com/repos/{repo}/tags?per_page=1")
    return {"repo": repo, "tag": tags[0]["name"] if tags else "", "date": "", "url": f"https://github.com/{repo}/tags"}


def watch(cfg, store: Store, memory: Memory | None = None, pause: float = 7.0) -> dict:
    """Veille planifiée : versions des briques suivies, nouveaux dépôts et modèles pour les requêtes
    de `[watch]`. Écrit un rapport daté dans `var/reports/` ; n'installe et ne modifie rien."""
    installed = dict(cfg.get("watch.installed", {}) or {})
    seen = {}
    for ev in store.rows("SELECT data FROM events WHERE kind='watch' ORDER BY id DESC LIMIT 1"):
        seen = json.loads(ev["data"]).get("releases", {})
    releases, errors, new_repos, models = {}, [], [], []
    for repo in cfg.get("watch.repos", []) or []:
        try:
            rel = latest_release(repo)
            rel["installed"] = installed.get(repo, "")
            rel["changed"] = bool(seen.get(repo)) and seen[repo] != rel["tag"]
            rel["behind"] = bool(rel["installed"]) and rel["installed"] != rel["tag"]
            releases[repo] = rel
        except Exception as e:
            errors.append(f"{repo}: {type(e).__name__}: {e}")
    for i, q in enumerate(cfg.get("watch.queries", []) or []):
        if i:
            time.sleep(pause)           # l'API de recherche GitHub sans compte : 10 requêtes par minute
        found = discover(q, store, memory, n=6)
        new_repos += [dict(r, query=q) for r in found if r.get("new")]
    for q in cfg.get("watch.model_queries", []) or []:
        try:
            known = {m for ev in store.rows("SELECT data FROM events WHERE kind='watch' ORDER BY id DESC LIMIT 30")
                     for m in json.loads(ev["data"]).get("models_seen", [])}
            models += [dict(m, query=q, new=m["name"] not in known) for m in huggingface(q, 8)]
        except Exception as e:
            errors.append(f"huggingface {q}: {type(e).__name__}: {e}")
    day = time.strftime("%Y-%m-%d")
    lines = [f"# Veille du {day}", "", "Produit par `fygo watch`. Rien n'a été installé ni modifié.", "", "## Versions des briques suivies", "",
             "| Dépôt | Dernière version | Date | Installée | À noter |", "|---|---|---|---|---|"]
    for repo, r in releases.items():
        note = "nouvelle version depuis la dernière veille" if r["changed"] else ("version installée différente" if r["behind"] else "")
        lines.append(f"| {repo} | {r['tag']} | {r['date']} | {r['installed'] or '—'} | {note} |")
    lines += ["", "## Dépôts vus pour la première fois", ""]
    lines += [f"- [{r['name']}]({r['url']}) — {r['description'][:140]} (licence {r['license']}, {r['stars']} étoiles, "
              f"score {r['score']}, requête « {r['query']} »)" for r in new_repos] or ["Aucun."]
    lines += ["", "## Modèles (Hugging Face, par téléchargements)", ""]
    lines += [f"- {'**nouveau** ' if m['new'] else ''}[{m['name']}]({m['url']}) — {m['downloads']} téléchargements (requête « {m['query']} »)"
              for m in models] or ["Aucune requête de modèles configurée."]
    if errors:
        lines += ["", "## Erreurs", ""] + [f"- {e}" for e in errors]
    out_dir = cfg.data_dir / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / f"veille-{day}.md"
    report.write_text("\n".join(lines) + "\n")
    summary = {"report": str(report), "releases": {k: v["tag"] for k, v in releases.items()},
               "changed": [k for k, v in releases.items() if v["changed"]], "behind": [k for k, v in releases.items() if v["behind"]],
               "new_repos": [r["name"] for r in new_repos], "models_seen": [m["name"] for m in models],
               "new_models": [m["name"] for m in models if m["new"]], "errors": errors}
    store.event("watch", summary, actor="discovery")
    return summary
