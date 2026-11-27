"""V0.24 (chantier B, expérimental) — fichiers téléchargeables produits depuis le chat. DÉSACTIVÉ par défaut :
`[chat] livrables = true` pour l'offrir (décision du propriétaire), docs/V024-LIVRABLES.md.

- Outil `produire_fichier(format, titre, sections)` : CSV, XLSX, DOCX, PPTX, PDF. Le modèle choisit la structure et rédige
  le texte ; **les tableaux viennent des résultats d'outils déterministes** de la même réponse (`data_query`, `data_profile`,
  `data_analyse`, `document_tableaux`), désignés par leur numéro (R1, R2…), jamais recopiés par le modèle.
- Contrôle « aucun nombre inventé » (avant ET après écriture) : chaque nombre du texte, des titres et du fichier relu doit
  figurer dans ces résultats (à l'arrondi d'affichage près). Sinon : refus, avec la liste des nombres en cause.
- Exécution isolée : XLSX, DOCX et PPTX sont écrits puis relus par `chat/livrable_gen.py` dans venv-docling, sous bwrap
  sans réseau, avec délai et mémoire plafonnés (`fygo.ingest.isolated`). CSV (module csv) et PDF (`fygo.datalivrable`,
  PDF 1.4 écrit en bibliothèque standard depuis la V0.12) : code de FYGO, sans bibliothèque tierce, dans le processus.
- Stockage cloisonné : `var/chat-livrables/<compte>/<id>.<ext>` (empreinte du compte comme `chat.documents.Store`),
  dossier 0700, fichiers 0600, suppression après `[chat] livrables_ttl_h` (24 h) et sur « supprime mes documents ».
- Téléchargement : lien signé HMAC (compte, fichier, échéance), valable `[chat] livrables_lien_s` (3 600 s), servi par
  l'adaptateur (`GET /livrable/<compte>/<id>.<ext>?e=…&s=…`). Le lien est un droit au porteur : qui l'a peut télécharger
  jusqu'à l'échéance ; aucun fichier ne quitte la machine.
- `document_tableaux(fichier)` : tableaux et lignes de texte d'un document de l'espace documentaire (PDF, PDF numérisé par
  l'OCR expérimental si `[chat] documents_ocr`, DOCX, XLSX, PPTX, CSV, Markdown), extraits de façon déterministe.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import io
import json
import math
import os
import re
import secrets
import sys
import tempfile
import time
from pathlib import Path

FORMATS = {"csv": "text/csv", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
           "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
           "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation", "pdf": "application/pdf"}
PYTHON = "~/upstream/venv-docling/bin/python"         # openpyxl, python-docx, python-pptx (MIT), déjà installés
SOURCES = ("data_query", "data_profile", "data_analyse", "document_tableaux")
MAX_SECTIONS, MAX_TEXTE, MAX_LIGNES, MAX_COLONNES, MAX_OCTETS = 20, 6000, 5000, 40, 20 * 2**20
TIMEOUT_S, MEMORY_MB = 20, 2048
NAME = re.compile(r"^([0-9a-f]{24})\.(csv|xlsx|docx|pptx|pdf)$")
OID = re.compile(r"^[0-9a-f]{16}$")
PIED_PDF = re.compile(r"^Page \d+ / \d+ - .*$", re.M)
NUMERIQUE = re.compile(r"^-?\d{1,3}(?:[   ]\d{3})+(?:,\d+)?$|^-?\d+(?:[.,]\d+)?$")


class Refus(ValueError):
    """Livrable refusé (données, nombres, format) : le message est montré au modèle, qui peut corriger."""


# --- configuration ---------------------------------------------------------------------------------------------------
def enabled(cfg) -> bool:
    try:
        return cfg.get("chat.livrables", False) is True
    except Exception:
        return False


def owner_id(user: str) -> str:
    from chat.documents import Store
    return Store.owner_id(user)


def user_of(adapter) -> str:
    who = adapter.who()
    return who.user or who.role          # même clé que les documents temporaires (chat.documents.answer)


# --- nombres ---------------------------------------------------------------------------------------------------------
NB = re.compile(r"(?<![\w.,])(-?\d{1,3}(?:[\u202f\u00a0 ]\d{3})+(?:,\d+)?|-?\d+(?:[.,]\d+)?)(?![\w]|[.,]\d)")
DATES = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?(?:[ T]\d{2}:\d{2}(?::\d{2})?)?\b|\b\d{1,2}:\d{2}(?::\d{2})?\b|\b\d{1,2}/\d{1,2}/\d{4}\b")


def nombres(text: str) -> list[float]:
    """Nombres d'un texte (« 1 164,25 », « 93,333333 », « 9.5 », « -3 ») ; dates ISO, heures et JJ/MM/AAAA ignorées. Propre
    au contrôle des livrables : celui des réponses (chat.dataplan.nombres) retire aussi les suites de 12 chiffres et plus
    (empreintes), ce qui tronquait « 93,33333333333333 » en « 93 » (essai du 26/11, cas C03)."""
    out = []
    for m in NB.finditer(DATES.sub(" ", str(text))):
        t = re.sub(r"[\u202f\u00a0 ]", "", m.group(1)).replace(",", ".")
        try:
            out.append(float(t))
        except ValueError:
            pass
    return out


def _valeurs(obj, acc: list) -> None:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        acc.append(float(obj))
    elif isinstance(obj, str):
        acc += nombres(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            acc += nombres(k)
            _valeurs(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _valeurs(v, acc)


def autorises(resultats: list[str]) -> list[float]:
    """Toutes les valeurs numériques des résultats d'outils (JSON parcouru, ou texte)."""
    ok: list[float] = []
    for out in resultats:
        try:
            _valeurs(json.loads(out), ok)
        except ValueError:
            ok += nombres(out)
    return ok


def _couvert(n: float, ok: list[float]) -> bool:
    for v in ok:
        if abs(n - v) <= 1e-9 * max(1.0, abs(v)):
            return True
        for k in range(1, 5):                        # arrondi d'affichage (1 à 4 décimales, demi au-dessus ou au pair)
            if abs(n * 10**k - round(n * 10**k)) < 1e-6 and abs(n - v) <= 0.5 * 10**-k + 1e-9 * max(1.0, abs(v)):
                return True
        if abs(v) >= 100 and not float(v).is_integer() and n == round(v):
            return True
        if abs(v) <= 1 and v and any(abs(n - round(100 * v, k)) <= 1e-9 for k in range(0, 3)):    # part exprimée en %
            return True
    return False


def hors_resultats(text: str, ok: list[float]) -> list[float]:
    return [n for n in nombres(text) if not _couvert(n, ok)]


# --- tableaux des résultats d'outils ---------------------------------------------------------------------------------
def _scalaire(v) -> bool:
    return v is None or isinstance(v, (str, int, float, bool))


def tables_of(obj, label: str = "") -> list[dict]:
    """Tableaux d'un résultat d'outil : {colonnes, lignes} explicites, listes d'enregistrements (dictionnaires de valeurs
    simples), `tableaux` de document_tableaux. Ordre de parcours stable (ordre des clés du JSON)."""
    out: list[dict] = []
    if isinstance(obj, dict):
        cols, rows = obj.get("colonnes"), obj.get("lignes")
        if isinstance(cols, list) and cols and all(isinstance(c, str) for c in cols) and isinstance(rows, list) \
                and all(isinstance(r, list) for r in rows):
            out.append({"titre": label or "résultat", "colonnes": cols, "lignes": rows})
            obj = {k: v for k, v in obj.items() if k not in ("colonnes", "lignes")}
        for k, v in obj.items():
            out += tables_of(v, k if not label else f"{label} · {k}")
    elif isinstance(obj, list) and obj and all(isinstance(x, dict) and isinstance(x.get("colonnes"), list) for x in obj):
        for i, x in enumerate(obj):                    # liste de tableaux (document_tableaux) : chacun garde son titre
            out += tables_of(x, str(x.get("titre") or f"{label} · {_lettre(i + 1)}"))
    elif isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
        keys: list[str] = []
        for x in obj:
            keys += [k for k, v in x.items() if k not in keys and _scalaire(v)]
        if keys:
            out.append({"titre": label or "enregistrements", "colonnes": keys, "lignes": [[x.get(k) for k in keys] for x in obj]})
        for i, x in enumerate(obj):
            for k, v in x.items():
                if not _scalaire(v):
                    out += tables_of(v, f"{label} · {_lettre(i + 1)} · {k}")
    return out


def annonce(n: int, out: str) -> str:
    """Ligne ajoutée au résultat d'un outil source pour que le modèle puisse le désigner dans produire_fichier."""
    try:
        tabs = tables_of(json.loads(out))
    except ValueError:
        tabs = []
    desc = "; ".join(f"tableau {k} = {t['titre']} ({', '.join(map(str, t['colonnes'][:8]))})" for k, t in enumerate(tabs[:8], 1))
    return f"\n[Résultat R{n} — utilisable par produire_fichier : " + (desc or "aucun tableau") + "]"


def _num(v):
    """Valeur d'une cellule : nombre si c'en est un (y compris « 1 164,00 » écrit à la française), sinon texte."""
    if isinstance(v, bool) or v is None:
        return "" if v is None else str(v)
    if isinstance(v, (int, float)):
        return v if math.isfinite(v) else str(v)
    s = str(v).strip()
    if NUMERIQUE.match(s):
        t = re.sub(r"[   ]", "", s)
        t = t.replace(",", ".")
        try:
            f = float(t)
            return int(f) if f.is_integer() and "." not in t and abs(f) < 2**53 else f
        except ValueError:
            return s
    return s


def _table(spec, resultats: list[str]) -> dict:
    if not isinstance(spec, dict):
        raise Refus("tableau : objet attendu ({\"resultat\": n, \"tableau\": k} ou {\"comparer\": [n, m], \"cle\": colonne})")
    if "comparer" in spec:
        a, b = spec.get("comparer") if isinstance(spec.get("comparer"), list) and len(spec["comparer"]) == 2 else (None, None)
        ta, tb = _table({"resultat": a, "tableau": spec.get("tableau", 1)}, resultats), \
            _table({"resultat": b, "tableau": spec.get("tableau_b", spec.get("tableau", 1))}, resultats)
        return comparer(ta, tb, str(spec.get("cle") or ""), spec.get("titre"))
    if "lignes" in spec and "resultat" not in spec:
        raise Refus("tableau : les valeurs ne se recopient pas ; désigne un résultat d'outil, ex. {\"resultat\": 1}")
    n, k = spec.get("resultat"), spec.get("tableau", 1)
    if isinstance(n, str) and re.fullmatch(r"R?\d+", n.strip(), re.I):
        n = int(n.strip().lstrip("Rr"))
    if isinstance(k, str) and k.strip().isdigit():
        k = int(k.strip())
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(resultats):
        raise Refus(f"tableau : résultat {n!r} inconnu ({len(resultats)} résultat(s) d'outil dans cette réponse : "
                    + (", ".join(f"R{i}" for i in range(1, len(resultats) + 1)) or "aucun — appelle d'abord un outil de données") + ")")
    try:
        tabs = tables_of(json.loads(resultats[n - 1]))
    except ValueError:
        tabs = []
    if not isinstance(k, int) or isinstance(k, bool) or not 1 <= k <= len(tabs):
        raise Refus(f"tableau : R{n} contient {len(tabs)} tableau(x) ; tableau {k!r} inexistant")
    t = tabs[k - 1]
    cols = spec.get("colonnes")
    if cols:
        if not isinstance(cols, list) or any(c not in t["colonnes"] for c in cols):
            raise Refus(f"tableau : colonnes inconnues dans R{n} (disponibles : {', '.join(map(str, t['colonnes']))})")
        idx = [t["colonnes"].index(c) for c in cols]
        t = {"titre": t["titre"], "colonnes": cols, "lignes": [[r[i] if i < len(r) else None for i in idx] for r in t["lignes"]]}
    titre = str(spec.get("titre") or t["titre"])[:120]
    if len(t["lignes"]) > MAX_LIGNES or len(t["colonnes"]) > MAX_COLONNES:
        raise Refus(f"tableau trop grand (au plus {MAX_LIGNES} lignes et {MAX_COLONNES} colonnes)")
    return {"titre": titre, "modele": bool(spec.get("titre")), "colonnes": [str(c) for c in t["colonnes"]],
            "lignes": [[_num(v) for v in r] for r in t["lignes"]], "source": f"R{n}"}


def comparer(ta: dict, tb: dict, cle: str, titre=None) -> dict:
    """Comparaison de deux tableaux par une colonne clé : valeurs A et B côte à côte et statut, SANS nouveau nombre
    (aucun écart calculé : il serait absent des résultats d'outils)."""
    if cle not in ta["colonnes"] or cle not in tb["colonnes"]:
        raise Refus(f"comparer : colonne clé « {cle} » absente (A : {', '.join(ta['colonnes'])} ; B : {', '.join(tb['colonnes'])})")
    ia, ib = ta["colonnes"].index(cle), tb["colonnes"].index(cle)
    common = [c for c in ta["colonnes"] if c != cle and c in tb["colonnes"]]
    da = {str(r[ia]): r for r in ta["lignes"] if ia < len(r)}
    db = {str(r[ib]): r for r in tb["lignes"] if ib < len(r)}
    cols = [cle] + [f"{c} ({x})" for c in common for x in ("A", "B")] + ["statut"]
    rows = []
    for key in list(da) + [k for k in db if k not in da]:
        ra, rb = da.get(key), db.get(key)
        row, same = [_num(key)], True
        for c in common:
            va = ra[ta["colonnes"].index(c)] if ra else None
            vb = rb[tb["colonnes"].index(c)] if rb else None
            row += [va if va is not None else "", vb if vb is not None else ""]
            same = same and ra is not None and rb is not None and va == vb
        row.append("absent de B" if rb is None else "absent de A" if ra is None else "identique" if same else "différent")
        rows.append(row)
    return {"titre": str(titre or f"Comparaison par {cle}")[:120], "modele": bool(titre), "colonnes": cols, "lignes": rows,
            "source": f"{ta.get('source')} / {tb.get('source')}"}


def resolve(args: dict, resultats: list[str]) -> dict:
    """Spécification complète et vérifiée (format, titre, sections avec tableaux résolus), ou Refus."""
    fmt = str(args.get("format") or "").lower().lstrip(".")
    if fmt not in FORMATS:
        raise Refus(f"format inconnu : {fmt or '(vide)'} — csv, xlsx, docx, pptx ou pdf")
    titre = re.sub(r"\s+", " ", str(args.get("titre") or "")).strip()[:200]
    if not titre:
        raise Refus("titre manquant")
    secs = args.get("sections") or []
    if isinstance(secs, dict):
        secs = [secs]
    if not isinstance(secs, list) or not secs or len(secs) > MAX_SECTIONS:
        raise Refus(f"sections : liste de 1 à {MAX_SECTIONS} sections")
    out = []
    for s in secs:
        if not isinstance(s, dict):
            raise Refus("section : objet attendu {titre, texte, tableaux}")
        tabs = s.get("tableaux", s.get("tableau"))
        tabs = [] if tabs is None else tabs if isinstance(tabs, list) else [tabs]
        texte = str(s.get("texte") or "")
        if len(texte) > MAX_TEXTE:
            raise Refus(f"texte de section trop long (au plus {MAX_TEXTE} caractères)")
        out.append({"titre": str(s.get("titre") or "")[:200], "texte": texte, "tableaux": [_table(t, resultats) for t in tabs]})
    spec = {"format": fmt, "titre": titre, "sections": out}
    if fmt == "csv" and sum(len(s["tableaux"]) for s in out) != 1:
        raise Refus("CSV : exactement un tableau (pour plusieurs tableaux, choisir xlsx)")
    ok = autorises(resultats)
    prose = "\n".join([titre] + [x for s in out for x in (s["titre"], s["texte"])]          # écrit par le modèle
                      + [t["titre"] for s in out for t in s["tableaux"] if t["modele"]])
    bad = hors_resultats(prose, ok)
    if bad:
        raise Refus("nombres absents des résultats d'outils : " + ", ".join(dict.fromkeys(f"{b:g}" for b in bad))
                    + ". Retire-les du titre et du texte (les chiffres viennent seulement des tableaux des résultats R1, R2…), "
                      "ou appelle d'abord l'outil de données qui les calcule.")
    return spec


def labels(spec) -> list[float]:
    """Nombres des libellés posés par FYGO (titres par défaut, en-têtes venus des résultats, mentions fixes du fichier) :
    admis à la relecture ; le texte du modèle, lui, a été contrôlé avant l'écriture."""
    fixed = "Synthèse (suite) Document produit par FYGO OS"
    return nombres("\n".join([fixed] + [t["titre"] for s in spec["sections"] for t in s["tableaux"]]
                             + [str(c) for s in spec["sections"] for t in s["tableaux"] for c in t["colonnes"]]))


def fidelite(spec, relu: str, cellules: list) -> list:
    """Valeurs des tableaux introuvables dans le fichier relu : nombres comptés (multiensemble), textes cherchés tels quels."""
    pool = nombres(relu) + [float(v) for _, v in cellules if isinstance(v, (int, float)) and not isinstance(v, bool)]
    plat = re.sub(r"\s+", " ", relu)
    if spec["format"] == "pdf":
        from fygo.datalivrable import pdf_text as conv        # PDF en WinAnsi : mêmes translittérations qu'à l'écriture
    else:
        conv = str
    manque = []
    for s in spec["sections"]:
        for t in s["tableaux"]:
            for r in t["lignes"]:
                for v in r:
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        hit = next((i for i, x in enumerate(pool) if abs(x - v) <= 1e-9 * max(1.0, abs(v))), None)
                        if hit is None:
                            manque.append(v)
                        else:
                            pool.pop(hit)
                    elif str(v).strip() and re.sub(r"\s+", " ", conv(str(v)).strip()) not in plat:
                        manque.append(v)
    return manque


# --- écriture --------------------------------------------------------------------------------------------------------
def _txt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() and abs(v) < 1e15 else repr(v).replace(".", ",")
    return str(v)


def _csv(spec) -> tuple[bytes, str]:
    t = [t for s in spec["sections"] for t in s["tableaux"]][0]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")

    def safe(v):                                         # injection de formules dans un tableur : préfixe « ' »
        if isinstance(v, str) and v[:1] in ("=", "+", "@") or isinstance(v, str) and re.match(r"-[^\d]", v):
            return "'" + v
        return v if not isinstance(v, float) else repr(v)
    w.writerow([safe(c) for c in t["colonnes"]])
    for r in t["lignes"]:
        w.writerow([safe(v) for v in r])
    text = buf.getvalue()
    relu = list(csv.reader(io.StringIO(text)))          # relecture par le module csv : « 150,9.5 » = deux cellules
    cells = [v for r in relu for v in r]
    return ("\ufeff" + text).encode("utf-8"), "\n".join(" | ".join(r) for r in relu), cells


def _pdf(spec) -> tuple[bytes, str]:
    from fygo import datalivrable as L
    d = L._Doc()
    d.para(spec["titre"], 15, True, gap=6)
    for s in spec["sections"]:
        if s["titre"]:
            d.y -= 6
            d.para(s["titre"], 11, True, gap=4)
        for para in s["texte"].split("\n"):
            if para.strip():
                d.para(para, 9.5)
        for pt in s.get("points") or []:
            d.para("• " + pt, 9.5)
        for t in s["tableaux"]:
            d.y -= 4
            d.para(t["titre"], 9.5, True)
            d.table(t["colonnes"], [[_txt(v) for v in r] for r in t["lignes"]], 8)
    data = L._assemble(d.pages, {"Title": spec["titre"], "Producer": "FYGO OS (fygo.datalivrable)"})
    lu = L.read_pdf(data)
    if lu["erreurs"]:
        raise Refus("PDF produit illisible : " + "; ".join(lu["erreurs"])[:200])
    text = "\n".join("\n".join(p) if isinstance(p, list) else str(p) for p in lu["texte"])
    return data, PIED_PDF.sub("", text)


def generate(spec: dict, cfg, guardian) -> tuple[bytes, str, list]:
    """(octets, texte relu, cellules relues). XLSX / DOCX / PPTX : sous-processus isolé ; CSV / PDF : FYGO, sans tiers."""
    if spec["format"] == "csv":
        data, text, cells = _csv(spec)
        return data, text, [["csv", float(v) if NUMERIQUE.match(v) and "," not in v else v] for v in cells]
    if spec["format"] == "pdf":
        data, text = _pdf(spec)
        return data, text, []
    from fygo import ingest
    code = Path(__file__).with_name("livrable_gen.py").read_text()
    with tempfile.TemporaryDirectory(prefix="fygo-livrable-") as d:
        f = Path(d) / "spec.json"
        f.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
        os.chmod(f, 0o600)
        out = ingest.isolated(code, f, cfg, guardian, timeout=float(cfg.get("chat.livrables_delai_s", TIMEOUT_S) or TIMEOUT_S),
                              what="écriture du livrable",
                              python=str(cfg.get("chat.livrables_python", PYTHON) or PYTHON),
                              memory_mb=int(cfg.get("chat.livrables_memoire_mo", MEMORY_MB) or MEMORY_MB))
    r = json.loads(out.strip().splitlines()[-1])
    return base64.b64decode(r["b64"]), r["texte"], r.get("cellules") or []


# --- stockage et liens -----------------------------------------------------------------------------------------------
class Depot:
    """Livrables par compte : `root/<empreinte du compte>/<id>.<ext>` (0600) et `<id>.json` (métadonnées)."""

    def __init__(self, root: Path, key: str, ttl_h: float = 24, lien_s: float = 3600):
        self.root, self.key, self.ttl, self.lien_s = Path(root), key, ttl_h * 3600, lien_s

    def _sig(self, oid: str, name: str, exp: int) -> str:
        return hmac.new(self.key.encode(), f"livrable:{oid}:{name}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]

    def save(self, user: str, fmt: str, data: bytes, meta: dict) -> str:
        oid = owner_id(user)
        d = self.root / oid
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(d, 0o700)
        fid = secrets.token_hex(12)
        for name, payload in ((f"{fid}.{fmt}", data),
                              (f"{fid}.json", json.dumps(dict(meta, at=time.time(), format=fmt), ensure_ascii=False).encode())):
            fd = os.open(d / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with open(fd, "wb") as fh:
                fh.write(payload)
        return f"{fid}.{fmt}"

    def link(self, public: str, user: str, name: str, now: float | None = None) -> tuple[str, int]:
        oid = owner_id(user)
        exp = int((now or time.time()) + self.lien_s)
        return f"{public.rstrip('/')}/livrable/{oid}/{name}?e={exp}&s={self._sig(oid, name, exp)}", exp

    def load(self, oid: str, name: str, exp, sig: str, now: float | None = None) -> tuple[bytes, str, str] | None:
        """(octets, nom de téléchargement, type MIME) ou None : lien falsifié, expiré, fichier d'un autre compte ou purgé."""
        now = now or time.time()
        m = NAME.match(name or "")
        if not OID.match(oid or "") or not m:
            return None
        try:
            exp = int(exp)
        except (TypeError, ValueError):
            return None
        if not hmac.compare_digest(self._sig(oid, name, exp), str(sig or "")) or exp < now:
            return None
        f, mf = self.root / oid / name, self.root / oid / f"{m.group(1)}.json"
        try:
            meta = json.loads(mf.read_text())
            data = f.read_bytes()
        except (OSError, ValueError):
            return None
        if now - meta.get("at", 0) > self.ttl:
            return None
        base = re.sub(r"[^\w .-]+", "", meta.get("titre", "livrable"), flags=re.U).strip()[:60] or "livrable"
        return data, f"{base}.{m.group(2)}", FORMATS[m.group(2)]

    def purge(self, now: float | None = None) -> int:
        now, n = now or time.time(), 0
        if not self.root.exists():
            return 0
        for mf in self.root.glob("*/*.json"):
            try:
                old = now - json.loads(mf.read_text())["at"] > self.ttl
            except (OSError, ValueError, KeyError):
                old = True
            if old:
                for f in mf.parent.glob(mf.stem + ".*"):
                    f.unlink(missing_ok=True)
                    n += f.suffix != ".json"
        return n

    def forget(self, user: str) -> int:
        d, n = self.root / owner_id(user), 0
        for f in d.glob("*"):
            if f.is_file():
                n += f.suffix != ".json"
                f.unlink()
        return n


def depot(adapter) -> Depot:
    cfg = adapter.system.cfg
    return Depot(cfg.path("data", "var") / "chat-livrables", adapter.key, float(cfg.get("chat.livrables_ttl_h", 24) or 24),
                 float(cfg.get("chat.livrables_lien_s", 3600) or 3600))


# --- outils de l'Assistant --------------------------------------------------------------------------------------------
def produire(a, args: dict, resultats: list[str]) -> str:
    """Fonction de l'outil produire_fichier (a : Assistant). Rend un message pour le modèle avec le lien à recopier."""
    s, ad = a.s, a.a
    t0 = time.time()
    try:
        spec = resolve(args, resultats)
        data, relu, cellules = generate(spec, s.cfg, s.guardian)
        if len(data) > MAX_OCTETS:
            raise Refus("fichier trop gros")
        ok = autorises(resultats) + labels(spec)
        bad = hors_resultats(relu, ok) + [float(v) for _, v in cellules
                                          if isinstance(v, (int, float)) and not isinstance(v, bool) and not _couvert(float(v), ok)]
        if bad:                                          # contrôle APRÈS écriture, sur le fichier relu
            raise Refus("le fichier relu contient des nombres absents des résultats d'outils : "
                        + ", ".join(dict.fromkeys(f"{b:g}" for b in bad)))
        manque = fidelite(spec, relu, cellules)
        if manque:                                       # valeur tronquée ou perdue à l'écriture (PDF trop large…)
            raise Refus("valeurs absentes du fichier relu (tableau trop large pour ce format ? essayer xlsx) : "
                        + ", ".join(map(str, manque[:10])))
    except Refus as e:
        s.store.event("chat_livrable", {"issue": "refus", "motif": str(e)[:300], "format": args.get("format"),
                                        "user": ad.who().tag}, actor="chat")
        raise ValueError(str(e)) from None
    dep = depot(ad)
    dep.purge()
    user = user_of(ad)
    name = dep.save(user, spec["format"], data, {"titre": spec["titre"], "sha256": hashlib.sha256(data).hexdigest(),
                                                 "octets": len(data), "sources": sorted({t["source"] for x in spec["sections"]
                                                                                         for t in x["tableaux"]})})
    url, exp = dep.link(ad.public, user, name)
    dt = round(time.time() - t0, 3)
    s.store.event("chat_livrable", {"issue": "ok", "format": spec["format"], "octets": len(data), "secondes": dt,
                                    "tableaux": sum(len(x["tableaux"]) for x in spec["sections"]), "user": ad.who().tag,
                                    "sha256": hashlib.sha256(data).hexdigest()}, actor="chat")
    return json.dumps({"fichier": f"{spec['titre']}.{spec['format']}", "lien": url, "expire": time.strftime("%H:%M", time.localtime(exp)),
                       "octets": len(data), "secondes": dt,
                       "consigne": "Donne ce lien à l'utilisateur tel quel, en Markdown [nom](lien) ; il expire à l'heure indiquée "
                                   "et le fichier est supprimé après 24 h ou sur « supprime mes documents ». N'ajoute aucun chiffre."},
                      ensure_ascii=False)


def _lettre(i: int) -> str:
    """A, B… Z, AA… : libellés sans chiffre (un chiffre de libellé passerait pour un nombre hors résultats)."""
    s = ""
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}")


def tableaux_texte(text: str) -> tuple[list[dict], list[str]]:
    """Tableaux (lignes à cellules séparées par « | » : Markdown de MarkItDown, sortie de l'OCR) et autres lignes."""
    tabs, cur, other = [], [], []
    for line in text.splitlines() + [""]:
        if "|" in line and not TABLE_SEP.match(line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 2:
                cur.append(cells)
                continue
        if TABLE_SEP.match(line) and cur:
            continue
        if cur:
            while len(cur) > 2 and not any(cur[0]):        # en-tête vide (tableau Word sans ligne d'en-tête, via MarkItDown)
                cur.pop(0)
            if len(cur) >= 2:
                w = max(len(r) for r in cur)
                tabs.append({"colonnes": cur[0] + [f"colonne {_lettre(i)}" for i in range(len(cur[0]) + 1, w + 1)],
                             "lignes": [r + [""] * (w - len(r)) for r in cur[1:]]})
            else:
                other.append(" | ".join(cur[0]))
            cur = []
        if line.strip() and not re.fullmatch(r"\[(Page|Diapositive) \d+\]|<!--.*-->|#+ .*", line.strip()):
            other.append(line.strip())
    return tabs, other


def document_tableaux(a, args: dict) -> str:
    """Fonction de l'outil document_tableaux : lecture SEULE d'un fichier de l'espace documentaire."""
    from chat import documents
    from chat.tools import _data_file, _data_roots
    from fygo import ingest
    raw = _data_file(a, args.get("fichier"))
    p = Path(os.path.expanduser(str(raw)))
    if not p.is_absolute() or p.is_symlink():
        raise PermissionError("fichier hors de l'espace documentaire (chemin relatif introuvable ou lien symbolique)")
    p = p.resolve()
    if not any(r in p.parents for r in _data_roots(a)):
        raise PermissionError("fichier hors de l'espace documentaire autorisé")
    if not p.is_file() or p.stat().st_size > MAX_OCTETS:
        raise ValueError("fichier introuvable ou trop gros")
    cfg, g = a.s.cfg, a.s.guardian
    ext, info = p.suffix.lower(), {}
    if ext in (".csv", ".tsv"):
        text, _ = ingest.decode(p.read_bytes())
        rows = list(csv.reader(io.StringIO(text), delimiter="\t" if ext == ".tsv" else (";" if text.count(";") > text.count(",") else ",")))
        tabs, other = ([{"colonnes": rows[0], "lignes": rows[1:]}] if len(rows) >= 2 else []), []
    else:
        if ext in documents.IMAGES:
            if not documents.ocr_on(cfg):
                raise ValueError("image : l'OCR n'est pas activé ([chat] documents_ocr)")
            text, info = documents.ocr(p, cfg, g)
        elif ext == ".pdf":
            text = ingest.isolated(documents.PDF_PAGES, p, cfg, g, timeout=120, what="lecture du PDF")
            if len(documents.PAGE.sub("", text).strip()) < 20:
                if not documents.ocr_on(cfg):
                    raise ValueError("PDF sans texte (numérisé) : l'OCR n'est pas activé ([chat] documents_ocr)")
                text, info = documents.ocr(p, cfg, g)
        else:
            text = ingest.convert(p, cfg, g, timeout=120)
        tabs, other = tableaux_texte(re.sub(r"^\(Texte obtenu.*$", "", text, flags=re.M))
    out = {"fichier": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
           "extracteur": "rapidocr (OCR expérimental)" if info else "fygo.ingest",
           **({"confiance_ocr": info.get("confiance")} if info else {}),
           "tableaux": [dict(t, titre=f"{p.stem} · tableau {_lettre(i)}") for i, t in enumerate(tabs[:20], 1)],
           "lignes_texte": other[:200]}
    return json.dumps(out, ensure_ascii=False)


def forget_request(adapter, body: dict) -> str | None:
    """« Supprime mes documents » quand le chemin documents est désactivé (sinon chat.documents.answer s'en charge)."""
    from chat import documents
    if not enabled(adapter.system.cfg) or documents.enabled():
        return None
    users = [m for m in body.get("messages") or [] if m.get("role") == "user"]
    q = documents.text_of(users[-1].get("content")).strip() if users else ""
    if not (documents.FORGET.search(q) and len(q) < 160):
        return None
    n = depot(adapter).forget(user_of(adapter))
    adapter.system.store.event("chat_livrable", {"issue": "suppression", "fichiers": n, "user": adapter.who().tag}, actor="chat")
    return f"{n} fichier(s) produit(s) par FYGO supprimé(s) ; leurs liens de téléchargement ne fonctionnent plus."


def main(argv: list[str]) -> int:
    if argv[:1] in (["-h"], ["--help"], ["--version"]):                # aide sans aucun effet (audit V0.22)
        print(__doc__)
        return 0
    if argv[:1] != ["purge"]:
        print("usage : python3 -m chat.livrables purge", file=sys.stderr)
        return 2
    from fygo.system import System
    from chat.adapter import load_key
    s = System()
    d = Depot(s.cfg.path("data", "var") / "chat-livrables", load_key(s), float(s.cfg.get("chat.livrables_ttl_h", 24) or 24))
    print(f"{d.purge()} livrable(s) expiré(s) supprimé(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
