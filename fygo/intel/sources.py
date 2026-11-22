"""Lot C — collecte des sources publiques approuvées : actualités (RSS/Atom), versions (flux Atom des releases GitHub),
innovations (recherche GitHub, réutilise discovery.py), modèles (API Hugging Face), publications (arXiv, Hugging Face
Daily Papers), actualités par SearXNG local.

Règles : seuls les hôtes des sources approuvées sont joints ; réponse limitée à 3 Mo ; XML avec déclarations d'entités
refusé ; tout texte reçu est une donnée non fiable (HTML retiré, longueur bornée, jamais exécuté ni suivi comme
instruction) ; pauses entre requêtes (arXiv : 3 s au moins, conditions de l'API) ; aucun terme de `search.deny_terms`
n'est envoyé ; rien n'est téléchargé d'autre que des métadonnées.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

UA = "fygo-os-veille/0.8 (veille locale, lecture seule)"
MAX_BYTES = 3 * 2**20
ATOM = "{http://www.w3.org/2005/Atom}"
KINDS = {"actualite": "Actualité", "publication": "Publication", "version": "Nouvelle version", "innovation": "Innovation technique",
         "modele": "Modèle"}

# Sources approuvées par défaut (vérifiées joignables le 17/11/2026, 23 h) ; modifiables dans les réglages de la veille.
DEFAULT_SOURCES = {
    "flux": [
        {"nom": "Hugging Face — blog", "url": "https://huggingface.co/blog/feed.xml", "type": "actualite", "nature": "annonce officielle"},
        {"nom": "PyTorch — blog", "url": "https://pytorch.org/blog/feed.xml", "type": "actualite", "nature": "annonce officielle"},
        {"nom": "AMD ROCm — blogs", "url": "https://rocm.blogs.amd.com/blog/atom.xml", "type": "actualite", "nature": "annonce officielle"},
        {"nom": "Google DeepMind — blog", "url": "https://deepmind.google/blog/rss.xml", "type": "actualite", "nature": "annonce officielle"},
        {"nom": "OpenAI — actualités", "url": "https://openai.com/news/rss.xml", "type": "actualite", "nature": "annonce officielle"},
        {"nom": "Google — IA", "url": "https://blog.google/technology/ai/rss/", "type": "actualite", "nature": "annonce officielle"},
        {"nom": "Mistral AI — actualités", "url": "https://mistral.ai/rss.xml", "type": "actualite", "nature": "annonce officielle"},
        {"nom": "GitHub — blog", "url": "https://github.blog/feed/", "type": "actualite", "nature": "annonce officielle"},
        {"nom": "MIT News — IA", "url": "https://news.mit.edu/rss/topic/artificial-intelligence2", "type": "actualite", "nature": "presse"},
        {"nom": "ActuIA", "url": "https://www.actuia.com/feed/", "type": "actualite", "nature": "presse"},
        {"nom": "Simon Willison", "url": "https://simonwillison.net/atom/everything/", "type": "actualite", "nature": "analyse indépendante"},
        {"nom": "Latent Space", "url": "https://www.latent.space/feed", "type": "actualite", "nature": "analyse indépendante"},
        {"nom": "EU AI Act — lettre", "url": "https://artificialintelligenceact.substack.com/feed", "type": "actualite", "nature": "réglementation"},
        {"nom": "CNIL", "url": "https://www.cnil.fr/fr/rss.xml", "type": "actualite", "nature": "réglementation"},
    ],
    "releases": ["ggml-org/llama.cpp", "leejet/stable-diffusion.cpp", "open-webui/open-webui", "ROCm/ROCm", "vllm-project/vllm",
                 "huggingface/transformers", "docling-project/docling", "microsoft/markitdown", "adbar/trafilatura",
                 "modelcontextprotocol/python-sdk", "searxng/searxng", "lemonade-sdk/lemonade", "ggml-org/whisper.cpp"],
    "github_queries": ["llm inference vulkan", "rocm gfx1151", "strix halo llm", "speculative decoding gguf", "rag reranker local",
                       "mcp server", "llm agent framework local", "quantization llm 4-bit",
                       # reprises de l'ancienne veille `fygo watch` (fygo.toml [watch]) pour ne rien perdre en la retirant
                       "llama.cpp server tools", "mcp server memory", "agent evaluation benchmark coding"],
    # tendances générales, puis nouveautés des quantificateurs reconnus (les nouveautés « tous auteurs » sont surtout du bruit)
    "hf_queries": [{"search": "gguf", "sort": "trendingScore"}, {"search": "", "sort": "trendingScore", "limit": 20},
                   {"author": "ggml-org", "sort": "createdAt"}, {"author": "unsloth", "search": "gguf", "sort": "createdAt"},
                   {"author": "bartowski", "sort": "createdAt"}, {"author": "lmstudio-community", "sort": "createdAt"},
                   # familles des modèles en service, par téléchargements (reprises de `fygo watch`)
                   {"search": "gguf qwen3", "sort": "downloads", "limit": 8}, {"search": "gguf gpt-oss", "sort": "downloads", "limit": 8}],
    "arxiv": ["abs:\"retrieval-augmented generation\"", "abs:\"LLM agents\"", "abs:quantization AND abs:\"large language model\"",
              "abs:\"speculative decoding\"", "abs:\"Model Context Protocol\""],
    "hf_daily_papers": True,
    "searxng_news": ["intelligence artificielle open source", "open-weight LLM release", "AI regulation Europe", "LLM benchmark"],
}

DOMAINS = {
    "modèles": r"\b(llm|model[es]?|modèles?|gguf|weights|poids|qwen|llama|mistral|gemma|gpt-oss|deepseek|phi-?\d|open-weight)\b",
    "recherche": r"\b(paper|arxiv|publication|research|recherche|study|étude|benchmark)\b",
    "agents": r"\b(agents?|agentic|tool[- ]use|function calling|multi-agent|orchestrat\w*)\b",
    "RAG": r"\b(rag|retrieval|récupération|embedding|reranker|rerank\w*|vector|vectoriel\w*|graphrag)\b",
    "multimodal": r"\b(multimodal|vision|image|vidéo|video|audio|speech|diffusion|tts|asr|whisper)\b",
    "open source": r"\b(open[- ]source|apache|mit license|licence libre|github|release)\b",
    "réglementation": r"\b(regulation|réglementation|ai act|cnil|rgpd|gdpr|law|loi|compliance|conformité)\b",
    "usages": r"\b(enterprise|entreprise|usage|adoption|productivity|productivité|education|santé|health)\b",
    "inférence": r"\b(inference|inférence|llama\.cpp|vllm|throughput|latency|latence|tokens?/s|kv[- ]cache|speculative|flash[- ]attention)\b",
    "quantification": r"\b(quantiz\w*|quantif\w*|q4_k|q8_0|mxfp4|int4|int8|fp8|gptq|awq|exl2|bitnet)\b",
    "MCP": r"\b(mcp|model context protocol)\b",
    "matériel AMD": r"\b(amd|rocm|hip|vulkan|radeon|strix|gfx1151|ryzen|npu)\b",
}
DOMAIN_RX = {k: re.compile(v, re.I) for k, v in DOMAINS.items()}


RELEASE_ASSETS = re.compile(r"\b(?:Website: |Attestation|macOS/iOS:|Linux: Ubuntu|Windows: Windows|Ubuntu x64 \()")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


class SourceError(Exception):
    pass


def clean(text: str, n: int = 1500) -> str:
    """Texte non fiable → texte brut borné (balises retirées, entités décodées, caractères de contrôle supprimés)."""
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text or "", flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", t)
    return re.sub(r"\s+", " ", t).strip()[:n]


def domains(text: str) -> list[str]:
    return [k for k, rx in DOMAIN_RX.items() if rx.search(text)]


def norm_url(url: str) -> str:
    u = urllib.parse.urlsplit(url.strip())
    host = u.netloc.lower().removeprefix("www.")
    q = urllib.parse.urlencode([(k, v) for k, v in urllib.parse.parse_qsl(u.query) if not k.lower().startswith(("utm_", "ref", "fbclid", "gclid"))])
    path = u.path.rstrip("/")
    m = re.match(r"/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?", path) if host.endswith("arxiv.org") else None
    if m:
        return f"arxiv:{m.group(1)}"
    return f"{host}{path}" + (f"?{q}" if q else "")


def fingerprint(title: str) -> str:
    words = [w for w in re.findall(r"[a-z0-9]+", clean(title).lower()) if len(w) > 2][:12]
    return hashlib.sha1(" ".join(sorted(words)).encode()).hexdigest()[:16]


def iso(value: str) -> str:
    if not value:
        return ""
    for parse in (lambda v: parsedate_to_datetime(v), lambda v: datetime.fromisoformat(v.replace("Z", "+00:00"))):
        try:
            d = parse(value.strip())
            return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (TypeError, ValueError, IndexError):
            continue
    return ""



def read_all(r, max_bytes: int) -> bytes:
    """Lit une réponse jusqu'à la fin, ou jusqu'à max_bytes + 1 octets. read(n) seul peut rendre moins de n octets
    (lecture partielle), ce qui tronquait des JSON et des flux XML (V0.14)."""
    chunks, total = [], 0
    while total <= max_bytes:
        c = r.read(min(2**20, max_bytes + 1 - total))
        if not c:
            break
        chunks.append(c)
        total += len(c)
    return b"".join(chunks)

class Fetcher:
    """HTTP en lecture seule vers les seuls hôtes approuvés ; rythme minimal par hôte."""

    def __init__(self, hosts: set[str], deny: list[str], pause: dict | None = None, timeout: float = 25):
        self.hosts, self.deny, self.timeout = {h.lower() for h in hosts}, [d.lower() for d in deny if d], timeout
        self.pause = {"export.arxiv.org": 3.2, "api.github.com": 7.0} | (pause or {})
        self.last: dict[str, float] = {}
        self.requests = 0
        self.retry_wait = 20.0

    def get(self, url: str, accept: str = "*/*", timeout: float | None = None) -> bytes:
        u = urllib.parse.urlsplit(url)
        host = u.netloc.lower()
        if u.scheme not in ("https", "http") or host not in self.hosts:
            raise SourceError(f"hôte non approuvé : {host}")
        if host != "127.0.0.1:8888" and u.scheme != "https":
            raise SourceError("https requis")
        if any(d in urllib.parse.unquote(url).lower() for d in self.deny):
            raise SourceError("terme interdit dans la requête (search.deny_terms)")
        wait = self.pause.get(host, 1.0) - (time.time() - self.last.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
        for attempt in (1, 2):
            try:
                with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                    data = read_all(r, MAX_BYTES)
                break
            except urllib.error.HTTPError as e:
                # limitation de débit du serveur (arXiv en particulier) : une seule nouvelle tentative, après le délai
                # demandé (Retry-After), borné à 60 s ; jamais de boucle
                hd = e.headers or {}
                # quota GitHub épuisé (403, x-ratelimit-remaining = 0) : attendre la réinitialisation si elle est proche (V0.14)
                gh_wait = None
                if e.code == 403 and host == "api.github.com" and hd.get("x-ratelimit-remaining") == "0":
                    try:
                        gh_wait = float(hd.get("x-ratelimit-reset", "")) - time.time() + 1
                    except ValueError:
                        gh_wait = None
                if attempt == 2 or (e.code not in (429, 503) and not (gh_wait is not None and 0 <= gh_wait <= 75)):
                    raise
                ra = hd.get("Retry-After", "")
                time.sleep(gh_wait if gh_wait is not None else min(60.0, float(ra)) if ra.strip().isdigit() else self.retry_wait)
            finally:
                self.last[host] = time.time()
                self.requests += 1
        if len(data) > MAX_BYTES:
            raise SourceError("réponse trop volumineuse (> 3 Mo)")
        return data

    def json(self, url: str):
        return json.loads(self.get(url, "application/json"))


def parse_feed(data: bytes) -> list[dict]:
    """RSS 2.0 ou Atom → [{title, url, summary, published}] ; XML à entités refusé."""
    if b"<!ENTITY" in data[:4096] or b"<!entity" in data[:4096]:
        raise SourceError("flux refusé : déclaration d'entités XML")
    root = ET.fromstring(data)
    out = []
    if root.tag == f"{ATOM}feed":
        for e in root.findall(f"{ATOM}entry"):
            link = next((l.get("href") for l in e.findall(f"{ATOM}link") if l.get("rel", "alternate") == "alternate"), None) \
                or (e.find(f"{ATOM}link").get("href") if e.find(f"{ATOM}link") is not None else "")
            body = e.findtext(f"{ATOM}summary") or e.findtext(f"{ATOM}content") or ""
            out.append({"title": clean(e.findtext(f"{ATOM}title") or "", 300), "url": link or "", "summary": clean(body),
                        "published": iso(e.findtext(f"{ATOM}published") or e.findtext(f"{ATOM}updated") or "")})
    else:
        for it in root.iter("item"):
            out.append({"title": clean(it.findtext("title") or "", 300), "url": (it.findtext("link") or "").strip(),
                        "summary": clean(it.findtext("description") or it.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or ""),
                        "published": iso(it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date") or "")})
    return [x for x in out if x["title"] and x["url"].startswith(("https://", "http://"))]


def item(kind: str, source: str, title: str, url: str, summary: str = "", published: str = "", **data) -> dict:
    return {"kind": kind, "source": source, "title": clean(title, 300), "url": url, "summary": clean(summary),
            "published": published, "uid": norm_url(url) if kind != "version" else f"release:{data.get('repo')}:{data.get('tag')}",
            "fp": fingerprint(title), "data": data}


# ---------- collecteurs : chacun renvoie une liste d'éléments, ou lève une exception (journalisée, sans bloquer les autres)

def c_feed(f: Fetcher, src: dict) -> list[dict]:
    return [item(src.get("type", "actualite"), src["nom"], e["title"], e["url"], e["summary"], e["published"], nature=src.get("nature"))
            for e in parse_feed(f.get(src["url"], "application/rss+xml, application/atom+xml, application/xml"))[:40]]


def c_releases(f: Fetcher, repo: str) -> list[dict]:
    out = []
    for e in parse_feed(f.get(f"https://github.com/{repo}/releases.atom", "application/atom+xml"))[:10]:
        tag = e["url"].rstrip("/").split("/")[-1]
        # notes de version : on garde le texte des changements, sans la liste des fichiers publiés ni les adresses
        e["summary"] = RELEASE_ASSETS.split(e["summary"], 1)[0].strip()
        e["summary"] = EMAIL.sub("[adresse]", e["summary"])
        out.append(item("version", f"GitHub · {repo}", f"{repo} {tag}" if repo.split("/")[-1].lower() not in e["title"].lower() else e["title"],
                        e["url"], e["summary"], e["published"], repo=repo, tag=tag, nature="publication officielle du projet"))
    return out


def c_github_search(f: Fetcher, query: str) -> list[dict]:
    from ..discovery import score
    q = urllib.parse.quote(f"{query} pushed:>{time.strftime('%Y-%m-%d', time.gmtime(time.time() - 120 * 86400))}")
    data = f.json(f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page=8")
    out = []
    for r in data.get("items", []):
        lic = ((r.get("license") or {}).get("spdx_id") or "").lower()
        days = (time.time() - datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00")).timestamp()) / 86400
        out.append(item("innovation", "GitHub · recherche", r["full_name"], r["html_url"], r.get("description") or "",
                        iso(r.get("created_at") or ""), repo=r["full_name"], stars=r.get("stargazers_count", 0), forks=r.get("forks_count", 0),
                        license=lic or "inconnue", pushed=r.get("pushed_at"), created=r.get("created_at"), archived=r.get("archived", False),
                        topics=r.get("topics", [])[:10], days_since_push=round(days, 1),
                        discovery_score=score(r.get("stargazers_count", 0), days, lic), query=query, nature="métadonnées du dépôt"))
    return out


def c_hf(f: Fetcher, q: dict) -> list[dict]:
    params = urllib.parse.urlencode({k: v for k, v in {"search": q.get("search", ""), "author": q.get("author", ""), "sort": q.get("sort", "trendingScore"),
                                                        "limit": q.get("limit", 15), "full": "false"}.items() if v != ""})
    out = []
    for m in f.json(f"https://huggingface.co/api/models?{params}"):
        mid = m.get("id") or m.get("modelId")
        tags = m.get("tags") or []
        lic = next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), "inconnue")
        out.append(item("modele", "Hugging Face", mid, f"https://huggingface.co/{mid}", " ".join(t for t in tags if ":" not in t)[:300],
                        iso(m.get("createdAt") or ""), model=mid, downloads=m.get("downloads", 0), likes=m.get("likes", 0),
                        license=lic, gguf="gguf" in [t.lower() for t in tags], pipeline=m.get("pipeline_tag"), query=q.get("search") or q.get("author"),
                        trending=m.get("trendingScore"), author=mid.split("/")[0], nature="métadonnées Hugging Face"))
    return out


def c_arxiv(f: Fetcher, query: str, n: int = 12) -> list[dict]:
    q = urllib.parse.quote(f"({query}) AND (cat:cs.CL OR cat:cs.LG OR cat:cs.AI OR cat:cs.IR)")
    root_items = parse_feed(f.get(f"https://export.arxiv.org/api/query?search_query={q}&sortBy=submittedDate&sortOrder=descending&max_results={n}",
                                  "application/atom+xml"))
    return [item("publication", "arXiv", e["title"], e["url"], e["summary"], e["published"], query=query, nature="prépublication (non relue)")
            for e in root_items]


ARXIV_CATS = "(cat:cs.CL OR cat:cs.LG OR cat:cs.AI OR cat:cs.IR)"


def _arxiv_terms(query: str) -> list[list[str]]:
    """Termes d'une requête arXiv (abs:"expression" ou abs:mot) → listes de mots, en minuscules."""
    return [(a or b).lower().split() for a, b in re.findall(r'abs:(?:"([^"]+)"|([^\s()]+))', query)]


def arxiv_match(query: str, text: str) -> float:
    """Part des termes de la requête présents dans le texte (mot ou son radical sans « s » final) ; arXiv lemmatise,
    on reste tolérant au pluriel."""
    t, terms = text.lower(), _arxiv_terms(query)
    ok = lambda w: w in t or (w.endswith("s") and w[:-1] in t)
    return sum(all(ok(w) for w in ws) for ws in terms) / len(terms) if terms else 0.0


def c_arxiv_group(f: Fetcher, queries: list[str], n_each: int = 12) -> list[dict]:
    """V0.15 : UNE requête arXiv pour toutes les recherches configurées, au lieu d'une par recherche. arXiv refuse
    (429, délais dépassés) les rafales de 5 requêtes du créneau de 6 h 15. Chaque prépublication est rattachée à la
    recherche dont elle contient le plus de termes."""
    q = urllib.parse.quote(f"({' OR '.join(f'({x})' for x in queries)}) AND {ARXIV_CATS}")
    entries = parse_feed(f.get(f"https://export.arxiv.org/api/query?search_query={q}&sortBy=submittedDate&sortOrder=descending"
                               f"&max_results={min(100, n_each * len(queries))}", "application/atom+xml", timeout=60))
    out = []
    for e in entries:
        text = f"{e['title']} {e['summary']}"
        best = max(queries, key=lambda x: arxiv_match(x, text))      # max : premier en cas d'égalité
        out.append(item("publication", "arXiv", e["title"], e["url"], e["summary"], e["published"], query=best,
                        nature="prépublication (non relue)", requete="groupée"))
    return out


def arxiv_jobs(queries: list[str]) -> list[tuple[str, callable]]:
    """Une ligne d'état par recherche (table `sources`, audit inchangé), mais une seule requête réseau partagée."""
    memo: dict = {}

    def job(f: Fetcher, q: str) -> list[dict]:
        if "r" not in memo:
            try:
                memo["r"] = c_arxiv_group(f, queries)
            except Exception as e:                                  # même échec pour toutes : une seule requête
                memo["r"] = e
        if isinstance(memo["r"], Exception):
            raise memo["r"]
        return [x for x in memo["r"] if x["data"]["query"] == q]
    return [(f"arxiv:{q}", (lambda q: lambda f: job(f, q))(q)) for q in queries]


def c_daily_papers(f: Fetcher) -> list[dict]:
    out = []
    for d in f.json("https://huggingface.co/api/daily_papers")[:40]:
        p = d.get("paper") or {}
        pid = p.get("id")
        if not pid:
            continue
        out.append(item("publication", "Hugging Face · Daily Papers", p.get("title") or d.get("title") or pid, f"https://arxiv.org/abs/{pid}",
                        p.get("summary") or "", iso(d.get("publishedAt") or p.get("publishedAt") or ""), upvotes=p.get("upvotes", 0),
                        nature="prépublication sélectionnée par la communauté"))
    return out


def c_searxng(f: Fetcher, base: str, query: str) -> list[dict]:
    data = f.json(f"{base.rstrip('/')}/search?{urllib.parse.urlencode({'q': query, 'format': 'json', 'categories': 'news', 'time_range': 'week'})}")
    return [item("actualite", f"SearXNG · {', '.join(r.get('engines') or [])[:40]}", r.get("title") or "", r.get("url") or "",
                 r.get("content") or "", iso(r.get("publishedDate") or ""), query=query, nature="agrégateur d'actualités")
            for r in (data.get("results") or [])[:12] if (r.get("url") or "").startswith("https://")]


def plan(sources: dict, searx: str) -> list[tuple[str, callable]]:
    """Liste ordonnée (nom de source, fonction(fetcher)) ; une source = une ligne d'état dans la table `sources`."""
    jobs = [(f"flux:{s['nom']}", (lambda s: lambda f: c_feed(f, s))(s)) for s in sources.get("flux", [])]
    jobs += [(f"releases:{r}", (lambda r: lambda f: c_releases(f, r))(r)) for r in sources.get("releases", [])]
    jobs += arxiv_jobs(list(sources.get("arxiv", [])))
    if sources.get("hf_daily_papers"):
        jobs.append(("hf:daily_papers", c_daily_papers))
    jobs += [(f"hf:{q.get('author') or ''}{'/' if q.get('author') else ''}{q.get('search') or '*'}/{q.get('sort')}", (lambda q: lambda f: c_hf(f, q))(q)) for q in sources.get("hf_queries", [])]
    jobs += [(f"github:{q}", (lambda q: lambda f: c_github_search(f, q))(q)) for q in sources.get("github_queries", [])]
    if searx:
        jobs += [(f"searxng:{q}", (lambda q: lambda f: c_searxng(f, searx, q))(q)) for q in sources.get("searxng_news", [])]
    return jobs


def hosts_of(sources: dict, searx: str) -> set[str]:
    h = {urllib.parse.urlsplit(s["url"]).netloc for s in sources.get("flux", [])}
    h |= {"github.com", "api.github.com", "huggingface.co", "export.arxiv.org"}
    if searx:
        h.add(urllib.parse.urlsplit(searx).netloc)
    return h
