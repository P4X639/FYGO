"""FYGO Discovery : veille open source (GitHub + Hugging Face), notation et capitalisation.

Seuls des termes de recherche génériques sortent de la machine ; aucun contenu du projet.
Les descriptions récupérées sont des données non fiables : elles sont stockées et
notées par heuristique, jamais exécutées ni interprétées comme des instructions.
"""
from __future__ import annotations

import json
import math
import time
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
            if r["source"] == "github":
                memory.add("discovery", f"{r['name']} — {r['description']} (licence {r['license']}, "
                           f"{r['stars']} étoiles, score {r['score']}, requête « {query} »)", {"url": r["url"]})
    return found
