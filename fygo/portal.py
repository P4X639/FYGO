"""Portail FYGO OS (ADR-078) : registre déclaratif des services (fygo/services.toml + fygo/services.d/*.toml) et état réel.

Le portail découvre les services dans le registre, sans modification de son code. Chaque entrée est VALIDÉE : une entrée
invalide est écartée et signalée (jamais affichée à moitié). Sécurité :
- adresses : chemin de fygo-ui (« /… », jamais « // ») ou http sur la boucle locale (127.0.0.1, localhost, ::1), sans
  identifiants ; tout autre schéma (javascript:, data:, file:, https vers l'extérieur…) est refusé ;
- sondes : seulement celles DÉCLARÉES (aucun balayage de ports), sur la boucle locale, délai 1 s, au plus MAX_PROBES ;
  unités systemd limitées à fygo-*, interrogées par `systemctl --user is-active` (lecture : rien n'est démarré) ;
- résultats en cache CACHE_S secondes : afficher le portail ne multiplie pas les vérifications ;
- textes bornés ; la page les insère comme texte (jamais comme HTML).
La disponibilité technique (le service répond) est distincte du droit d'accès (« acces » : qui peut s'en servir).
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
import tomllib
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from .version import ROOT

REGISTRY = ROOT / "fygo" / "services.toml"
EXTRA_DIR = ROOT / "fygo" / "services.d"
CACHE_S = 30
MAX_PROBES = 24
PROBE_TIMEOUT = 1.0

CATEGORIES = {     # V0.10 : douze catégories d'usage (mission V0.10, chantier 5)
    "assistant": "Assistant et conversation", "documents": "Documents et RAG", "donnees": "Analyse de données",
    "images": "Création d'images", "video-audio": "Vidéo et audio", "missions": "Missions et agents",
    "modeles": "Modèles et inférence", "automatisation": "Automatisation", "surveillance": "Surveillance et performances",
    "securite": "Sécurité et sauvegardes", "veille": "Veille et innovations", "administration": "Administration et documentation",
}
MATURITES = {"production": "Production", "experimental": "Expérimental", "developpement": "En développement", "prevu": "Prévu"}
ACCES = {"local": "Toute session de cette machine", "compte-openwebui": "Compte Open WebUI",
         "cle-api": "Clé d'API (programmes du propriétaire)", "proprietaire": "Propriétaire (compte système, ligne de commande)"}
VUES = {"interface": "Interface", "supervision": "Supervision (lecture)", "api": "API"}
FIELDS = {"id", "nom", "description", "categorie", "maturite", "acces", "url", "vue", "commande", "sonde", "version", "doc",
          "depend", "prerequis", "accueil", "usages", "ressources"}
REQUIRED = ("id", "nom", "description", "categorie", "maturite", "acces")
LIMITS = {"id": 41, "nom": 80, "description": 300, "commande": 200, "doc": 120, "version": 120, "url": 200, "sonde": 200,
          "depend": 200, "prerequis": 240, "accueil": 1, "usages": 240, "ressources": 160}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
PATH_RE = re.compile(r"^/(?!/)[A-Za-z0-9/_.\-#?=&%]*$")
UNIT_RE = re.compile(r"^fygo-[a-z0-9-]{1,40}\.(service|timer)$")
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
DOC_RE = re.compile(r"^[A-Za-z0-9_./-]{1,120}$")


class Invalid(ValueError):
    pass


def loopback_url(u: str) -> str:
    """Adresse http de boucle locale, sans identifiants ni caractères de contrôle ; sinon Invalid."""
    if any(ord(c) < 33 or c in "\"'<>\\`" for c in u):
        raise Invalid("caractères interdits dans l'adresse")
    p = urlsplit(u)
    if p.scheme != "http":
        raise Invalid(f"schéma refusé ({p.scheme or 'aucun'}) : http sur la boucle locale seulement")
    if p.username or p.password or "@" in p.netloc:
        raise Invalid("identifiants interdits dans l'adresse")
    if p.hostname not in LOOPBACK:
        raise Invalid(f"hôte refusé ({p.hostname}) : boucle locale seulement")
    try:
        port = p.port
    except ValueError:
        raise Invalid("port invalide") from None
    if port is None or not 1 <= port <= 65535:
        raise Invalid("port explicite requis")
    if p.path and not PATH_RE.match(p.path):
        raise Invalid("chemin invalide")
    return u


def target(u: str) -> str:
    """URL d'une entrée : chemin de fygo-ui ou adresse de boucle locale."""
    if u.startswith("/"):
        if not PATH_RE.match(u):
            raise Invalid("chemin invalide (« // », caractères interdits)")
        return u
    return loopback_url(u)


def validate(e: dict) -> dict:
    if not isinstance(e, dict):
        raise Invalid("entrée non structurée")
    unknown = set(e) - FIELDS
    if unknown:
        raise Invalid("champs inconnus : " + ", ".join(sorted(unknown)))
    for k in REQUIRED:
        if not isinstance(e.get(k), str) or not e[k].strip():
            raise Invalid(f"champ « {k} » requis")
    for k, v in e.items():
        if not isinstance(v, str):
            raise Invalid(f"champ « {k} » : texte attendu")
        if len(v) > LIMITS.get(k, 80):
            raise Invalid(f"champ « {k} » trop long")
        if any(ord(c) < 32 for c in v):
            raise Invalid(f"champ « {k} » : caractères de contrôle")
    if not ID_RE.match(e["id"]):
        raise Invalid("identifiant invalide (minuscules, chiffres, tirets)")
    if e["categorie"] not in CATEGORIES:
        raise Invalid(f"catégorie inconnue : {e['categorie']}")
    if e["maturite"] not in MATURITES:
        raise Invalid(f"maturité inconnue : {e['maturite']}")
    if e["acces"] not in ACCES:
        raise Invalid(f"accès inconnu : {e['acces']}")
    if "vue" in e and e["vue"] not in VUES:
        raise Invalid(f"vue inconnue : {e['vue']}")
    if "url" in e:
        target(e["url"])
        if e["maturite"] == "prevu":
            raise Invalid("un service prévu n'a pas d'adresse")
    if "doc" in e and (not DOC_RE.match(e["doc"]) or ".." in e["doc"]):
        raise Invalid("document invalide")
    s = e.get("sonde")
    if s is not None:
        if s.startswith("systemd:"):
            if not UNIT_RE.match(s[8:]):
                raise Invalid("unité systemd refusée (fygo-*.service|timer seulement)")
        elif s != "route":
            loopback_url(s)
    if "depend" in e:                                  # identifiants d'autres services, séparés par des virgules
        deps = [d.strip() for d in e["depend"].split(",")]
        if not all(ID_RE.match(d) for d in deps) or e["id"] in deps or len(deps) > 8:
            raise Invalid("dépendances invalides (identifiants séparés par des virgules, 8 au plus, pas soi-même)")
    if "accueil" in e and e["accueil"] not in "123456789":
        raise Invalid("accueil : rang de 1 à 9")
    v = e.get("version")
    if v and v.startswith(("http:", "https:", "javascript:", "data:", "file:")) and v != "fygo":
        loopback_url(v)
    return {k: v.strip() for k, v in e.items()}


def load(paths: list[Path] | None = None) -> tuple[list[dict], list[dict]]:
    """(services valides, rejets). Un identifiant déjà vu est rejeté (pas d'écrasement silencieux)."""
    if paths is None:
        paths = [REGISTRY] + (sorted(EXTRA_DIR.glob("*.toml")) if EXTRA_DIR.is_dir() else [])
    ok, rejected, seen = [], [], set()
    for p in paths:
        try:
            data = tomllib.loads(Path(p).read_text())
        except (OSError, tomllib.TOMLDecodeError) as ex:
            rejected.append({"fichier": Path(p).name, "id": None, "raison": f"registre illisible : {type(ex).__name__}"})
            continue
        entries = data.get("service", [])
        if set(data) - {"service"} or not isinstance(entries, list):
            rejected.append({"fichier": Path(p).name, "id": None, "raison": "seules des entrées [[service]] sont admises"})
            continue
        for e in entries:
            sid = e.get("id") if isinstance(e, dict) else None
            try:
                v = validate(e)
                if v["id"] in seen:
                    raise Invalid("identifiant déjà déclaré")
            except Invalid as ex:
                rejected.append({"fichier": Path(p).name, "id": str(sid)[:41] if sid else None, "raison": str(ex)})
                continue
            seen.add(v["id"])
            ok.append(v | {"source": Path(p).name})
    return ok, rejected


# --- état réel ------------------------------------------------------------------------------------------------------

def _units(names: list[str]) -> dict:
    if not names:
        return {}
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", *names], capture_output=True, text=True, timeout=5)
        states = r.stdout.split()
        return dict(zip(names, states)) if len(states) == len(names) else {}
    except (OSError, subprocess.SubprocessError):
        return {}


def _http(url: str) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=PROBE_TIMEOUT) as r:
            return 200 <= r.status < 400, f"HTTP {r.status}"
    except urllib.error.HTTPError as ex:
        return False, f"HTTP {ex.code}"
    except (OSError, ValueError) as ex:
        return False, type(ex).__name__


def _page(url: str) -> tuple[int | None, str]:
    """Code HTTP et début du corps (pour vérifier une ancre) d'une page de fygo-ui."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=PROBE_TIMEOUT * 3) as r:
            return r.status, r.read(600_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as ex:
        return ex.code, ""
    except (OSError, ValueError):
        return None, ""


def route_state(url: str, code: int | None, body: str) -> tuple[str, str]:
    """État d'une page de fygo-ui d'après sa vraie réponse : la page répond, et l'ancre éventuelle existe dans la page."""
    path, _, anchor = url.partition("#")
    if path.startswith("/v1/"):
        return ("actif", f"API : HTTP {code} (clé exigée)") if code in (200, 401) else ("indisponible", f"API : HTTP {code}")
    if code != 200:
        return "indisponible", f"lien vérifié : {path} répond {code if code else 'pas'}"
    if anchor and f'id="{anchor}"' not in body and f"id='{anchor}'" not in body and f'"{anchor}"' not in body:
        return "indisponible", f"lien vérifié : section #{anchor} absente de {path}"
    return "actif", "page de fygo-ui, lien vérifié"


def _version(url: str) -> str | None:
    try:
        with urllib.request.urlopen(url, timeout=PROBE_TIMEOUT) as r:
            v = json.loads(r.read(4096) or b"{}").get("version")
            return str(v)[:40] if v else None
    except (OSError, ValueError, AttributeError):
        return None


def probe(services: list[dict], fygo_version: str, base: str | None = None) -> dict:
    """État de chaque service : actif, arrete (installé, arrêté ou injoignable), sans-interface (ligne de commande),
    prevu, inconnu (aucune sonde déclarée). Les sondes identiques ne sont faites qu'une fois."""
    units = sorted({s["sonde"][8:] for s in services if s.get("sonde", "").startswith("systemd:")})
    https = sorted({s["sonde"] for s in services if s.get("sonde", "").startswith("http")})[:MAX_PROBES]
    vers = sorted({s["version"] for s in services if s.get("version", "").startswith("http")})[:MAX_PROBES]
    routes = sorted({s["url"].split("#")[0] or "/" for s in services if s.get("sonde") == "route" and s.get("url")}) if base else []
    with ThreadPoolExecutor(8) as ex:
        hres = dict(zip(https, ex.map(_http, https)))
        vres = dict(zip(vers, ex.map(_version, vers)))
        pres = dict(zip(routes, ex.map(lambda p: _page(base + p), routes)))
    ures = _units(units)
    out = {}
    for s in services:
        sonde, etat, detail = s.get("sonde"), "inconnu", ""
        if s["maturite"] == "prevu":
            etat, detail = "prevu", "pas encore disponible"
        elif sonde == "route" and base and s.get("url"):
            etat, detail = route_state(s["url"], *pres.get(s["url"].split("#")[0] or "/", (None, "")))
        elif sonde == "route":
            etat, detail = "actif", "page de fygo-ui (lien non vérifié)"
        elif sonde and sonde.startswith("systemd:"):
            st = ures.get(sonde[8:], "inconnu")
            etat = "actif" if st == "active" else "arrete" if st in ("inactive", "failed", "deactivating") else "inconnu"
            detail = f"{sonde[8:]} : {st}"
        elif sonde:
            res = hres.get(sonde)
            etat, detail = ("actif" if res[0] else "arrete", res[1]) if res else ("inconnu", "sonde non faite (limite)")
        elif "url" not in s:
            etat, detail = "sans-interface", "ligne de commande" if s.get("commande") else "fichier ou réglage, sans interface"
        v = s.get("version")
        version = fygo_version if v == "fygo" else vres.get(v) if v and v.startswith("http") else v
        out[s["id"]] = {"etat": etat, "detail": detail, "version": version}
    # dépendances : un service dont une dépendance est arrêtée ou absente du registre est « indisponible » (sa propre sonde
    # peut répondre, mais il ne rend pas le service attendu) ; l'état de chaque dépendance est joint à l'entrée
    names = {s["id"]: s.get("nom", s["id"]) for s in services}
    for s in services:
        deps = [d.strip() for d in s.get("depend", "").split(",") if d.strip()]
        out[s["id"]]["dependances"] = [{"id": d, "nom": names.get(d, d), "etat": out[d]["etat"] if d in out else "absent"} for d in deps]
        down = [x for x in out[s["id"]]["dependances"] if x["etat"] in ("arrete", "absent")]
        if down and out[s["id"]]["etat"] in ("actif", "sans-interface", "inconnu"):
            out[s["id"]]["etat"] = "indisponible"
            out[s["id"]]["detail"] = "dépend de : " + ", ".join(f"{x['nom']} ({'arrêté' if x['etat'] == 'arrete' else 'absent du registre'})" for x in down)
    return out


_cache: dict = {"t": 0.0, "data": None}
_lock = threading.Lock()


def payload(system=None, *, paths: list[Path] | None = None, now: float | None = None, base: str | None = None) -> dict:
    """Registre validé + état réel, en cache CACHE_S secondes (une seule série de sondes à la fois)."""
    now = time.time() if now is None else now
    with _lock:
        if paths is None and _cache["data"] and now - _cache["t"] < CACHE_S:
            return _cache["data"]
        from .version import info
        vi = info()
        services, rejected = load(paths)
        states = probe(services, f"{vi.get('stable')} (dév. {vi.get('development')}) · {vi.get('commit')}", base=base)
        data = {"genere": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)), "cache_s": CACHE_S, "version": vi.get("label"),
                "categories": CATEGORIES, "maturites": MATURITES, "acces": ACCES, "vues": VUES,
                "services": [s | states[s["id"]] for s in services], "rejets": rejected,
                "accueil": [s["id"] for s in sorted((s for s in services if s.get("accueil")), key=lambda s: s["accueil"])]}
        if paths is None:
            _cache.update(t=now, data=data)
        return data
