"""Vérification déterministe des affirmations chiffrées d'un livrable (V0.11, chantier « missions robustes »).

Défaut corrigé : le relecteur (un modèle) a accepté deux erreurs factuelles (V0.10, cas réel n° 1). Une étape exécutée
n'est pas un résultat correct, et l'avis d'un modèle n'est pas une preuve.

Règle : chaque nombre affirmé dans un livrable texte doit se retrouver dans une SOURCE indépendante de la rédaction :
  - la sortie d'un outil qui calcule ou lit une source (py_run, kb_search, web_*, memory_search, MCP, tests_run,
    fs_read / fs_grep d'un fichier que la mission n'a PAS écrit elle-même), lue dans le journal complet des preuves
    (fygo/guardian.evidence_path, hors de l'espace de travail) ;
  - le texte d'un extrait de base cité par le livrable ([base · document #n/N]) ;
  - les données d'entrée de la mission (dossier donnees/, copié par --data) ;
  - la consigne elle-même.
Ne comptent PAS : ce que l'agent a écrit (fs_write / fs_edit), relu ensuite (fs_read d'un fichier écrit par la mission),
ni le compte rendu des agents. Un nombre introuvable rend l'affirmation « à vérifier » : jamais « vraie ».

Concordance : même valeur au niveau de précision de l'affirmation (12,3 couvre 12,34 ; 1 234 couvre 1234), ou en
pourcentage (12,5 % couvre 0,125). Un nombre isolé de 0 à 10 sans unité (numéros, « trois points ») n'est pas contrôlé ;
les années, renvois, adresses, noms de fichiers et identifiants (gpt-oss-20b, V0.10) non plus.

Limites (docs/V011-MISSIONS-SECURITE.md) : un nombre peut coïncider par hasard avec une source sans en provenir ; un
calcul « blanchi » par py_run (print(42)) passe pour une source ; le sens de la phrase n'est pas contrôlé ici (voir la
confrontation phrase / extrait de fygo/checks.py).
"""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

# nombre : milliers séparés par espace / espace insécable / espace fine, décimale « , » ou « . », signe facultatif
_SP = "[   ]"
NUMBER = re.compile(rf"(?<![\w.,/#·-])([-−]?\d{{1,3}}(?:{_SP}\d{{3}})+(?:[.,]\d+)?|[-−]?\d+(?:[.,]\d+)?)(?![\w]|[.,]\d)(\s?%)?")
CITE = re.compile(r"\[[^\[\]\n]{1,200}#\d+/\d+\]")
URL = re.compile(r"https?://\S+|\b[\w-]+(?:\.[\w-]+)+/\S*")
DATETIME = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{1,2}:\d{2}(?::\d{2})?)?|\b\d{1,2}[:h]\d{2}(?::\d{2})?\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
FILE = re.compile(r"\b[\w-]+\.(?:md|txt|py|json|csv|html|toml|png|jpg|webp|xlsx|pdf)\b")
LIST_MARK = re.compile(r"^\s*(?:#+\s*)?\d+[.)]\s")
UNIT_AFTER = re.compile(r"^\s?(?:%|€|\$|°|×|x\b|k?g\b|[kKMGT]i?[oB]\b|Go|Mo|Gio|Mio|ms\b|s\b|min\b|h\b|t/s|jetons|tokens|W\b|kWh|m\b|km\b|cm\b|mm\b|ans?\b|jours?\b|mois\b|fois\b|points?\b|lignes?\b|mots\b|personnes|clients|ventes|euros?)", re.I)

# outils dont la sortie peut servir de source ; fs_write / fs_edit n'en sont jamais
SOURCE_TOOLS_READ = {"fs_read", "fs_grep"}
NOT_SOURCES = {"fs_write", "fs_edit", "fs_list", "memory_save", "media_generate", "media_edit"}


def _value(raw: str) -> tuple[Decimal, int] | None:
    """Valeur décimale et nombre de décimales d'un nombre écrit à la française ou à l'anglaise."""
    t = re.sub(_SP, "", raw).replace("−", "-")
    if "," in t and "." in t:                      # 1,234.5 (anglais)
        t = t.replace(",", "")
    t = t.replace(",", ".")
    try:
        v = Decimal(t)
    except InvalidOperation:
        return None
    dec = len(t.split(".", 1)[1]) if "." in t else 0
    return v, dec


def _masked(text: str) -> str:
    """Texte où renvois, adresses, noms de fichiers et blocs de code sont neutralisés (leurs chiffres ne sont pas des affirmations)."""
    t = re.sub(r"```.*?```", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    for rx in (CITE, URL, FILE, DATETIME):
        t = rx.sub(lambda m: " " * len(m.group(0)), t)
    return t


def claims(text: str) -> list[dict]:
    """Affirmations chiffrées d'un texte : [{"ligne", "nombre", "valeur", "decimales", "pourcent"}]."""
    out = []
    for line, orig in zip(_masked(text).splitlines(), text.splitlines()):
        if not line.strip() or line.lstrip().startswith("|---"):
            continue
        body = LIST_MARK.sub(lambda m: " " * len(m.group(0)), line)
        for m in NUMBER.finditer(body):
            got = _value(m.group(1))
            if got is None:
                continue
            v, dec = got
            pct = bool(m.group(2))
            unit = pct or bool(UNIT_AFTER.match(body[m.end(1):]))
            if dec == 0 and 0 <= v <= 10 and not unit:
                continue                            # numéros, « trois points », quantités triviales
            if dec == 0 and 1900 <= v <= 2100 and not unit:
                continue                            # années : contrôlées par le relecteur, pas ici
            out.append({"ligne": orig.strip()[:200], "nombre": m.group(0).strip(), "valeur": v, "decimales": dec, "pourcent": pct})
    return out


def numbers_in(text: str) -> list[Decimal]:
    """Tous les nombres d'une source (sans exclusion). « 1,234 » est ambigu : les deux lectures sont retenues."""
    vals = []
    for m in re.finditer(rf"[-−]?\d{{1,3}}(?:{_SP}\d{{3}})+(?:[.,]\d+)?|[-−]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?", text or ""):
        raw = m.group(0)
        got = _value(raw) if "e" not in raw.lower() else (Decimal(raw.replace("−", "-")), 0)
        if got:
            vals.append(got[0])
        if re.fullmatch(r"\d{1,3},\d{3}", raw):
            vals.append(Decimal(raw.replace(",", "")))
    return vals


def _matches(claim: dict, value: Decimal) -> bool:
    """Même valeur à la précision de l'affirmation (écart d'au plus une demi-unité du dernier chiffre écrit) ;
    pour un pourcentage, la proportion correspondante (0,125 pour 12,5 %) est acceptée aussi."""
    half = Decimal(1).scaleb(-claim["decimales"]) / 2
    for c in [value] + ([value * 100] if claim["pourcent"] else []):
        if abs(c - claim["valeur"]) <= half:
            return True
    return False


def load_evidence(path: Path | None) -> list[dict]:
    """Lignes du journal des preuves ; une ligne coupée (arrêt brutal) est ignorée."""
    out = []
    if path is None or not Path(path).is_file():
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def sources(goal: str, ws: Path, store=None, mission_id: int | None = None, evidence: Path | None = None,
            cites: list[str] = ()) -> list[tuple[str, str]]:
    """(libellé, texte) de chaque source acceptée."""
    from .guardian import evidence_path
    ws = Path(ws)
    out = [("consigne", goal)]
    ev = load_evidence(evidence if evidence is not None else evidence_path(ws))
    if not ev and store is not None and mission_id is not None:     # mission antérieure à la V0.11 : sorties tronquées
        for r in store.rows("SELECT data FROM events WHERE mission_id=? AND kind='tool' ORDER BY id", (mission_id,)):
            ev.append(json.loads(r["data"]))
    written = {str(e.get("args", {}).get("path", "")).lstrip("./") for e in ev if e.get("tool") in ("fs_write", "fs_edit")}
    for i, e in enumerate(ev):
        tool = str(e.get("tool") or "")
        if e.get("verdict") not in ("ok", "deja_fait") or tool in NOT_SOURCES:
            continue
        if tool in SOURCE_TOOLS_READ:
            path = str((e.get("args") or {}).get("path", "")).lstrip("./")
            if tool == "fs_read" and path in written:
                continue                            # relecture de ce que la mission a écrit : pas une source
            if tool == "fs_grep":
                # lignes « fichier:n: texte » : seules celles des fichiers non écrits par la mission comptent
                keep = [ln for ln in str(e.get("output", "")).splitlines() if ln.split(":", 1)[0].lstrip("./") not in written]
                out.append((f"{tool} n° {i + 1}", "\n".join(keep)))
                continue
        out.append((f"{tool} n° {i + 1}", str(e.get("output", ""))))
    if store is not None:
        from .checks import resolve
        for c in dict.fromkeys(cites):
            ext = resolve(store, c)
            if ext:
                out.append((c, ext))
    data = ws / "donnees"
    if data.is_dir():
        for f in sorted(data.rglob("*")):
            if f.is_file() and not f.is_symlink() and f.suffix.lower() in (".csv", ".txt", ".md", ".json", ".tsv") and f.stat().st_size < 5 * 2**20:
                out.append((f"donnees/{f.relative_to(data)}", f.read_text(errors="replace")))
    return out


def documents(goal: str, ws: Path) -> dict[str, str]:
    """Livrables texte contrôlés : ceux que la consigne nomme (.md / .txt), sinon tous les .md / .txt produits à la racine."""
    from .checks import requirements
    ws = Path(ws)
    named = [f for f in requirements(goal)["files"] if Path(f).suffix in (".md", ".txt")]
    files = [ws / f for f in named] if named else sorted(x for x in ws.glob("*") if x.suffix in (".md", ".txt"))
    return {p.name: p.read_text(errors="replace") for p in files
            if p.is_file() and not p.is_symlink() and not p.name.startswith(".")}


def verify(goal: str, ws: Path, store=None, mission_id: int | None = None, evidence: Path | None = None,
           texts: dict[str, str] | None = None) -> dict:
    """Contrôle chaque affirmation chiffrée. Résultat :
    {"ok": bool|None, "affirmations": [{"fichier","ligne","nombre","statut": "retrouvé"|"à vérifier","source"}],
     "a_verifier": n, "retrouvees": n} — ok None si aucun nombre à contrôler."""
    from .checks import CITE as KB_CITE
    texts = documents(goal, ws) if texts is None else texts
    allcites = [m.group(0) for t in texts.values() for m in KB_CITE.finditer(t)]
    src = [(label, numbers_in(text)) for label, text in sources(goal, ws, store, mission_id, evidence, allcites)]
    found = []
    for f, t in texts.items():
        for c in claims(t):
            where = next((label for label, vals in src if any(_matches(c, v) for v in vals)), None)
            found.append({"fichier": f, "ligne": c["ligne"], "nombre": c["nombre"], "statut": "retrouvé" if where else "à vérifier",
                          "source": where})
    bad = [x for x in found if x["statut"] == "à vérifier"]
    return {"ok": (not bad) if found else None, "affirmations": found, "a_verifier": len(bad), "retrouvees": len(found) - len(bad)}


def as_check(res: dict, blocking: bool = True) -> dict:
    """Entrée au format de fygo/checks.py."""
    bad = [x for x in res["affirmations"] if x["statut"] == "à vérifier"]
    if res["ok"] is None:
        detail = "aucune affirmation chiffrée à contrôler"
    elif not bad:
        detail = f"{res['retrouvees']} affirmation(s) chiffrée(s), toutes retrouvées dans une source (outil, extrait, données, consigne)"
    else:
        detail = (f"{len(bad)} affirmation(s) chiffrée(s) sur {len(res['affirmations'])} À VÉRIFIER (nombre absent de toute source) — "
                  + " ; ".join(f"{x['fichier']} : « {x['nombre']} » dans « {x['ligne'][:80]} »" for x in bad[:4]))
    return {"check": "chiffres retrouvés", "ok": res["ok"], "detail": detail, "blocking": blocking and res["ok"] is False}
