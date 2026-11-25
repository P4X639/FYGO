"""V0.13 — Observatoire IA : quatre sections (GitHub émergents, évolutions des IA, classements, tarifs), branchées sur la
veille existante (var/intel.db, table `sources` pour l'état des sources, `journal` pour les erreurs, analyseurs et
nettoyage de `sources.py`).

Principes (docs/V013-OBSERVATOIRE.md) :
- collecte déterministe, sans LLM : API publiques (GitHub sans jeton, Hugging Face, OpenRouter) et fichiers officiels
  lisibles par programme ; cache disque avec en-têtes conditionnels (ETag / Last-Modified) ; quotas GitHub respectés ;
- chaque donnée est un enregistrement daté et versionné (`obs_records`) : source, URL directe, date de publication si
  connue, première collecte, dernière vérification, niveau de confiance, état de validité, identifiant de version ;
  une nouvelle ligne seulement quand le contenu suivi change (déduplication et historique) ;
- en cas d'échec, le dernier résultat valide reste affiché avec son ancienneté ;
- une valeur absente vaut None, jamais 0 ; un calcul impossible renvoie None avec la raison ;
- tout texte reçu est une donnée non fiable : nettoyé (balises retirées, longueur bornée), liens filtrés (http/https).
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import obs_analyse as A
from .db import IntelDB
from .sources import UA, SourceError, clean, fingerprint, iso, norm_url, parse_feed, read_all

SCHEMA = """
CREATE TABLE IF NOT EXISTS obs_records(
  id INTEGER PRIMARY KEY, section TEXT NOT NULL, key TEXT NOT NULL, sha TEXT NOT NULL, first_seen REAL NOT NULL,
  last_seen REAL NOT NULL, verified REAL NOT NULL, published TEXT NOT NULL DEFAULT '', source TEXT NOT NULL, url TEXT NOT NULL,
  confidence TEXT NOT NULL, validity TEXT NOT NULL DEFAULT 'valide', version TEXT NOT NULL DEFAULT '', data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS obs_rec_key ON obs_records(section, key, id);
CREATE TABLE IF NOT EXISTS obs_http(url TEXT PRIMARY KEY, etag TEXT, last_modified TEXT, body BLOB, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS obs_events(
  key TEXT PRIMARY KEY, ts REAL NOT NULL, section TEXT NOT NULL, level TEXT NOT NULL, title TEXT NOT NULL, url TEXT NOT NULL,
  data TEXT NOT NULL DEFAULT '{}', notified INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS obs_collects(
  id INTEGER PRIMARY KEY, started REAL NOT NULL, ended REAL, sections TEXT NOT NULL, status TEXT NOT NULL,
  requests INTEGER NOT NULL DEFAULT 0, cached INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0,
  records TEXT NOT NULL DEFAULT '{}', errors TEXT NOT NULL DEFAULT '[]', diagnostic TEXT NOT NULL DEFAULT '{}');
"""
DAY = 86400.0
SECTIONS = {"github": "GitHub — projets émergents", "modeles": "Évolutions des IA", "benchmarks": "Classements et benchmarks",
            "tarifs": "Tarifs"}
# fréquence proposée (jours) ; une section est « ancienne » au-delà de 2 périodes sans collecte réussie
FREQUENCY = {"github": 1, "modeles": 1, "benchmarks": 7, "tarifs": 1}
HOSTS = {"api.github.com", "huggingface.co", "datasets-server.huggingface.co", "openrouter.ai", "raw.githubusercontent.com"}
MAX_BYTES = 3 * 2**20
PAUSE = {"api.github.com/search": 7.0, "api.github.com": 1.0}       # recherche GitHub sans jeton : 10 requêtes / minute
GH_RESERVE = {"core": 5, "search": 1}                                # on s'arrête avant d'épuiser le quota
INSTANTANE_TOLERANCE = 3 * 3600.0                                    # V0.18 : aléa du minuteur (10 min) + durée de collecte
GH_WAIT_MAX = 75                                                     # attente maximale d'une réinitialisation proche (s)

CONF_HIGH, CONF_MED = "élevée", "moyenne"


def safe_url(u) -> str:
    """Lien externe affichable : http ou https avec un hôte, sans caractères de contrôle ni guillemets ; sinon chaîne vide."""
    if not isinstance(u, str):
        return ""
    u = u.strip()
    if not u or re.search(r"[\x00-\x20\"'<>`\\]", u):
        return ""
    p = urllib.parse.urlsplit(u)
    return u if p.scheme in ("http", "https") and p.netloc else ""


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def day_fr(ts: float) -> str:
    return time.strftime("%d/%m", time.localtime(ts))


# ---------------------------------------------------------------- HTTP : cache conditionnel, hôtes approuvés, quotas

def _urllib(url: str, headers: dict, timeout: float, max_bytes: int):
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, read_all(r, max_bytes)
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, b""


class Http:
    """Lecture seule. `transport(url, headers, timeout, max_bytes) -> (statut, en-têtes, corps)` est remplaçable (tests)."""

    def __init__(self, db: IntelDB, hosts: set[str] | None = None, transport=None, pause: dict | None = None,
                 timeout: float = 25, clock=time.time, sleep=time.sleep):
        self.db, self.hosts, self.transport = db, set(hosts or HOSTS), transport or _urllib
        self.pause = PAUSE if pause is None else pause
        self.timeout, self.clock, self.sleep = timeout, clock, sleep
        self.last: dict[str, float] = {}
        self.quota: dict[str, tuple[int, float]] = {}
        self.requests = self.cached = self.bytes = 0

    def get(self, url: str, accept: str = "application/json", max_bytes: int = MAX_BYTES, _retry: bool = True) -> tuple[bytes, dict]:
        u = urllib.parse.urlsplit(url)
        host = u.netloc.lower()
        if u.scheme != "https" or host not in self.hosts:
            raise SourceError(f"hôte non approuvé ou non https : {host}")
        lane = f"{host}/search" if host == "api.github.com" and u.path.startswith("/search") else host
        if host == "api.github.com":
            res = "search" if lane.endswith("/search") else "core"
            left, reset = self.quota.get(res, (None, 0))
            if left is not None and left <= GH_RESERVE[res] and 0 < reset - self.clock() <= GH_WAIT_MAX:
                self.sleep(reset - self.clock() + 1)     # fenêtre de recherche d'une minute : attendre plutôt qu'abandonner
                self.quota.pop(res, None)
            elif left is not None and left <= GH_RESERVE[res] and reset > self.clock():
                raise SourceError(f"quota GitHub « {res} » presque épuisé ({left} restantes) ; reprise après "
                                  f"{time.strftime('%H:%M', time.localtime(reset))}")
        wait = self.pause.get(lane, 0) - (self.clock() - self.last.get(lane, 0))
        if wait > 0:
            self.sleep(wait)
        headers = {"User-Agent": UA.replace("0.8", "0.13"), "Accept": accept}
        old = self.db.one("SELECT etag, last_modified, body FROM obs_http WHERE url=?", (url,))
        if old and old["etag"]:
            headers["If-None-Match"] = old["etag"]
        elif old and old["last_modified"]:
            headers["If-Modified-Since"] = old["last_modified"]
        status, h, body = self.transport(url, headers, self.timeout, max_bytes)
        self.last[lane] = self.clock()
        self.requests += 1
        if host == "api.github.com" and "x-ratelimit-remaining" in h:
            try:
                self.quota[h.get("x-ratelimit-resource", "core")] = (int(h["x-ratelimit-remaining"]), float(h.get("x-ratelimit-reset", 0)))
            except ValueError:
                pass
        if host == "api.github.com" and status in (403, 429) and h.get("x-ratelimit-remaining") == "0" and _retry:
            delay = _num(h.get("x-ratelimit-reset", 0)) - self.clock() if h.get("x-ratelimit-reset") else _num(h.get("retry-after"))
            if delay is not None and 0 <= delay <= GH_WAIT_MAX:        # quota épuisé, réinitialisation proche : une seule reprise
                self.sleep(delay + 1)
                self.quota.pop(h.get("x-ratelimit-resource", "core"), None)
                return self.get(url, accept, max_bytes, _retry=False)
        if status == 304 and old:
            self.cached += 1
            return bytes(old["body"]), h
        if status != 200:
            raise SourceError(f"HTTP {status} pour {host}{u.path[:80]}")
        if len(body) > max_bytes:
            raise SourceError(f"réponse trop volumineuse (> {max_bytes // 2**20} Mo)")
        announced = h.get("content-length")
        if announced and announced.isdigit() and not h.get("content-encoding") and int(announced) != len(body):
            raise SourceError(f"réponse incomplète ({len(body)} octets sur {announced}) pour {host}{u.path[:80]}")
        self.bytes += len(body)
        if h.get("etag") or h.get("last-modified"):
            self.db.execute("INSERT INTO obs_http(url, etag, last_modified, body, ts) VALUES(?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET "
                            "etag=excluded.etag, last_modified=excluded.last_modified, body=excluded.body, ts=excluded.ts",
                            (url, h.get("etag"), h.get("last-modified"), body, self.clock()))
        return body, h

    def json(self, url: str, max_bytes: int = MAX_BYTES):
        body, h = self.get(url, "application/json", max_bytes)
        try:
            return json.loads(body), h
        except ValueError:        # corps illisible : purgé du cache (jamais resservi via l'ETag), puis une seule relecture complète
            self.db.execute("DELETE FROM obs_http WHERE url=?", (url,))
        body, h = self.get(url, "application/json", max_bytes)
        try:
            return json.loads(body), h
        except ValueError as e:
            self.db.execute("DELETE FROM obs_http WHERE url=?", (url,))
            raise SourceError(f"JSON illisible pour {urllib.parse.urlsplit(url).netloc} : {str(e)[:80]}") from e


def link_count(h: dict, fallback: int) -> int:
    """Nombre total d'éléments d'une liste GitHub demandée avec per_page=1 : numéro de la dernière page (en-tête Link)."""
    m = re.search(r'[?&]page=(\d+)[^>]*>;\s*rel="last"', h.get("link", ""))
    return int(m.group(1)) if m else fallback


# ---------------------------------------------------------------- registres

GH_DOMAINS = {   # domaine affiché → (requête de recherche des émergents, motif de classement)
    "LLM": ("topic:llm", r"\b(llm|large language model|language model|gpt|chatbot)\b"),
    "agents": ("topic:ai-agents", r"\b(agents?|agentic|multi-agent|autonomous)\b"),
    "RAG": ("topic:rag", r"\b(rag|retrieval|graphrag|vector (db|database|search)|embedding)\b"),
    "MCP": ("topic:mcp", r"\b(mcp|model context protocol)\b"),
    "inférence": ("topic:llm-inference", r"\b(inference|serving|llama\.cpp|vllm|gguf|runtime)\b"),
    "quantification": ("topic:quantization", r"\b(quantiz\w*|gptq|awq|int4|fp8|gguf|bitnet)\b"),
    "multimodal": ("topic:multimodal", r"\b(multimodal|vision-language|vlm|omni)\b"),
    "vision": ("topic:computer-vision", r"\b(vision|image|segmentation|detection|ocr)\b"),
    "audio": ("topic:speech", r"\b(speech|audio|tts|asr|voice|whisper)\b"),
    "vidéo": ("topic:video-generation", r"\b(video|vidéo)\b"),
    "sécurité": ("topic:llm-security", r"\b(security|jailbreak|guardrails?|prompt injection|red[- ]team)\b"),
    "optimisation GPU": ("topic:gpu llm", r"\b(gpu|cuda|rocm|vulkan|kernel|triton|flash[- ]attention)\b"),
    "évaluation": ("topic:llm-evaluation", r"\b(evals?|evaluation|benchmark\w*|leaderboards?|llm[- ]as[- ]a[- ]judge)\b"),   # V0.17
    "outils développeurs": ("topic:developer-tools ai", r"\b(cli|ide|copilot|coding|code assistant|sdk|developer)\b"),
}
GH_CONFIRMED = ["topic:llm stars:>15000", "topic:ai-agents stars:>8000", "topic:rag stars:>5000"]
FYGO_INTERESTS = {"inférence": 1.0, "quantification": 0.9, "RAG": 0.9, "agents": 0.8, "MCP": 0.8, "LLM": 0.7,
                  "optimisation GPU": 0.8, "multimodal": 0.6, "audio": 0.5, "vision": 0.5, "vidéo": 0.4, "sécurité": 0.6,
                  "outils développeurs": 0.5, "évaluation": 0.7}
FYGO_KEYWORDS = re.compile(r"(?i)\b(llama\.cpp|gguf|vulkan|rocm|amd|strix|local|offline|self[- ]hosted|on[- ]device|open[- ]weight)\b")
PERMISSIVE = {"mit", "apache-2.0", "bsd-3-clause", "bsd-2-clause", "isc", "mpl-2.0", "unlicense"}

# fournisseurs : comptes Hugging Face officiels (modèles à poids ouverts), flux officiels, pages officielles (lien seulement)
PROVIDERS = [
    {"id": "openai", "nom": "OpenAI", "hf": ["openai"], "flux": ["https://openai.com/news/rss.xml"],
     "pages": {"actualités": "https://openai.com/news/", "tarifs API": "https://openai.com/api/pricing/"}},
    {"id": "google", "nom": "Google", "hf": ["google"], "flux": ["https://blog.google/technology/ai/rss/", "https://deepmind.google/blog/rss.xml"],
     "pages": {"journal Gemini API": "https://ai.google.dev/gemini-api/docs/changelog", "tarifs API": "https://ai.google.dev/gemini-api/docs/pricing"}},
    {"id": "anthropic", "nom": "Anthropic", "hf": [], "flux": [],
     "pages": {"actualités": "https://www.anthropic.com/news", "notes de version": "https://docs.anthropic.com/en/release-notes/overview",
               "tarifs API": "https://www.anthropic.com/pricing"},
     "lisible": "aucune source lisible par programme vérifiée (pas de flux officiel, pas de compte Hugging Face de modèles)"},
    {"id": "mistral", "nom": "Mistral AI", "hf": ["mistralai"], "flux": ["https://mistral.ai/rss.xml"],
     "pages": {"journal": "https://docs.mistral.ai/getting-started/changelog/", "tarifs": "https://mistral.ai/pricing"}},
    {"id": "microsoft", "nom": "Microsoft", "hf": ["microsoft"], "flux": [], "pages": {"blog Copilot": "https://www.microsoft.com/en-us/microsoft-copilot/blog/", "blog IA": "https://blogs.microsoft.com/ai/"},
     "lisible": "compte Hugging Face officiel (modèles Phi…, sans rapport avec Copilot) ; aucun flux Copilot lisible (vérifié le 21/11/2026 : "
                "flux du blog IA supprimé, HTTP 410 ; blog Copilot sans flux XML valide)"},
    {"id": "xai", "nom": "xAI", "hf": ["xai-org"], "flux": [], "pages": {"actualités": "https://x.ai/news", "API": "https://docs.x.ai/docs/models"},
     "lisible": "pas de flux officiel vérifié ; seul le compte Hugging Face (rares publications de poids) est lu"},
    {"id": "deepseek", "nom": "DeepSeek", "hf": ["deepseek-ai"], "flux": [], "pages": {"notes API": "https://api-docs.deepseek.com/news/news"}},
    {"id": "qwen", "nom": "Alibaba (Qwen)", "hf": ["Qwen"], "flux": [], "pages": {"blog": "https://qwenlm.github.io/blog/"}},
    {"id": "moonshot", "nom": "Moonshot (Kimi)", "hf": ["moonshotai"], "flux": [], "pages": {"plateforme": "https://platform.moonshot.ai/"}},
    {"id": "perplexity", "nom": "Perplexity", "hf": ["perplexity-ai"], "flux": [], "pages": {"changelog": "https://docs.perplexity.ai/changelog"},
     "lisible": "pas de flux officiel vérifié ; compte Hugging Face lu"},
    {"id": "meta", "nom": "Meta (Llama)", "hf": ["meta-llama"], "flux": [], "pages": {"Llama": "https://www.llama.com/"}},
    {"id": "nvidia", "nom": "NVIDIA (Nemotron)", "hf": ["nvidia"], "flux": [], "pages": {"blog": "https://blogs.nvidia.com/"}},
    {"id": "cohere", "nom": "Cohere", "hf": ["CohereLabs"], "flux": [], "pages": {"changelog": "https://docs.cohere.com/changelog"}},
]
FEED_TYPE = [("application", re.compile(r"(?i)\b(chatgpt|gemini app|le chat|copilot|claude\.ai|app|application|mobile)\b")),
             ("API", re.compile(r"(?i)\b(api|developers?|platform|sdk|endpoint)\b")),
             ("modèle", re.compile(r"(?i)\b(model|modèle|weights|open[- ]weight|reasoning|gpt-\d|gemini \d|mistral \w+)\b"))]

# V0.14 — les dix assistants suivis : produit → (fournisseur PROVIDERS, préfixe OpenRouter, motif dans le texte)
ASSISTANTS = [
    ("ChatGPT", "openai", "openai", r"\b(chatgpt|gpt-?\d[\w.-]*|sora|codex)\b"),
    ("Claude", "anthropic", "anthropic", r"\b(claude|anthropic)\b"),
    ("Gemini", "google", "google", r"\b(gemini|gemma|notebooklm)\b"),
    ("Mistral", "mistral", "mistralai", r"\b(mistral|le chat|magistral|devstral|codestral|pixtral|ministral)\b"),
    ("Copilot", "microsoft", "microsoft", r"\bcopilot\b"),
    ("Grok", "xai", "x-ai", r"\bgrok\b"),
    ("DeepSeek", "deepseek", "deepseek", r"\bdeepseek\b"),
    ("Qwen", "qwen", "qwen", r"\b(qwen|qwq)\w*"),
    ("Kimi", "moonshot", "moonshotai", r"\bkimi\b"),
    ("Perplexity", "perplexity", "perplexity", r"\b(perplexity|sonar)\b"),
]
STATUT_EXPERIMENTAL = re.compile(r"(?i)\b(preview|beta|experimental|expérimental|research preview|early access|waitlist|prototype|alpha|labs?)\b")
STATUT_DISPONIBLE = re.compile(r"(?i)\b(now available|available (today|now|in|to|for|on|globally|everywhere)|generally available|"
                               r"general availability|rolling out|rolls? out|is live|now live|disponible)\b")
STATUT_ANNONCE = re.compile(r"(?i)\b(announc\w*|introduc\w*|launch\w*|unveil\w*|meet |releas\w*|coming (soon|to)|new\b|today|"
                            r"présent\w*|lance\w*|nouveau|nouvelle)")    # V0.19 : sans indice, « non qualifié »
PERTINENT = re.compile(r"(?i)\b(models?|modèles?|features?|fonctionnalités?|launch\w*|releas\w*|introduc\w*|updates?|versions?|"
                       r"available|api|agents?|apps?|assistants?|reasoning|multimodal|open[- ]weights?)\b")
STATUTS = ("disponible", "expérimental", "annonce", "non qualifié")
VERSIONS_JOURS = 90                 # versions API récentes (catalogue OpenRouter) affichées dans « Évolutions »

SWE_URL = "https://raw.githubusercontent.com/SWE-bench/swe-bench.github.io/master/data/leaderboards.json"
OLL_DS = "open-llm-leaderboard/contents"
OLL_METRICS = {"MMLU-PRO": "connaissances", "GPQA": "raisonnement", "MATH Lvl 5": "maths", "IFEval": "suivi des consignes"}
BENCHMARKS = [
    {"id": "swe-bench", "nom": "SWE-bench", "organisme": "équipe SWE-bench (Princeton / Stanford)", "url": "https://www.swebench.com/",
     "methodologie": "https://www.swebench.com/SWE-bench/", "donnees": SWE_URL, "acces": "JSON public du site (dépôt GitHub)",
     "collecte": True, "unite": "% de tâches résolues", "usages": ["code", "agents", "performance/coût", "open weights"],
     "reserves": "score d'un SYSTÈME (agent + modèle), pas du modèle seul ; « vérifié » = résultats contrôlés par l'équipe SWE-bench"},
    {"id": "open-llm-leaderboard", "nom": "Open LLM Leaderboard (Hugging Face)", "organisme": "Hugging Face",
     "url": "https://huggingface.co/spaces/open-llm-leaderboard/open_llm_leaderboard",
     "methodologie": "https://huggingface.co/docs/leaderboards/open_llm_leaderboard/about",
     "donnees": "https://huggingface.co/datasets/open-llm-leaderboard/contents", "acces": "jeu de données public (API datasets-server)",
     "collecte": True, "unite": "score normalisé 0–100 (référence aléatoire = 0)",
     "usages": ["connaissances", "raisonnement", "maths", "suivi des consignes", "open weights"],
     "reserves": "classement ARCHIVÉ (plus de nouvelles soumissions) : modèles ouverts anciens seulement ; MMLU-Pro, GPQA, MATH, IFEval "
                 "mesurés par le harnais lm-eval de Hugging Face, pas par les auteurs des benchmarks"},
    {"id": "livecodebench", "nom": "LiveCodeBench", "organisme": "UC Berkeley / MIT / Cornell", "url": "https://livecodebench.github.io/leaderboard.html",
     "methodologie": "https://arxiv.org/abs/2403.07974", "acces": "fichier JSON du site (performances_generation.json), format non documenté",
     "collecte": False, "raison": "analyseur non écrit en V0.13 (format non documenté) ; lien direct seulement", "usages": ["code"]},
    {"id": "lmarena", "nom": "LMArena", "organisme": "LMArena", "url": "https://arena.ai/leaderboard",
     "methodologie": "https://arena.ai/how-it-works", "donnees": "https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset",
     "acces": "jeu de données public Hugging Face lmarena-ai/leaderboard-dataset (API datasets-server), publié par LMArena",
     "collecte": True, "usages": ["préférence humaine", "code (préférence humaine)", "maths (préférence humaine)",
                                  "requêtes difficiles (préférence humaine)", "vision", "développement web"],
     "unite": "score Elo (Bradley-Terry) de préférence humaine",
     "reserves": "classement par votes de préférence d'utilisateurs, pas une mesure d'exactitude ; deux modèles dont les "
                 "intervalles de confiance se chevauchent ne sont pas départagés ; un tableau par catégorie, jamais mélangés"},
    {"id": "artificial-analysis", "nom": "Artificial Analysis", "organisme": "Artificial Analysis", "url": "https://artificialanalysis.ai/leaderboards/models",
     "methodologie": "https://artificialanalysis.ai/methodology", "acces": "API avec clé gratuite",
     "collecte": False, "raison": "clé d'API requise : décision du propriétaire (aucun jeton sans accord)", "usages": ["rapidité", "performance/coût"]},
    {"id": "gpqa", "nom": "GPQA", "organisme": "Rein et al. (NYU)", "url": "https://github.com/idavidrein/gpqa", "methodologie": "https://arxiv.org/abs/2311.12022",
     "acces": "jeu de test public, pas de classement officiel maintenu", "collecte": False,
     "raison": "résultats repris via l'Open LLM Leaderboard (GPQA) ; scores des fournisseurs = affirmations", "usages": ["raisonnement"]},
    {"id": "aime", "nom": "AIME", "organisme": "MAA (énoncés)", "url": "https://maa.org/maa-invitational-competitions/",
     "methodologie": "pas de protocole d'évaluation officiel des IA", "acces": "pas de classement officiel", "collecte": False,
     "raison": "scores publiés uniquement par les fournisseurs (affirmations), conditions variables", "usages": ["maths"]},
    {"id": "mmlu-pro", "nom": "MMLU-Pro", "organisme": "TIGER-Lab", "url": "https://huggingface.co/spaces/TIGER-Lab/MMLU-Pro",
     "methodologie": "https://arxiv.org/abs/2406.01574", "acces": "space dynamique", "collecte": False,
     "raison": "résultats repris via l'Open LLM Leaderboard (MMLU-PRO)", "usages": ["connaissances"]},
    {"id": "mmmu", "nom": "MMMU", "organisme": "MMMU team", "url": "https://mmmu-benchmark.github.io/#leaderboard",
     "methodologie": "https://arxiv.org/abs/2311.16502", "acces": "tableau HTML statique", "collecte": False,
     "raison": "analyseur HTML non écrit en V0.13", "usages": ["vision"]},
    {"id": "longbench", "nom": "LongBench v2", "organisme": "THUDM", "url": "https://longbench2.github.io/#leaderboard",
     "methodologie": "https://arxiv.org/abs/2412.15204", "acces": "tableau HTML statique", "collecte": False,
     "raison": "analyseur HTML non écrit en V0.13", "usages": ["contexte long"]},
]
# V0.19 — méthodologie résumée (affichée avec chaque tableau) et lien direct vers le classement original
RESUME_METHODO = {
    "swe-bench": "Chaque système (agent + modèle) doit corriger de vraies issues GitHub de dépôts Python ; une tâche est "
                 "résolue si les tests cachés passent. « Verified » : sous-ensemble de 500 tâches contrôlées par des annotateurs "
                 "humains. Score : % de tâches résolues.",
    "open-llm-leaderboard": "Évaluation automatique par Hugging Face (harnais lm-evaluation-harness), mêmes conditions pour tous "
                            "les modèles ouverts ; scores normalisés (hasard = 0). Classement archivé : plus de nouvelles soumissions.",
    "lmarena": "Des utilisateurs comparent à l'aveugle deux réponses anonymes et votent ; les votes donnent un score "
               "Bradley-Terry (type Elo) avec intervalle de confiance, calculé séparément par catégorie de requêtes.",
    "local": "Bancs FYGO (fygo intel bench) : débit de génération médian mesuré sur la machine locale, conditions enregistrées.",
}
LMA_DS = "lmarena-ai/leaderboard-dataset"
# Adresses publiques des classements LMArena (devenu arena.ai), vérifiées le 24/11/2026 dans Firefox et dans
# https://arena.ai/sitemap.xml : l'ancienne forme /leaderboard/{text|vision|webdev} redirige vers le tableau général,
# jamais vers la catégorie ; les catégories prennent un tiret (hard-prompts) et non un souligné.
LMA_SECTIONS = {"text": "chat/text", "vision": "chat/vision", "webdev": "code/webdev"}


def lmarena_link(board: str) -> str:
    """Lien direct vers le classement LMArena d'un tableau « catégorie/clé » (overall = tableau général)."""
    cat, _, key = (board or "").partition("/")
    base = LMA_SECTIONS.get(cat)
    if not base:
        return "https://arena.ai/leaderboard"
    return f"https://arena.ai/leaderboard/{base}" + ("" if key in ("", "overall") else "/" + key.replace("_", "-"))
LMA_BOARDS = {"préférence humaine": ("text", "overall"), "code (préférence humaine)": ("text", "coding"),
              "maths (préférence humaine)": ("text", "math"), "requêtes difficiles (préférence humaine)": ("text", "hard_prompts"),
              "vision": ("vision", "overall"), "développement web": ("webdev", "overall")}
# dimension évaluée par chaque usage : qualité, raisonnement, code, multimodalité, vitesse, coût — jamais additionnées
DIMENSIONS = {"code": "code", "agents": "code", "code (préférence humaine)": "code", "développement web": "code",
              "raisonnement": "raisonnement", "maths": "raisonnement", "maths (préférence humaine)": "raisonnement",
              "requêtes difficiles (préférence humaine)": "raisonnement", "connaissances": "qualité", "suivi des consignes": "qualité",
              "préférence humaine": "qualité", "open weights": "qualité", "contexte long": "qualité", "vision": "multimodalité",
              "rapidité": "vitesse", "inférence locale": "vitesse", "performance/coût": "coût"}
USAGES = ["code", "agents", "code (préférence humaine)", "développement web", "connaissances", "raisonnement", "maths",
          "maths (préférence humaine)", "requêtes difficiles (préférence humaine)", "suivi des consignes", "préférence humaine",
          "open weights", "performance/coût", "inférence locale", "vision", "contexte long", "rapidité"]

# V0.17 — dimensions demandées → usages (tableaux) existants, toujours présentés séparément
MATRICE = {"raisonnement": ["raisonnement", "maths", "maths (préférence humaine)", "requêtes difficiles (préférence humaine)"],
           "programmation": ["code", "code (préférence humaine)", "développement web"],
           "connaissances": ["connaissances"], "multimodal": ["vision"],
           "qualité conversationnelle": ["préférence humaine", "suivi des consignes"],
           "performances d'inférence": ["inférence locale"], "coût": ["performance/coût"]}
NATURE_MESURE = {"LMArena": "mesure publique (votes de préférence)", "SWE-bench": "mesure publique (résultats soumis ; « Verified » contrôlés)",
                 "Open LLM Leaderboard (Hugging Face)": "mesure publique archivée (harnais Hugging Face)",
                 "mesures locales FYGO (bancs fygo intel bench)": "mesure locale FYGO"}

OPENROUTER = "https://openrouter.ai/api/v1/models"
SUBSCRIPTIONS = [   # aucune grille lisible par programme : prix « non vérifié » tant qu'une saisie manuelle datée n'existe pas
    {"fournisseur": "OpenAI", "offre": "ChatGPT (Plus, Pro…)", "url": "https://openai.com/chatgpt/pricing/"},
    {"fournisseur": "Anthropic", "offre": "Claude (Pro, Max…)", "url": "https://www.anthropic.com/pricing"},
    {"fournisseur": "Google", "offre": "Google AI (Pro, Ultra)", "url": "https://one.google.com/about/google-ai-plans/"},
    {"fournisseur": "Mistral AI", "offre": "Le Chat (Pro…)", "url": "https://mistral.ai/pricing"},
    {"fournisseur": "Microsoft", "offre": "Copilot Pro", "url": "https://www.microsoft.com/microsoft-365/copilot"},
    {"fournisseur": "Perplexity", "offre": "Perplexity Pro", "url": "https://www.perplexity.ai/pro"},
    {"fournisseur": "xAI", "offre": "SuperGrok", "url": "https://grok.com/plans"},
]
CACHE = ("cache_lecture", "cache_ecriture")              # V0.19 : variations du cache calculées à part (jamais mêlées)
ORIGINE_INTERMEDIAIRE = "intermédiaire (OpenRouter) : pas la grille officielle du fournisseur"
REFERENCE_SCENARIO = {"requetes": 1000, "jetons_entree": 2000, "jetons_sortie": 500, "part_cache": 0.0}
# Modèle API par défaut du simulateur : les modèles servis localement par FYGO, pour comparer API et local.
REFERENCE_MODELES = ["openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.6-35b-a3b"]


# ---------------------------------------------------------------- calculs (purs, testés)

def variation(cur, prev):
    """(actuel − précédent) / précédent × 100 ; None si l'une des valeurs manque ou si le précédent vaut 0."""
    cur, prev = _num(cur), _num(prev)
    if cur is None or prev is None or prev == 0:
        return None
    return round((cur - prev) / prev * 100, 2)


def per_million(v):
    """Prix par jeton (chaîne OpenRouter) → prix par million ; absent ou négatif (prix variable) → None, jamais 0."""
    x = _num(v)
    if x is None or x < 0:
        return None
    return round(x * 1e6, 6)


def gratuit_declare(mid: str, nom: str = "") -> bool:
    """Offre gratuite déclarée par la source : suffixe « :free », routeur « openrouter/free » ou nom « (free) »."""
    return mid.endswith(":free") or mid == "openrouter/free" or "(free)" in (nom or "").lower()


def simulate(prices: dict, requetes: float, jetons_entree: float, jetons_sortie: float, part_cache: float = 0.0) -> dict:
    """Coût d'un volume de requêtes. Prix par million de jetons. Rien n'est supposé nul : un prix absent rend le coût
    non calculable, sauf le prix de lecture du cache, remplacé par le prix d'entrée (hypothèse affichée, borne haute)."""
    hyp = [f"{requetes:g} requêtes × {jetons_entree:g} jetons d'entrée et {jetons_sortie:g} de sortie, {part_cache * 100:g} % de l'entrée en cache"]
    pin, pout, pcache = _num(prices.get("entree")), _num(prices.get("sortie")), _num(prices.get("cache_lecture"))
    if not 0 <= part_cache <= 1 or min(requetes, jetons_entree, jetons_sortie) < 0:
        return {"cout": None, "raison": "paramètres invalides", "hypotheses": hyp}
    missing = [n for n, v in (("entrée", pin), ("sortie", pout)) if v is None]
    if missing:
        return {"cout": None, "raison": f"prix {' et '.join(missing)} non publié(s) par la source : coût non calculable", "hypotheses": hyp}
    if part_cache > 0 and pcache is None:
        pcache = pin
        hyp.append("prix de lecture du cache non publié : facturé au prix d'entrée (borne haute)")
    cin = requetes * jetons_entree * (1 - part_cache) * pin / 1e6
    ccache = requetes * jetons_entree * part_cache * (pcache or 0) / 1e6
    cout_s = requetes * jetons_sortie * pout / 1e6
    return {"cout": round(cin + ccache + cout_s, 6), "detail": {"entree": round(cin, 6), "cache": round(ccache, 6), "sortie": round(cout_s, 6)},
            "devise": prices.get("devise", "USD"), "hypotheses": hyp,
            "nature": "estimation : calcul FYGO à partir des prix publiés, pas une facture"}          # V0.19


def _growth(now_v, then_v):
    if now_v is None or then_v is None:
        return None
    return {"absolue": now_v - then_v, "relative_pct": variation(now_v, then_v)}


def popularity(m: dict) -> dict:
    """Score de popularité 0–100, explicable : somme pondérée de composantes bornées à [0, 1], calculée sur les seules
    composantes disponibles ; `couverture` = part des poids disponibles. Formules dans docs/V013-OBSERVATOIRE.md."""
    lg = lambda x, top: None if x is None else max(0.0, min(1.0, math.log10(max(x, 0) + 1) / top))
    rel = lambda g, top: None if g is None or g["relative_pct"] is None else max(0.0, min(1.0, g["relative_pct"] / 100 / top))
    g7, g30 = m.get("croissance_7j"), m.get("croissance_30j")

    def growth(g, ltop, rtop):
        if g is None:
            return None
        a, r = lg(max(g["absolue"], 0), ltop), rel(g, rtop)
        return a if r is None else 0.5 * a + 0.5 * r
    age = m.get("age_jours")
    parts = [("etoiles", 20, lg(m.get("etoiles"), 5), "log10(étoiles+1)/5 (100 000 étoiles = 1)"),
             ("croissance_30j", 25, growth(g30, 3.5, 0.5), "½·log10(Δ30+1)/3,5 + ½·min(1, Δ30 relatif / 50 %)"),
             ("croissance_7j", 10, growth(g7, 2.7, 0.15), "½·log10(Δ7+1)/2,7 + ½·min(1, Δ7 relatif / 15 %)"),
             ("vitesse_moyenne", 15, lg(m["etoiles"] / max(age, 1), 2.5) if m.get("etoiles") is not None and age else None,
              "log10(étoiles par jour depuis la création + 1)/2,5"),
             ("activite", 15, lg(m.get("commits_30j"), 2), "log10(commits des 30 derniers jours + 1)/2"),
             ("contributeurs", 10, lg(m.get("contributeurs"), 2.5), "log10(contributeurs + 1)/2,5"),
             ("adoption", 5, lg(m.get("forks"), 4), "log10(forks + 1)/4")]
    known = [(k, w, v, f) for k, w, v, f in parts if v is not None]
    tw = sum(w for _, w, _, _ in parts)
    kw = sum(w for _, w, _, _ in known)
    score = round(100 * sum(w * v for _, w, v, _ in known) / kw, 1) if kw else None
    return {"score": score, "couverture_pct": round(100 * kw / tw),
            "parties": [{"critere": k, "poids": w, "valeur": None if v is None else round(v, 3),
                         "formule": f, "etat": "disponible" if v is not None else "non disponible"} for k, w, v, f in parts]}


def maturity(m: dict) -> float:
    age, rel, contrib = m.get("age_jours") or 0, m.get("releases"), m.get("contributeurs")
    s = 30 * min(1, age / 730) + (25 * min(1, (rel or 0) / 5) if rel is not None else 0)
    s += 20 if m.get("licence") not in (None, "", "inconnue", "noassertion", "other") else 0
    s += 25 * min(1, (contrib or 0) / 20) if contrib is not None else 0
    return round(s, 1)


def maintenance(m: dict, now: float) -> float | None:
    if m.get("archive"):
        return 0.0
    push = m.get("jours_depuis_push")
    if push is None or m.get("commits_30j") is None:      # commits non collectés : non disponible, jamais compté comme 0
        return None
    s = 40 * max(0.0, 1 - max(push - 7, 0) / 173)
    s += 40 * min(1, (m.get("commits_30j") or 0) / 30) if m.get("commits_30j") is not None else 0
    lr = m.get("derniere_release")
    if lr:
        d = (now - datetime.fromisoformat(lr.replace("Z", "+00:00")).timestamp()) / DAY
        s += 20 if d <= 90 else 10 if d <= 365 else 0
    return round(s, 1)


def relevance(m: dict) -> dict:
    """« Pertinence FYGO » : correspondance thématique avec les intérêts de FYGO, distincte de la popularité."""
    doms = m.get("domaines") or []
    best = max((FYGO_INTERESTS.get(d, 0) for d in doms), default=0)
    text = f"{m.get('nom', '')} {m.get('description', '')} {' '.join(m.get('topics') or [])}"
    kw = sorted({k.lower() for k in FYGO_KEYWORDS.findall(text)})
    lic = (m.get("licence") or "").lower() in PERMISSIVE
    score = round(60 * best + (25 if kw else 0) + (15 if lic else 0), 1)
    return {"score": score, "raisons": [f"domaine le plus proche des intérêts FYGO : {best:.1f}"]
            + ([f"mots-clés FYGO : {', '.join(kw[:5])}"] if kw else []) + (["licence permissive"] if lic else [])}


def anomalies(m: dict, peers: list[dict]) -> list[str]:
    """Signaux prudents à vérifier ; jamais une conclusion sur l'origine des étoiles."""
    out = []
    if m.get("fork"):
        out.append("dépôt fork : la popularité peut venir du projet d'origine")
    if m.get("archive"):
        out.append("dépôt archivé par ses auteurs")
    if (m.get("jours_depuis_push") or 0) > 180:
        out.append(f"abandon possible : aucun envoi depuis {int(m['jours_depuis_push'])} jours")
    st, c, cm = m.get("etoiles") or 0, m.get("contributeurs"), m.get("commits_30j")
    if st >= 2000 and c is not None and c <= 2 and cm is not None and cm <= 2:
        out.append("popularité élevée mais activité et contributeurs très faibles : à vérifier (aucune conclusion possible "
                   "sur l'origine des étoiles)")
    g7, g30 = m.get("croissance_7j"), m.get("croissance_30j")
    if g7 and g30 and g30["absolue"] > 0 and g7["absolue"] >= 0.8 * g30["absolue"] and (g7["relative_pct"] or 0) >= 30:
        out.append("croissance concentrée sur les 7 derniers jours (pic isolé ou emballement) : à confirmer")
    if (m.get("age_jours") or 999) <= 30 and st >= 5000:
        out.append("plus de 5 000 étoiles en moins de 30 jours : emballement possible, à confirmer dans la durée")
    short = m["nom"].split("/")[-1].lower()
    for p in peers:
        if p["nom"] != m["nom"] and p["nom"].split("/")[-1].lower() == short:
            out.append(f"nom identique à {p['nom']} : doublon ou copie possible")
            break
    return out


# ---------------------------------------------------------------- l'observatoire

class Observatoire:
    def __init__(self, db: IntelDB, transport=None, clock=time.time, sleep=time.sleep, pause: dict | None = None,
                 lock_dir=None, manual_path=None):
        self.db, self.clock = db, clock
        with db._lock:
            db.db.executescript(SCHEMA)
            cols = {r[1] for r in db.db.execute("PRAGMA table_info(obs_collects)")}
            if "diagnostic" not in cols:                                 # V0.18 : base créée avant le diagnostic des pannes
                db.db.execute("ALTER TABLE obs_collects ADD COLUMN diagnostic TEXT NOT NULL DEFAULT '{}'")
                db.db.commit()
        self.http = Http(db, transport=transport, clock=clock, sleep=sleep, pause=pause)
        self.lock_dir = lock_dir or db.path.parent
        self.manual_path = manual_path or (db.path.parent / "observatoire-manuel.json")

    # ---------- enregistrements versionnés
    def put(self, section: str, key: str, data: dict, *, source: str, url: str, confidence: str, published: str = "",
            version: str = "", tracked: dict | None = None, refresh: bool = False) -> str:
        now = self.clock()
        sha = hashlib.sha1(json.dumps(tracked if tracked is not None else data, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]
        last = self.db.one("SELECT id, sha, validity FROM obs_records WHERE section=? AND key=? ORDER BY id DESC LIMIT 1", (section, key))
        if last and last["sha"] == sha:
            self.db.execute("UPDATE obs_records SET last_seen=?, verified=?, validity='valide' WHERE id=?", (now, now, last["id"]))
            if refresh:      # champs descriptifs (date d'ajout, nom…) : rafraîchis sans nouvelle version de l'historique
                self.db.execute("UPDATE obs_records SET data=? WHERE id=?", (json.dumps(data, ensure_ascii=False, default=str), last["id"]))
            return "inchangé"
        self.db.execute("INSERT INTO obs_records(section, key, sha, first_seen, last_seen, verified, published, source, url, confidence, "
                        "validity, version, data) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (section, key, sha, now, now, now, published, source, safe_url(url), confidence, "valide", version,
                         json.dumps(data, ensure_ascii=False, default=str)))
        return "modifié" if last else "nouveau"

    def latest(self, section: str, key: str | None = None) -> list[dict]:
        sql = ("SELECT * FROM obs_records r WHERE section=? " + ("AND key=? " if key else "") +
               "AND id=(SELECT MAX(id) FROM obs_records WHERE section=r.section AND key=r.key)")
        return self.db.rows(sql, (section, key) if key else (section,))

    def at(self, section: str, key: str, t: float) -> dict | None:
        """Valeur en vigueur à l'instant t (dernière version apparue avant t) ; None si l'historique ne remonte pas si loin."""
        return self.db.one("SELECT * FROM obs_records WHERE section=? AND key=? AND first_seen<=? ORDER BY id DESC LIMIT 1", (section, key, t))

    def history(self, section: str, key: str) -> list[dict]:
        return self.db.rows("SELECT id, first_seen, last_seen, verified, validity, data FROM obs_records WHERE section=? AND key=? ORDER BY id",
                            (section, key))

    def retire(self, section: str, seen: set[str], source: str) -> list[str]:
        """Source complète (liste intégrale) : les clés absentes de la dernière collecte réussie passent « retiré »."""
        gone = [r["key"] for r in self.latest(section) if r["source"] == source and r["key"] not in seen and r["validity"] == "valide"]
        for k in gone:
            self.db.execute("UPDATE obs_records SET validity='retiré', verified=? WHERE id=(SELECT MAX(id) FROM obs_records WHERE section=? AND key=?)",
                            (self.clock(), section, k))
        return gone

    def event(self, key: str, section: str, level: str, title: str, url: str = "", **data) -> bool:
        """Événement dédoublonné par clé (jamais deux fois la même alerte) ; préparé, jamais envoyé ici."""
        cur = self.db.execute("INSERT OR IGNORE INTO obs_events(key, ts, section, level, title, url, data) VALUES(?,?,?,?,?,?,?)",
                              (key, self.clock(), section, level, clean(title, 300), safe_url(url), json.dumps(data, ensure_ascii=False, default=str)))
        return cur.rowcount > 0

    def _source(self, name: str, ok: bool, n: int = 0, new: int = 0, err: str = "") -> None:
        now = self.clock()
        if ok:
            getattr(self, "_ok_sections", set()).add(name.split(":")[1] if name.count(":") else name)
            self.db.execute("INSERT INTO sources(name, last_ok, fetched, new) VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET "
                            "last_ok=excluded.last_ok, fetched=excluded.fetched, new=excluded.new", (name, now, n, new))
        else:
            self.db.execute("INSERT INTO sources(name, last_error, last_error_ts) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET "
                            "last_error=excluded.last_error, last_error_ts=excluded.last_error_ts", (name, err[:300], now))
            self.db.log("erreur_source", {"source": name, "erreur": err[:300]})

    # ---------- collecte
    def collect(self, sections: list[str] | None = None) -> dict:
        secs = [s for s in (sections or list(SECTIONS)) if s in SECTIONS]
        fd = os.open(self.lock_dir / "observatoire.lock", os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return {"etat": "déjà en cours"}
        try:
            t0, h = self.clock(), self.http
            rid = self.db.execute("INSERT INTO obs_collects(started, sections, status) VALUES(?,?,?)",
                                  (t0, json.dumps(secs), "en cours")).lastrowid
            stats, errors = {}, []
            self._ok_sections = set()
            before = {r["name"]: r for r in self.db.rows("SELECT name, last_ok, last_error_ts FROM sources WHERE name LIKE 'obs:%'")}
            for s in secs:
                fn = {"github": self.collect_github, "modeles": self.collect_models, "benchmarks": self.collect_benchmarks,
                      "tarifs": self.collect_prices}[s]
                r0 = h.requests
                try:
                    stats[s] = fn(errors)
                except Exception as e:                                   # garde-fou : une section n'arrête pas les autres
                    errors.append(f"{s}: {type(e).__name__}: {str(e)[:200]}")
                    stats[s] = {"erreur": str(e)[:200]}
                stats[s]["requetes"] = h.requests - r0
            abouties = [s for s in secs if s in self._ok_sections and "erreur" not in stats[s]]
            status = "terminé" if not errors else "partiel" if abouties else "échec"     # V0.17 : échec = aucune section aboutie
            diag = self._diagnostic(secs, before, t0, errors, status)
            self.db.execute("UPDATE obs_collects SET ended=?, status=?, requests=?, cached=?, bytes=?, records=?, errors=?, diagnostic=? "
                            "WHERE id=?", (self.clock(), status, h.requests, h.cached, h.bytes, json.dumps(stats, ensure_ascii=False),
                                           json.dumps(errors, ensure_ascii=False), json.dumps(diag, ensure_ascii=False), rid))
            return {"id": rid, "etat": status, "etat_detail": diag["detail"], "diagnostic": diag, "secondes": round(self.clock() - t0, 1),
                    "requetes": h.requests, "reponses_en_cache": h.cached, "octets": h.bytes, "sections": stats, "erreurs": errors}
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def _diagnostic(self, secs: list[str], before: dict, t0: float, errors: list[str], status: str) -> dict:
        """V0.18 : « partiel » ne dit pas si la panne est nouvelle. Chaque source en échec pendant cette collecte est classée
        d'après son état AVANT la collecte : nouvelle panne (elle avait réussi la fois précédente), panne persistante (déjà en
        échec), jamais réussie ; avec, par rubrique, le nombre de sources en échec sur le nombre de sources interrogées."""
        rows = self.db.rows("SELECT name, last_ok, last_error_ts FROM sources WHERE name LIKE 'obs:%'")
        par, nouv, pers, jamais = {}, [], [], []
        for r in rows:
            sec = r["name"].split(":")[1] if r["name"].count(":") >= 2 else ""
            if sec not in secs:
                continue
            ok_now, err_now = r["last_ok"] or 0, r["last_error_ts"] or 0
            if max(ok_now, err_now) < t0:
                continue                                              # source non interrogée pendant cette collecte
            p = par.setdefault(sec, {"interrogees": 0, "en_echec": 0})
            p["interrogees"] += 1
            if err_now < t0 or err_now <= ok_now:
                continue
            p["en_echec"] += 1
            b = before.get(r["name"]) or {}
            if not b.get("last_ok"):
                jamais.append(r["name"])
            elif (b.get("last_error_ts") or 0) > b["last_ok"]:
                pers.append(r["name"])
            else:
                nouv.append(r["name"])
        named = set(nouv) | set(pers) | set(jamais)
        autres = sum(1 for e in errors if not any(e.startswith(n + ":") for n in named))
        parts = [f"{len(nouv)} nouvelle(s) panne(s)" if nouv else "", f"{len(pers)} panne(s) persistante(s)" if pers else "",
                 f"{len(jamais)} source(s) jamais réussie(s)" if jamais else "", f"{autres} autre(s) erreur(s)" if autres else ""]
        rub = ", ".join(f"{s} {p['en_echec']}/{p['interrogees']}" for s, p in par.items() if p["en_echec"])
        detail = status if not errors else f"{status} : " + ", ".join(x for x in parts if x) + (f" — sources en échec : {rub}" if rub else "")
        return {"nouvelles_pannes": sorted(nouv), "pannes_persistantes": sorted(pers), "jamais_reussies": sorted(jamais),
                "autres_erreurs": autres, "par_rubrique": par, "detail": detail}

    def _tally(self, st: dict, res: str) -> None:
        st[res] = st.get(res, 0) + 1

    # B1 — GitHub
    def collect_github(self, errors: list, enrich: int = 12) -> dict:
        since = time.strftime("%Y-%m-%d", time.gmtime(self.clock() - 180 * DAY))
        found: dict[str, dict] = {}
        queries = [(d, f"{q} created:>{since}") for d, (q, _) in GH_DOMAINS.items()] + [(None, q) for q in GH_CONFIRMED]
        for dom, q in queries:
            name = f"obs:github:{q.split(' created')[0]}"
            url = f"https://api.github.com/search/repositories?q={urllib.parse.quote(q)}&sort=stars&order=desc&per_page=15"
            try:
                data, _ = self.http.json(url)
                items = data.get("items") or []
                for r in items:
                    if not isinstance(r, dict) or not r.get("full_name"):
                        continue
                    e = found.setdefault(r["full_name"], {"r": r, "domaines": set()})
                    if dom:
                        e["domaines"].add(dom)
                self._source(name, True, len(items))
            except Exception as e:
                errors.append(f"{name}: {e}")
                self._source(name, False, err=str(e))
        now, st = self.clock(), {}
        metas = []
        for full, e in found.items():
            r = e["r"]
            text = f"{full} {r.get('description') or ''} {' '.join(r.get('topics') or [])}"
            doms = sorted(e["domaines"] | {d for d, (_, rx) in GH_DOMAINS.items() if re.search(rx, text, re.I)})
            created, pushed = iso(r.get("created_at") or ""), iso(r.get("pushed_at") or "")
            ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() if s else None
            metas.append({"nom": clean(full, 140), "url": safe_url(r.get("html_url")), "description": clean(r.get("description") or "", 400),
                          "etoiles": _num(r.get("stargazers_count")), "forks": _num(r.get("forks_count")),
                          "issues_et_pr_ouvertes": _num(r.get("open_issues_count")), "licence": ((r.get("license") or {}).get("spdx_id") or "inconnue").lower(),
                          "langage": clean(r.get("language") or "", 40), "topics": [clean(t, 40) for t in (r.get("topics") or [])[:12]],
                          "cree": created, "dernier_push": pushed, "archive": bool(r.get("archived")), "fork": bool(r.get("fork")),
                          "age_jours": round((now - ts(created)) / DAY, 1) if created else None,
                          "jours_depuis_push": round((now - ts(pushed)) / DAY, 1) if pushed else None, "domaines": doms})
        # enrichissement par rotation (V0.14) : contributeurs, commits 30 j, releases (API « core », 60 requêtes / heure sans
        # jeton). D'abord les dépôts jamais enrichis ou enrichis depuis plus de 7 jours, puis les plus pertinents pour FYGO,
        # puis les plus étoilés : la couverture des mesures progresse à chaque collecte.
        prev = {r["key"]: r["data"] for r in self.latest("github")}
        stale = lambda m: not (prev.get(m["nom"]) or {}).get("enrichi") or now - prev[m["nom"]]["enrichi"] > 7 * DAY
        metas.sort(key=lambda m: (not stale(m), -(relevance(m).get("score") or 0), -(m["etoiles"] or 0)))
        since30 = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 30 * DAY))
        for i, m in enumerate(metas):
            old = prev.get(m["nom"]) or {}
            for k in ("contributeurs", "commits_30j", "releases", "derniere_release", "dates_releases"):
                m[k] = old.get(k)                              # valeurs précédentes conservées si non recollectées
            m["enrichi"] = old.get("enrichi")
            if i >= enrich:
                continue
            base = f"https://api.github.com/repos/{urllib.parse.quote(m['nom'])}"
            try:
                body, hd = self.http.get(f"{base}/contributors?per_page=1&anon=1")
                m["contributeurs"] = link_count(hd, len(json.loads(body) or []))
                body, hd = self.http.get(f"{base}/commits?since={since30}&per_page=1")
                m["commits_30j"] = link_count(hd, len(json.loads(body) or []))
                rels, _ = self.http.json(f"{base}/releases?per_page=5")
                rels = [x for x in rels if isinstance(x, dict) and not x.get("draft")]
                m["releases"] = len(rels)
                m["derniere_release"] = iso(rels[0].get("published_at") or "") if rels else None
                m["dates_releases"] = [iso(x.get("published_at") or "") for x in rels if x.get("published_at")]   # V0.17 : fréquence
                m["enrichi"] = now
            except Exception as e:
                errors.append(f"obs:github:détail {m['nom']}: {e}")
                if "quota" in str(e):
                    break
        for m in metas:
            # croissance : seulement à partir d'instantanés datés ; sinon « non disponible »
            for n in (7, 30, 90):
                m[f"croissance_{n}j"] = self._croissance(m, now, n)
            tracked = {k: m.get(k) for k in ("etoiles", "forks", "issues_et_pr_ouvertes", "commits_30j", "contributeurs", "releases",
                                             "derniere_release", "archive", "licence", "dernier_push")}
            res = self.put("github", m["nom"], m, source="API GitHub (recherche publique)", url=m["url"], confidence=CONF_HIGH,
                           published=m["cree"], version=m.get("dernier_push") or "", tracked=tracked)
            self._tally(st, res)
        st["depots"] = len(metas)
        # événements : au plus 3 émergents par collecte, pertinents, détaillés (couverture ≥ 60 %), maintenus, sans signal
        cands = [v for v in self.github() if v["categorie"] == "émergent" and (v["pertinence"]["score"] or 0) >= 70
                 and (v["popularite"]["score"] or 0) >= 55 and v["popularite"]["couverture_pct"] >= 60 and (v["etoiles"] or 0) >= 1000
                 and (v["maintenance"] or 0) >= 50 and not v["anomalies"]]
        for v in cands[:3]:
            self.event(f"github:emergent:{v['nom']}", "github", "important", f"Projet émergent pertinent : {v['nom']}", v["url"],
                           popularite=v["popularite"]["score"], pertinence=v["pertinence"]["score"])
        return st

    def _croissance(self, m: dict, now: float, n: int) -> dict | None:
        """Croissance des étoiles sur n jours depuis un instantané daté. V0.18 : tolérance de 3 h — la collecte de J+7 peut
        démarrer quelques minutes plus tôt que celle de J (aléa du minuteur) ; sans elle l'instantané de J était ignoré et la
        tendance n'apparaissait qu'à J+8. L'intervalle réellement mesuré est noté dans `croissance_{n}j_intervalle_jours`."""
        then = self.at("github", m["nom"], now - n * DAY + INSTANTANE_TOLERANCE)
        g = _growth(m.get("etoiles"), then["data"].get("etoiles") if then else None)
        m[f"croissance_{n}j_intervalle_jours"] = round((now - then["first_seen"]) / DAY, 3) if g else None
        return g

    def serie_etoiles(self, nom: str) -> list[tuple[float, float]]:
        """V0.19 : observations datées des étoiles d'un dépôt. Une version vaut de sa première collecte (first_seen) à sa
        dernière vérification (last_seen) : la valeur n'avait pas changé entre les deux."""
        out = []
        for h in self.history("github", nom):
            s = _num((h["data"] or {}).get("etoiles"))
            out += [(h["first_seen"], s), (h["last_seen"], s)]
        return out

    def github(self, domaine: str = "", categorie: str = "", utile: bool = False) -> list[dict]:
        rows = self.latest("github")
        now = self.clock()
        first = self.db.one("SELECT MIN(first_seen) AS t FROM obs_records WHERE section='github'") or {}
        metas = [dict(r["data"], _r=r) for r in rows]
        out = []
        for m in metas:
            r = m.pop("_r")
            for n in (7, 30, 90):                                  # recalcul à l'affichage (l'historique a pu s'allonger)
                g = self._croissance(m, now, n)
                m[f"croissance_{n}j"] = g
                if g is None:
                    m[f"croissance_{n}j_note"] = f"non disponible (premier instantané du {day_fr(first.get('t') or r['first_seen'])})"
            age = m.get("age_jours")
            maint = maintenance(m, now)
            cat = ("émergent" if age is not None and age <= 180 else
                   "confirmé" if (age or 0) >= 365 and (m.get("etoiles") or 0) >= 5000 and (maint or 0) >= 50 else "en croissance")
            mat, pert, anom = maturity(m), relevance(m), anomalies(m, metas)
            em, ut = A.emergence(self.serie_etoiles(m["nom"]), now), A.utile_fygo(m, PERMISSIVE)      # V0.19
            v = dict(m, popularite=popularity(m), maturite=mat, maintenance=maint, pertinence=pert,
                     anomalies=anom, categorie=cat, collecte=r["first_seen"], verifie=r["verified"],
                     source=r["source"], confiance=r["confidence"], validite=r["validity"],
                     signaux=A.signals(m, now, mat, maint, pert), tendance=A.trend(m), emergence=em, utile_fygo=ut,
                     legitimite=A.legitimacy(m, maint, anom, em))
            if (not domaine or domaine in (m.get("domaines") or [])) and (not categorie or cat == categorie) and (not utile or ut["utile"]):
                out.append(v)
        out.sort(key=lambda v: -(v["popularite"]["score"] or 0))
        return out

    # B2 — évolutions des IA
    def collect_models(self, errors: list) -> dict:
        st = {}
        for p in PROVIDERS:
            for org in p["hf"]:
                name = f"obs:modeles:hf:{org}"
                try:
                    data, _ = self.http.json(f"https://huggingface.co/api/models?author={urllib.parse.quote(org)}&sort=createdAt&direction=-1&limit=8")
                    for m in data if isinstance(data, list) else []:
                        mid = clean(str(m.get("id") or ""), 160)
                        if not mid.lower().startswith(org.lower() + "/"):
                            continue
                        tags = [clean(t, 60) for t in (m.get("tags") or [])[:40]]
                        lic = next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), None)
                        d = {"fournisseur": p["id"], "type": "modèle", "disponibilite": "poids ouverts (téléchargeables) — local possible",
                             "titre": mid, "modele": mid, "tache": clean(m.get("pipeline_tag") or "", 60) or None, "licence": lic,
                             "bibliotheque": clean(m.get("library_name") or "", 40) or None,
                             "telechargements": _num(m.get("downloads")), "likes": _num(m.get("likes")),
                             "contexte_max": None, "contexte_note": "non lu (config.json non collecté)"}
                        res = self.put("modeles", f"hf:{mid}", d, source=f"Hugging Face — compte officiel {org}",
                                       url=f"https://huggingface.co/{mid}", confidence=CONF_HIGH, published=iso(m.get("createdAt") or ""),
                                       version=mid, tracked={k: d[k] for k in ("tache", "licence")})
                        self._tally(st, res)
                        if res == "nouveau" and d["tache"] in ("text-generation", "image-text-to-text", "any-to-any"):
                            created = iso(m.get("createdAt") or "")
                            if created and self.clock() - datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp() < 7 * DAY:
                                self.event(f"modele:{mid}", "modeles", "important", f"Nouveau modèle officiel {p['nom']} : {mid}",
                                           f"https://huggingface.co/{mid}")
                    self._source(name, True, len(data) if isinstance(data, list) else 0)
                except Exception as e:
                    errors.append(f"{name}: {e}")
                    self._source(name, False, err=str(e))
            for feed in p["flux"]:
                name = f"obs:modeles:flux:{urllib.parse.urlsplit(feed).netloc}"
                try:
                    entries = self._feed_entries(feed)
                    for e in entries[:25]:
                        res = self.put_announce(p, e)
                        self._tally(st, res)
                    self._source(name, True, len(entries))
                except Exception as e:
                    errors.append(f"{name}: {e}")
                    self._source(name, False, err=str(e))
        return st

    def _feed_entries(self, feed: str) -> list[dict]:
        """Réutilise d'abord la veille : éléments déjà collectés de ce flux (< 2 jours) ; sinon lecture directe du flux."""
        host = urllib.parse.urlsplit(feed).netloc.lower()
        rows = self.db.rows("SELECT title, url, summary, published, last_seen FROM items WHERE kind='actualite' AND url LIKE ? AND last_seen > ? "
                            "ORDER BY first_seen DESC LIMIT 25", (f"https://{host}/%", self.clock() - 2 * DAY))
        if rows:
            return [dict(r, via="veille") for r in rows]
        self.http.hosts.add(host)
        body, _ = self.http.get(feed, "application/rss+xml, application/atom+xml, application/xml")
        return [dict(e, via="flux") for e in parse_feed(body)]

    def put_announce(self, p: dict, e: dict) -> str:
        title, url = clean(e.get("title") or "", 300), safe_url(e.get("url"))
        if not title or not url:
            return "ignoré"
        text = f"{title} {e.get('summary', '')}"
        typ = next((t for t, rx in FEED_TYPE if rx.search(text)), "annonce")
        fp = fingerprint(title)
        dup = self.db.one("SELECT key, data FROM obs_records WHERE section='modeles' AND key LIKE 'annonce:%' AND key!=? AND "
                          "json_extract(data,'$.empreinte')=? AND first_seen > ? ORDER BY id DESC LIMIT 1",
                          (f"annonce:{norm_url(url)}", fp, self.clock() - 10 * DAY))
        if dup:                                                     # reprise d'une même annonce : rattachée, pas dupliquée
            d = dup["data"]
            d["reprises"] = sorted(set(d.get("reprises", [])) | {url})[:10]
            self.db.execute("UPDATE obs_records SET data=?, verified=? WHERE id=(SELECT MAX(id) FROM obs_records WHERE section='modeles' AND key=?)",
                            (json.dumps(d, ensure_ascii=False), self.clock(), dup["key"]))
            return "reprise"
        d = {"fournisseur": p["id"], "type": typ, "titre": title, "resume": clean(e.get("summary") or "", 600), "empreinte": fp,
             "nature": "annonce officielle (affirmation du fournisseur)", "via": e.get("via", "flux")}
        return self.put("modeles", f"annonce:{norm_url(url)}", d, source=f"{p['nom']} — flux officiel", url=url, confidence=CONF_HIGH,
                        published=e.get("published") or "", tracked={"titre": title})

    @staticmethod
    def qualify(d: dict, ident: str = "") -> dict:
        """Produit suivi, statut (annonce / disponible / expérimental) et pertinence d'une entrée, recalculés à la lecture."""
        text = " ".join(str(d.get(k) or "") for k in ("titre", "resume", "nom")) + " " + ident
        prov = {a[1]: a[0] for a in ASSISTANTS if a[1] != "microsoft"}   # modèles Microsoft (Phi…) ≠ Copilot
        mentions = [a[0] for a in ASSISTANTS if re.search(a[3], text, re.I)]
        produit = prov.get(d.get("fournisseur")) or (mentions[0] if mentions else None)
        typ = d.get("type")
        if typ == "version API":
            statut = "disponible"
        elif str(ident).startswith("hf:") or typ == "poids publiés":
            statut = "expérimental" if STATUT_EXPERIMENTAL.search(text) else "disponible"
        elif STATUT_EXPERIMENTAL.search(text):
            statut = "expérimental"
        elif STATUT_DISPONIBLE.search(text):
            statut = "disponible"
        elif STATUT_ANNONCE.search(text):
            statut = "annonce"
        else:                     # V0.19 : la source ne permet pas de qualifier (annonce, disponibilité ou expérimentation)
            statut = "non qualifié"
        hors = typ not in ("version API",) and not str(ident).startswith("hf:") and not mentions and not PERTINENT.search(text)
        return {"produit": produit, "mentions": [m for m in mentions if m != produit], "statut": statut, "hors_sujet": hors}

    def api_versions(self, days: int = VERSIONS_JOURS) -> list[dict]:
        """Versions ajoutées récemment au catalogue OpenRouter pour les dix assistants : disponibilité effective par API,
        datée par l'intermédiaire (pas la date d'annonce officielle)."""
        pref = {a[2]: a for a in ASSISTANTS}
        limit, out = time.strftime("%Y-%m-%d", time.gmtime(self.clock() - days * DAY)), []
        for r in self.latest("tarifs"):
            d, a = r["data"], pref.get(r["key"].split("/")[0])
            if not a or r["validity"] != "valide" or not d.get("ajout_catalogue") or d["ajout_catalogue"] < limit or ":" in r["key"]:
                continue
            out.append({"fournisseur": a[1], "type": "version API", "titre": d.get("nom") or r["key"], "modele": r["key"],
                        "resume": f"Ajouté au catalogue OpenRouter le {d['ajout_catalogue']} ; contexte {int(d['contexte']) if d.get('contexte') else '?'} jetons ; "
                                  f"modalités {d.get('modalites') or '?'}.",
                        "nature": "disponibilité par API constatée chez l'intermédiaire OpenRouter (date d'ajout au catalogue, "
                                  "pas date d'annonce officielle)", "url": r["url"], "source": r["source"], "publie": d["ajout_catalogue"],
                        "date_nature": "ajout au catalogue", "collecte": r["first_seen"], "verifie": r["verified"], "confiance": r["confidence"],
                        "validite": r["validity"], "version": r["version"], "cle": f"tarifs:{r['key']}"})
        return out

    def models(self, fournisseur: str = "", type_: str = "", produit: str = "", statut: str = "", q: str = "",
               hors_sujet: bool = False, categorie: str = "") -> dict:
        rows = []
        for r in self.latest("modeles"):
            d = r["data"]
            rows.append(dict(d, url=r["url"], source=r["source"], publie=r["published"], collecte=r["first_seen"], verifie=r["verified"],
                             confiance=r["confidence"], validite=r["validity"], version=r["version"], cle=f"modeles:{r['key']}",
                             date_nature="publication à la source" if r["published"] else "inconnue (seule la date de collecte est connue)",
                             **self.qualify(d, r["key"]), details=A.assistant_details(d, r["key"]), categories=A.categories(d)))
        for v in self.api_versions():
            rows.append(dict(v, **self.qualify(v, v["modele"]), details=A.assistant_details(v, v["modele"]), categories=A.categories(v)))
        total_hors = sum(1 for x in rows if x["hors_sujet"])
        pertinents = [x for x in rows if not x["hors_sujet"]]
        ql = q.lower().strip()
        rows = [x for x in rows if (hors_sujet or not x["hors_sujet"]) and (not fournisseur or x.get("fournisseur") == fournisseur)
                and (not type_ or x.get("type") == type_) and (not produit or x.get("produit") == produit)
                and (not statut or x.get("statut") == statut) and (not categorie or categorie in x.get("categories", []))
                and (not ql or ql in " ".join(str(x.get(k) or "") for k in ("titre", "resume", "nom", "modele", "version")).lower())]
        rows.sort(key=lambda x: x.get("publie") or "", reverse=True)
        provs = []
        for p in PROVIDERS:
            srcs = self.db.rows("SELECT * FROM sources WHERE name LIKE ? OR name IN (" + ",".join("?" * len(p["flux"])) + ")",
                                (f"obs:modeles:hf:{p['hf'][0]}" if p["hf"] else "-",
                                 *[f"obs:modeles:flux:{urllib.parse.urlsplit(f).netloc}" for f in p["flux"]])) if (p["hf"] or p["flux"]) else []
            provs.append({"id": p["id"], "nom": p["nom"], "pages": {k: safe_url(v) for k, v in p["pages"].items()},
                          "comptes_hf": p["hf"], "flux": p["flux"], "lisible": p.get("lisible") or
                          ("compte Hugging Face officiel" + (" et flux officiel" if p["flux"] else "") if p["hf"] else "flux officiel"),
                          "sources": srcs, "entrees": sum(1 for x in rows if x.get("fournisseur") == p["id"])})
        produits = []
        for nom, pid, _, _ in ASSISTANTS:
            mine = [x for x in pertinents if x.get("produit") == nom]
            prov = next((p for p in provs if p["id"] == pid), {})
            produits.append({"produit": nom, "fournisseur": pid, "entrees": len(mine),
                             "par_statut": {k: sum(1 for x in mine if x["statut"] == k) for k in STATUTS},
                             "par_categorie": {c: sum(1 for x in mine if c in x["categories"]) for c, _ in A.CATEGORIES},
                             "etat_couverture": ("aucune entrée : aucune source lisible collectée pour cet assistant (rien n'est inventé)"
                                                 if not mine else "intermédiaire seulement : versions constatées au catalogue OpenRouter, "
                                                 "aucune source officielle lue" if not any(x.get("type") != "version API" for x in mine)
                                                 else "sources officielles lues"),
                             "derniere_date": max((x.get("publie") or "" for x in mine), default="") or None,
                             "entrees_officielles": sum(1 for x in mine if x.get("type") != "version API"),
                             "sources_officielles_lues": any(x.get("type") != "version API" for x in mine),
                             "couverture": prov.get("lisible", "") + ("" if nom != "Copilot" else
                                           " — les modèles Microsoft publiés sur Hugging Face (Phi…) ne concernent pas Copilot ; "
                                           "aucune source Copilot lisible par programme"), "pages": prov.get("pages", {})})
        return {"entrees": rows[:400], "total": len(rows), "hors_sujet_masques": 0 if hors_sujet else total_hors,
                "fournisseurs": provs, "produits": produits, "statuts": list(STATUTS), "categories": [c for c, _ in A.CATEGORIES],
                "manuel": self.manual().get("modeles", []),
                "regle_dates": "Une entrée est datée par sa publication à la source ; la date de collecte ne la rend jamais récente."}

    # B3 — classements
    def collect_benchmarks(self, errors: list) -> dict:
        st = {}
        try:
            data, _ = self.http.json(SWE_URL, max_bytes=8 * 2**20)
            for lb in data.get("leaderboards") or []:
                board = clean(str(lb.get("name") or ""), 40)
                results = [r for r in lb.get("results") or [] if isinstance(r, dict)]
                schema = sorted({k for r in results for k in r})
                self.put("benchmarks", f"methodo:swe-bench:{board}", {"champs": schema}, source="SWE-bench", url=SWE_URL,
                         confidence=CONF_HIGH, tracked={"champs": schema})
                for r in results:
                    d = {"benchmark": "swe-bench", "tableau": board, "systeme": clean(str(r.get("name") or ""), 160),
                         "modele": clean(str(r.get("model_display") or ""), 100) or None, "organisme_modele": clean(str(r.get("model_org") or ""), 60) or None,
                         "score": _num(r.get("resolved")), "unite": "% résolu", "date": clean(str(r.get("date") or ""), 12),
                         "verifie_par_source": bool(r.get("checked")), "poids_ouverts": bool(r.get("os_model")),
                         "cout_par_tache_usd": _num(r.get("instance_cost")), "site": safe_url(r.get("site"))}
                    res = self.put("benchmarks", f"swe-bench:{board}:{clean(str(r.get('folder') or d['systeme']), 120)}", d, source="SWE-bench",
                                   url="https://www.swebench.com/", confidence=CONF_HIGH, published=d["date"], version=board)
                    self._tally(st, res)
            self._source("obs:benchmarks:swe-bench", True, sum(len(lb.get("results") or []) for lb in data.get("leaderboards") or []))
        except Exception as e:
            errors.append(f"obs:benchmarks:swe-bench: {e}")
            self._source("obs:benchmarks:swe-bench", False, err=str(e))
        for metric, usage in OLL_METRICS.items():
            name = f"obs:benchmarks:open-llm-leaderboard:{metric}"
            url = ("https://datasets-server.huggingface.co/filter?dataset=" + urllib.parse.quote(OLL_DS, safe="") +
                   "&config=default&split=train&where=" + urllib.parse.quote('"Official Providers"=true') +
                   "&orderby=" + urllib.parse.quote(f'"{metric}" DESC') + "&offset=0&length=15")
            try:
                data, _ = self.http.json(url)
                rows = [x.get("row") or {} for x in data.get("rows") or []]
                for r in rows:
                    model = clean(str(r.get("fullname") or ""), 160)
                    if not model:
                        continue
                    d = {"benchmark": "open-llm-leaderboard", "tableau": metric, "systeme": model, "modele": model,
                         "score": _num(r.get(metric)), "unite": "score normalisé 0–100", "date": clean(str(r.get("Submission Date") or ""), 12),
                         "verifie_par_source": True, "poids_ouverts": True, "parametres_md": _num(r.get("#Params (B)")),
                         "precision": clean(str(r.get("Precision") or ""), 20), "site": f"https://huggingface.co/{model}"}
                    res = self.put("benchmarks", f"oll:{metric}:{model}:{d['precision']}", d, source="Open LLM Leaderboard (archivé)",
                                   url=f"https://huggingface.co/{model}", confidence=CONF_HIGH, published=d["date"], version=metric)
                    self._tally(st, res)
                self._source(name, True, len(rows))
            except Exception as e:
                errors.append(f"{name}: {e}")
                self._source(name, False, err=str(e))
        for usage, (config, cat) in LMA_BOARDS.items():
            name = f"obs:benchmarks:lmarena:{config}/{cat}"
            url = ("https://datasets-server.huggingface.co/filter?dataset=" + urllib.parse.quote(LMA_DS, safe="") +
                   f"&config={config}&split=latest&where=" + urllib.parse.quote(f"\"category\"='{cat}'") +
                   "&orderby=" + urllib.parse.quote('"rank" ASC') + "&offset=0&length=25")
            try:
                data, _ = self.http.json(url)
                rows = [x.get("row") or {} for x in data.get("rows") or []]
                for r in rows:
                    model = clean(str(r.get("model_name") or ""), 160)
                    if not model or _num(r.get("rating")) is None:
                        continue
                    lic = clean(str(r.get("license") or ""), 60)
                    d = {"benchmark": "lmarena", "tableau": f"{config}/{cat}", "systeme": model, "modele": model,
                         "organisation": clean(str(r.get("organization") or ""), 60), "licence": lic,
                         "score": round(float(r["rating"]), 1), "intervalle": [_num(r.get("rating_lower")), _num(r.get("rating_upper"))],
                         "votes": _num(r.get("vote_count")), "rang": _num(r.get("rank")), "unite": "score Elo (Bradley-Terry) de préférence humaine",
                         "date": clean(str(r.get("leaderboard_publish_date") or ""), 12), "verifie_par_source": True,
                         "poids_ouverts": bool(lic) and lic.lower() != "proprietary", "site": "https://arena.ai/leaderboard"}
                    res = self.put("benchmarks", f"lma:{config}/{cat}:{model}", d, source="LMArena — jeu de données public",
                                   url=f"https://huggingface.co/datasets/{LMA_DS}", confidence=CONF_HIGH, published=d["date"],
                                   version=d["date"], tracked={k: d[k] for k in ("score", "rang", "date")})
                    self._tally(st, res)
                self._source(name, True, len(rows))
            except Exception as e:
                errors.append(f"{name}: {e}")
                self._source(name, False, err=str(e))
        for usage in USAGES:                                        # changement de tête de classement → événement
            top = (self.ranking(usage).get("resultats") or [None])[0]
            if top:
                prev = self.db.get(f"obs:tete:{usage}")
                if prev and prev != top["systeme"]:
                    self.event(f"tete:{usage}:{top['systeme']}", "benchmarks", "important",
                               f"Nouveau premier en « {usage} » : {top['systeme']} (avant : {prev})", top.get("site") or "")
                self.db.set(f"obs:tete:{usage}", top["systeme"])
        return st

    def ranking(self, usage: str, limit: int = 25) -> dict:
        """Classement d'UN tableau d'UN benchmark par usage ; jamais de mélange entre benchmarks ni de score global."""
        spec = {"code": ("swe-bench", "Verified", None), "agents": ("swe-bench", "Verified", None),
                "performance/coût": ("swe-bench", "Verified", "cout"), "open weights": ("swe-bench", "Verified", "ouverts"),
                **{u: ("open-llm-leaderboard", m, None) for m, u in OLL_METRICS.items()},
                **{u: ("lmarena", f"{c}/{k}", "derniere") for u, (c, k) in LMA_BOARDS.items()}}.get(usage)
        if usage == "inférence locale":
            res = self.local_measures()
            return {"usage": usage, "dimension": DIMENSIONS.get(usage), "benchmark": "mesures locales FYGO (bancs fygo intel bench)",
                    "resultats": res, "unite": "jetons générés / s (médiane)", "nature": "mesure locale",
                    "publication": max((x.get("date") or "" for x in res), default="") or None,
                    "methodologie_resume": RESUME_METHODO["local"], "lien_classement": None,
                    "note_lien": "mesure locale : pas de classement public"}
        if not spec:
            return {"usage": usage, "dimension": DIMENSIONS.get(usage), "resultats": [],
                    "note": "aucune source collectée pour cet usage ; voir le registre des benchmarks"}
        bench, board, flt = spec
        rows = [dict(r["data"], cle=r["key"], collecte=r["first_seen"], verifie=r["verified"], validite=r["validity"])
                for r in self.latest("benchmarks") if r["data"].get("benchmark") == bench and r["data"].get("tableau") == board]
        if flt == "ouverts":
            rows = [r for r in rows if r.get("poids_ouverts")]
        if flt == "cout":
            rows = [r for r in rows if r.get("cout_par_tache_usd") is not None]
        if flt == "derniere":                                     # seulement la dernière publication du tableau
            last = max((r.get("date") or "" for r in rows), default="")
            rows = [r for r in rows if (r.get("date") or "") == last]
        rows = [r for r in rows if r.get("score") is not None and r.get("validite") == "valide"]
        rows.sort(key=lambda r: -r["score"])
        uniq, idx = [], {}                     # V0.18 : un même système (variantes de précision, soumissions successives)
        for r in rows:                          # n'occupe qu'un rang : on garde sa meilleure entrée, les autres sont comptées
            k = self.nom_normalise(r.get("systeme") or r["cle"]) if r.get("systeme") else r["cle"]
            if k in idx:
                idx[k]["variantes_masquees"] = idx[k].get("variantes_masquees", 0) + 1
                continue
            idx[k] = r
            uniq.append(r)
        rows = uniq
        pubs = []
        if flt == "derniere":                                     # V0.15 : historique entre publications successives
            pubs = sorted({str(h["d"] or "") for h in self.db.rows("SELECT DISTINCT json_extract(data, '$.date') AS d FROM obs_records "
                                                                   "WHERE section='benchmarks' AND key LIKE ?", (f"lma:{board}:%",))} - {""})
            for x in rows[:limit]:
                prev = next((h["data"] for h in reversed(self.history("benchmarks", x["cle"]))
                             if (h["data"].get("date") or "") < (x.get("date") or "")), None)
                if prev:
                    x["precedent"] = {"rang": prev.get("rang"), "score": prev.get("score"), "date": prev.get("date"),
                                      "evolution_rang": (prev["rang"] - x["rang"]) if isinstance(prev.get("rang"), (int, float)) and isinstance(x.get("rang"), (int, float)) else None}
                else:
                    x["precedent"] = None
                    x["entrant"] = len(pubs) > 1 and pubs[0] < (x.get("date") or "")
        meta = next(b for b in BENCHMARKS if b["id"] == bench)
        meth = self.history("benchmarks", f"methodo:{bench}:{board}")
        lien = lmarena_link(board) if bench == "lmarena" else meta["url"]
        return {"usage": usage, "dimension": DIMENSIONS.get(usage), "benchmark": meta["nom"], "tableau": board,
                "publication": max((r.get("date") or "" for r in rows), default="") or None, "unite": rows[0]["unite"] if rows else meta.get("unite"),
                "methodologie": meta["methodologie"], "lien": meta["url"], "reserves": meta.get("reserves", ""),
                "methodologie_resume": RESUME_METHODO.get(bench, ""), "lien_classement": lien, "donnees": meta.get("donnees"),
                "nature": NATURE_MESURE.get(meta["nom"], "mesure publique"),
                "changements_methodologie": max(0, len(meth) - 1), "publications_collectees": pubs, "resultats": rows[:limit]}

    def pistes(self, n: int = 10) -> dict:
        """Pistes pour la feuille de route FYGO : propositions justifiées et sourcées, jamais adoptées automatiquement."""
        gh = [v for v in self.github() if (v["pertinence"]["score"] or 0) >= 70 and str(v.get("licence") or "").lower() in PERMISSIVE
              and (v["maintenance"] or 0) >= 50 and not v["anomalies"] and v["popularite"]["couverture_pct"] >= 60 and not v.get("archive")]
        gh.sort(key=lambda v: (-(v["pertinence"]["score"] or 0), -(v["popularite"]["score"] or 0)))
        projets = [{"type": "projet open source", "titre": v["nom"], "url": v["url"], "licence": v["licence"],
                    "domaines": v.get("domaines", []), "categorie": v["categorie"],
                    "justification": f"pertinence FYGO {v['pertinence']['score']:.0f}/100 ({'; '.join(v['pertinence']['raisons'][:3])}) ; "
                                     f"maintenance {v['maintenance']:.0f}/100 ; popularité {v['popularite']['score'] or 0:.0f}/100 "
                                     f"(la popularité ne mesure pas la qualité)",
                    "prochaine_etape": "évaluation isolée : python3 -m fygo intel candidate (clone, licence, tests)"} for v in gh[:n]]
        seen, modeles = set(), []
        for usage in LMA_BOARDS:
            r = self.ranking(usage, limit=25)
            for x in r.get("resultats", []):
                if not x.get("poids_ouverts") or x["systeme"] in seen:
                    continue
                seen.add(x["systeme"])
                modeles.append({"type": "modèle à poids ouverts", "titre": x["systeme"], "url": x.get("site"), "licence": x.get("licence"),
                                "justification": f"classé dans LMArena « {usage} » ({r['tableau']}, publié le {r.get('publication')}) : "
                                                 f"{x['score']:.0f} Elo, IC 95 % {x['intervalle'][0]:.0f}–{x['intervalle'][1]:.0f}, {x.get('votes') or 0:.0f} votes",
                                "reserve": "taille, quantification GGUF et débit sur le matériel FYGO non vérifiés",
                                "prochaine_etape": "vérifier la disponibilité GGUF puis mesurer avec fygo intel bench (un passage, sous verrou GPU)"})
        return {"projets": projets, "modeles": modeles[:n], "statut": "propositions non validées : aucune adoption automatique",
                "criteres": {"projets": "pertinence ≥ 70, licence permissive, maintenance ≥ 50, couverture des mesures ≥ 60 %, aucun signal à vérifier",
                             "modeles": "poids ouverts déclarés par LMArena, présents dans au moins un tableau de la dernière publication"}}

    # ---------- V0.17 : tendances GitHub, matrice des classements, comparaison, recommandations
    def github_trends(self, domaine: str = "", n: int = 20) -> dict:
        """Classement par croissance récente des étoiles, limité aux dépôts dont l'historique daté le permet."""
        rows = self.github(domaine)
        ok = [v for v in rows if v["tendance"]["etat"] == "disponible"]
        ok.sort(key=lambda v: (-(v["tendance"].get("relative_pct") or 0), -(v["tendance"].get("absolue") or 0)))
        first = (self.db.one("SELECT MIN(first_seen) AS t FROM obs_records WHERE section='github'") or {}).get("t")
        return {"resultats": [{"nom": v["nom"], "url": v["url"], "domaines": v.get("domaines"), "tendance": v["tendance"],
                               "etoiles": v.get("etoiles"), "legitimite": v["legitimite"]["verdict"]} for v in ok[:n]],
                "depots_sans_historique": len(rows) - len(ok),
                "etat": "disponible" if ok else A.TENDANCE_NA,
                "note": None if ok else f"aucun instantané de plus de 7 jours (premier instantané : {day_fr(first) if first else 'aucun'})",
                "regle": "croissance mesurée entre deux instantanés datés ; la croissance ne dit rien de la qualité ni de la fiabilité"}

    def matrix(self, top: int = 5) -> dict:
        """Tableaux disponibles par dimension, séparés ; aucun score global, aucun mélange entre benchmarks."""
        out = []
        for dim, usages in MATRICE.items():
            tabs = []
            for u in usages:
                r = self.ranking(u, limit=top)
                bench = r.get("benchmark") or "—"
                pub = r.get("publication") or max((x.get("date") or "" for x in r.get("resultats", [])), default="") or None
                tabs.append({"usage": u, "benchmark": bench, "tableau": r.get("tableau"), "publication": pub,
                             "ancien": bool(pub and pub < time.strftime("%Y-%m-%d", time.gmtime(self.clock() - 180 * DAY))),
                             "methodologie": r.get("methodologie"), "lien": r.get("lien"), "reserves": r.get("reserves") or r.get("note", ""),
                             "methodologie_resume": r.get("methodologie_resume") or "", "lien_classement": r.get("lien_classement"),
                             "donnees": r.get("donnees"),
                             "unite": r.get("unite"), "nature": NATURE_MESURE.get(bench, "mesure publique" if r.get("resultats") else "aucune donnée"),
                             "resultats": [{"rang": i + 1, "systeme": x.get("systeme"), "score": x.get("score")} for i, x in enumerate(r.get("resultats", [])[:top])],
                             "note": r.get("note")})
            out.append({"dimension": dim, "tableaux": tabs})
        decl = [{"benchmark": b["nom"], "raison": b.get("raison"), "lien": b["url"]} for b in BENCHMARKS if not b.get("collecte")]
        par_bench: dict[str, list] = {}                          # V0.19 : vue par benchmark (mêmes tableaux, sans agrégat)
        for d in out:
            for t in d["tableaux"]:
                if t["resultats"]:
                    par_bench.setdefault(t["benchmark"], []).append({"dimension": d["dimension"], "usage": t["usage"], "tableau": t["tableau"],
                                                                     "publication": t["publication"], "lien_classement": t["lien_classement"]})
        return {"dimensions": out, "non_collectes": decl, "par_benchmark": par_bench,
                "regle": "chaque tableau garde sa source, sa date, sa méthodologie et ses limites ; aucun classement global",
                "natures": sorted(set(NATURE_MESURE.values())) + ["déclaration du fournisseur (jamais mélangée, non collectée)"]}

    @staticmethod
    def nom_normalise(v: str) -> str:
        """Nom de modèle comparable : casse ignorée, préfixe fournisseur « org/ » retiré, séparateurs unifiés."""
        v = str(v or "").strip().lower()
        v = v.rsplit("/", 1)[-1]
        return re.sub(r"[\s_\-.:()\[\]]+", "-", v).strip("-")

    def compare(self, q: str, limit: int = 40) -> dict:
        """Positions d'un modèle tableau par tableau, sans agrégat. V0.18 : correspondance EXACTE prioritaire sur le nom
        normalisé (système ou modèle) ; à défaut seulement, repli par sous-chaîne, signalé par `correspondance`."""
        ql = (q or "").lower().strip()
        if len(ql) < 2:
            return {"q": q, "positions": [], "correspondance": "aucune", "note": "indiquez au moins 2 caractères"}
        qn = self.nom_normalise(ql)
        exact, part = [], []
        for dim, usages in MATRICE.items():
            for u in usages:
                r = self.ranking(u, limit=500)
                res = r.get("resultats", [])
                for i, x in enumerate(res):
                    noms = (x.get("systeme") or "", x.get("modele") or "")
                    hit_exact = bool(qn) and any(self.nom_normalise(n) == qn for n in noms if n)
                    if hit_exact or ql in f"{noms[0]} {noms[1]}".lower():
                        (exact if hit_exact else part).append({"dimension": dim, "usage": u, "benchmark": r.get("benchmark"), "tableau": r.get("tableau"),
                                    "systeme": x.get("systeme"), "rang": i + 1, "sur": len(res), "score": x.get("score"),
                                    "unite": r.get("unite"), "date": x.get("date") or r.get("publication"),
                                    "nature": NATURE_MESURE.get(r.get("benchmark"), "mesure publique")})
        pos = exact or part
        mode = "exacte" if exact else "partielle" if part else "aucune"
        return {"q": q, "positions": pos[:limit], "total": len(pos), "correspondance": mode,
                "note": {"exacte": "correspondance exacte sur le nom (casse, préfixe fournisseur et séparateurs ignorés)",
                         "partielle": "aucun nom exact : repli par sous-chaîne — plusieurs modèles distincts peuvent apparaître",
                         "aucune": "aucun modèle correspondant"}[mode],
                "regle": "un rang n'est comparable qu'à l'intérieur de son tableau ; les rangs ne s'additionnent pas"}

    def recommendations(self, n: int = 15) -> dict:
        """Pistes priorisées, déterministes et explicables ; aucune action automatique."""
        recs = [A.recommendation(v) for v in self.github() if (v["pertinence"]["score"] or 0) >= 60 and not v.get("archive")]
        recs.sort(key=lambda x: -x["priorite"]["score"])
        return {"recommandations": recs[:n], "total_evalues": len(recs), "modeles": self.pistes(n)["modeles"],
                "statut": "propositions non déployées : aucune installation, mise à jour de modèle ni changement de service",
                "methode": "intérêt = pertinence FYGO ; priorité = 0,4 × intérêt + 0,2 × maintenance + 0,2 × maturité + 0,2 × légitimité "
                           "(100 si émergence confirmée, 50 si données insuffisantes, 0 sinon) − 10 par risque (40 au plus)"}

    def local_measures(self) -> list[dict]:
        out = {}
        for b in self.db.rows("SELECT ts, model, results, label FROM benches WHERE status='terminé' ORDER BY id DESC"):
            res = b["results"] if isinstance(b["results"], dict) else {}
            tps = _num(res.get("debit_generation_tps"))
            if b["model"] and tps is not None and b["model"] not in out:
                out[b["model"]] = {"systeme": b["model"], "modele": b["model"], "score": tps, "unite": "jetons/s",
                                   "lecture_prompt_tps": _num(res.get("debit_prompt_tps")), "date": time.strftime("%Y-%m-%d", time.localtime(b["ts"])),
                                   "nature": "mesure locale", "banc": b["label"]}
        return sorted(out.values(), key=lambda r: -r["score"])

    # B4 — tarifs
    def collect_prices(self, errors: list) -> dict:
        st, seen = {}, set()
        src = "OpenRouter — API publique des modèles"
        try:
            data, _ = self.http.json(OPENROUTER, max_bytes=6 * 2**20)
            models = [m for m in data.get("data") or [] if isinstance(m, dict) and m.get("id")]
            prev = {r["key"]: r for r in self.latest("tarifs") if r["source"] == src}
            for m in models:
                mid = clean(str(m["id"]), 160)
                pr = m.get("pricing") or {}
                d = {"fournisseur": mid.split("/")[0], "modele": mid, "nom": clean(str(m.get("name") or ""), 160),
                     "canonique": clean(str(m.get("canonical_slug") or ""), 160) or None, "hf": clean(str(m.get("hugging_face_id") or ""), 160) or None,
                     "entree": per_million(pr.get("prompt")), "sortie": per_million(pr.get("completion")),
                     "cache_lecture": per_million(pr.get("input_cache_read")), "cache_ecriture": per_million(pr.get("input_cache_write")),
                     "raisonnement": per_million(pr.get("internal_reasoning")), "recherche_web_par_requete": _num(pr.get("web_search")),
                     "batch": None, "devise": "USD", "unite": "par million de jetons", "contexte": _num(m.get("context_length")),
                     "modalites": clean(str((m.get("architecture") or {}).get("modality") or ""), 60),
                     "preuve": "champ pricing de l'API OpenRouter (prix par jeton × 1 000 000)",
                     "nature": "prix de l'intermédiaire OpenRouter, pas la grille officielle du fournisseur",
                     "ajout_catalogue": time.strftime("%Y-%m-%d", time.gmtime(m["created"])) if _num(m.get("created")) else None}
                if d["entree"] == 0 and d["sortie"] == 0 and not gratuit_declare(mid, d["nom"]):
                    # V0.15 : 0 / 0 hors offre gratuite = prix non exprimé en jetons (ex. Lyria : musique facturée au morceau),
                    # jamais « gratuit ». Valeur brute conservée, prix affiché « non publié », exclu du simulateur.
                    d.update(entree=None, sortie=None, prix_brut={"entree": 0, "sortie": 0},
                             prix_statut="non publié en jetons (la source renvoie 0 sans offre gratuite déclarée)")
                for k, f in (("audio", "audio"), ("image", "image"), ("sortie_audio", "audio_output"), ("sortie_image", "image_output")):
                    if pr.get(f) is not None:
                        d[k] = per_million(pr.get(f))
                pd_ = (prev.get(mid) or {}).get("data") or {}         # V0.19 : changements de conditions conservés (historique)
                chg = list(pd_.get("changements_conditions") or [])
                for champ in ("contexte", "modalites"):
                    if pd_.get(champ) not in (None, "") and d.get(champ) not in (None, "") and pd_[champ] != d[champ]:
                        chg.append({"date": time.strftime("%Y-%m-%d", time.localtime(self.clock())), "champ": champ,
                                    "avant": pd_[champ], "apres": d[champ]})
                if chg:
                    d["changements_conditions"] = chg[-10:]
                if mid not in prev:                                  # renommage : même identifiant canonique ou HF, ancienne clé disparue
                    old = next((k for k, r in prev.items() if k not in {x.get("id") for x in models} and
                                ((d["canonique"] and r["data"].get("canonique") == d["canonique"]) or (d["hf"] and r["data"].get("hf") == d["hf"]))), None)
                    if old:
                        d["renomme_depuis"] = old
                res = self.put("tarifs", mid, d, source=src, url=f"https://openrouter.ai/{mid}", confidence=CONF_MED, version=d["canonique"] or "", refresh=True,
                               tracked={k: d[k] for k in ("entree", "sortie", "cache_lecture", "cache_ecriture", "raisonnement", "recherche_web_par_requete")})
                self._tally(st, res)
                seen.add(mid)
                if res == "modifié":
                    oldh = self.history("tarifs", mid)[-2]
                    old = oldh["data"]
                    for k in ("entree", "sortie") if not A.comparable(d, old, oldh["validity"]) else ():
                        v = variation(d[k], old.get(k))
                        if v is not None and abs(v) >= 10:
                            self.event(f"tarif:{mid}:{k}:{self.clock():.0f}", "tarifs", "important",
                                       f"Tarif {k} de {mid} : {old.get(k)} → {d[k]} USD/M ({v:+.1f} %)", f"https://openrouter.ai/{mid}")
            for k in self.retire("tarifs", seen, src):
                new = next((x for x in seen if (self.latest("tarifs", x) or [{}])[0].get("data", {}).get("renomme_depuis") == k), None)
                if new:
                    self.db.execute("UPDATE obs_records SET validity=? WHERE id=(SELECT MAX(id) FROM obs_records WHERE section='tarifs' AND key=?)",
                                    (f"renommé → {new}", k))
                st["retires"] = st.get("retires", 0) + 1
            self._source("obs:tarifs:openrouter", True, len(models))
        except Exception as e:
            errors.append(f"obs:tarifs:openrouter: {e}")
            self._source("obs:tarifs:openrouter", False, err=str(e))
        return st

    def prices(self, fournisseur: str = "", q: str = "") -> list[dict]:
        now, out = self.clock(), []
        manuels = {m.get("modele"): m for m in self.manual().get("tarifs", []) if m.get("modele")}
        first = (self.db.one("SELECT MIN(first_seen) AS t FROM obs_records WHERE section='tarifs'") or {}).get("t")
        for r in self.latest("tarifs"):
            d = r["data"]
            if (fournisseur and d.get("fournisseur") != fournisseur) or (q and q.lower() not in r["key"].lower()):
                continue
            hist = self.history("tarifs", r["key"])
            v = {"modele": r["key"], **d, "url": r["url"], "source": r["source"], "confiance": r["confidence"], "validite": r["validity"],
                 "collecte": r["first_seen"], "verifie": r["verified"], "versions": len(hist)}
            prevh = hist[-2] if len(hist) > 1 else None
            v["categorie_offre"] = A.price_category(d, gratuit_declare(r["key"], d.get("nom", "")))
            cur_ok = r["validity"] == "valide"
            why = A.comparable(d, prevh["data"] if prevh else None, prevh["validity"] if prevh else "valide") if cur_ok else f"observation actuelle {r['validity']}"
            v["variation_precedent"] = {k: variation(d.get(k), prevh["data"].get(k)) if not why else None for k in ("entree", "sortie")}
            v["variation_cache_precedent"] = {k: variation(d.get(k), prevh["data"].get(k)) if not why else None for k in CACHE}   # V0.19
            if why:
                v["variation_precedent_note"] = why
            v["origine_prix"] = ORIGINE_INTERMEDIAIRE if "OpenRouter" in r["source"] else "officiel (source du fournisseur)"
            man = manuels.get(r["key"])
            if man:
                ecart = [f for f in ("entree", "sortie") if _num(man.get(f)) and _num(d.get(f)) is not None
                         and abs(_num(d.get(f)) - _num(man[f])) / _num(man[f]) > 0.05]
                v["verification"] = (f"écart avec la grille officielle saisie le {man.get('date')} ({', '.join(ecart)}) : la grille officielle fait foi"
                                     if ecart else f"concordant avec la grille officielle saisie le {man.get('date')}")
            else:
                v["verification"] = "non vérifié auprès du fournisseur (prix de l'intermédiaire)"
            chg = list(d.get("changements_conditions") or [])
            if prevh and not why:                     # publication ou retrait d'une dimension de prix = changement de conditions
                for k in ("cache_lecture", "cache_ecriture", "raisonnement", "recherche_web_par_requete"):
                    a_, b_ = prevh["data"].get(k), d.get(k)
                    if (a_ is None) != (b_ is None):
                        chg.append({"date": time.strftime("%Y-%m-%d", time.localtime(r["first_seen"])), "champ": k,
                                    "avant": a_ if a_ is not None else "non publié", "apres": b_ if b_ is not None else "non publié"})
            v["changements_conditions"] = chg
            for n in (7, 30, 90):
                then = self.at("tarifs", r["key"], now - n * DAY)
                why = (A.comparable(d, then["data"], then["validity"], then["source"] == r["source"]) if then else None) if cur_ok else f"observation actuelle {r['validity']}"
                v[f"variation_{n}j"] = {k: variation(d.get(k), then["data"].get(k)) if then and not why else None for k in ("entree", "sortie")}
                v[f"variation_cache_{n}j"] = {k: variation(d.get(k), then["data"].get(k)) if then and not why else None for k in CACHE}
                if not then:
                    v[f"variation_{n}j_note"] = f"non disponible (historique depuis le {day_fr(first or r['first_seen'])})"
                elif why:
                    v[f"variation_{n}j_note"] = f"non comparable : {why}"
            out.append(v)
        by = {v["modele"]: v for v in out}
        for v in out:                       # variante « :batch » publiée par la source → prix batch du modèle de base
            base = by.get(v["modele"].removesuffix(":batch")) if v["modele"].endswith(":batch") else None
            if base is not None:
                base["batch"] = {"entree": v.get("entree"), "sortie": v.get("sortie"), "variante": v["modele"]}
        out.sort(key=lambda v: (v["validite"] != "valide", v["modele"]))
        return out

    def manual(self) -> dict:
        """Saisies manuelles (var/observatoire-manuel.json) : acceptées seulement avec URL officielle https, date et mention."""
        try:
            raw = json.loads(self.manual_path.read_text())
        except (OSError, ValueError):
            return {}
        ok = {}
        for sec, rows in (raw.items() if isinstance(raw, dict) else []):
            ok[sec] = [dict(r, url=safe_url(r.get("url")), saisie="manuelle") for r in rows if isinstance(r, dict)
                       and safe_url(r.get("url")).startswith("https://") and re.match(r"\d{4}-\d{2}-\d{2}$", str(r.get("date", "")))]
        return ok

    def subscriptions(self) -> list[dict]:
        man = {(m.get("fournisseur"), m.get("offre")): m for m in self.manual().get("abonnements", [])}
        return [dict(s, prix=(man.get((s["fournisseur"], s["offre"])) or {}).get("prix"),
                     etat=("saisie manuelle du " + man[(s["fournisseur"], s["offre"])]["date"]) if (s["fournisseur"], s["offre"]) in man
                     else "non vérifié : page officielle non lisible par programme") for s in SUBSCRIPTIONS]

    def local_cost(self, tps, jetons_sortie: float, watts=None, eur_kwh=None) -> dict:
        """Inférence locale : durée à partir du débit MESURÉ ; énergie seulement si puissance et prix sont fournis (hypothèses)."""
        tps = _num(tps)
        if tps is None or tps <= 0:
            return {"cout": None, "raison": "non mesuré (aucun banc local pour ce modèle)"}
        sec = jetons_sortie / tps
        if _num(watts) is None or _num(eur_kwh) is None:
            return {"duree_s": round(sec, 2), "cout": None, "raison": "puissance non mesurée : indiquez puissance (W) et prix du kWh"}
        kwh = float(watts) * sec / 3600 / 1000
        return {"duree_s": round(sec, 2), "kwh": round(kwh, 6), "cout": round(kwh * float(eur_kwh), 6), "devise": "EUR",
                "hypotheses": [f"puissance moyenne {watts} W (hypothèse)", f"{eur_kwh} €/kWh (hypothèse)", f"débit mesuré {tps} jetons/s"]}

    # ---------- fraîcheur, résumés
    def freshness(self) -> dict:
        now, out = self.clock(), {}
        for s in SECTIONS:
            src = self.db.rows("SELECT * FROM sources WHERE name LIKE ?", (f"obs:{s}:%",))
            ok = max((r["last_ok"] or 0 for r in src), default=0)
            err = [r for r in src if (r["last_error_ts"] or 0) > (r["last_ok"] or 0)]
            age_h = round((now - ok) / 3600, 1) if ok else None
            if not ok:
                etat = "jamais collecté"
            elif age_h > 48 * FREQUENCY[s]:
                etat = f"ancien : dernier résultat valide du {time.strftime('%d/%m %H:%M', time.localtime(ok))}"
            elif age_h > 24 * FREQUENCY[s] + 6:          # V0.19 : même seuil que la surveillance (échéance manquée)
                etat = "en retard : échéance de collecte manquée, dernier résultat valide conservé"
            else:
                etat = "à jour"
            par_source = []                               # V0.19 : fraîcheur et état de CHAQUE source de la rubrique
            for r in sorted(src, key=lambda r: r["name"]):
                a = round((now - r["last_ok"]) / 3600, 1) if r["last_ok"] else None
                e = ("jamais réussie" if not r["last_ok"] else "en échec" if (r["last_error_ts"] or 0) > r["last_ok"]
                     else "en retard" if a > 24 * FREQUENCY[s] + 6 else "à jour")
                par_source.append({"nom": r["name"], "etat": e, "derniere_reussite": r["last_ok"], "anciennete_h": a,
                                   "erreur": r["last_error"] if e in ("jamais réussie", "en échec") else None,
                                   "erreur_depuis": r["last_error_ts"] if e in ("jamais réussie", "en échec") else None})
            out[s] = {"titre": SECTIONS[s], "derniere_reussite": ok or None, "anciennete_h": age_h, "etat": etat,
                      "frequence_jours": FREQUENCY[s], "sources_en_echec": [{"nom": r["name"], "erreur": r["last_error"],
                                                                            "depuis": r["last_error_ts"]} for r in err],
                      "echeance_manquee": bool(age_h is not None and age_h > 24 * FREQUENCY[s] + 6), "sources": par_source}
        return out

    def due_sections(self) -> list[str]:
        """Collecte incrémentale (minuteur quotidien `--dues`) : sections jamais collectées ou arrivées à échéance.
        L'âge part de la dernière réussite d'une source de la rubrique (donc de la FIN de sa collecte). Échéance : âge ≥
        fréquence − 1 h, OU (V0.18) changement de jour calendaire local depuis au moins « fréquence » jours avec un âge ≥
        fréquence − 12 h. Sans la seconde règle, une collecte tardive (manuelle, ou rattrapage `Persistent=true` après un
        démarrage tardif) faisait sauter le passage du lendemain matin (ex. 22/11 11 h 38 → 23/11 7 h 44 : 20 h, rien collecté)."""
        fr, now = self.freshness(), self.clock()
        jour = lambda t: datetime.fromtimestamp(t).date()
        out = []
        for s in SECTIONS:
            age, f = fr[s]["anciennete_h"], FREQUENCY[s]
            if age is None or age >= 24 * f - 1:
                out.append(s)
            elif (jour(now) - jour(fr[s]["derniere_reussite"])).days >= f and age >= 24 * f - 12:
                out.append(s)
        return out

    def controle(self) -> dict:
        """Contrôles de cohérence et de provenance sur la dernière version de chaque enregistrement, et contradictions
        entre sources. Lecture seule."""
        now, an, n = self.clock(), [], 0
        today = time.strftime("%Y-%m-%d", time.gmtime(now + DAY))
        add = lambda typ, r, msg: an.append({"type": typ, "section": r["section"], "cle": r["key"], "detail": msg})
        for sec in SECTIONS:
            for r in self.latest(sec):
                n += 1
                d = r["data"]
                if not r["source"] or not str(r["url"]).startswith("https://"):
                    add("provenance", r, "source absente ou lien non https")
                if not (r["first_seen"] <= r["verified"] and r["first_seen"] <= r["last_seen"]):
                    add("dates", r, "dates de collecte et de vérification incohérentes")
                pub = str(r["published"] or "")[:10]
                if pub and (not re.match(r"\d{4}-\d{2}-\d{2}$", pub) or pub > today):
                    add("dates", r, f"date de publication invalide ou future : {r['published']}")
                if sec == "tarifs":
                    for k in ("entree", "sortie", "cache_lecture", "cache_ecriture", "raisonnement"):
                        v = d.get(k)
                        if v is not None and (not isinstance(v, (int, float)) or v < 0):
                            add("valeur", r, f"{k} invalide : {v!r}")
                    if not d.get("devise") or not d.get("unite"):
                        add("valeur", r, "devise ou unité absente")
                    if d.get("entree") == 0 and d.get("sortie") == 0 and not gratuit_declare(r["key"], d.get("nom") or ""):
                        add("valeur", r, "prix nul hors offre gratuite déclarée : à vérifier (un prix absent n'est jamais 0)")
                    if isinstance(d.get("cache_lecture"), (int, float)) and isinstance(d.get("entree"), (int, float)) and d["cache_lecture"] > d["entree"] > 0:
                        add("valeur", r, "lecture en cache plus chère que l'entrée : incohérent")
                elif sec == "benchmarks" and not r["key"].startswith("methodo:"):
                    if not isinstance(d.get("score"), (int, float)) or not d.get("unite"):
                        add("valeur", r, "score non numérique ou unité absente")
                    if not (d.get("date") or r["published"]):
                        add("dates", r, "résultat sans date")
                elif sec == "github" and not str(r["url"]).startswith("https://github.com/"):
                    add("provenance", r, "lien hors github.com")
        dup = self.db.one("SELECT COUNT(*) AS n FROM (SELECT a.id FROM obs_records a JOIN obs_records b ON a.section=b.section AND a.key=b.key "
                          "AND b.id=(SELECT MIN(id) FROM obs_records c WHERE c.section=a.section AND c.key=a.key AND c.id>a.id) WHERE a.sha=b.sha)")["n"]
        if dup:
            an.append({"type": "doublon", "section": "*", "cle": "*", "detail": f"{dup} versions consécutives identiques"})
        contra = []
        man = {m.get("modele"): m for m in self.manual().get("tarifs", []) if m.get("modele")}
        for k, m in man.items():
            cur = (self.latest("tarifs", k) or [None])[0]
            for f in ("entree", "sortie"):
                a_, b_ = _num(m.get(f)), _num(cur["data"].get(f)) if cur else None
                if a_ is not None and b_ is not None and a_ > 0 and abs(b_ - a_) / a_ > 0.05:
                    contra.append({"cle": k, "champ": f, "saisie_manuelle": a_, "openrouter": b_, "date_saisie": m.get("date"),
                                   "lecture": "prix différents selon la source : la grille officielle saisie fait foi, OpenRouter est un intermédiaire"})
        undated = sum(1 for r in self.latest("modeles") if not r["published"])
        non_publies = sorted(r["key"] for r in self.latest("tarifs") if r["data"].get("prix_statut"))
        return {"enregistrements": n, "anomalies": an[:200], "nombre_anomalies": len(an),
                "par_type": {t: sum(1 for x in an if x["type"] == t) for t in sorted({x["type"] for x in an})},
                "contradictions": contra, "evolutions_sans_date_de_publication": undated,
                "tarifs_non_publies_en_jetons": non_publies, "conforme": not an and not contra,
                "regle": "Récent = publié récemment à la source ; la date de collecte ne rend jamais une information récente."}

    def digest(self, days: int = 1) -> dict:
        since = self.clock() - days * DAY
        new = {s: self.db.one("SELECT COUNT(*) AS n FROM obs_records WHERE section=? AND first_seen>? AND id=(SELECT MIN(id) FROM obs_records r2 "
                              "WHERE r2.section=obs_records.section AND r2.key=obs_records.key)", (s, since))["n"] for s in SECTIONS}
        changed = {s: self.db.one("SELECT COUNT(*) AS n FROM obs_records WHERE section=? AND first_seen>?", (s, since))["n"] - new[s] for s in SECTIONS}
        ev = self.db.rows("SELECT * FROM obs_events WHERE ts>? ORDER BY ts DESC LIMIT 50", (since,))
        first = (self.db.one("SELECT MIN(started) AS t FROM obs_collects") or {}).get("t")
        lim = time.strftime("%Y-%m-%d", time.gmtime(since))
        pub = {s: sum(1 for r in self.latest(s) if str(r["published"] or "")[:10] >= lim) for s in SECTIONS}
        return {"periode_jours": days, "publies": pub, "premiere_observation": new, "nouveaux": new, "modifies": changed, "evenements": ev,
                "etat_initial": bool(first and first > since),
                "note_dates": ("La première collecte a eu lieu pendant cette période : les éléments vus pour la première fois forment l'état "
                               "initial, pas des nouveautés. « Publiés » compte les éléments datés de la période par leur source.")
                if first and first > since else "« Publiés » compte les éléments datés de la période par leur source.",
                "a_notifier": [e for e in ev if e["level"] == "important" and not e["notified"]],
                "note": "notifications préparées, jamais envoyées : tout envoi externe exige l'accord du propriétaire"}

    def summary(self) -> dict:
        last = self.db.one("SELECT * FROM obs_collects ORDER BY id DESC LIMIT 1")
        if last and isinstance(last.get("diagnostic"), str):
            try:
                last["diagnostic"] = json.loads(last["diagnostic"] or "{}")
            except ValueError:
                last["diagnostic"] = {}
        return {"fraicheur": self.freshness(), "jour": self.digest(1), "semaine": self.digest(7), "derniere_collecte": last,
                "compte": {s: self.db.one("SELECT COUNT(DISTINCT key) AS n FROM obs_records WHERE section=?", (s,))["n"] for s in SECTIONS}}
