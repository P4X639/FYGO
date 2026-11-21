"""Traitement documentaire de bout en bout (V0.12, 20/11, EXPÉRIMENTAL) : ce que l'import guidé (`fygo.kbimport`) sait
d'un fichier avant et après son indexation.

- `identify` : type **réel**, lu dans le contenu (signatures, structure des archives Office, validité du texte), comparé à
  l'extension déclarée. Un `.pdf` qui est un exécutable, un `.docx` qui est un classeur, un `.txt` binaire sont refusés.
- `security` : contrôles sans rien exécuter ni décompresser — taille, archive piégée (taux de compression, nombre
  d'entrées, chemins « .. » ou absolus, chiffrement), macros VBA, exécutables incorporés, objets OLE, modèles distants,
  PDF actifs (JavaScript, lancement d'application, fichiers joints) ou chiffrés.
- `pdf_info` : pages, texte et images par page, par pypdf dans le processus isolé de `fygo.ingest` (bwrap, sans réseau) ;
  distingue un **PDF sans couche texte** (scanné : OCR nécessaire, jamais installé ni lancé ici) d'un PDF vide.
- `describe` : langue, lisibilité (caractères de remplacement, codes de contrôle, mojibake, « (cid:…) »), tableaux,
  nombre de passages prévus.
- `similar` : quasi-doublons par empreintes de n-grammes de mots (Jaccard et inclusion), candidats trouvés par la
  recherche lexicale de la base — jamais une comparaison avec toute la base.
- `propose` : base de destination proposée et **argumentée** (extraits les plus proches, documents voisins, mots-clés,
  description des bases), avec un niveau de confiance ; une proposition, jamais une décision.
- `quality` : contrôle qualité après indexation — passages, vectorisation, lisibilité, langue, tableaux, et recherches de
  contrôle qui doivent retrouver le document.

Bibliothèque standard seulement. Le contenu des documents est une donnée non fiable : rien n'en est exécuté.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
import zipfile
from pathlib import Path

from . import ingest as _ingest

TEXT_EXT = _ingest.TEXT
OFFICE = {".docx": "docx", ".xlsx": "xlsx", ".pptx": "pptx", ".odt": "odt"}
EXEC_EXT = (".exe", ".dll", ".scr", ".com", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".msi", ".jar",
            ".sh", ".elf", ".so", ".dylib", ".app", ".lnk", ".hta", ".cpl")
ARCHIVE_EXT = (".zip", ".7z", ".rar", ".gz", ".tgz", ".xz", ".bz2", ".tar", ".cab", ".iso")
# archive piégée : bornes larges pour des documents de bureau ordinaires (un .docx de 30 Mio se décompresse rarement
# au-delà de 150 Mio ; le texte XML se compresse de 5 à 30 fois)
ZIP_MAX_ENTRIES, ZIP_MAX_TOTAL, ZIP_MAX_RATIO = 5000, 300 * 2**20, 200

STOPWORDS = {
    "fr": set("le la les des une est pour dans que qui sur pas par avec sont ce cette aux du au il elle nous vous ils ont été être "
              "mais ou donc car ses leur leurs plus tout tous comme fait entre sans sous très aussi chaque doit".split()),
    "en": set("the and of to is in that for it with as are on be this by an was from at or which have not has but can "
              "will their each must should into been these those than".split()),
    "de": set("der die das und ist nicht mit sich des auf für ein eine dem den von zu im auch wird sind oder bei".split()),
    "es": set("el los las del que una por con para está son como pero sus más este esta entre sobre también".split()),
    "it": set("il gli della che per una con sono non come più alla questo questa anche nella degli delle".split()),
}
LANG_NAMES = {"fr": "français", "en": "anglais", "de": "allemand", "es": "espagnol", "it": "italien"}
KEY_STOP = STOPWORDS["fr"] | STOPWORDS["en"] | set(
    "alors avant après autre autres avoir bien cela celui celle ceux dont encore ensuite être faire lors même moins "
    "notre votre puis quand quelle quelles quels selon soit toute toutes depuis peut peuvent ainsi donc également "
    "about after also any because been before being both could does doing other over same some such then there "
    "they what when where while would your".split())

_PDF_INFO = r"""
import sys, json
from pypdf import PdfReader
r = PdfReader(sys.argv[1])
out = {"chiffre": bool(r.is_encrypted), "pages": 0, "texte": [], "images": [], "actif": []}
if r.is_encrypted:
    try:
        r.decrypt("")
    except Exception:
        print(json.dumps(out)); sys.exit(0)
try:
    root = r.trailer["/Root"].get_object()
    oa = root.get("/OpenAction")
    oa = oa.get_object() if oa is not None else None
    if hasattr(oa, "get") and oa.get("/S") in ("/JavaScript", "/Launch"):
        out["actif"].append("action automatique " + str(oa.get("/S"))[1:])
    if root.get("/AA") is not None:
        out["actif"].append("actions additionnelles du document (/AA)")
    names = root.get("/Names")
    names = names.get_object() if names is not None else {}
    for k, label in (("/JavaScript", "JavaScript"), ("/EmbeddedFiles", "fichiers joints")):
        if k in names:
            out["actif"].append(label)
    af = root.get("/AcroForm")
    if af is not None and "/XFA" in af.get_object():
        out["actif"].append("formulaire XFA")
except Exception as e:
    out["erreur_catalogue"] = type(e).__name__
pages = r.pages
out["pages"] = len(pages)
for i, pg in enumerate(pages):
    if i >= 300:
        break
    try:
        out["texte"].append(len((pg.extract_text() or "").strip()))
    except Exception:
        out["texte"].append(0)
    n = 0
    try:
        xo = pg.get("/Resources", {}).get_object().get("/XObject")
        if xo is not None:
            for v in xo.get_object().values():
                if v.get_object().get("/Subtype") == "/Image":
                    n += 1
    except Exception:
        pass
    out["images"].append(n)
print(json.dumps(out))
"""


def check(level: str, message: str) -> dict:
    return {"niveau": level, "message": message}


# --- 1. type réel -------------------------------------------------------------------------
def identify(path: Path, head: bytes | None = None) -> dict:
    """Type réel d'après le contenu. Retour {type, famille, detail, encodage?}. `famille` : texte | pdf | office | exécutable |
    binaire | archive. Aucune confiance n'est accordée à l'extension."""
    path = Path(path)
    head = head if head is not None else path.read_bytes()[:1 << 20]
    if head.startswith(b"%PDF-") or b"%PDF-" in head[:1024]:
        return {"type": "pdf", "famille": "pdf", "detail": "PDF " + head[head.find(b"%PDF-") + 5:][:3].decode("ascii", "replace")}
    if head[:2] == b"MZ":
        return {"type": "exécutable Windows", "famille": "exécutable", "detail": "signature MZ (PE)"}
    if head[:4] == b"\x7fELF":
        return {"type": "exécutable Linux", "famille": "exécutable", "detail": "signature ELF"}
    if head[:4] in (b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
        return {"type": "exécutable macOS ou classe Java", "famille": "exécutable", "detail": "signature Mach-O / CAFEBABE"}
    if head[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return {"type": "document Office ancien (OLE2)", "famille": "binaire",
                "detail": "Word/Excel 97-2003 : format binaire non pris en charge, peut contenir des macros"}
    if head[:4] in (b"PK\x03\x04", b"PK\x05\x06"):
        return _identify_zip(path)
    for sig, name in ((b"\x89PNG", "image PNG"), (b"\xff\xd8\xff", "image JPEG"), (b"GIF8", "image GIF"), (b"7z\xbc\xaf", "archive 7z"),
                      (b"Rar!", "archive RAR"), (b"\x1f\x8b", "archive gzip"), (b"BZh", "archive bzip2"), (b"\xfd7zXZ", "archive xz")):
        if head.startswith(sig):
            return {"type": name, "famille": "archive" if name.startswith("archive") else "binaire", "detail": "signature " + name}
    if b"\x00" in head[:8192]:
        return {"type": "binaire inconnu", "famille": "binaire", "detail": "octets nuls : pas un texte"}
    text, enc = _ingest.decode(head)
    if text.count("�") > max(3, len(text) // 200):
        return {"type": "binaire inconnu", "famille": "binaire", "detail": "ni UTF-8 ni Windows-1252 valide"}
    return {"type": _text_kind(text), "famille": "texte", "detail": "", "encodage": enc}


def _text_kind(text: str) -> str:
    t = text.lstrip()[:4000]
    low = t.lower()
    if t.startswith("#!"):
        return "script"
    if low.startswith(("<!doctype html", "<html")) or "<body" in low[:2000]:
        return "html"
    if t[:1] in "{[":
        try:
            json.loads(text)
            return "json"
        except ValueError:
            pass
    lines = [ln for ln in t.splitlines()[:30] if ln.strip()]
    if len(lines) >= 3:
        for d in (";", ",", "\t", "|"):
            counts = [ln.count(d) for ln in lines[:20]]
            if counts[0] >= 1 and len(set(counts)) == 1 and not t.startswith(("#", "|")):
                return "csv"
    if re.search(r"(?m)^#{1,6} \S|^\s*[-*] \S.*\n\s*[-*] \S|\[[^\]]+\]\([^)]+\)|^```", t):
        return "markdown"
    return "texte"


def _identify_zip(path: Path) -> dict:
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            if "word/document.xml" in names:
                kind = "docx"
            elif "xl/workbook.xml" in names:
                kind = "xlsx"
            elif "ppt/presentation.xml" in names:
                kind = "pptx"
            elif "mimetype" in names and z.getinfo("mimetype").file_size < 200:
                mt = z.read("mimetype").decode("ascii", "replace").strip()
                kind = {"application/vnd.oasis.opendocument.text": "odt"}.get(mt, "zip")
            else:
                kind = "zip"
    except (zipfile.BadZipFile, OSError, KeyError) as e:
        return {"type": "archive ZIP illisible", "famille": "archive", "detail": f"{type(e).__name__}"}
    if kind == "zip":
        return {"type": "archive ZIP", "famille": "archive", "detail": "archive sans structure de document Office"}
    return {"type": kind, "famille": "office", "detail": "Office Open XML" if kind != "odt" else "OpenDocument"}


def coherent(ext: str, real: dict) -> str | None:
    """None si l'extension déclarée correspond au type réel ; sinon la raison du refus."""
    t, fam = real["type"], real["famille"]
    if fam in ("exécutable",):
        return f"exécutable ({real['detail']}) déposé sous l'extension {ext or '(aucune)'}"
    if ext == ".pdf":
        return None if t == "pdf" else f"extension .pdf, contenu réel : {t}"
    if ext in OFFICE:
        return None if t == OFFICE[ext] else f"extension {ext}, contenu réel : {t}"
    if ext in (".html", ".htm"):
        return None if fam == "texte" else f"extension {ext}, contenu réel : {t}"
    if ext in TEXT_EXT:
        return None if fam == "texte" else f"extension {ext} (texte), contenu réel : {t}"
    return f"extension non prise en charge : {ext or '(aucune)'}"


# --- 2. sécurité ----------------------------------------------------------------------------
def security(path: Path, real: dict, data: bytes) -> list[dict]:
    """Contrôles de sécurité (lecture seule, sans décompression). Niveaux : bloquant | avertissement | info."""
    out = []
    if real["famille"] == "office" or real["type"].startswith("archive ZIP"):
        out += _zip_checks(path)
    if real["type"] == "pdf":
        raw = data
        for marker, label in ((b"/JavaScript", "JavaScript"), (b"/Launch", "lancement d'application (/Launch)"),
                              (b"/EmbeddedFile", "fichier joint (/EmbeddedFile)"), (b"/RichMedia", "contenu multimédia actif")):
            if marker in raw:
                out.append(check("bloquant", f"PDF actif : {label} — jamais exécuté ici, mais refusé (réimprimer le document en PDF simple)"))
        if re.search(rb"/JS\s*[(<\[/]", raw) and not any("JavaScript" in c["message"] for c in out):
            out.append(check("bloquant", "PDF actif : JavaScript (/JS) — refusé"))
        if b"/Encrypt" in raw:
            out.append(check("bloquant", "PDF chiffré : contenu non lisible sans mot de passe"))
    if real["type"] == "script":
        out.append(check("avertissement", "script (ligne #!) : traité comme du texte, jamais exécuté"))
    return out


def _zip_checks(path: Path) -> list[dict]:
    out = []
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        return [check("bloquant", f"archive illisible ({type(e).__name__})")]
    with z:
        infos = z.infolist()
        if len(infos) > ZIP_MAX_ENTRIES:
            out.append(check("bloquant", f"archive piégée : {len(infos)} entrées (> {ZIP_MAX_ENTRIES})"))
        total = sum(i.file_size for i in infos)
        if total > ZIP_MAX_TOTAL:
            out.append(check("bloquant", f"archive piégée : {total / 2**20:.0f} Mio une fois décompressée (> {ZIP_MAX_TOTAL // 2**20} Mio)"))
        worst = max(((i.file_size / max(1, i.compress_size), i) for i in infos if i.file_size > 2**20), default=(0, None), key=lambda x: x[0])
        if worst[0] > ZIP_MAX_RATIO:
            out.append(check("bloquant", f"archive piégée : « {worst[1].filename[:60]} » compressée {worst[0]:.0f} fois (> {ZIP_MAX_RATIO})"))
        for i in infos:
            n = i.filename.replace("\\", "/")
            low = n.lower()
            if n.startswith("/") or ".." in n.split("/") or re.match(r"^[a-zA-Z]:", n):
                out.append(check("bloquant", f"chemin dangereux dans l'archive : « {n[:80]} »"))
            if i.flag_bits & 0x1:
                out.append(check("bloquant", f"entrée chiffrée dans l'archive : « {n[:80]} »"))
            if low.endswith("vbaproject.bin") or low.endswith("vbadata.xml") or "/macros/" in low or low.startswith("basic/"):
                out.append(check("bloquant", f"macro VBA (« {n[:60]} ») : les macros ne sont jamais exécutées ni indexées ; "
                                             "enregistrer le document sans macro (.docx/.xlsx ordinaire)"))
            elif low.endswith(EXEC_EXT):
                out.append(check("bloquant", f"exécutable incorporé : « {n[:80]} »"))
            elif low.endswith(ARCHIVE_EXT):
                out.append(check("avertissement", f"archive incorporée (non ouverte) : « {n[:80]} »"))
            elif "/embeddings/" in low or "oleobject" in low:
                out.append(check("avertissement", f"objet incorporé non extrait : « {n[:80]} »"))
        try:
            ct = z.read("[Content_Types].xml")[:200000].decode("utf-8", "replace") if "[Content_Types].xml" in z.namelist() else ""
        except (KeyError, zipfile.BadZipFile, OSError, RuntimeError):
            ct = ""
        if "macroEnabled" in ct and not any("macro" in c["message"] for c in out):
            out.append(check("bloquant", "document Office prenant en charge les macros (macroEnabled) : refusé"))
        for i in infos:
            if i.filename.endswith(".rels") and i.file_size < 2**20:
                try:
                    rel = z.read(i.filename).decode("utf-8", "replace")
                except (zipfile.BadZipFile, OSError, RuntimeError):
                    continue
                if 'TargetMode="External"' in rel and re.search(r'Type="[^"]*(attachedTemplate|oleObject|frame|subDocument)"', rel):
                    out.append(check("bloquant", "référence externe active (modèle ou objet distant) : refusé"))
                    break
                if 'TargetMode="External"' in rel:
                    out.append(check("info", "liens hypertextes externes (non suivis)"))
                    break
    seen, uniq = set(), []
    for c in out:                                            # une ligne par message
        if c["message"] not in seen:
            seen.add(c["message"])
            uniq.append(c)
    return uniq[:12]


# --- 3. PDF ---------------------------------------------------------------------------------
def pdf_info(path: Path, cfg, guardian=None) -> dict:
    """Pages, texte et images par page (pypdf, processus isolé). Retour enrichi : `couche_texte` = complète | partielle |
    absente | vide, et la liste des pages sans texte."""
    try:
        info = json.loads(_ingest.isolated(_PDF_INFO, path, cfg, guardian, timeout=120, what="analyse PDF"))
    except (_ingest.IngestError, ValueError) as e:
        return {"erreur": str(e)[:200]}
    texts, imgs = info.get("texte", []), info.get("images", [])
    empty = [i + 1 for i, n in enumerate(texts) if n < 20]
    if info.get("chiffre") and not texts:
        info["couche_texte"] = "inconnue (chiffré)"
    elif texts and not empty:
        info["couche_texte"] = "complète"
    elif texts and len(empty) == len(texts):
        info["couche_texte"] = "absente" if sum(imgs) else "vide"
    elif texts:
        info["couche_texte"] = "partielle"
    else:
        info["couche_texte"] = "vide"
    info["pages_sans_texte"] = empty[:50]
    return info


def ocr_option(cfg) -> dict:
    """OCR : jamais installé ni lancé par l'import. Disponible seulement si le propriétaire a configuré `[ingest] ocr_command`
    (non utilisé en V0.12 : la proposition reste à autoriser)."""
    cmd = str(cfg.get("ingest.ocr_command", "") or "")
    return {"necessaire": True, "disponible": False, "configure": bool(cmd),
            "proposition": "OCR à autoriser par le propriétaire : moteur non installé (candidats : Tesseract, Apache-2.0 ; "
                           "OCRmyPDF, MPL-2.0, qui ajoute une couche texte au PDF). Rien n'est installé ni envoyé à un service."}


# --- 4. description du texte extrait ---------------------------------------------------------
def language(text: str) -> dict:
    words = re.findall(r"[a-zàâäçéèêëîïôöùûüÿœæßñ]+", text[:200000].lower())
    if len(words) < 15:
        return {"code": None, "nom": "indéterminée (trop peu de mots)", "confiance": 0.0}
    scores = {k: sum(w in sw for w in words) for k, sw in STOPWORDS.items()}
    best = max(scores, key=scores.get)
    total = sum(scores.values()) or 1
    if scores[best] < 3:
        return {"code": None, "nom": "indéterminée", "confiance": 0.0}
    return {"code": best, "nom": LANG_NAMES[best], "confiance": round(scores[best] / total, 2)}


MOJIBAKE = re.compile(r"Ã[\u0080-¿]|â€[\u0080-¿™œ\x9d]|Â[ -¿]")


def readability(text: str) -> dict:
    """Lisibilité du texte extrait : lisible | douteux | illisible, avec les raisons."""
    sample = text[:400000]
    n = max(1, len(sample))
    non_space = max(1, sum(not c.isspace() for c in sample))
    repl = sample.count("�")
    ctrl = sum(1 for c in sample if unicodedata.category(c) == "Cc" and c not in "\n\r\t")
    usual = set("|-.,;:!?'\"()[]{}%€$£/+*=_#&@<>«»’–—…°§")
    noise = sum(1 for c in sample if not c.isalnum() and not c.isspace() and c not in usual)   # symboles hors ponctuation
    moji = len(MOJIBAKE.findall(sample))
    cid = sample.count("(cid:")
    words = re.findall(r"\w+", sample)
    long_words = sum(len(w) > 30 for w in words)
    reasons = []
    if repl / n > 0.002:
        reasons.append(f"{repl} caractère(s) de remplacement (encodage perdu)")
    if ctrl / n > 0.002:
        reasons.append(f"{ctrl} caractère(s) de contrôle")
    if moji > 3:
        reasons.append(f"{moji} séquence(s) de type « Ã© » (double encodage)")
    if cid > 3:
        reasons.append(f"{cid} glyphe(s) « (cid:…) » (police sans table de caractères)")
    if noise / non_space > 0.1:
        reasons.append(f"{100 * noise / non_space:.0f} % de symboles inhabituels")
    if words and long_words / len(words) > 0.05:
        reasons.append("mots anormalement longs (espaces perdues à l'extraction)")
    ratio = (repl + ctrl + 4 * moji + 4 * cid) / n
    state = "illisible" if ratio > 0.05 or noise / non_space > 0.3 else ("douteux" if reasons else "lisible")
    return {"etat": state, "raisons": reasons}


def tables(text: str) -> dict:
    """Tableaux Markdown du texte extrait (CSV, XLSX et DOCX convertis en tableaux)."""
    lines = text.split("\n")
    count, rows, cols, i = 0, 0, 0, 0
    while i < len(lines) - 1:
        if lines[i].lstrip().startswith("|") and _ingest.TABLE_RULE.match(lines[i + 1]):
            count += 1
            cols = max(cols, lines[i].count("|") - 1)
            j = i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                j += 1
            rows += j - i - 2
            i = j
        else:
            i += 1
    return {"nombre": count, "lignes": rows, "colonnes_max": cols}


def describe(text: str, chunk_chars: int = 1200) -> dict:
    from .knowledge import structure
    parts = [p for p in _ingest.chunks(structure(text), chunk_chars) if len(p) >= 40]
    sheets = re.findall(r"(?m)^## (.+)$", text) if text.lstrip().startswith("## ") else []
    return {"caracteres": len(text), "mots": len(re.findall(r"\w+", text)), "langue": language(text),
            "lisibilite": readability(text), "tableaux": tables(text), "passages": len(parts),
            **({"feuilles": sheets[:20]} if sheets else {})}


# --- 5. quasi-doublons ---------------------------------------------------------------------------
def _words(text: str) -> list[str]:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", t)


def shingles(text: str, n: int = 5) -> set[int]:
    w = _words(text)
    if len(w) < 60:
        n = 3
    if len(w) < n:
        return {int.from_bytes(hashlib.blake2b(" ".join(w).encode(), digest_size=8).digest(), "big")} if w else set()
    return {int.from_bytes(hashlib.blake2b(" ".join(w[i:i + n]).encode(), digest_size=8).digest(), "big") for i in range(len(w) - n + 1)}


def resemblance(a: set, b: set) -> dict:
    if not a or not b:
        return {"jaccard": 0.0, "inclusion": 0.0}
    inter = len(a & b)
    return {"jaccard": round(inter / len(a | b), 3), "inclusion": round(inter / min(len(a), len(b)), 3)}


NEAR_JACCARD, NEAR_INCLUSION = 0.6, 0.85


def is_near(r: dict) -> bool:
    return r["jaccard"] >= NEAR_JACCARD or r["inclusion"] >= NEAR_INCLUSION


def keywords(text: str, k: int = 12) -> list[str]:
    """Mots distinctifs (fréquents, longs, hors mots vides) — servent aux recherches de candidats, de base et de contrôle."""
    freq: dict[str, int] = {}
    for w in re.findall(r"[^\W\d_]{4,}", text.lower()):
        if w not in KEY_STOP:
            freq[w] = freq.get(w, 0) + 1
    return [w for w, _ in sorted(freq.items(), key=lambda x: (-x[1] * min(len(x[0]), 10), x[0]))[:k]]


def doc_text(store, doc_id: int) -> str:
    rows = store.rows("SELECT text FROM kb_chunks WHERE doc_id=? ORDER BY n", (doc_id,))
    return "\n".join(re.sub(r"^\[[^\]\n]*\]\n", "", r["text"]) for r in rows)


def similar(knowledge, base: str, text: str, exclude_sha: str = "") -> list[dict]:
    """Documents de la base quasi identiques à `text` (candidats : recherche lexicale sur ses mots distinctifs)."""
    kw = keywords(text, 16)
    if not kw:
        return []
    rows = knowledge.store.rows(
        "SELECT DISTINCT c.doc_id FROM kb_fts f JOIN kb_chunks c ON c.id=f.rowid WHERE kb_fts MATCH ? AND c.kb=? ORDER BY bm25(kb_fts) LIMIT 60",
        (" OR ".join(f'"{w}"' for w in kw), base))
    mine, out = shingles(text), []
    for r in rows[:15]:
        d = knowledge.store.rows("SELECT id, name, sha256 FROM kb_docs WHERE id=?", (r["doc_id"],))
        if not d or d[0]["sha256"] == exclude_sha:
            continue
        sim = resemblance(mine, shingles(doc_text(knowledge.store, d[0]["id"])))
        if is_near(sim):
            out.append({"doc_id": d[0]["id"], "nom": d[0]["name"], **sim})
    return sorted(out, key=lambda x: -max(x["jaccard"], x["inclusion"]))


# --- 6. base de destination ----------------------------------------------------------------------
def propose(knowledge, text: str, name: str, deposited: str, semantic: bool = True) -> dict:
    """Base proposée, argumentée — une proposition, jamais une décision. Pour chaque base du choix automatique (et la base
    de dépôt) : part des mots distinctifs du document présents dans la base (index plein texte), documents voisins,
    similarité sémantique du début du document avec les extraits de la base (trois bases les mieux couvertes seulement),
    recoupement avec la description de la base. Confiance forte | moyenne | faible ; faible → la base de dépôt est gardée."""
    kw = keywords(f"{Path(name).stem.replace('-', ' ').replace('_', ' ')}\n{text}", 12)
    bases = list(dict.fromkeys(knowledge.auto_names() + [deposited]))
    st = knowledge.store
    rows = {}
    # rareté de chaque mot dans l'ensemble des bases candidates (IDF) : un mot courant, présent partout, ne désigne aucune base
    ph = ",".join("?" * len(bases))
    total = st.rows(f"SELECT COUNT(*) AS n FROM kb_chunks WHERE kb IN ({ph})", tuple(bases))[0]["n"]
    idf = {}
    for w in kw:
        df = st.rows(f"SELECT COUNT(*) AS n FROM kb_fts f JOIN kb_chunks c ON c.id=f.rowid WHERE kb_fts MATCH ? AND c.kb IN ({ph})",
                     (f'"{w}"', *bases))[0]["n"]
        idf[w] = math.log((total + 1) / (df + 1))
    idf_max = math.log(total + 1) or 1.0
    for b in bases:
        info = knowledge.info(b)
        found, near = [], []
        for w in kw:
            if st.rows("SELECT 1 FROM kb_fts f JOIN kb_chunks c ON c.id=f.rowid WHERE kb_fts MATCH ? AND c.kb=? LIMIT 1", (f'"{w}"', b)):
                found.append(w)
        if found:
            hits = st.rows("SELECT d.name FROM kb_fts f JOIN kb_chunks c ON c.id=f.rowid JOIN kb_docs d ON d.id=c.doc_id "
                           "WHERE kb_fts MATCH ? AND c.kb=? ORDER BY bm25(kb_fts) LIMIT 30", (" OR ".join(f'"{w}"' for w in found), b))
            near = list(dict.fromkeys(r["name"] for r in hits))[:3]
        dw = set(_words(info.get("description") or ""))
        desc = [w for w in kw if set(_words(w)) & dw or any(len(w) >= 6 and x.startswith(_words(w)[0][:6]) for x in dw if _words(w))]
        rows[b] = {"base": b, "couverture": round(sum(idf[w] for w in found) / (idf_max * max(1, len(kw))), 2), "mots_trouves": found, "documents": near,
                   "description": desc, "semantique": None, "documents_base": info["docs"]}
    if semantic and kw:
        top = list(dict.fromkeys(sorted(bases, key=lambda b: -rows[b]["couverture"])[:3] + [deposited]))
        try:
            got = knowledge.brain.embed([text[:2000]])
        except Exception:                                     # noqa: BLE001 — sans embedding : critères lexicaux seuls
            got = None
        if got:
            n = math.sqrt(math.sumprod(got[0], got[0])) or 1.0
            q = [x / n for x in got[0]]
            for b in top:
                _, vecs = knowledge._vectors(b)
                sims = [math.sumprod(q, v) for v in vecs if len(v) == len(q)]
                rows[b]["semantique"] = round(max(sims), 3) if sims else None
    sem = [r["semantique"] for r in rows.values() if r["semantique"] is not None]
    lo, hi = (min(sem), max(sem)) if sem else (0, 0)
    for r in rows.values():
        s_norm = ((r["semantique"] - lo) / (hi - lo)) if r["semantique"] is not None and hi > lo else 0.0
        r["score"] = round(0.65 * r["couverture"] + 0.2 * s_norm + 0.08 * min(3, len(r["description"])), 3)
    ranking = sorted(rows.values(), key=lambda r: -r["score"])
    best = ranking[0]
    margin = best["score"] - (ranking[1]["score"] if len(ranking) > 1 else 0.0)
    if best["score"] >= 0.45 and margin >= 0.15:
        conf = "forte"
    elif best["score"] >= 0.25 and margin >= 0.08:
        conf = "moyenne"
    else:
        conf = "faible"
    # garde sémantique (mesurée le 21/11 sur les bases réelles, Qwen3-Embedding) : documents sans rapport ≤ 0,56 de
    # similarité maximale avec une base ; document du sujet de la base 0,86. Sous le seuil, aucune base n'est proposée.
    tau = float(getattr(knowledge, "cfg", None).get("knowledge.import_seuil_semantique", 0.65) if getattr(knowledge, "cfg", None) else 0.65)
    gate = None
    if best["semantique"] is not None and best["semantique"] < tau and best["base"] != deposited:
        conf, gate = "faible", f"similarité sémantique maximale avec « {best['base']} » : {best['semantique']:.2f} (< {tau:.2f}) — sujet différent"
    elif best["semantique"] is None and conf == "forte":
        conf = "moyenne"                                      # sans embedding : jamais « forte »
    elif best["semantique"] is not None and best["semantique"] >= tau and conf == "faible" and best["score"] >= 0.2:
        conf = "moyenne"                                      # sujet commun avéré, mais deux bases voisines se le disputent
    runner = ranking[1] if len(ranking) > 1 and margin < 0.08 and conf != "faible" else None
    b = best["base"]
    reasons = []
    if best["mots_trouves"]:
        reasons.append(f"{len(best['mots_trouves'])} des {len(kw)} mots distinctifs du document figurent dans « {b} » : "
                       + ", ".join(best["mots_trouves"][:6]))
    if best["documents"]:
        reasons.append("documents voisins : " + ", ".join(best["documents"]))
    if best["description"]:
        reasons.append("la description de la base mentionne : " + ", ".join(best["description"][:5]))
    if best["semantique"] is not None and len(sem) > 1 and best["semantique"] == hi:
        reasons.append(f"meilleure similarité sémantique ({best['semantique']:.2f})")
    if not reasons:
        reasons.append("aucun mot distinctif du document ne figure dans les bases existantes")
    if gate:
        reasons.append(gate)
    if runner:
        reasons.append(f"« {runner['base']} » presque aussi proche (score {runner['score']} contre {best['score']}) : à trancher")
    if rows[deposited]["documents_base"] == 0:
        reasons.append(f"la base de dépôt « {deposited} » est encore vide : rien à comparer de ce côté")
    chosen = b if conf != "faible" else deposited
    if conf == "faible":
        reasons.append(f"aucune base nettement plus proche : la base de dépôt « {deposited} » est gardée")
    elif b != deposited:
        reasons.append(f"déposé dans « {deposited} » : orienter vers « {b} » ? (décision humaine)")
    return {"base": chosen, "confiance": conf, "raisons": reasons, "mots_cles": kw[:8], "differe_du_depot": chosen != deposited,
            "classement": [{k: r[k] for k in ("base", "score", "couverture", "semantique", "documents")} for r in ranking[:5]]}


# --- 7. contrôle qualité après indexation -------------------------------------------------------
def quality(knowledge, base: str, doc_id: int, k: int = 6) -> dict:
    """Contrôle qualité d'un document indexé : passages (vides, courts), vectorisation, lisibilité, langue, tableaux, et
    deux recherches de contrôle (titre/mots distinctifs du document, puis d'un passage du milieu) qui doivent le retrouver."""
    st = knowledge.store
    d = st.rows("SELECT id, name, chars FROM kb_docs WHERE id=? AND kb=?", (doc_id, base))
    if not d:
        return {"verdict": "échec", "alertes": ["document introuvable après indexation"]}
    rows = st.rows("SELECT n, text, embedding IS NOT NULL AS emb FROM kb_chunks WHERE doc_id=? ORDER BY n", (doc_id,))
    text = "\n".join(re.sub(r"^\[[^\]\n]*\]\n", "", r["text"]) for r in rows)
    alerts, notes = [], []
    if not rows:
        alerts.append("aucun passage indexé")
    short = sum(len(r["text"].strip()) < 80 for r in rows)
    if rows and short > len(rows) // 2:
        alerts.append(f"{short} passage(s) presque vides sur {len(rows)}")
    emb = sum(r["emb"] for r in rows)
    if rows and emb < len(rows):
        notes.append(f"{len(rows) - emb} passage(s) non vectorisé(s) (modèle d'embedding indisponible) : recherche lexicale seulement")
    read = readability(text) if text else {"etat": "illisible", "raisons": ["texte vide"]}
    if read["etat"] != "lisible":
        alerts.append("texte " + read["etat"] + " : " + "; ".join(read["raisons"]))
    lang = language(text)
    tab = tables(text)
    if tab["nombre"]:
        with_head = sum(1 for r in rows if r["text"].lstrip("[").split("\n", 1)[-1].lstrip().startswith("|") or "\n|" in r["text"][:300])
        notes.append(f"{tab['nombre']} tableau(x) (≈ {tab['lignes']} lignes) ; {with_head} passage(s) commencent par l'en-tête du tableau")
    controls = []
    queries = []
    head = " ".join(keywords(text[:3000], 6))
    if head:
        queries.append(("mots distinctifs du début", head))
    if len(rows) >= 3:
        mid = re.sub(r"^\[[^\]\n]*\]\n", "", rows[len(rows) // 2]["text"])
        q = " ".join(keywords(mid, 6))
        if q:
            queries.append((f"passage {rows[len(rows) // 2]['n']}", q))
    for label, q in queries:
        try:
            hits = knowledge.search(q, base, k=k, bilingual=False)["hits"]
        except Exception as e:                                # noqa: BLE001
            controls.append({"requete": q, "origine": label, "rang": None, "erreur": type(e).__name__})
            continue
        rank = next((i + 1 for i, h in enumerate(hits) if h["doc_id"] == doc_id), None)
        controls.append({"requete": q, "origine": label, "rang": rank, "cite": hits[rank - 1]["cite"] if rank else None})
    if controls and not any(c["rang"] for c in controls):
        alerts.append(f"recherche de contrôle : document non retrouvé dans les {k} premiers résultats")
    return {"verdict": "conforme" if not alerts else "à vérifier", "passages": len(rows), "vectorises": emb,
            "passages_courts": short, "caracteres": d[0]["chars"], "langue": lang, "lisibilite": read, "tableaux": tab,
            "recherches": controls, "alertes": alerts, "notes": notes}
