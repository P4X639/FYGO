#!/usr/bin/env python3
"""Sélecteur de FYGO Chat (lot A, V0.8) : noms, descriptions, étiquettes, suggestions d'accueil, entrées secondaires masquées.

Passe uniquement par l'API d'administration d'Open WebUI (fiches de modèle, `meta.hidden`), sans toucher à l'adaptateur :
une entrée masquée reste utilisable (`@modèle` dans le message, ou son identifiant par l'API). Idempotent.
Les fiches sont privées (aucun droit accordé à d'autres comptes) : les droits par utilisateur sont l'objet du lot G.

  python3 -I scripts/openwebui-models.py            appliquer
  python3 -I scripts/openwebui-models.py --check    lister ce que voit le sélecteur, sans rien changer
  python3 -I scripts/openwebui-models.py --reset    supprimer les fiches FYGO : retour à la liste brute de l'adaptateur
Hors bac à sable, services lancés. Le jeton de session est obtenu en mémoire et jamais affiché.
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UI = __import__("os").environ.get("OWUI_URL", "http://127.0.0.1:8092")
OWNED = re.compile(r"^(fygo-rag|fygo-assistant|fygo-auto|fygo-fast)([:/].*)?$")


def call(path: str, tok: str, body=None):
    req = urllib.request.Request(UI + path, json.dumps(body).encode() if body is not None else None,
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def token() -> str:
    """Session d'administration : mot de passe saisi sans écho, jamais enregistré (décision du propriétaire, 17/11)."""
    import getpass
    f = ROOT / "var" / "openwebui" / "admin-credentials"
    known = re.search(r"courriel : (\S+)", f.read_text()).group(1) if f.exists() else ""
    email = input(f"Courriel administrateur [{known}] : ").strip() or known
    cred = {"email": email, "password": getpass.getpass("Mot de passe administrateur (non affiché, non enregistré) : ")}
    req = urllib.request.Request(UI + "/api/v1/auths/signin", json.dumps(cred).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=30))["token"]


def entries_ids(tok: str) -> list[str]:
    return [m["id"] for m in call("/api/models", tok)["data"]]


def S(title: str, sub: str, content: str) -> dict:
    return {"title": [title, sub], "content": content}


def plan(models: list[dict], kb_desc: dict, local: list[str]) -> dict[str, dict]:
    """Fiche voulue pour chaque identifiant servi par l'adaptateur (aucun identifiant n'est inventé)."""
    at = " · ".join(f"@{m}" for m in local)
    out = {}
    for m in models:
        i = m["id"]
        if i == "fygo-rag":
            out[i] = {"name": "FYGO RAG · bases automatiques", "tags": ["Documents"], "hidden": False,
                      "description": "Répond à partir de vos documents et cite chaque extrait. Choisit les bases pertinentes ; "
                                     f"@base pour les choisir (plusieurs possibles), {at} pour changer de modèle. « aide » : mode d'emploi.",
                      "suggestions": [S("Aide", "bases, modèles, exemples", "aide"),
                                      S("Quels documents", "sont disponibles ?", "Quels documents sont disponibles ?"),
                                      S("@python-docs", "À quoi sert functools.lru_cache ?", "@python-docs À quoi sert functools.lru_cache et comment vider son cache ?"),
                                      S("Comparer", "deux bases à la fois", "@ia-recherche @defi-inference Que propose QLoRA pour affiner un grand modèle ?")]}
        elif i.startswith("fygo-rag:") and "/" not in i:
            kb = i.split(":", 1)[1]
            out[i] = {"name": f"FYGO RAG · {kb}", "tags": ["Documents", "Une base"], "hidden": False,
                      "description": f"Seulement la base {kb} : {kb_desc.get(kb, '')}".strip(" :"),
                      "suggestions": [S("Liste", f"les documents de {kb}", f"Liste les documents de {kb}"), S("Aide", "mode d'emploi", "aide")]}
        elif i == "fygo-assistant":
            out[i] = {"name": "FYGO Assistant", "tags": ["Assistant"], "hidden": False,
                      "description": "Point d'entrée : explique FYGO (documentation fygo-docs, commandes vérifiées), cherche dans vos bases, "
                                     "applique skills, pipelines et outils MCP ; missions et images seulement sur votre « oui ».",
                      "suggestions": [S("Administrer FYGO", "ajouter une base documentaire", "Comment ajouter une nouvelle base documentaire pour le RAG ?"),
                                      S("Que peux-tu faire ?", "outils et droits réels", "Que peux-tu faire ? Liste tes outils réels."),
                                      S("Une image", "paysage, en PNG", "Génère une image paysage en PNG : un phare au lever du soleil, aquarelle."),
                                      S("Anonymiser", "un texte", "Anonymise ce texte : écrire à jeanne.martin@example.org ou au 06 12 34 56 78."),
                                      S("Où en est", "la dernière mission ?", "Où en est la dernière mission ?")]}
        elif i == "fygo-auto":
            out[i] = {"name": "Sans documents · modèle automatique", "tags": ["Sans documents"], "hidden": False,
                      "description": "Conversation libre avec le meilleur modèle local mesuré, sans base documentaire ni outil.", "suggestions": []}
        elif OWNED.match(i) or i in local:
            out[i] = {"name": m.get("name") or i, "tags": ["Avancé"], "hidden": True,
                      "description": "Variante masquée : utilisable par @modèle dans le message.", "suggestions": []}
    return out


def grants_for(readers: list[str]) -> list[dict]:
    return [{"principal_type": "user", "principal_id": u, "permission": "read"} for u in readers]


def get_grants(tok: str, i: str) -> list[dict]:
    """Droits d'une fiche : se lisent par `GET /model?id=` et s'écrivent par `POST /model/access/update`. Constats du
    17/11 (Open WebUI 0.13.3) : `/model/update` ignore les droits, et `/models/export` peut renvoyer une liste vide à
    l'administrateur (BYPASS_ADMIN_ACCESS_CONTROL désactivé) — il n'est plus utilisé."""
    g = (fiche(tok, i) or {}).get("access_grants") or []
    return [{k: x[k] for k in ("principal_type", "principal_id", "permission")} for x in g]


def fiche(tok: str, i: str) -> dict | None:
    try:
        return call(f"/api/v1/models/model?id={urllib.parse.quote(i, safe='')}", tok)
    except urllib.error.HTTPError as e:
        if e.code in (401, 404):
            return None
        raise


def fiches(tok: str) -> list[str]:
    """Identifiants servis qui ont une fiche Open WebUI (ceux de l'adaptateur et les autres)."""
    return [i for i in entries_ids(tok) if fiche(tok, i)]


def set_grants(tok: str, i: str, grants: list[dict]) -> None:
    call("/api/v1/models/model/access/update", tok, {"id": i, "access_grants": grants})


def revoke_readers(tok: str, ids: set[str], orphans: bool = False, dry: bool = False) -> int:
    """Retire des fiches les droits donnés aux comptes `ids` ; avec `orphans`, aussi ceux de tout compte qui n'existe plus.
    Renvoie le nombre de droits retirés (avec `dry` : à retirer, sans rien changer)."""
    existing: set[str] = set()
    page = 1
    while orphans:                                        # toutes les pages : un compte existant ne doit jamais passer pour orphelin
        users = (call(f"/api/v1/users/?page={page}", tok) or {}).get("users", [])
        if not users:
            break
        existing |= {u["id"] for u in users}
        page += 1
    n = 0
    for i in fiches(tok):
        g = get_grants(tok, i)
        keep = [x for x in g if not (x["principal_type"] == "user" and (x["principal_id"] in ids or (orphans and x["principal_id"] not in existing)))]
        if len(keep) != len(g):
            n += len(g) - len(keep)                       # compté aussi en contrôle (`dry`) : sinon « 0 restant » ne prouve rien
            if not dry:
                set_grants(tok, i, keep)
    return n


def main(argv: list[str], tok: str | None = None, readers: list[str] | None = None) -> int:
    """`tok` : session d'administration fournie par l'appelant (scripts/openwebui-test-account.py) ; `readers` : comptes
    qui reçoivent le droit de lecture sur les fiches FYGO (compte de test). Renvoie le nombre de fiches quand `readers`."""
    tok = tok or token()
    raw = call("/api/models", tok)["data"]
    if "--check" in argv:
        vis = [m for m in raw if not ((m.get("info") or {}).get("meta") or {}).get("hidden")]
        print(f"{len(vis)} entrées visibles sur {len(raw)} :")
        for m in vis:
            print(f"- {m['name']}  ({m['id']})")
        return 0
    entries = set(fiches(tok))
    if "--reset" in argv:
        n = 0
        for i in entries:
            if OWNED.match(i) or i in [m["id"] for m in raw if (m.get("owned_by") == "fygo")]:
                call(f"/api/v1/models/model/delete?id={urllib.parse.quote(i, safe='')}", tok, {})
                n += 1
        print(f"{n} fiche(s) supprimée(s) : le sélecteur montre de nouveau la liste brute de l'adaptateur")
        return 0
    sys.path.insert(0, str(ROOT))
    from fygo.system import System
    s = System()
    kb_desc = {k["name"]: k.get("description") or "" for k in s.knowledge.list()}
    local = [m.name for m in s.brain.available("chat") if m.endpoint == "local"]
    adapter_models = [m for m in raw if m.get("owned_by") == "fygo" or OWNED.match(m["id"])]
    created = updated = 0
    for i, p in plan(adapter_models, kb_desc, local).items():
        form = {"id": i, "base_model_id": None, "name": p["name"], "params": {}, "access_grants": grants_for(readers or []),
                "meta": {"description": p["description"], "tags": [{"name": t} for t in p["tags"]], "hidden": p["hidden"],
                         "suggestion_prompts": p["suggestions"] or None}}
        if i in entries:
            call(f"/api/v1/models/model/update?id={urllib.parse.quote(i, safe='')}", tok, form)
            updated += 1
        else:
            call("/api/v1/models/create", tok, form)
            created += 1
        if readers:                                       # /model/update ignore les droits : ajout explicite, sans effacer les autres
            g = get_grants(tok, i)
            set_grants(tok, i, g + [x for x in grants_for(readers) if x not in g])
    print(f"{created} fiche(s) créée(s), {updated} mise(s) à jour")
    # FYGO Assistant : choix par défaut et premier du sélecteur (réglage à chaud ; scripts/openwebui.sh le reprend au redémarrage)
    conf = call("/api/v1/configs/models", tok)
    order = [i for i in ["fygo-assistant", "fygo-rag"] + sorted(k for k in entries_ids(tok) if k.startswith("fygo-rag:")) + ["fygo-auto"]]
    conf.update({"DEFAULT_MODELS": "fygo-assistant", "MODEL_ORDER_LIST": order})
    call("/api/v1/configs/models", tok, conf)
    print("modèle par défaut : fygo-assistant ; ordre :", ", ".join(order))
    if readers is not None:
        return created + updated
    return main(["--check"], tok=tok)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except urllib.error.HTTPError as e:
        print(f"Open WebUI a refusé : {e.code} {e.read()[:300]!r}")
        sys.exit(1)
