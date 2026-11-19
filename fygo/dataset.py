"""Assistant d'analyse de données (prototype EXPÉRIMENTAL, branche `donnees`) : CSV, JSON (tableau d'objets / JSON Lines)
et XLSX lus en bibliothèque standard, profil des colonnes, anomalies, agrégations, rapport Markdown / JSON / SVG.

Principes (docs/DONNEES.md) :
- **Lecture confinée** : les racines autorisées sont celles de l'espace documentaire (`fygo.docspace.DocSpace.roots`,
  `[docspace] roots`), ou `[data] roots` si défini ; `..`, liens symboliques et fichiers non réguliers sont refusés.
- **Aucun code fourni n'est exécuté** : filtres et agrégations sont déclaratifs (pas d'`eval` / `exec`) ; aucune
  formule de tableur n'est évaluée (seule la valeur en cache est lue) ; un classeur à macros est refusé.
- **Limites strictes**, jamais de troncature silencieuse : un dépassement lève `LimitError`.
- **Vérifiabilité** : chaque résultat porte sa provenance (fichier, SHA-256 des octets analysés, enregistrements
  utilisés, opération exacte, limites) et l'empreinte de son contenu ; `verify` relit le fichier et recalcule.
- Toutes les cellules sont d'abord ramenées à leur texte, puis typées par les mêmes règles quel que soit le format.
"""
from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import math
import os
import re
import stat
import statistics
import time
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from .guardian import Denied

VERSION = "fygo.dataset 0.1"
TYPES = ("entier", "decimal", "date", "booleen", "texte", "vide")
AGGS = ("somme", "moyenne", "compte", "min", "max")
OPS = ("=", "!=", "<", "<=", ">", ">=", "contient", "commence_par", "vide", "non_vide")


class DataError(ValueError):
    """Fichier mal formé, non pris en charge, ou opération invalide."""


class LimitError(DataError):
    """Une limite (taille, lignes, colonnes, profondeur, délai…) est dépassée : rien n'est tronqué en silence."""


@dataclass
class Limits:
    max_octets: int = 50 * 2**20          # taille du fichier lu
    max_lignes: int = 200_000             # enregistrements de données (hors en-tête)
    max_colonnes: int = 500
    max_cellule: int = 100_000            # caractères par cellule
    max_profondeur: int = 20              # imbrication JSON
    max_decompresse: int = 200 * 2**20    # XLSX : somme des tailles décompressées
    delai_s: float = 60.0                 # lecture + calcul
    memoire_mo: int = 4096                # plafond RLIMIT_AS appliqué par la CLI (0 = aucun)

    @classmethod
    def from_cfg(cls, cfg) -> "Limits":
        lim = cls()
        for k in asdict(lim):
            v = cfg.get(f"data.{k}", None) if cfg is not None else None
            if v is not None:
                setattr(lim, k, type(getattr(lim, k))(v))
        return lim


class Clock:
    def __init__(self, seconds: float):
        self.end = time.monotonic() + seconds
        self.seconds = seconds

    def check(self):
        if time.monotonic() > self.end:
            raise LimitError(f"délai dépassé ({self.seconds:g} s)")


# --- périmètre ---------------------------------------------------------------------------------------------------
def allowed_roots(cfg) -> list[Path]:
    """`[data] roots` s'il est défini, sinon exactement les racines de l'espace documentaire (même règle, même défaut)."""
    own = cfg.get("data.roots", None) if cfg is not None else None
    if own:
        return [Path(os.path.expanduser(str(r))).resolve() for r in own]
    from .docspace import DocSpace
    return DocSpace(SimpleNamespace(cfg=cfg)).roots


def check_path(path, roots: list[Path]) -> Path:
    """Chemin d'un fichier régulier sous une racine autorisée. Refuse `..`, tout lien symbolique (fichier ou dossier
    intermédiaire sous la racine) et toute cible hors des racines."""
    raw = Path(os.path.expanduser(str(path)))
    if ".." in raw.parts:
        raise Denied(f"chemin refusé (« .. ») : {path}")
    absolute = raw if raw.is_absolute() else Path.cwd() / raw
    resolved = absolute.resolve()
    root = next((r for r in roots if resolved == r or r in resolved.parents), None)
    if root is None:
        raise Denied(f"fichier hors des racines autorisées ({', '.join(map(str, roots))}) : {resolved}")
    if absolute != resolved:                        # un lien symbolique quelque part entre la racine et le fichier
        p = absolute
        while p != p.parent:
            if p.is_symlink():
                raise Denied(f"lien symbolique refusé : {p}")
            if p.resolve() == root:                 # au-dessus de la racine : hors de notre périmètre de contrôle
                break
            p = p.parent
    if not resolved.exists():
        raise DataError(f"fichier introuvable : {resolved}")
    if not stat.S_ISREG(resolved.stat().st_mode):
        raise Denied(f"pas un fichier régulier : {resolved}")
    return resolved


def read_bytes(path: Path, limits: Limits) -> bytes:
    """Lit le fichier sans suivre de lien (O_NOFOLLOW), après contrôle de la taille sur le descripteur ouvert."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise Denied(f"pas un fichier régulier : {path}")
        if st.st_size > limits.max_octets:
            raise LimitError(f"fichier de {st.st_size} octets > limite {limits.max_octets}")
        with os.fdopen(fd, "rb", closefd=False) as f:
            data = f.read(limits.max_octets + 1)
    finally:
        os.close(fd)
    if len(data) > limits.max_octets:
        raise LimitError(f"fichier > limite {limits.max_octets} octets")
    return data


# --- table commune -------------------------------------------------------------------------------------------------
@dataclass
class Table:
    columns: list[str]
    rows: list[list[str]]                   # cellules en texte ("" = manquant), toutes de largeur len(columns)
    meta: dict = field(default_factory=dict)
    decimal_comma: bool = False
    provenance: dict = field(default_factory=dict)


def _decode(data: bytes) -> tuple[str, str]:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8"), "utf-8 (BOM)"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16"), "utf-16 (BOM)"
    if b"\x00" in data[:8192]:
        raise DataError("fichier binaire (octets nuls) : ni CSV ni JSON")
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1252"), "cp1252 (supposé : UTF-8 invalide)"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1 (supposé : UTF-8 et CP1252 invalides)"


def _header(names: list[str], limits: Limits) -> tuple[list[str], list[str]]:
    if len(names) > limits.max_colonnes:
        raise LimitError(f"{len(names)} colonnes > limite {limits.max_colonnes}")
    out, notes, seen = [], [], set()
    for i, n in enumerate(names, 1):
        n = (n or "").strip() or f"colonne_{i}"
        base, k = n, 2
        while n in seen:
            n = f"{base}_{k}"
            k += 1
        if n != base:
            notes.append(f"nom de colonne en double renommé : {base} → {n}")
        seen.add(n)
        out.append(n)
    return out, notes


def _square(columns, raw_rows, meta, clock):
    width, short, long_ = len(columns), [], []
    rows = []
    for i, r in enumerate(raw_rows, 1):
        if len(r) < width:
            short.append(i)
            r = r + [""] * (width - len(r))
        elif len(r) > width:
            if any(c.strip() for c in r[width:]):
                long_.append(i)
            r = r[:width]
        rows.append(r)
        if i % 1000 == 0:
            clock.check()
    meta["lignes_courtes"] = {"compte": len(short), "enregistrements": short[:20]}
    meta["lignes_longues"] = {"compte": len(long_), "enregistrements": long_[:20],
                              "note": "valeurs au-delà de l'en-tête ignorées" if long_ else ""}
    return rows


def _read_csv(data: bytes, limits: Limits, clock: Clock, tsv: bool) -> Table:
    text, enc = _decode(data)
    if not text.strip():
        raise DataError("fichier vide")
    sample = text[:65536]
    if tsv:
        delim = "\t"
    else:
        try:
            delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            first = sample.splitlines()[0] if sample.splitlines() else ""
            delim = max(",;\t|", key=first.count) if any(c in first for c in ",;\t|") else ","
    old = csv.field_size_limit()
    csv.field_size_limit(limits.max_cellule)
    raw = []
    try:
        for r in csv.reader(io.StringIO(text, newline=""), delimiter=delim):
            if not r:                                  # ligne entièrement vide : ignorée, comptée
                continue
            raw.append(r)
            if len(raw) > limits.max_lignes + 1:
                raise LimitError(f"plus de {limits.max_lignes} lignes de données")
            if len(r) > limits.max_colonnes:
                raise LimitError(f"{len(r)} colonnes > limite {limits.max_colonnes}")
            if len(raw) % 1000 == 0:
                clock.check()
    except csv.Error as e:
        raise DataError(f"CSV mal formé (enregistrement {len(raw) + 1}) : {e}") from None
    finally:
        csv.field_size_limit(old)
    columns, notes = _header(raw[0], limits)
    meta = {"format": "csv", "encodage": enc, "delimiteur": delim, "notes": notes}
    rows = _square(columns, raw[1:], meta, clock)
    return Table(columns, rows, meta, decimal_comma=delim in ";\t")


def _depth_ok(obj, limit: int) -> None:
    stack = [(obj, 1)]
    while stack:
        o, d = stack.pop()
        if d > limit:
            raise LimitError(f"profondeur JSON > limite {limit}")
        if isinstance(o, dict):
            stack.extend((v, d + 1) for v in o.values())
        elif isinstance(o, list):
            stack.extend((v, d + 1) for v in o)


def _bad_constant(name):
    raise DataError(f"constante JSON non standard refusée : {name}")


def _loads(s: str, limits: Limits):
    try:
        obj = json.loads(s, parse_constant=_bad_constant)
    except RecursionError:
        raise LimitError(f"profondeur JSON > limite {limits.max_profondeur}") from None
    _depth_ok(obj, limits.max_profondeur)
    return obj


def _flat(obj: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in obj.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict) and v:
            out.update(_flat(v, key + "."))
        else:
            out[key] = v
    return out


def _cell_text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return json.dumps(v)
    if isinstance(v, str):
        return v
    return json.dumps(v, ensure_ascii=False)        # liste ou objet vide : gardé comme texte JSON


def _read_json(data: bytes, limits: Limits, clock: Clock, lines: bool | None) -> Table:
    text, enc = _decode(data)
    if not text.strip():
        raise DataError("fichier vide")
    records, fmt = [], "json"
    try:
        if lines is not True:
            try:
                obj = _loads(text, limits)
            except json.JSONDecodeError as e:
                if lines is None and text.lstrip().startswith("{") and "Extra data" in str(e):
                    lines = True                    # plusieurs objets : JSON Lines
                else:
                    raise DataError(f"JSON mal formé : {e}") from None
            else:
                if not isinstance(obj, list):
                    raise DataError("JSON attendu : un tableau d'objets (ou JSON Lines) ; trouvé : "
                                    + type(obj).__name__.replace("dict", "objet"))
                records = obj
        if lines:
            fmt = "jsonl"
            for n, line in enumerate(text.splitlines(), 1):
                if line.strip():
                    try:
                        records.append(_loads(line, limits))
                    except json.JSONDecodeError as e:
                        raise DataError(f"JSON Lines mal formé, ligne {n} : {e}") from None
                    if len(records) > limits.max_lignes:
                        raise LimitError(f"plus de {limits.max_lignes} enregistrements")
    except ValueError as e:                         # dont entiers géants (limite de conversion de Python)
        if isinstance(e, DataError):
            raise
        raise DataError(f"JSON invalide : {e}") from None
    if len(records) > limits.max_lignes:
        raise LimitError(f"{len(records)} enregistrements > limite {limits.max_lignes}")
    columns, flat = [], []
    seen = set()
    for i, r in enumerate(records, 1):
        if not isinstance(r, dict):
            raise DataError(f"enregistrement {i} : objet attendu, trouvé {type(r).__name__}")
        f = _flat(r)
        for k in f:
            if k not in seen:
                seen.add(k)
                columns.append(k)
                if len(columns) > limits.max_colonnes:
                    raise LimitError(f"plus de {limits.max_colonnes} colonnes")
        flat.append(f)
        if i % 1000 == 0:
            clock.check()
    rows = []
    for f in flat:
        row = [_cell_text(f.get(c)) for c in columns]
        if any(len(c) > limits.max_cellule for c in row):
            raise LimitError(f"cellule > {limits.max_cellule} caractères")
        rows.append(row)
    meta = {"format": fmt, "encodage": enc, "notes": ["objets imbriqués aplatis (clé « a.b »), listes gardées en texte JSON"]}
    meta["lignes_courtes"] = {"compte": sum(1 for f in flat if len(f) < len(columns)), "enregistrements": [],
                              "note": "clés absentes = valeurs manquantes"}
    return Table(columns, rows, meta)


# --- XLSX (bibliothèque standard, valeurs en cache, aucune formule évaluée) --------------------------------------------
_BUILTIN_DATE_FMTS = set(range(14, 23)) | {45, 46, 47}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xml(zf: zipfile.ZipFile, name: str):
    data = zf.read(name)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise DataError(f"XLSX refusé : déclaration DOCTYPE / ENTITY dans {name}")
    return ET.fromstring(data)


def _col_index(ref: str) -> int:
    n = 0
    for ch in ref:
        if ch.isalpha():
            n = n * 26 + (ord(ch.upper()) - 64)
        else:
            break
    return n - 1


def _is_date_format(code: str) -> bool:
    code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code).lower()
    return bool(re.search(r"[dy]", code))


def _read_xlsx(data: bytes, limits: Limits, clock: Clock, sheet: str | None) -> Table:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise DataError("XLSX mal formé (archive ZIP illisible)") from None
    names = zf.namelist()
    if any(n.lower().endswith("vbaproject.bin") for n in names):
        raise Denied("classeur à macros refusé (vbaProject.bin présent)")
    total = sum(i.file_size for i in zf.infolist())
    if total > limits.max_decompresse:
        raise LimitError(f"XLSX : {total} octets décompressés > limite {limits.max_decompresse}")
    try:
        wb = _xml(zf, "xl/workbook.xml")
        rels = {e.get("Id"): e.get("Target") for e in _xml(zf, "xl/_rels/workbook.xml.rels")}
    except KeyError as e:
        raise DataError(f"XLSX mal formé : partie absente {e}") from None
    except ET.ParseError as e:
        raise DataError(f"XLSX mal formé : {e}") from None
    sheets, date1904 = [], False
    for el in wb.iter():
        t = _local(el.tag)
        if t == "sheet":
            rid = next((v for k, v in el.attrib.items() if _local(k) == "id"), None)
            sheets.append((el.get("name"), rels.get(rid)))
        elif t == "workbookPr" and el.get("date1904") in ("1", "true"):
            date1904 = True
    if not sheets:
        raise DataError("XLSX sans feuille")
    if sheet is None:
        name, target = sheets[0]
    else:
        found = [s for s in sheets if s[0] == sheet]
        if not found:
            raise DataError(f"feuille « {sheet} » absente ; feuilles : {', '.join(s[0] for s in sheets)}")
        name, target = found[0]
    if not target:
        raise DataError("XLSX mal formé : feuille sans cible")
    target = target.lstrip("/")
    path = target if target.startswith("xl/") else "xl/" + target
    shared = []
    if "xl/sharedStrings.xml" in names:
        for si in _xml(zf, "xl/sharedStrings.xml"):
            if _local(si.tag) == "si":
                shared.append("".join(t.text or "" for t in si.iter() if _local(t.tag) == "t"))
    date_styles = set()
    if "xl/styles.xml" in names:
        st = _xml(zf, "xl/styles.xml")
        custom = {}
        for el in st.iter():
            if _local(el.tag) == "numFmt":
                custom[int(el.get("numFmtId", "0"))] = el.get("formatCode", "")
        xfs = next((el for el in st.iter() if _local(el.tag) == "cellXfs"), None)
        for i, xf in enumerate(list(xfs) if xfs is not None else []):
            fid = int(xf.get("numFmtId", "0"))
            if fid in _BUILTIN_DATE_FMTS or (fid in custom and _is_date_format(custom[fid])):
                date_styles.add(i)
    base = datetime(1904, 1, 1) if date1904 else datetime(1899, 12, 30)
    try:
        ws = _xml(zf, path)
    except KeyError:
        raise DataError(f"XLSX mal formé : partie absente {path}") from None
    except ET.ParseError as e:
        raise DataError(f"XLSX mal formé : {e}") from None
    raw, formulas, no_cache, errors = [], 0, 0, 0
    for row in ws.iter():
        if _local(row.tag) != "row":
            continue
        cells = {}
        for c in row:
            if _local(c.tag) != "c":
                continue
            ref, t, s = c.get("r", ""), c.get("t", "n"), int(c.get("s", "0") or 0)
            col = _col_index(ref) if ref else len(cells)
            if col >= limits.max_colonnes:
                raise LimitError(f"colonne {col + 1} > limite {limits.max_colonnes}")
            v, f, inline = None, None, None
            for ch in c:
                lt = _local(ch.tag)
                if lt == "v":
                    v = ch.text
                elif lt == "f":
                    f = ch
                elif lt == "is":
                    inline = "".join(x.text or "" for x in ch.iter() if _local(x.tag) == "t")
            if f is not None:
                formulas += 1                       # jamais évaluée : seule la valeur en cache compte
                if v is None:
                    no_cache += 1
            if t == "s" and v is not None:
                try:
                    val = shared[int(v)]
                except (ValueError, IndexError):
                    raise DataError(f"XLSX mal formé : chaîne partagée {v} absente ({ref})") from None
            elif t == "inlineStr":
                val = inline or ""
            elif t == "b":
                val = "" if v is None else ("true" if v.strip() in ("1", "true") else "false")
            elif t == "e":
                errors += 1
                val = v or ""
            elif t in ("str", "d"):
                val = v or ""
            else:
                val = v or ""
                if val and s in date_styles:
                    try:
                        dt = base + timedelta(days=float(val))
                        val = dt.date().isoformat() if dt.time() == datetime.min.time() else dt.isoformat(timespec="seconds")
                    except (ValueError, OverflowError):
                        pass
            if len(val) > limits.max_cellule:
                raise LimitError(f"cellule {ref} > {limits.max_cellule} caractères")
            cells[col] = val
        width = max(cells) + 1 if cells else 0
        raw.append([cells.get(i, "") for i in range(width)])
        if len(raw) > limits.max_lignes + 1:
            raise LimitError(f"plus de {limits.max_lignes} lignes de données")
        if len(raw) % 1000 == 0:
            clock.check()
    while raw and not any(x.strip() for x in raw[-1]):
        raw.pop()
    if not raw:
        raise DataError(f"feuille « {name} » vide")
    columns, notes = _header(raw[0], limits)
    width = max(len(r) for r in raw)
    if width > len(columns):
        columns, more = _header(raw[0] + [""] * (width - len(raw[0])), limits)
        notes += more
    if formulas:
        notes.append(f"{formulas} formule(s) NON évaluée(s) : valeur en cache utilisée"
                     + (f", {no_cache} sans valeur en cache (cellule vide)" if no_cache else ""))
    if errors:
        notes.append(f"{errors} cellule(s) en erreur (#DIV/0!…) gardées en texte")
    meta = {"format": "xlsx", "encodage": "xml (utf-8)", "feuille": name, "feuilles": [s[0] for s in sheets],
            "formules": formulas, "formules_sans_cache": no_cache, "notes": notes}
    rows = _square(columns, [r for r in raw[1:]], meta, clock)
    return Table(columns, rows, meta)


# --- chargement --------------------------------------------------------------------------------------------------------
def detect_format(path: Path, data: bytes) -> str:
    ext = path.suffix.lower()
    if ext in (".xlsm", ".xltm", ".xlsb"):
        raise Denied(f"format {ext} refusé (classeur à macros ou binaire)")
    if ext == ".xls":
        raise DataError("format .xls (binaire Excel 97) non pris en charge : enregistrer en .xlsx ou .csv")
    if data[:4] == b"PK\x03\x04":
        if ext in (".xlsx", ""):
            return "xlsx"
        raise DataError(f"archive ZIP avec l'extension {ext} : non prise en charge")
    if ext == ".xlsx":
        raise DataError("extension .xlsx mais contenu non ZIP : fichier mal formé")
    if ext in (".jsonl", ".ndjson"):
        return "jsonl"
    if ext == ".json":
        return "json"
    if ext == ".tsv":
        return "tsv"
    if ext in (".csv", ".txt"):
        return "csv"
    head = data.lstrip(b"\xef\xbb\xbf \t\r\n")[:1]
    return {b"[": "json", b"{": "json"}.get(head, "csv")


def load(path, roots: list[Path], limits: Limits | None = None, sheet: str | None = None,
         clock: Clock | None = None) -> Table:
    limits = limits or Limits()
    clock = clock or Clock(limits.delai_s)
    p = check_path(path, roots)
    data = read_bytes(p, limits)
    fmt = detect_format(p, data)
    if fmt == "xlsx":
        t = _read_xlsx(data, limits, clock, sheet)
    elif fmt in ("json", "jsonl"):
        t = _read_json(data, limits, clock, True if fmt == "jsonl" else None)
    else:
        t = _read_csv(data, limits, clock, fmt == "tsv")
    if len(t.rows) > limits.max_lignes:
        raise LimitError(f"{len(t.rows)} lignes > limite {limits.max_lignes}")
    t.provenance = {"fichier": p.name, "chemin": str(p), "sha256": hashlib.sha256(data).hexdigest(), "octets": len(data),
                    "format": t.meta["format"], "encodage": t.meta.get("encodage"),
                    "delimiteur": t.meta.get("delimiteur"), "feuille": t.meta.get("feuille")}
    return t


# --- typage ------------------------------------------------------------------------------------------------------------
_INT = re.compile(r"[+-]?\d+")
_DEC = re.compile(r"[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?")
_DEC_COMMA = re.compile(r"[+-]?\d+,\d+")
_FR_DATE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")
_TRUE = {"true", "vrai", "oui", "yes"}
_FALSE = {"false", "faux", "non", "no"}


def _parse_date(s: str):
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        try:
            if len(s) == 10:
                return datetime.combine(date.fromisoformat(s), datetime.min.time()), s
            d = datetime.fromisoformat(s.replace(" ", "T", 1))
            if d.tzinfo is not None:
                return None
            return d, d.isoformat(timespec="seconds")
        except ValueError:
            return None
    m = _FR_DATE.fullmatch(s)
    if m:
        try:
            d = date(int(m[3]), int(m[2]), int(m[1]))
            return datetime.combine(d, datetime.min.time()), d.isoformat()
        except ValueError:
            return None
    return None


def classify(cell: str, decimal_comma: bool = False) -> str:
    s = cell.strip()
    if not s:
        return "vide"
    if _INT.fullmatch(s):
        digits = s.lstrip("+-")
        if (len(digits) > 1 and digits[0] == "0") or len(digits) > 30:
            return "texte"                          # code (« 007 », code postal…) : les zéros de tête comptent
        return "entier"
    if _DEC.fullmatch(s) or (decimal_comma and _DEC_COMMA.fullmatch(s)):
        try:
            return "decimal" if math.isfinite(float(s.replace(",", "."))) else "texte"
        except ValueError:
            return "texte"
    if s.lower() in _TRUE or s.lower() in _FALSE:
        return "booleen"
    if _parse_date(s):
        return "date"
    return "texte"


def column_type(observed: dict) -> str:
    kinds = {k for k, n in observed.items() if n and k != "vide"}
    if not kinds:
        return "vide"
    if kinds <= {"entier"}:
        return "entier"
    if kinds <= {"entier", "decimal"}:
        return "decimal"
    if len(kinds) == 1:
        return kinds.pop()
    return "texte"


def value(cell: str, ctype: str, decimal_comma: bool = False):
    """Valeur typée d'une cellule non vide selon le type de sa colonne (les dates : objet datetime)."""
    s = cell.strip()
    if ctype == "entier":
        return int(s)
    if ctype == "decimal":
        return float(s.replace(",", ".")) if decimal_comma else float(s)
    if ctype == "date":
        return _parse_date(s)[0]
    if ctype == "booleen":
        return s.lower() in _TRUE
    return cell


def _iso(v):
    if isinstance(v, datetime):
        return v.date().isoformat() if v.time() == datetime.min.time() else v.isoformat(timespec="seconds")
    return v


def types_of(t: Table) -> dict:
    out = {}
    for j, c in enumerate(t.columns):
        obs = {k: 0 for k in TYPES}
        for r in t.rows:
            obs[classify(r[j], t.decimal_comma)] += 1
        out[c] = (column_type(obs), {k: n for k, n in obs.items() if n})
    return out


# --- filtres déclaratifs (aucun eval) -------------------------------------------------------------------------------
def parse_filter(expr: str, columns: list[str]) -> dict:
    """« colonne opérateur valeur » → {"colonne", "op", "valeur"}. Opérateurs : = != < <= > >= contient commence_par,
    et unaires vide / non_vide. La colonne doit exister (ce qui lève les ambiguïtés)."""
    cands = []
    m = re.fullmatch(r"\s*(.+?)\s+(contient|commence_par)\s+(.*?)\s*", expr)
    if m:
        cands.append(m.groups())
    m = re.fullmatch(r"\s*(.+?)\s+(vide|non_vide)\s*", expr)
    if m:
        cands.append((m[1], m[2], None))
    m = re.fullmatch(r"\s*(.+?)\s*(<=|>=|!=|=|<|>)\s*(.*?)\s*", expr)
    if m:
        cands.append(m.groups())
    for col, op, val in cands:
        if col in columns:
            return {"colonne": col, "op": op, "valeur": val}
    if not cands:
        raise DataError(f"filtre illisible : « {expr} » (forme : colonne opérateur valeur ; opérateurs : {', '.join(OPS)})")
    raise DataError(f"filtre « {expr} » : colonne inconnue « {cands[0][0]} »")


def _matcher(f: dict, ctype: str, decimal_comma: bool):
    op, raw = f["op"], f.get("valeur")
    if op not in OPS:
        raise DataError(f"opérateur inconnu : {op}")
    if op in ("vide", "non_vide"):
        want = op == "vide"
        return lambda cell: (not cell.strip()) == want
    raw = "" if raw is None else str(raw)
    if op in ("contient", "commence_par"):
        return (lambda cell: raw in cell) if op == "contient" else (lambda cell: cell.startswith(raw))
    if ctype in ("entier", "decimal", "date"):
        kind = classify(raw, decimal_comma)
        ok = {"entier": ("entier",), "decimal": ("entier", "decimal"), "date": ("date",)}[ctype]
        if kind not in ok:
            raise DataError(f"filtre sur « {f['colonne']} » ({ctype}) : valeur « {raw} » non comparable")
        ref = value(raw, "decimal" if ctype == "decimal" else ctype, decimal_comma)
        conv = lambda cell: value(cell, ctype, decimal_comma)        # noqa: E731
    elif ctype == "booleen":
        if classify(raw) != "booleen":
            raise DataError(f"filtre sur « {f['colonne']} » (booléen) : valeur « {raw} » non booléenne")
        ref, conv = value(raw, "booleen"), (lambda cell: value(cell, "booleen"))
    else:
        ref, conv = raw, (lambda cell: cell)
    cmp = {"=": lambda a: a == ref, "!=": lambda a: a != ref, "<": lambda a: a < ref, "<=": lambda a: a <= ref,
           ">": lambda a: a > ref, ">=": lambda a: a >= ref}[op]
    if op == "!=":
        return lambda cell: (not cell.strip()) or cmp(conv(cell))
    return lambda cell: bool(cell.strip()) and cmp(conv(cell))


def apply_filters(t: Table, filters: list[dict], types: dict) -> list[int]:
    """Indices (base 0) des enregistrements retenus (ET logique entre filtres)."""
    preds = []
    for f in filters:
        if f["colonne"] not in t.columns:
            raise DataError(f"filtre : colonne inconnue « {f['colonne']} »")
        preds.append((t.columns.index(f["colonne"]), _matcher(f, types[f["colonne"]][0], t.decimal_comma)))
    return [i for i, r in enumerate(t.rows) if all(p(r[j]) for j, p in preds)]


# --- statistiques ------------------------------------------------------------------------------------------------------
def _num(x):
    return x if isinstance(x, int) else float(x)


def _numeric_stats(vals: list) -> dict:
    n = len(vals)
    allint = all(isinstance(v, int) for v in vals)
    total = sum(vals) if allint else math.fsum(vals)
    d = {"min": min(vals), "max": max(vals), "somme": total, "moyenne": math.fsum(vals) / n,
         "mediane": _num(statistics.median(vals)), "ecart_type": statistics.stdev(vals) if n > 1 else None}
    if n > 1:
        q1, q2, q3 = statistics.quantiles(vals, n=4, method="inclusive")
        d.update(q1=q1, q3=q3)
    else:
        d.update(q1=_num(vals[0]), q3=_num(vals[0]))
    return d


def _iqr_outliers(vals_idx: list[tuple[int, float]]) -> dict | None:
    if len(vals_idx) < 4:
        return None
    vals = [v for _, v in vals_idx]
    q1, _, q3 = statistics.quantiles(vals, n=4, method="inclusive")
    iqr = q3 - q1
    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    out = [(i, v) for i, v in vals_idx if v < lo or v > hi]
    return {"borne_basse": lo, "borne_haute": hi, "compte": len(out),
            "valeurs": [{"enregistrement": i + 1, "valeur": v} for i, v in out[:20]]}


def profile_rows(t: Table, idx: list[int], types: dict, clock: Clock) -> dict:
    cols, anomalies = [], {"doublons": None, "aberrantes": {}, "constantes": [], "vides": []}
    for j, c in enumerate(t.columns):
        ctype, observed_all = types[c]
        cells = [t.rows[i][j] for i in idx]
        present = [(i, x) for i, x in zip(idx, cells) if x.strip()]
        d = {"nom": c, "type": ctype, "types_observes": observed_all, "compte": len(present),
             "manquants": len(cells) - len(present)}
        if ctype in ("entier", "decimal", "date", "booleen"):
            vals = [(i, value(x, ctype, t.decimal_comma)) for i, x in present]
        else:
            vals = present
        d["distincts"] = len({v for _, v in vals})
        if vals and ctype in ("entier", "decimal"):
            d.update(_numeric_stats([v for _, v in vals]))
            o = _iqr_outliers(vals)
            if o and o["compte"]:
                anomalies["aberrantes"][c] = o
        elif vals and ctype == "date":
            d.update(min=_iso(min(v for _, v in vals)), max=_iso(max(v for _, v in vals)))
        elif vals and ctype == "booleen":
            d.update(vrai=sum(1 for _, v in vals if v), faux=sum(1 for _, v in vals if not v))
        elif vals:
            counts = {}
            for _, v in vals:
                counts[v] = counts.get(v, 0) + 1
            d["valeurs_frequentes"] = [[v, n] for v, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:5]]
            lens = [len(v) for _, v in vals]
            d.update(longueur_min=min(lens), longueur_max=max(lens))
        if d["distincts"] == 1 and len(idx) > 1:
            anomalies["constantes"].append(c)
        if not present:
            anomalies["vides"].append(c)
        cols.append(d)
        clock.check()
    seen = {}
    for i in idx:
        seen.setdefault(tuple(x.strip() for x in t.rows[i]), []).append(i + 1)
    groups = [g for g in seen.values() if len(g) > 1]
    anomalies["doublons"] = {"lignes_en_trop": sum(len(g) - 1 for g in groups), "groupes": len(groups),
                             "exemples": groups[:10]}
    anomalies["structure"] = {k: t.meta[k] for k in ("lignes_courtes", "lignes_longues") if k in t.meta}
    return {"lignes": len(idx), "colonnes": cols, "anomalies": anomalies}


def parse_agg(spec: str) -> dict:
    fn, _, col = spec.partition(":")
    fn = fn.strip()
    if fn not in AGGS:
        raise DataError(f"agrégat inconnu « {fn} » ({', '.join(AGGS)})")
    if not col and fn != "compte":
        raise DataError(f"agrégat « {fn} » : colonne requise (forme {fn}:COLONNE)")
    return {"fonction": fn, "colonne": col or None}


def groupby_rows(t: Table, idx: list[int], by: list[str], aggs: list[dict], types: dict, clock: Clock) -> dict:
    for c in by + [a["colonne"] for a in aggs if a["colonne"]]:
        if c not in t.columns:
            raise DataError(f"colonne inconnue « {c} »")
    for a in aggs:
        if a["fonction"] in ("somme", "moyenne") and types[a["colonne"]][0] not in ("entier", "decimal"):
            raise DataError(f"{a['fonction']}:{a['colonne']} : colonne non numérique ({types[a['colonne']][0]})")
    bj = [t.columns.index(c) for c in by]
    groups: dict[tuple, list[int]] = {}
    for n, i in enumerate(idx):
        groups.setdefault(tuple(t.rows[i][j].strip() for j in bj), []).append(i)
        if n % 1000 == 0:
            clock.check()
    labels = [f"{a['fonction']}({a['colonne'] or '*'})" for a in aggs]
    ignored = {lab: 0 for lab in labels}
    lines = []
    for key in sorted(groups, key=lambda k: tuple((0, float(x)) if classify(x) in ("entier", "decimal") else (1, x)
                                                  for x in k)):
        members, row = groups[key], [x if x else "(vide)" for x in key]
        for a, lab in zip(aggs, labels):
            if a["fonction"] == "compte" and not a["colonne"]:
                row.append(len(members))
                continue
            j, ct = t.columns.index(a["colonne"]), types[a["colonne"]][0]
            cells = [t.rows[i][j] for i in members if t.rows[i][j].strip()]
            ignored[lab] += len(members) - len(cells)
            if a["fonction"] == "compte":
                row.append(len(cells))
                continue
            vals = [value(x, ct, t.decimal_comma) for x in cells]
            if not vals:
                row.append(None)
            elif a["fonction"] == "somme":
                row.append(sum(vals) if ct == "entier" else math.fsum(vals))
            elif a["fonction"] == "moyenne":
                row.append(math.fsum(vals) / len(vals))
            else:
                row.append(_iso((min if a["fonction"] == "min" else max)(vals)))
        lines.append(row)
    return {"colonnes": by + labels, "lignes": lines, "groupes": len(lines),
            "valeurs_vides_ignorees": {k: v for k, v in ignored.items() if v}}


# --- résultats vérifiables ------------------------------------------------------------------------------------------
def canonical(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _used(idx: list[int]) -> dict:
    nums = [i + 1 for i in idx]
    d = {"compte": len(nums), "empreinte": hashlib.sha256(",".join(map(str, nums)).encode()).hexdigest(),
         "numerotation": "1 = premier enregistrement de données (après l'en-tête)"}
    d["liste"] = nums if len(nums) <= 200 else nums[:200]
    if len(nums) > 200:
        d["liste_tronquee"] = True
    return d


def run(operation: dict, roots: list[Path], limits: Limits | None = None) -> dict:
    """Exécute une opération déclarative et retourne un résultat avec provenance. `operation` :
    {"type": "profil" | "groupby", "fichier": chemin, "feuille": nom|None, "filtres": [...], "by": [...], "agg": [...]}"""
    limits = limits or Limits()
    clock = Clock(limits.delai_s)
    t0 = time.monotonic()
    t = load(operation["fichier"], roots, limits, operation.get("feuille"), clock)
    types = types_of(t)
    filters = [f if isinstance(f, dict) else parse_filter(f, t.columns) for f in operation.get("filtres") or []]
    idx = apply_filters(t, filters, types)
    op = {"type": operation["type"], "feuille": t.meta.get("feuille"), "filtres": filters}
    if operation["type"] == "profil":
        res = profile_rows(t, idx, types, clock)
    elif operation["type"] == "groupby":
        by = list(operation.get("by") or [])
        aggs = [a if isinstance(a, dict) else parse_agg(a) for a in operation.get("agg") or []] or [parse_agg("compte")]
        if not by:
            raise DataError("groupby : au moins une colonne --by")
        op.update(by=by, agg=aggs)
        res = groupby_rows(t, idx, by, aggs, types, clock)
    else:
        raise DataError(f"opération inconnue : {operation['type']}")
    return {"module": VERSION, "provenance": dict(t.provenance, total_enregistrements=len(t.rows), colonnes=t.columns,
                                                  notes=t.meta.get("notes", [])),
            "operation": op, "limites": asdict(limits), "enregistrements_utilises": _used(idx),
            "resultat": res, "empreinte_resultat": hashlib.sha256(canonical(res).encode()).hexdigest(),
            "calcule_le": datetime.now().isoformat(timespec="seconds"), "secondes": round(time.monotonic() - t0, 3)}


def verify(result: dict, roots: list[Path]) -> dict:
    """Relit le fichier d'origine (mêmes racines autorisées), contrôle son empreinte, recalcule l'opération et compare."""
    items = result.get("resultats") if "resultats" in result else [result]
    checks = []
    for r in items:
        prov, op = r["provenance"], r["operation"]
        lim = Limits(**r.get("limites", {}))
        c = {"fichier": prov["chemin"], "operation": op["type"], "sha256_attendu": prov["sha256"]}
        try:
            again = run(dict(op, fichier=prov["chemin"]), roots, lim)
        except (DataError, Denied) as e:
            checks.append(dict(c, conforme=False, raison=str(e)))
            continue
        c["sha256_relu"] = again["provenance"]["sha256"]
        same_file = c["sha256_relu"] == prov["sha256"]
        same_rows = again["enregistrements_utilises"]["empreinte"] == r["enregistrements_utilises"]["empreinte"]
        same_res = again["empreinte_resultat"] == r["empreinte_resultat"] == \
            hashlib.sha256(canonical(r["resultat"]).encode()).hexdigest()
        c.update(fichier_identique=same_file, enregistrements_identiques=same_rows, resultat_identique=same_res,
                 conforme=same_file and same_rows and same_res)
        if not same_file:
            c["raison"] = "le fichier a changé depuis le calcul"
        elif not same_res:
            c["raison"] = "le résultat enregistré diffère du recalcul (ou a été modifié)"
        checks.append(c)
    return {"conforme": all(c["conforme"] for c in checks), "verifications": checks}


# --- sorties : neutralisation, Markdown, CSV, SVG -------------------------------------------------------------------
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def neutralize(v):
    """Texte venu des données : préfixé d'une apostrophe s'il commence par = + - @ tabulation ou retour chariot (injection
    de formule à l'ouverture dans un tableur). Les nombres calculés par le module ne sont pas modifiés."""
    if isinstance(v, str) and v.startswith(_FORMULA_START):
        return "'" + v
    return v


def _fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "vrai" if v else "faux"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return f"{v:.6g}" if abs(v) < 1e15 else repr(v)
    return str(v)


def md_cell(v) -> str:
    s = _fmt(neutralize(v))
    s = html.escape(s, quote=False).replace("|", "\\|").replace("\r", " ").replace("\n", " ")
    return s[:200] + ("…" if len(s) > 200 else "")


def md_table(header: list, rows: list[list]) -> str:
    out = ["| " + " | ".join(md_cell(h) for h in header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(md_cell(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


def to_csv(header: list, rows: list[list]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([neutralize(h) for h in header])
    for r in rows:
        w.writerow(["" if x is None else neutralize(x) for x in r])
    return buf.getvalue()


_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def svg_text(s, width: int = 40) -> str:
    s = _CTRL.sub("", str(s))
    s = s if len(s) <= width else s[:width - 1] + "…"
    return html.escape(s, quote=True)


def bar_svg(title: str, labels: list, values: list, unit: str = "") -> str:
    """Barres horizontales ; texte échappé ; aucune dépendance."""
    n = len(labels)
    w, left, top, bh = 720, 220, 40, 22
    h = top + n * bh + 20
    vmax = max([abs(v) for v in values if v is not None] or [1]) or 1
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
             f'font-family="sans-serif" font-size="12">',
             f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
             f'<text x="10" y="22" font-size="14" font-weight="bold">{svg_text(title, 95)}</text>']
    for k, (lab, v) in enumerate(zip(labels, values)):
        y = top + k * bh
        bw = 0 if v is None else (w - left - 90) * abs(v) / vmax
        parts.append(f'<text x="{left - 6}" y="{y + 15}" text-anchor="end">{svg_text(lab)}</text>')
        parts.append(f'<rect x="{left}" y="{y + 3}" width="{bw:.1f}" height="{bh - 6}" fill="#3b6ea5"/>')
        parts.append(f'<text x="{left + bw + 4:.1f}" y="{y + 15}">{svg_text(_fmt(v) + unit)}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def histogram(vals: list, bins: int = 10) -> list[tuple[float, float, int]]:
    lo, hi = min(vals), max(vals)
    if lo == hi:
        return [(lo, hi, len(vals))]
    width = (hi - lo) / bins
    counts = [0] * bins
    for v in vals:
        counts[min(int((v - lo) / width), bins - 1)] += 1
    return [(lo + k * width, lo + (k + 1) * width, counts[k]) for k in range(bins)]


def histogram_svg(title: str, vals: list, bins: int = 10) -> str:
    hist = histogram(vals, bins)
    labels = [f"[{_fmt(a)} ; {_fmt(b)}{']' if k == len(hist) - 1 else '['}" for k, (a, b, _) in enumerate(hist)]
    return bar_svg(title, labels, [c for _, _, c in hist])


def _safe_write(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def report(fichier, out_dir, roots: list[Path], limits: Limits | None = None, sheet: str | None = None,
           filters: list | None = None, by: list | None = None, aggs: list | None = None) -> dict:
    """Écrit rapport.json (résultats complets et vérifiables), rapport.md et des graphiques SVG dans `out_dir`."""
    limits = limits or Limits()
    out = Path(os.path.expanduser(str(out_dir)))
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise Denied(f"dossier de sortie refusé (lien symbolique ou fichier) : {out}")
    out.mkdir(parents=True, exist_ok=True)
    base = {"fichier": fichier, "feuille": sheet, "filtres": filters or []}
    results = [run(dict(base, type="profil"), roots, limits)]
    if by:
        results.append(run(dict(base, type="groupby", by=by, agg=aggs or ["compte"]), roots, limits))
    prof = results[0]
    # graphiques : recalculés depuis le fichier relu par `run` (même empreinte)
    t = load(fichier, roots, limits, sheet)
    if t.provenance["sha256"] != prof["provenance"]["sha256"]:
        raise DataError("le fichier a changé pendant la génération du rapport")
    types = types_of(t)
    idx = apply_filters(t, [f for f in prof["operation"]["filtres"]], types)
    charts = []
    for c in prof["resultat"]["colonnes"]:
        j = t.columns.index(c["nom"])
        if c["type"] in ("entier", "decimal") and c["compte"] and len([x for x in charts if x[0] == "h"]) < 6:
            vals = [value(t.rows[i][j], c["type"], t.decimal_comma) for i in idx if t.rows[i][j].strip()]
            charts.append(("h", f"histogramme_{len(charts) + 1:02d}.svg", f"Distribution de {c['nom']} (10 classes)",
                           histogram_svg(f"Distribution de {c['nom']}", vals)))
        elif c["type"] == "texte" and c.get("valeurs_frequentes") and len([x for x in charts if x[0] == "b"]) < 4:
            vf = c["valeurs_frequentes"]
            charts.append(("b", f"barres_{len(charts) + 1:02d}.svg", f"Valeurs fréquentes de {c['nom']}",
                           bar_svg(f"Valeurs fréquentes de {c['nom']} (top {len(vf)})", [v for v, _ in vf], [n for _, n in vf])))
    if by:
        g = results[1]["resultat"]
        k = len(by)
        labels = [" / ".join(str(x) for x in r[:k]) for r in g["lignes"][:30]]
        title = f"{g['colonnes'][k]} par {', '.join(by)}" + (f" (30 premiers groupes sur {len(g['lignes'])})" if len(g["lignes"]) > 30 else "")
        charts.append(("g", "groupby.svg", title, bar_svg(title, labels, [r[k] for r in g["lignes"][:30]])))
    for _, name, _, svg in charts:
        _safe_write(out / name, svg)
    doc = {"module": VERSION, "resultats": results, "graphiques": [n for _, n, _, _ in charts],
           "verification": "python3 -m fygo data verify rapport.json"}
    _safe_write(out / "rapport.json", json.dumps(doc, ensure_ascii=False, indent=1, default=str))
    _safe_write(out / "rapport.md", report_md(results, [(n, ttl) for _, n, ttl, _ in charts]))
    return {"dossier": str(out.resolve()), "fichiers": ["rapport.json", "rapport.md"] + [n for _, n, _, _ in charts],
            "sha256": prof["provenance"]["sha256"], "empreintes": [r["empreinte_resultat"] for r in results]}


def report_md(results: list[dict], charts: list[tuple[str, str]]) -> str:
    p, prof = results[0]["provenance"], results[0]
    r = prof["resultat"]
    L = [f"# Rapport d'analyse — {md_cell(p['fichier'])}", "",
         "Rapport produit par `fygo data report` (" + VERSION + "). Les chiffres du tableau sont arrondis à 6 chiffres "
         "significatifs ; les valeurs exactes sont dans `rapport.json`, recalculables par `python3 -m fygo data verify rapport.json`.", "",
         "## Provenance", "",
         md_table(["Champ", "Valeur"], [["fichier", p["chemin"]], ["SHA-256", p["sha256"]], ["octets", p["octets"]],
                                        ["format", p["format"]], ["encodage", p.get("encodage")],
                                        ["délimiteur", repr(p["delimiteur"]) if p.get("delimiteur") else None],
                                        ["feuille", p.get("feuille")], ["enregistrements (total)", p["total_enregistrements"]],
                                        ["enregistrements utilisés", prof["enregistrements_utilises"]["compte"]],
                                        ["filtres", "; ".join(f"{f['colonne']} {f['op']} {f.get('valeur') or ''}".strip()
                                                              for f in prof["operation"]["filtres"]) or "aucun"],
                                        ["calculé le", prof["calcule_le"]], ["empreinte du profil", prof["empreinte_resultat"]]])]
    if p.get("notes"):
        L += ["", "Notes de lecture :", ""] + [f"- {md_cell(n)}" for n in p["notes"]]
    L += ["", "## Colonnes", "",
          md_table(["Colonne", "Type", "Compte", "Manquants", "Distincts", "Min", "Max", "Moyenne", "Médiane", "Écart-type",
                    "Q1", "Q3", "Valeurs fréquentes"],
                   [[c["nom"], c["type"], c["compte"], c["manquants"], c["distincts"], c.get("min"), c.get("max"),
                     c.get("moyenne"), c.get("mediane"), c.get("ecart_type"), c.get("q1"), c.get("q3"),
                     ", ".join(f"{neutralize(v)} ({n})" for v, n in c.get("valeurs_frequentes", []))]
                    for c in r["colonnes"]]),
          "", "Écart-type : échantillon (n − 1). Quartiles : méthode « inclusive » (comme QUARTILE.INCLUS d'un tableur).",
          "", "## Anomalies", ""]
    a = r["anomalies"]
    d = a["doublons"]
    L.append(f"- Doublons de lignes : {d['lignes_en_trop']} ligne(s) en trop dans {d['groupes']} groupe(s)"
             + (f" — exemples (n° d'enregistrement) : {md_cell(json.dumps(d['exemples'][:5]))}" if d["groupes"] else ""))
    L.append(f"- Colonnes constantes : {md_cell(', '.join(a['constantes'])) or 'aucune'}")
    L.append(f"- Colonnes entièrement vides : {md_cell(', '.join(a['vides'])) or 'aucune'}")
    for k, s in a.get("structure", {}).items():
        if s["compte"]:
            L.append(f"- {k.replace('_', ' ')} : {s['compte']} (premiers : {md_cell(json.dumps(s['enregistrements'][:10]))})")
    if a["aberrantes"]:
        L += ["", "Valeurs aberrantes (règle IQR : hors de [Q1 − 1,5 IQR ; Q3 + 1,5 IQR]) :", "",
              md_table(["Colonne", "Borne basse", "Borne haute", "Nombre", "Exemples (enregistrement : valeur)"],
                       [[c, o["borne_basse"], o["borne_haute"], o["compte"],
                         ", ".join(f"{v['enregistrement']} : {_fmt(v['valeur'])}" for v in o["valeurs"][:8])]
                        for c, o in a["aberrantes"].items()])]
    else:
        L.append("- Valeurs aberrantes (IQR) : aucune")
    for g in results[1:]:
        res = g["resultat"]
        L += ["", f"## Agrégation : {md_cell(', '.join(x['fonction'] + '(' + (x['colonne'] or '*') + ')' for x in g['operation']['agg']))}"
              f" par {md_cell(', '.join(g['operation']['by']))}", "", md_table(res["colonnes"], res["lignes"]), "",
              f"Empreinte du résultat : `{g['empreinte_resultat']}`"]
        if res["valeurs_vides_ignorees"]:
            L.append(f"Valeurs vides ignorées : {md_cell(json.dumps(res['valeurs_vides_ignorees'], ensure_ascii=False))}")
    if charts:
        L += ["", "## Graphiques", ""] + [f"![{md_cell(t)}]({n})" for n, t in charts]
    return "\n".join(L) + "\n"


# --- CLI ---------------------------------------------------------------------------------------------------------------
def apply_memory_limit(mb: int) -> None:
    """Plafond de mémoire virtuelle du processus (même mécanisme que Guardian._limits) : MemoryError plutôt que d'épuiser
    la mémoire partagée avec les modèles."""
    if mb and mb > 0:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        want = mb * 2**20
        if hard != resource.RLIM_INFINITY:
            want = min(want, hard)
        resource.setrlimit(resource.RLIMIT_AS, (want, hard))


def add_parser(sub) -> None:
    p = sub.add_parser("data", help="assistant d'analyse de données (EXPÉRIMENTAL) : profile, groupby, report, verify — "
                                    "CSV / JSON / JSON Lines / XLSX sous les racines autorisées, résultats vérifiables")
    p.add_argument("action", choices=["profile", "groupby", "report", "verify"])
    p.add_argument("fichier", help="fichier de données (verify : rapport.json ou résultat JSON)")
    p.add_argument("--feuille", help="XLSX : nom de la feuille (défaut : la première)")
    p.add_argument("--filtre", action="append", default=[], help="« colonne opérateur valeur » (répétable, ET logique) ; "
                                                                 "opérateurs : " + " ".join(OPS))
    p.add_argument("--by", action="append", default=[], help="groupby / report : colonne de regroupement (répétable)")
    p.add_argument("--agg", action="append", default=[], help="fonction:COLONNE — somme, moyenne, compte, min, max (répétable)")
    p.add_argument("--format", choices=["json", "md", "csv"], default="json", help="groupby : format de sortie")
    p.add_argument("--out", help="report : dossier de sortie")


def cli(a, cfg=None) -> int:
    from .config import Config
    cfg = cfg or Config()
    roots, limits = allowed_roots(cfg), Limits.from_cfg(cfg)
    apply_memory_limit(limits.memoire_mo)
    try:
        if a.action == "verify":
            p = Path(a.fichier)
            if p.is_symlink() or not p.is_file():
                raise Denied(f"résultat illisible : {p}")
            v = verify(json.loads(p.read_text(encoding="utf-8")), roots)
            print(json.dumps(v, ensure_ascii=False, indent=2))
            return 0 if v["conforme"] else 2
        if a.action == "profile":
            print(json.dumps(run({"type": "profil", "fichier": a.fichier, "feuille": a.feuille, "filtres": a.filtre},
                                 roots, limits), ensure_ascii=False, indent=2, default=str))
        elif a.action == "groupby":
            if not a.by:
                raise DataError("groupby : --by COLONNE requis")
            r = run({"type": "groupby", "fichier": a.fichier, "feuille": a.feuille, "filtres": a.filtre,
                     "by": a.by, "agg": a.agg}, roots, limits)
            if a.format == "json":
                print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
            elif a.format == "csv":
                sys_out(to_csv(r["resultat"]["colonnes"], r["resultat"]["lignes"]))
            else:
                sys_out(md_table(r["resultat"]["colonnes"], r["resultat"]["lignes"]) +
                        f"\n\nSource : {md_cell(r['provenance']['fichier'])} — SHA-256 {r['provenance']['sha256']} — "
                        f"{r['enregistrements_utilises']['compte']} enregistrement(s) — empreinte {r['empreinte_resultat']}\n")
        elif a.action == "report":
            if not a.out:
                raise DataError("report : --out DOSSIER requis")
            print(json.dumps(report(a.fichier, a.out, roots, limits, a.feuille, a.filtre, a.by or None, a.agg or None),
                             ensure_ascii=False, indent=2))
    except (Denied, DataError) as e:
        raise SystemExit(f"fygo data : refusé — {e}")
    except MemoryError:
        raise SystemExit(f"fygo data : refusé — plafond mémoire atteint ({limits.memoire_mo} Mo)")
    return 0


def sys_out(text: str) -> None:
    import sys
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
