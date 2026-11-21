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

V0.11 (docs/V011-PORTAIL.md) : « code disponible » est distinct de « fonction utilisable ». Un service peut déclarer
- « option » : réglage de fygo.toml qui conditionne la fonction (« chat.outils_donnees », « ui.auth=session ») ; lu dans la
  configuration de l'instance, jamais modifié ; réglage absent ou différent → état « desactive » (code présent, fonction coupée) ;
- « outil » : outil du chat dont la présence dans chat/tools.py est vérifiée ;
- « limites » (obligatoire) et « permission » (droit précis requis, en plus du niveau d'accès).
Le code d'une commande `python3 -m fygo X` est vérifié dans l'aide réelle de fygo ; un script, par son existence.
La recherche par intention (search) ne propose un service que s'il couvre TOUS les termes reconnus de la demande ; sinon
elle répond honnêtement qu'aucun service ne correspond, au lieu d'orienter vers un service inadapté.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import unicodedata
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
          "depend", "prerequis", "accueil", "usages", "ressources", "limites", "permission", "option", "outil", "intentions", "module"}
REQUIRED = ("id", "nom", "description", "categorie", "maturite", "acces", "limites")
LIMITS = {"id": 41, "nom": 80, "description": 300, "commande": 200, "doc": 120, "version": 120, "url": 200, "sonde": 200,
          "depend": 200, "prerequis": 240, "accueil": 1, "usages": 240, "ressources": 160, "limites": 300, "permission": 160,
          "option": 120, "outil": 40, "intentions": 240, "module": 120}
# V0.11 : statut affiché (la mission demande production / expérimental / désactivé / prévu) et niveau de disponibilité
STATUTS = {"production": "Production", "experimental": "Expérimental", "desactive": "Désactivé", "prevu": "Prévu"}
DISPONIBILITES = {
    "immediate": "Utilisable maintenant (vérifié)",
    "commande": "Utilisable en ligne de commande (code vérifié ; exécution non testée par le portail)",
    "chat": "Utilisable dans FYGO Chat (outil présent et activé ; non essayé par le portail)",
    "reglage": "Réglage actif (code vérifié ; effet non mesuré par le portail)",
    "sur-activation": "Code disponible, fonction désactivée (activation par le propriétaire)",
    "arretee": "Installée, arrêtée",
    "indisponible": "Indisponible",
    "prevue": "Pas encore disponible",
    "non-verifiee": "Non vérifiée (aucune sonde)",
    "fichier": "Fichier présent (consultation et modification par le propriétaire)",
}
OPTION_RE = re.compile(r"^([a-z][a-z0-9_]*(?:\.[a-z0-9_]+){1,4})(?:=([A-Za-z0-9_-]{1,40}))?$")
OPTION_DENY = re.compile(r"key|secret|token|password|passwd|credential|cle", re.I)   # jamais de réglage sensible
TOOL_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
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
    if "module" in e and (not DOC_RE.match(e["module"]) or ".." in e["module"] or e["module"].startswith("/")):
        raise Invalid("module invalide (chemin relatif au dépôt)")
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
    if "option" in e:
        conds = [c.strip() for c in e["option"].split("&")]
        if len(conds) > 3 or not all(OPTION_RE.match(c) for c in conds) or any(OPTION_DENY.search(c) for c in conds):
            raise Invalid("option invalide (« section.cle » ou « section.cle=valeur », 3 au plus, aucun réglage sensible)")
    if "outil" in e and not TOOL_RE.match(e["outil"]):
        raise Invalid("outil invalide (nom d'outil du chat)")
    if e["maturite"] == "prevu" and "commande" in e:
        raise Invalid("un service prévu n'a pas de commande")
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


def _enabled(names: list[str]) -> dict:
    """V0.12 : unité arrêtée volontairement (« disabled ») ou arrêtée alors qu'elle devrait tourner (« enabled ») ?
    Lecture seule (`systemctl --user is-enabled`) ; vide si illisible."""
    if not names:
        return {}
    try:
        r = subprocess.run(["systemctl", "--user", "is-enabled", *names], capture_output=True, text=True, timeout=5)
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


_SUBCOMMANDS: set | None = None


def subcommands() -> set:
    """Sous-commandes réellement déclarées par `python3 -m fygo --help` (lue une fois par processus ; vide si illisible)."""
    global _SUBCOMMANDS
    if _SUBCOMMANDS is None:
        try:
            r = subprocess.run([sys.executable, "-m", "fygo", "--help"], cwd=ROOT, capture_output=True, text=True, timeout=20)
            m = re.search(r"\{([a-z,-]+)\}", r.stdout)
            _SUBCOMMANDS = set(m.group(1).split(",")) if m else set()
        except (OSError, subprocess.SubprocessError):
            _SUBCOMMANDS = set()
    return _SUBCOMMANDS


def code_state(s: dict) -> dict:
    """Le code d'une fonction est-il présent ? Vérifié pour les commandes `python3 -m fygo X`, les scripts et les outils du chat."""
    checks, missing = [], []
    cmd = s.get("commande", "")
    subs = re.findall(r"python3 -m fygo ([a-z-]+)", cmd)
    if subs:
        known = subcommands()
        if not known:
            return {"etat": "non-verifie", "detail": "aide de fygo illisible"}
        checks += [f"fygo {x}" for x in subs]
        missing += [f"fygo {x}" for x in subs if x not in known]
    for sc in re.findall(r"(scripts/[A-Za-z0-9_.-]+)", cmd):
        checks.append(sc)
        if not (ROOT / sc).is_file():
            missing.append(sc)
    if s.get("outil"):
        checks.append(f"outil {s['outil']}")
        try:
            if f'Tool("{s["outil"]}"' not in (ROOT / "chat" / "tools.py").read_text():
                missing.append(f"outil {s['outil']}")
        except OSError:
            missing.append(f"outil {s['outil']}")
    if s.get("module"):
        checks.append(s["module"])
        if not (ROOT / s["module"]).is_file():
            missing.append(s["module"])
    if missing:
        return {"etat": "absent", "detail": "introuvable : " + ", ".join(missing)}
    if checks:
        return {"etat": "present", "detail": "vérifié : " + ", ".join(checks)}
    if s.get("sonde") or s.get("url"):
        return {"etat": "present" if s["maturite"] != "prevu" else "absent", "detail": "service ou page (voir l'état)"}
    if s.get("doc") and not s.get("option"):                     # V0.12 : fonction portée par un fichier (fygo.toml…)
        return ({"etat": "present", "detail": f"vérifié : {s['doc']} présent"} if (ROOT / s["doc"]).is_file()
                else {"etat": "absent", "detail": f"introuvable : {s['doc']}"})
    return {"etat": "non-verifie", "detail": "rien à vérifier (réglage ou document)"}


def option_state(spec: str, cfg) -> tuple[bool | None, str]:
    """(remplie ?, explication) pour une condition de réglage ; None si la configuration n'est pas lisible.
    La valeur affichée se limite à un booléen ou à « différent de … » : aucune valeur de réglage n'est recopiée."""
    if cfg is None:
        return None, f"réglage {spec} non lu"
    parts = []
    ok = True
    for c in (x.strip() for x in spec.split("&")):
        key, _, want = c.partition("=")
        v = cfg.get(key, None)
        if want:
            good = isinstance(v, str) and v == want
            parts.append(f"{key} = « {want} »" if good else f"{key} différent de « {want} »")
        else:
            good = v is True
            parts.append(f"{key} = true" if good else f"{key} = {'false' if v is False else 'absent' if v is None else 'non booléen'}")
        ok = ok and good
    return ok, "réglage : " + ", ".join(parts)


def availability(s: dict, etat: str, code: str) -> str:
    fixed = {"actif": "immediate", "desactive": "sur-activation", "arrete": "arretee", "indisponible": "indisponible",
             "prevu": "prevue"}.get(etat)
    if fixed or etat != "sans-interface" or code != "present":
        return fixed or "non-verifiee"
    return "chat" if s.get("outil") else "commande" if s.get("commande") else "reglage" if s.get("option") else \
        "fichier" if s.get("doc") else "non-verifiee"


def probe(services: list[dict], fygo_version: str, base: str | None = None, cfg=None) -> dict:
    """État de chaque service : actif, arrete (installé, arrêté ou injoignable), sans-interface (ligne de commande),
    desactive (code présent, réglage coupé), prevu, indisponible (dépendance ou lien), non-verifie / inconnu (aucune
    vérification possible). Les sondes identiques ne sont faites qu'une fois. Aucun service n'est « actif » sans
    vérification réelle : une page non demandée reste « non-verifie »."""
    units = sorted({s["sonde"][8:] for s in services if s.get("sonde", "").startswith("systemd:")})
    # V0.11 : l'adresse d'interface d'un service externe est demandée elle aussi (l'unité active ne prouve pas la page)
    ext = {s["url"] for s in services if s.get("url", "").startswith("http") and s.get("vue") != "api" and s.get("sonde") != s["url"]
           and s["maturite"] != "prevu"}
    https = sorted({s["sonde"] for s in services if s.get("sonde", "").startswith("http")} | ext)[:MAX_PROBES]
    vers = sorted({s["version"] for s in services if s.get("version", "").startswith("http")})[:MAX_PROBES]
    # pages de fygo-ui : celles sondées « route », et (V0.11) celles d'un service sondé autrement (minuterie, unité)
    routes = sorted({s["url"].split("#")[0] or "/" for s in services if s.get("url", "").startswith("/") and s["maturite"] != "prevu"
                     and (s.get("sonde") == "route" or (s.get("sonde") and s.get("vue") != "api"))}) if base else []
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
            etat, detail = "non-verifie", "page de fygo-ui (lien non vérifié)"
        elif sonde and sonde.startswith("systemd:"):
            st = ures.get(sonde[8:], "inconnu")
            etat = "actif" if st == "active" else "arrete" if st in ("inactive", "failed", "deactivating") else "inconnu"
            detail = f"{sonde[8:]} : {st}"
        elif sonde:
            res = hres.get(sonde)
            etat, detail = ("actif" if res[0] else "arrete", res[1]) if res else ("inconnu", "sonde non faite (limite)")
        elif "url" not in s:
            etat, detail = "sans-interface", "ligne de commande" if s.get("commande") else "fichier ou réglage, sans interface"
        if etat == "actif" and sonde != "route" and s.get("url", "").startswith("/") and s.get("vue") != "api" and base:
            pst, pdet = route_state(s["url"], *pres.get(s["url"].split("#")[0] or "/", (None, "")))
            if pst != "actif":                                          # minuterie active, mais la page ne répond pas
                etat, detail = "indisponible", f"{detail} ; {pdet}"
            else:
                detail = f"{detail} ; page vérifiée"
        if etat == "actif" and s.get("url") in ext:                   # unité ou sonde active : la page répond-elle ?
            res = hres.get(s["url"])
            if not res or not res[0]:
                etat, detail = "indisponible", f"{detail} ; adresse {s['url']} : {res[1] if res else 'non vérifiée (limite)'}"
            else:
                detail = f"{detail} ; adresse vérifiée ({res[1]})"
        code = code_state(s)
        if code["etat"] == "absent" and etat in ("actif", "sans-interface", "inconnu", "non-verifie"):
            etat, detail = "indisponible", "code " + code["detail"]
        opt = None
        if s.get("option") and etat != "prevu":
            ok, why = option_state(s["option"], cfg)
            opt = {"condition": s["option"], "remplie": ok, "detail": why}
            if ok is False:
                etat, detail = "desactive", f"fonction désactivée ({why})"
            elif ok is None and etat in ("actif", "sans-interface"):
                etat, detail = "non-verifie", why
        v = s.get("version")
        version = fygo_version if v == "fygo" else vres.get(v) if v and v.startswith("http") else v
        out[s["id"]] = {"etat": etat, "detail": detail, "version": version, "code": code, "option_etat": opt}
        if etat == "arrete" and sonde and sonde.startswith("systemd:"):
            out[s["id"]]["unite"] = sonde[8:]
    # dépendances : un service dont une dépendance est arrêtée ou absente du registre est « indisponible » (sa propre sonde
    # peut répondre, mais il ne rend pas le service attendu) ; l'état de chaque dépendance est joint à l'entrée
    names = {s["id"]: s.get("nom", s["id"]) for s in services}
    for s in services:
        deps = [d.strip() for d in s.get("depend", "").split(",") if d.strip()]
        out[s["id"]]["dependances"] = [{"id": d, "nom": names.get(d, d), "etat": out[d]["etat"] if d in out else "absent"} for d in deps]
        down = [x for x in out[s["id"]]["dependances"] if x["etat"] in ("arrete", "absent")]
        if down and out[s["id"]]["etat"] in ("actif", "sans-interface", "inconnu", "non-verifie"):
            out[s["id"]]["etat"] = "indisponible"
            out[s["id"]]["detail"] = "dépend de : " + ", ".join(f"{x['nom']} ({'arrêté' if x['etat'] == 'arrete' else 'absent du registre'})" for x in down)
    stopped = sorted({o["unite"] for o in out.values() if o.get("unite")})
    enabled = _enabled(stopped)
    for o in out.values():
        if o.get("unite"):
            o["unite_activee"] = enabled.get(o.pop("unite"), "inconnu")
    for s in services:
        o = out[s["id"]]
        o["disponibilite"] = availability(s, o["etat"], o["code"]["etat"])
        o["statut"] = ("desactive" if o["etat"] == "desactive" else "prevu" if s["maturite"] == "prevu"
                       else "production" if s["maturite"] == "production" else "experimental")
        o["autorisation"] = ACCES.get(s.get("acces"), s.get("acces") or "non déclaré") + (f" · {s['permission']}" if s.get("permission") else "")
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
        cfg = getattr(system, "cfg", None)
        if cfg is None:
            from .config import Config
            cfg = Config()
        states = probe(services, f"{vi.get('stable')} (dév. {vi.get('development')}) · {vi.get('commit')}", base=base, cfg=cfg)
        from .portal_sections import ETATS_PUBLICS, build, public_state
        merged = []
        for s in services:
            m = s | states[s["id"]]
            m["etat_public"], m["etat_public_raison"] = public_state(m)   # V0.12 : cinq états, dérivés de l'état vérifié
            merged.append(m)
        data = {"genere": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)), "cache_s": CACHE_S, "version": vi.get("label"),
                "categories": CATEGORIES, "maturites": MATURITES, "acces": ACCES, "vues": VUES,
                "statuts": STATUTS, "disponibilites": DISPONIBILITES, "etats_publics": ETATS_PUBLICS,
                "compte_public": {k: sum(1 for m in merged if m["etat_public"] == k) for k in ETATS_PUBLICS},
                "sections": build(merged, system),
                "services": merged, "rejets": rejected,
                "accueil": [s["id"] for s in sorted((s for s in services if s.get("accueil")), key=lambda s: s["accueil"])]}
        if paths is None:
            _cache.update(t=now, data=data)
        return data


# --- recherche par intention (V0.11) ----------------------------------------------------------------------------------
# Règle : un service n'est proposé que s'il couvre TOUS les termes reconnus de la demande (au plus un terme manquant à
# partir de quatre), et seulement si les mots inconnus du registre restent minoritaires ; sinon la réponse est
# « aucun service ne correspond », jamais un service approchant présenté comme la solution. Les termes sont ramenés à
# une racine (accents, pluriels, suffixes courants) et rapprochés par un petit lexique de synonymes, explicite ci-dessous.

STOP = set("""a au aux avec ce ces cet cette d de des du en et je j l la le les leur leurs ma me mes mon moi ne nos notre
nous on ou par pas plus pour qu que quel quelle quels quelles qui sa se ses son sur ta te tes ton tu un une vos votre vous y
est sont etre avoir faire fais fait voir veux voudrais souhaite peux puis pouvoir comment dans depuis partir aide
aider moyen possible quoi deux trois tout tous toute toutes cours entre chez via ici the of to and fygo os
connaitre savoir consulter afficher montrer obtenir ont as avez ai suis es""".split())
PHRASES = {"intelligence artificielle": "ia", "a partir d": "depuis", "en ligne": "web", "feuille de route": "feuilleroute",
           "ligne de commande": "cli", "multi agents": "multiagents", "multi-agents": "multiagents"}
SYNONYMES = [   # groupes d'équivalence (mots courants, ramenés à leur racine au chargement)
    "excel xlsx xls tableur classeur", "photo image illustration dessin visuel", "modifier retoucher editer changer transformer",
    "generer creer produire fabriquer", "chercher rechercher trouver", "internet web", "sante etat", "suivre surveiller superviser",
    "rapide rapidite vitesse debit", "utilisation occupation ressources", "nouveaute innovation", "question demander interroger",
    "document fichier", "reprendre reprise relancer", "annuler annulation arreter", "sauvegarder sauvegarde copie",
    "restaurer restauration", "comparer comparaison", "droit autorisation autoriser permission role", "graphique courbe diagramme", "erreur incident panne",
]
_SUFFIXES = ("issements", "issement", "ements", "ement", "ations", "ation", "aisons", "aison", "ateurs", "ateur", "ances", "ance",
             "ences", "ence", "iques", "ique", "ables", "able", "euses", "euse", "eurs", "eur", "ites", "ite", "ees", "ee", "er",
             "ez", "es", "e")
FIELD_W = {"intentions": 3.0, "usages": 3.0, "nom": 2.5, "id": 1.5, "categorie": 1.0, "description": 1.0}


def _fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c)).replace("œ", "oe")
    t = re.sub(r"\b([cdjlmnst]|qu)['’]", " ", t)                 # élisions : l'image, d'un, qu'il
    for k, v in PHRASES.items():
        t = t.replace(k, v)
    return t


def stem(w: str) -> str:
    if len(w) > 3 and w[-1] in "sx":
        w = w[:-1]
    for suf in _SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[:-len(suf)]
    return w


def terms(text: str) -> list[str]:
    return [stem(w) for w in re.findall(r"[a-z0-9]+", _fold(text)) if w not in STOP and (len(w) > 1 or w.isdigit())]


_SYN: dict[str, set] = {}
for _g in SYNONYMES:
    _grp = {stem(w) for w in _g.split()}
    for _w in _grp:
        _SYN.setdefault(_w, set()).update(_grp)


def _fields(s: dict) -> dict[str, set]:
    return {f: set(terms(s.get(f, "") if f != "categorie" else CATEGORIES.get(s["categorie"], "")))
            | (set(terms(s["id"].replace("-", " "))) if f == "id" else set()) for f in FIELD_W}


def search(q: str, services: list[dict], states: dict | None = None) -> dict:
    """Services qui répondent à une demande en langage courant, classés ; liste vide et message honnête sinon."""
    q = (q or "")[:200]
    qt = list(dict.fromkeys(terms(q)))
    words = [w for w in re.findall(r"[a-z0-9]+", _fold(q)) if w not in STOP and (len(w) > 1 or w.isdigit())]
    word = {}
    for w in words:                                            # racine → mot tel que tapé (sans accents), pour les messages
        word.setdefault(stem(w), w)
    fields = {s["id"]: _fields(s) for s in services}
    vocab = set().union(*(set().union(*f.values()) for f in fields.values())) if fields else set()
    known = [t for t in qt if ({t} | _SYN.get(t, set())) & vocab]
    unknown = [t for t in qt if t not in known]
    out = {"q": q, "termes": [word.get(t, t) for t in known], "inconnus": [word.get(t, t) for t in unknown], "resultats": [],
           "message": ""}
    if not qt:
        return out
    if not known or (unknown and len(unknown) >= len(known)):      # les mots inconnus doivent rester minoritaires
        out["message"] = ("Aucun service de FYGO OS ne correspond à cette demande"
                          + (f" (termes non reconnus : {', '.join(out['inconnus'])})" if unknown else "") + ".")
        return out
    # l'action demandée (premier mot porteur, à l'infinitif) doit être connue : « fusionner deux fichiers Excel » ne doit pas
    # renvoyer vers l'analyse de données au seul motif que « fichier » et « Excel » y figurent
    if words and words[0].endswith(("er", "ir", "re")) and stem(words[0]) in unknown:
        out["message"] = f"Aucun service de FYGO OS ne propose l'action « {words[0]} » (termes reconnus : {', '.join(out['termes'])})."
        return out
    res = []
    for s in services:
        f, score, covered = fields[s["id"]], 0.0, []
        for t in known:
            alts = {t} | _SYN.get(t, set())
            hit = [w for name, w in FIELD_W.items() if alts & f[name]]
            if hit:
                covered.append(t)
                score += sum(hit) + (0.5 if t in set().union(*f.values()) else 0)   # mot exact > synonyme
        miss = len(known) - len(covered)
        if miss == 0 or (len(known) >= 4 and miss == 1):
            st = (states or {}).get(s["id"], {})
            # à couverture égale, une fonction utilisable passe avant une fonction désactivée, arrêtée ou prévue
            bonus = {"actif": 0.3, "sans-interface": 0.3, "desactive": -1.0, "prevu": -1.0, "arrete": -0.5}.get(st.get("etat"), 0)
            res.append({"id": s["id"], "score": round(score + bonus - 2 * miss, 2), "couverts": covered,
                        "manquants": [t for t in known if t not in covered]})
    res.sort(key=lambda r: -r["score"])
    out["resultats"] = res[:8]
    if not res:
        out["message"] = ("Aucun service de FYGO OS ne fait cela : les termes « " + " », « ".join(out["termes"])
                          + " » existent séparément dans le registre, mais aucun service ne les réunit.")
    return out
