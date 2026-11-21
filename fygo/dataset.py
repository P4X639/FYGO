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
from dataclasses import asdict, dataclass, field, fields
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from .guardian import Denied

VERSION = "fygo.dataset 0.3"
TYPES = ("entier", "decimal", "date", "booleen", "texte", "vide")
AGGS = ("somme", "moyenne", "compte", "min", "max", "mediane", "ecart_type", "variance", "distincts")
NUMERIC_AGGS = ("somme", "moyenne", "mediane", "ecart_type", "variance")
MISSING_DEFAULT = ("NA", "N/A", "null", "-")          # marqueurs de valeur manquante (en plus des cellules vides), casse ignorée
OP_TYPES = ("profil", "groupby", "lignes", "pivot", "graphique", "anomalies")
CHARTS = ("histogramme", "barres", "courbe", "nuage")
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
    max_colonnes_pivot: int = 50          # tableau croisé : valeurs distinctes de la colonne en colonnes
    max_points: int = 20_000              # graphique : points d'une courbe ou d'un nuage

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
    brut: list | None = None                # V0.11 : cellules AVANT normalisation (doublons exacts = texte d'origine)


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


_SHARE_MAX = 50_000                     # V0.12 : valeurs distinctes partagées par colonne (au-delà : colonne d'identifiants)


def _square(columns, raw_rows, meta, clock):
    width, short, long_ = len(columns), [], []
    rows = []
    # V0.12 (fichier de 500 000 lignes : 1,7 Go) : une seule chaîne par valeur répétée d'une colonne (« non », « Web »,
    # « 289,00 € »…) au lieu d'une par cellule. Même contenu, moins de mémoire ; rien n'est modifié.
    shared = [{} for _ in range(width)]
    for i, r in enumerate(raw_rows, 1):
        if len(r) < width:
            short.append(i)
            r = r + [""] * (width - len(r))
        elif len(r) > width:
            if any(c.strip() for c in r[width:]):
                long_.append(i)
            r = r[:width]
        for j, x in enumerate(r):
            d = shared[j]
            y = d.get(x)
            if y is not None:
                r[j] = y
            elif len(d) < _SHARE_MAX:
                d[x] = x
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
    import zlib
    try:
        # lecture bornée par la taille DÉCLARÉE (zipfile s'arrête là) ; une taille falsifiée échoue au contrôle CRC
        data = zf.read(name)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError) as e:
        raise DataError(f"XLSX mal formé ou falsifié ({name}) : {e}") from None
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
        memo: dict = {}
        for r in t.rows:
            x = r[j]
            k = memo.get(x)
            if k is None:
                k = classify(x, t.decimal_comma)
                if len(memo) < _SHARE_MAX:
                    memo[x] = k
            obs[k] += 1
        out[c] = (column_type(obs), {k: n for k, n in obs.items() if n})
    return out


def _values(cells, ctype: str, decimal_comma: bool) -> list:
    """V0.12 : `value` de chaque cellule, calculée une fois par texte distinct (même résultat, moins de temps)."""
    memo: dict = {}
    out = []
    for x in cells:
        v = memo.get(x, memo)
        if v is memo:
            v = value(x, ctype, decimal_comma)
            if len(memo) < _SHARE_MAX:
                memo[x] = v
        out.append(v)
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
    d = {"min": min(vals), "max": max(vals), "etendue": max(vals) - min(vals), "somme": total, "moyenne": math.fsum(vals) / n,
         "mediane": _num(statistics.median(vals)), "variance": statistics.variance(vals) if n > 1 else None,
         "ecart_type": statistics.stdev(vals) if n > 1 else None}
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


def profile_rows(t: Table, idx: list[int], types: dict, clock: Clock, marks: dict | None = None) -> dict:
    cols, anomalies = [], {"doublons": None, "aberrantes": {}, "constantes": [], "vides": []}
    keep = set(idx) if marks else None
    for j, c in enumerate(t.columns):
        ctype, observed_all = types[c]
        cells = [t.rows[i][j] for i in idx]
        present = [(i, x) for i, x in zip(idx, cells) if x.strip()]
        d = {"nom": c, "type": ctype, "types_observes": observed_all, "compte": len(present),
             "manquants": len(cells) - len(present)}
        found = {tok: sum(1 for i in rows if i in keep) for tok, rows in (marks or {}).get(c, {}).items()}
        found = {tok: n for tok, n in found.items() if n}
        d["manquants_detail"] = dict({"vides": d["manquants"] - sum(found.values())}, **found)
        nc = (t.meta.get("normalisation") or {}).get("colonnes", {}).get(c)
        if nc and nc.get("unite"):
            d["unite"] = nc["unite"]
        if ctype in ("entier", "decimal", "date", "booleen"):
            vals = list(zip([i for i, _ in present], _values([x for _, x in present], ctype, t.decimal_comma)))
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
        seen.setdefault(tuple(x.strip() for x in _raw(t, i)), []).append(i + 1)
    groups = [g for g in seen.values() if len(g) > 1]
    anomalies["doublons"] = {"lignes_en_trop": sum(len(g) - 1 for g in groups), "groupes": len(groups),
                             "exemples": groups[:10]}
    anomalies["structure"] = {k: t.meta[k] for k in ("lignes_courtes", "lignes_longues") if k in t.meta}
    return {"lignes": len(idx), "colonnes": cols, "anomalies": anomalies}


def parse_agg(spec) -> dict:
    if isinstance(spec, dict):
        fn, col = str(spec.get("fonction", "")).strip(), spec.get("colonne") or ""
    else:
        txt = str(spec).strip()
        m = re.fullmatch(r"(\w+)\(\s*([^()]*?)\s*\)", txt)       # V0.10 : « somme(ca) » / « compte(*) » = forme des étiquettes
        if m and ":" not in txt:
            fn, col = m[1], ("" if m[2] == "*" else m[2])
        else:
            fn, _, col = txt.partition(":")
        fn, col = fn.strip(), col.strip()
    if fn not in AGGS:
        raise DataError(f"agrégat inconnu « {fn} » (forme fonction:COLONNE, ex. somme:ca ; fonctions : {', '.join(AGGS)})")
    if not col and fn != "compte":
        raise DataError(f"agrégat « {fn} » : colonne requise (forme {fn}:COLONNE)")
    return {"fonction": fn, "colonne": col or None}


def agg_label(a: dict) -> str:
    return f"{a['fonction']}({a['colonne'] or '*'})"


def _check_aggs(t: Table, aggs: list[dict], types: dict) -> None:
    for a in aggs:
        if a["colonne"] and a["colonne"] not in t.columns:
            raise DataError(f"colonne inconnue « {a['colonne']} »")
        if a["fonction"] in NUMERIC_AGGS and types[a["colonne"]][0] not in ("entier", "decimal"):
            raise DataError(f"{a['fonction']}:{a['colonne']} : colonne non numérique ({types[a['colonne']][0]})")


def _agg(a: dict, members: list[int], t: Table, types: dict):
    """(valeur, cellules vides ignorées) d'un agrégat sur des enregistrements (indices base 0)."""
    fn, col = a["fonction"], a["colonne"]
    if fn == "compte" and not col:
        return len(members), 0
    j, ct = t.columns.index(col), types[col][0]
    cells = [t.rows[i][j] for i in members if t.rows[i][j].strip()]
    ignored = len(members) - len(cells)
    if fn == "compte":
        return len(cells), ignored
    if ct == "texte":
        vals = [x.strip() for x in cells]
    else:
        vals = _values(cells, ct, t.decimal_comma)
    if fn == "distincts":
        return len(set(vals)), ignored
    if not vals:
        return None, ignored
    if fn == "somme":
        return (sum(vals) if ct == "entier" else math.fsum(vals)), ignored
    if fn == "moyenne":
        return math.fsum(vals) / len(vals), ignored
    if fn == "mediane":
        return _num(statistics.median(vals)), ignored
    if fn == "ecart_type":
        return (statistics.stdev(vals) if len(vals) > 1 else None), ignored
    if fn == "variance":
        return (statistics.variance(vals) if len(vals) > 1 else None), ignored
    return _iso((min if fn == "min" else max)(vals)), ignored


def _key_order(k: tuple):
    """Ordre des groupes : nombres (valeur), puis dates (chronologique, ISO ou JJ/MM/AAAA), puis texte, vides en dernier."""
    out = []
    for x in k:
        c = classify(x)
        if c in ("entier", "decimal"):
            out.append((0, float(x), ""))
        elif c == "date":
            out.append((1, _parse_date(x.strip())[0].timestamp(), x))
        else:
            out.append((2 if x else 3, 0.0, x))
    return tuple(out)


def groupby_rows(t: Table, idx: list[int], by: list[str], aggs: list[dict], types: dict, clock: Clock) -> dict:
    """Regroupement (une ou plusieurs colonnes ; aucune = agrégation globale, une seule ligne) et agrégats."""
    for c in by:
        if c not in t.columns:
            raise DataError(f"colonne inconnue « {c} »")
    _check_aggs(t, aggs, types)
    bj = [t.columns.index(c) for c in by]
    groups: dict[tuple, list[int]] = {} if by else {(): list(idx)}
    for n, i in enumerate(idx if by else []):
        groups.setdefault(tuple(t.rows[i][j].strip() for j in bj), []).append(i)
        if n % 1000 == 0:
            clock.check()
    labels = [agg_label(a) for a in aggs]
    ignored = {lab: 0 for lab in labels}
    lines = []
    for key in sorted(groups, key=_key_order):
        members, row = groups[key], [x if x else "(vide)" for x in key]
        for a, lab in zip(aggs, labels):
            v, ign = _agg(a, members, t, types)
            ignored[lab] += ign
            row.append(v)
        lines.append(row)
        clock.check()
    return {"colonnes": by + labels, "lignes": lines, "groupes": len(lines),
            "valeurs_vides_ignorees": {k: v for k, v in ignored.items() if v}}


# --- tri et top-N ------------------------------------------------------------------------------------------------------
def parse_sort(spec) -> dict:
    """« COLONNE » ou « COLONNE:desc » (ou « :asc ») → {"colonne", "ordre"}."""
    if isinstance(spec, dict):
        col, order = str(spec.get("colonne", "")), str(spec.get("ordre", "asc"))
    else:
        col, sep, order = str(spec).rpartition(":")
        if not sep or order.strip().lower() not in ("asc", "desc"):
            col, order = str(spec), "asc"
    order = order.strip().lower()
    if order not in ("asc", "desc") or not col.strip():
        raise DataError(f"tri illisible : « {spec} » (forme COLONNE ou COLONNE:desc)")
    return {"colonne": col.strip(), "ordre": order}


def _sort_kind(vals: list, decimal_comma: bool) -> str:
    present = [v for v in vals if v is not None and v != "" and v != "(vide)"]
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in present):
        return "nombre"
    if all(isinstance(v, str) for v in present):
        kinds = {classify(v, decimal_comma) for v in present}
        if kinds <= {"entier", "decimal"}:
            return "nombre_texte"
        if kinds == {"date"}:
            return "date"
    return "texte"


def sort_index(header: list, rows: list[list], tri: list[dict], decimal_comma: bool = False) -> list[int]:
    """Permutation des lignes selon les clés de tri (typées par colonne) ; vides en dernier quel que soit l'ordre ;
    tri stable : les égalités gardent l'ordre d'origine."""
    import functools
    keys = []
    for k in tri:
        if k["colonne"] not in header:
            raise DataError(f"tri : colonne inconnue « {k['colonne']} » (colonnes : {', '.join(map(str, header))})")
        j = header.index(k["colonne"])
        kind = _sort_kind([r[j] for r in rows], decimal_comma)
        if kind == "nombre":
            conv = lambda v: v                                                     # noqa: E731
        elif kind == "nombre_texte":
            conv = lambda v: float(v.strip().replace(",", ".") if decimal_comma else v.strip())   # noqa: E731
        elif kind == "date":
            conv = lambda v: _parse_date(v.strip())[0]                             # noqa: E731
        else:
            conv = lambda v: str(v)                                                # noqa: E731
        keys.append((j, conv, k["ordre"] == "desc"))
    conv_rows = [[None if (r[j] is None or r[j] == "" or r[j] == "(vide)") else c(r[j]) for j, c, _ in keys] for r in rows]

    def cmp(a, b):
        for (_, _, desc), va, vb in zip(keys, conv_rows[a], conv_rows[b]):
            if va is None or vb is None:
                if va is None and vb is None:
                    continue
                return 1 if va is None else -1
            if va != vb:
                r = -1 if va < vb else 1
                return -r if desc else r
        return 0
    return sorted(range(len(rows)), key=functools.cmp_to_key(cmp))


def _top(n) -> int | None:
    if n is None or n == "":
        return None
    try:
        n = int(n)
    except (TypeError, ValueError):
        raise DataError(f"top : entier positif attendu, trouvé « {n} »") from None
    if n < 1:
        raise DataError("top : entier positif attendu")
    return n


def _sorted_top(res: dict, tri: list[dict], top: int | None, decimal_comma: bool, extra: list | None = None) -> dict:
    if tri:
        order = sort_index(res["colonnes"], res["lignes"], tri, decimal_comma)
        res["lignes"] = [res["lignes"][k] for k in order]
        if extra is not None:
            extra[:] = [extra[k] for k in order]
    total = len(res["lignes"])
    if top is not None and total > top:
        res["lignes"] = res["lignes"][:top]
        if extra is not None:
            del extra[top:]
    if tri or top is not None:                    # absent sinon : les résultats du prototype 0.1 restent vérifiables
        res["top"] = {"n": top, "lignes_avant_top": total, "lignes_rendues": len(res["lignes"])}
    return res


# --- enregistrements, tableau croisé, séries de graphique -------------------------------------------------------------
def _typed(cell: str, ctype: str, decimal_comma: bool):
    if not cell.strip():
        return None
    return _iso(value(cell, ctype, decimal_comma)) if ctype != "texte" else cell


def rows_select(t: Table, idx: list[int], columns: list[str] | None, types: dict) -> dict:
    cols = list(columns or t.columns)
    for c in cols:
        if c not in t.columns:
            raise DataError(f"colonne inconnue « {c} »")
    js = [t.columns.index(c) for c in cols]
    return {"colonnes": cols, "lignes": [[_typed(t.rows[i][j], types[c][0], t.decimal_comma) for j, c in zip(js, cols)]
                                         for i in idx],
            "enregistrements": [i + 1 for i in idx]}


def pivot_rows(t: Table, idx: list[int], row_col: str, col_col: str, a: dict, types: dict, limits: Limits) -> dict:
    """Tableau croisé : une ligne par valeur de `row_col`, une colonne par valeur de `col_col`, cellule = agrégat des
    enregistrements correspondants ; totaux de ligne / colonne / général recalculés sur leurs membres (pas sommés)."""
    for c in (row_col, col_col):
        if c not in t.columns:
            raise DataError(f"colonne inconnue « {c} »")
    _check_aggs(t, [a], types)
    rj, cj = t.columns.index(row_col), t.columns.index(col_col)
    by_row, by_col, cells = {}, {}, {}
    for i in idx:
        rk, ck = t.rows[i][rj].strip(), t.rows[i][cj].strip()
        by_row.setdefault(rk, []).append(i)
        by_col.setdefault(ck, []).append(i)
        cells.setdefault((rk, ck), []).append(i)
    if len(by_col) > limits.max_colonnes_pivot:
        raise LimitError(f"tableau croisé : {len(by_col)} valeurs distinctes de « {col_col} » > limite {limits.max_colonnes_pivot}")
    rks = [k[0] for k in sorted(((k,) for k in by_row), key=_key_order)]
    cks = [k[0] for k in sorted(((k,) for k in by_col), key=_key_order)]
    empty = 0 if a["fonction"] in ("compte", "distincts") else None
    lab = lambda k: k if k else "(vide)"                                                    # noqa: E731
    lines = []
    for rk in rks:
        lines.append([lab(rk)] + [(_agg(a, cells[(rk, ck)], t, types)[0] if (rk, ck) in cells else empty) for ck in cks]
                     + [_agg(a, by_row[rk], t, types)[0]])
    total = ["(total)"] + [_agg(a, by_col[ck], t, types)[0] for ck in cks] + [_agg(a, list(idx), t, types)[0]]
    return {"colonnes": [row_col] + [lab(c) for c in cks] + ["(total)"], "lignes": lines, "total": total,
            "agregat": agg_label(a), "lignes_pivot": row_col, "colonnes_pivot": col_col,
            "note": "totaux recalculés sur les enregistrements de la ligne / colonne (pas la somme des cellules)"}


def histogram(vals: list, bins: int = 10) -> list[tuple[float, float, int]]:
    lo, hi = min(vals), max(vals)
    if lo == hi:
        return [(lo, hi, len(vals))]
    width = (hi - lo) / bins
    counts = [0] * bins
    for v in vals:
        counts[min(int((v - lo) / width), bins - 1)] += 1
    return [(lo + k * width, lo + (k + 1) * width, counts[k]) for k in range(bins)]


def chart_series(t: Table, idx: list[int], spec: dict, types: dict, limits: Limits, clock: Clock) -> dict:
    """Données d'un graphique (le SVG en est un rendu déterministe : `fygo.datachart`)."""
    kind, x, y = spec.get("genre"), spec.get("x"), spec.get("y")
    if kind not in CHARTS:
        raise DataError(f"graphique inconnu « {kind} » ({', '.join(CHARTS)})")
    if not x or x not in t.columns:
        raise DataError(f"graphique : colonne x inconnue ou absente « {x} »")
    if y and y not in t.columns:
        raise DataError(f"graphique : colonne y inconnue « {y} »")
    xt = types[x][0]
    xj = t.columns.index(x)
    if kind == "histogramme":
        if xt not in ("entier", "decimal"):
            raise DataError(f"histogramme : « {x} » n'est pas numérique ({xt})")
        bins = int(spec.get("classes") or 10)
        if not 1 <= bins <= 100:
            raise DataError("histogramme : 1 à 100 classes")
        vals = [value(t.rows[i][xj], xt, t.decimal_comma) for i in idx if t.rows[i][xj].strip()]
        return {"genre": kind, "x": x, "classes": [list(b) for b in histogram(vals, bins)] if vals else [], "valeurs": len(vals)}
    if kind == "barres":
        a = parse_agg(spec.get("agg") or "compte")
        g = groupby_rows(t, idx, [x], [a], types, clock)
        top = _top(spec.get("top")) or 30
        _sorted_top(g, [{"colonne": agg_label(a), "ordre": "desc"}], top, t.decimal_comma)
        return {"genre": kind, "x": x, "agregat": agg_label(a), "etiquettes": [r[0] for r in g["lignes"]],
                "valeurs": [r[1] for r in g["lignes"]], "groupes_total": g["groupes"], "premiers": top}
    if kind == "courbe":
        if xt != "date":
            raise DataError(f"courbe : « {x} » n'est pas une date ({xt})")
        a = parse_agg(spec.get("agg") or (f"somme:{y}" if y else "compte"))
        if a["colonne"] and y and a["colonne"] != y:
            raise DataError("courbe : l'agrégat porte sur la colonne y")
        _check_aggs(t, [a], types)
        groups: dict = {}
        for i in idx:
            if t.rows[i][xj].strip():
                groups.setdefault(value(t.rows[i][xj], "date"), []).append(i)
        if len(groups) > limits.max_points:
            raise LimitError(f"courbe : {len(groups)} dates > limite {limits.max_points} points")
        pts = [[_iso(d), _agg(a, groups[d], t, types)[0]] for d in sorted(groups)]
        return {"genre": kind, "x": x, "y": y, "agregat": agg_label(a), "points": pts,
                "sans_date": sum(1 for i in idx if not t.rows[i][xj].strip())}
    # nuage
    if not y:
        raise DataError("nuage : colonne y requise")
    yt, yj = types[y][0], t.columns.index(y)
    for c, ct in ((x, xt), (y, yt)):
        if ct not in ("entier", "decimal"):
            raise DataError(f"nuage : « {c} » n'est pas numérique ({ct})")
    pts = [[value(t.rows[i][xj], xt, t.decimal_comma), value(t.rows[i][yj], yt, t.decimal_comma)]
           for i in idx if t.rows[i][xj].strip() and t.rows[i][yj].strip()]
    if len(pts) > limits.max_points:
        raise LimitError(f"nuage : {len(pts)} points > limite {limits.max_points}")
    return {"genre": kind, "x": x, "y": y, "points": pts, "ignores_incomplets": len(idx) - len(pts)}


def render_chart(r: dict) -> str:
    """SVG accessible d'un résultat `graphique` (description : source, empreinte, opération)."""
    from . import datachart as C
    s, p = r["resultat"], r["provenance"]
    src = f"Source : {p['fichier']} (SHA-256 {p['sha256'][:16]}…), {r['enregistrements_utilises']['compte']} enregistrement(s)"
    if s["genre"] == "histogramme":
        return C.histogram(f"Distribution de {s['x']}", s["classes"], column=s["x"],
                           desc=f"Histogramme de {s['x']} : {s['valeurs']} valeurs en {len(s['classes'])} classes. {src}.")
    if s["genre"] == "barres":
        more = f" ({s['premiers']} premiers groupes sur {s['groupes_total']})" if s["groupes_total"] > len(s["etiquettes"]) else ""
        return C.bar(f"{s['agregat']} par {s['x']}{more}", s["etiquettes"], s["valeurs"], value_label=s["agregat"],
                     category_label=s["x"], desc=f"Barres : {s['agregat']} pour {len(s['etiquettes'])} valeurs de {s['x']}{more}. {src}.")
    if s["genre"] == "courbe":
        return C.line(f"{s['agregat']} selon {s['x']}", s["points"], x_label=s["x"], y_label=s["agregat"],
                      desc=f"Courbe temporelle : {s['agregat']} par date ({len(s['points'])} dates). {src}.")
    return C.scatter(f"{s['y']} en fonction de {s['x']}", s["points"], x_label=s["x"], y_label=s["y"],
                     desc=f"Nuage de {len(s['points'])} points ({s['ignores_incomplets']} enregistrement(s) incomplet(s) ignoré(s)). {src}.")


# --- valeurs manquantes ------------------------------------------------------------------------------------------------
def parse_missing(spec) -> list[str]:
    """« NA,null,- » ou liste → marqueurs (vides retirés). Chaîne vide → aucun marqueur (seules les cellules vides)."""
    if spec is None:
        return list(MISSING_DEFAULT)
    items = spec.split(",") if isinstance(spec, str) else list(spec)
    out = []
    for x in items:
        x = str(x).strip()
        if x and x not in out:
            out.append(x)
    return out


def apply_missing(t: Table, tokens: list[str]) -> dict:
    """Remplace par "" les cellules égales (espaces de bord et casse ignorés) à un marqueur ; retourne
    {colonne: {marqueur: [indices base 0]}} pour les signaler."""
    lut = {tok.lower(): tok for tok in tokens}
    if not lut:
        return {}
    longest = max(len(k) for k in lut)
    marks: dict = {}
    for i, r in enumerate(t.rows):
        for j, x in enumerate(r):
            if x and len(x) <= longest + 8:
                tok = lut.get(x.strip().lower())
                if tok is not None:
                    r[j] = ""
                    marks.setdefault(t.columns[j], {}).setdefault(tok, []).append(i)
    return marks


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


def apply_calcs(t: Table, specs: list, types: dict) -> list[dict]:
    """Colonnes calculées déclaratives (`fygo.dataexpr`, aucun eval) ajoutées à la table, en cellules texte relisibles sans
    perte. Une ligne dont une variable manque (ou division par zéro) reçoit une cellule vide, comptée par cause dans
    `t.meta["calculs_manquants"][nom]` = {cause: [indices base 0]}."""
    from . import dataexpr as X
    if len(specs) > X.MAX_CALCS:
        raise DataError(f"{len(specs)} colonnes calculées > limite {X.MAX_CALCS}")
    out = []
    for spec in specs:
        try:
            c = X.parse_calc(spec if isinstance(spec, str) else f"{spec.get('nom')} = {spec.get('expression')}", t.columns)
        except X.ExprError as e:
            raise DataError(f"colonne calculée : {e}") from None
        js = {v: (t.columns.index(v), types[v][0]) for v in c["variables"]}
        miss: dict = {}
        cells = []
        for i, r in enumerate(t.rows):
            def get(col, r=r):
                j, ct = js[col]
                x = r[j]
                if not x.strip():
                    return None
                return value(x, ct, t.decimal_comma) if ct != "texte" else x.strip()
            try:
                cells.append(X.to_cell(X.evaluate(c["arbre"], get)))
            except X.Missing as e:
                cells.append("")
                miss.setdefault(e.cause, []).append(i)
        t.columns.append(c["nom"])
        for r, x in zip(t.rows, cells):
            r.append(x)
        obs = {k: 0 for k in TYPES}
        for x in cells:
            obs[classify(x, t.decimal_comma)] += 1
        types[c["nom"]] = (column_type(obs), {k: n for k, n in obs.items() if n})
        t.meta.setdefault("calculs_manquants", {})[c["nom"]] = miss
        out.append({"nom": c["nom"], "expression": c["expression"], "variables": c["variables"]})
    return out


def _raw(t: Table, i: int) -> list[str]:
    return t.brut[i] if t.brut is not None else t.rows[i]


# --- V0.11 : normalisation « à la française » (nombres, unités, dates) -------------------------------------------------
_FR_NUM = re.compile(r"(?P<sign>[+-]?)(?P<int>\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d{1,3}(?:\.\d{3})+(?=,)|\d+)"
                     r"(?:(?P<sep>[,.])(?P<dec>\d+))?\s*(?P<unit>[A-Za-zµ€$£%°][A-Za-zµ€$£%°/²³]{0,5})?")
_FR_DATE_LOOSE = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})")


def parse_number_fr(cell: str):
    """« 1 234,50 € » → (1234.5, "€", True) ; « 12 kg » → (12, "kg", False) ; « 1.234,5 » → (1234.5, None, True) ;
    None si ce n'est pas un nombre. Milliers : espace, espace insécable, espace fine insécable (ou points suivis d'une
    virgule décimale) ; décimales après « , » ou « . » ; unité en suffixe (6 caractères au plus). Un code à zéros de
    tête (« 007 ») n'est pas un nombre. Aucun eval : expression régulière puis int() / float()."""
    s = cell.strip()
    m = _FR_NUM.fullmatch(s)
    if not m:
        return None
    ip, dec = m["int"], m["dec"]
    digits = re.sub(r"\D", "", ip)
    if dec is None and len(digits) > 1 and digits[0] == "0" and ip.isdigit():
        return None
    if len(digits) > 30:
        return None
    if dec is None:
        return int(m["sign"] + digits), m["unit"], False
    v = float(f"{m['sign']}{digits}.{dec}")
    return (v, m["unit"], True) if math.isfinite(v) else None


def parse_date_fr(cell: str):
    """Date ISO (AAAA-MM-JJ, avec heure éventuelle) ou française JJ/MM/AAAA (aussi J/M/AAAA, JJ-MM-AAAA, JJ.MM.AAAA) →
    (datetime, texte ISO) ; None sinon. Jamais MM/JJ : l'ordre jour/mois est celui de l'usage français."""
    s = cell.strip()
    d = _parse_date(s)
    if d:
        return d
    m = _FR_DATE_LOOSE.fullmatch(s)
    if m:
        try:
            x = date(int(m[3]), int(m[2]), int(m[1]))
        except ValueError:
            return None
        return datetime.combine(x, datetime.min.time()), x.isoformat()
    return None


def _num_text(v) -> str:
    return str(v) if isinstance(v, int) else repr(v)


def normalize_fr(t: Table, clock: Clock) -> dict:
    """Réécrit EN PLACE (t.rows ; t.brut garde l'original) les colonnes dont TOUTES les valeurs non manquantes sont des
    nombres « à la française » portant au plus une unité, ou des dates ISO / françaises : cellule → texte canonique
    (« 1234.5 », « 2025-03-05 »), l'unité est retirée et déclarée. Ne devine jamais :
    - plusieurs unités dans une colonne (« 1,5 h » et « 45 min ») → colonne laissée en texte, signalée (`unites_heterogenes`) ;
    - colonne presque numérique (≥ 80 % de nombres) → laissée en texte, signalée (`presque_numeriques`, exemples) ;
    - dates JJ/MM toutes ≤ 12 des deux côtés → ordre jour/mois SUPPOSÉ, déclaré (`ordre_suppose`)."""
    out = {"colonnes": {}, "unites_heterogenes": {}, "presque_numeriques": {},
           "regle": "nombres FR (1 234,50 ; 1.234,50 ; 3,5) et unité unique en suffixe ; dates JJ/MM/AAAA ou ISO → ISO ; "
                    "plusieurs unités ou valeurs non numériques : colonne laissée en texte et signalée"}
    for j, c in enumerate(t.columns):
        cells = [(i, r[j]) for i, r in enumerate(t.rows) if r[j].strip()]
        if not cells:
            continue
        memo: dict = {}                           # V0.12 : une analyse par texte distinct (fichiers volumineux)
        nums = []
        for i, x in cells:
            p = memo.get(x, memo)
            if p is memo:
                p = parse_number_fr(x)
                if len(memo) < _SHARE_MAX:
                    memo[x] = p
            nums.append((i, p))
        ok = [(i, p) for i, p in nums if p]
        if len(ok) == len(cells):
            units = sorted({p[1] for _, p in ok if p[1]})
            if len(units) > 1:
                out["unites_heterogenes"][c] = units
                continue
            changed = 0
            texts: dict = {}
            for i, p in ok:
                txt = texts.get(p[0])
                if txt is None:
                    txt = texts.setdefault(p[0], _num_text(p[0])) if len(texts) < _SHARE_MAX else _num_text(p[0])
                if t.rows[i][j].strip() != txt:
                    t.rows[i][j] = txt
                    changed += 1
            if changed or units:
                d = {"type": "nombre", "cellules_modifiees": changed}
                if units:
                    d.update(unite=units[0], sans_unite=sum(1 for _, p in ok if not p[1]))
                out["colonnes"][c] = d
            continue
        dmemo: dict = {}
        dates = []
        for i, x in cells:                        # V0.12 : arrêt à la première cellule qui n'est pas une date
            p = dmemo.get(x, dmemo)
            if p is dmemo:
                p = parse_date_fr(x)
                if len(dmemo) < _SHARE_MAX:
                    dmemo[x] = p
            if not p:
                break
            dates.append((i, x, p))
        if len(dates) == len(cells):
            changed, fr, proof = 0, 0, False
            for i, x, p in dates:
                m = _FR_DATE_LOOSE.fullmatch(x.strip())
                if m:
                    fr += 1
                    proof = proof or int(m[1]) > 12
                if x.strip() != p[1]:
                    t.rows[i][j] = p[1]
                    changed += 1
            if changed:
                d = {"type": "date", "cellules_modifiees": changed, "format_francais": fr}
                if fr and not proof:
                    d["ordre_suppose"] = "jour/mois (aucun jour > 12 ne le prouve)"
                out["colonnes"][c] = d
            continue
        if len(cells) >= 5 and len(ok) >= 0.8 * len(cells):
            bad = [x.strip() for (i, x), (_, p) in zip(cells, nums) if not p]
            out["presque_numeriques"][c] = {"non_numeriques": len(bad), "exemples": sorted(set(bad))[:3]}
        clock.check()
    t.decimal_comma = False                       # toutes les colonnes numériques reconnues sont désormais en notation « . »
    return out


def normalize_filter(f: dict, t: Table) -> dict:
    """Valeur d'un filtre ramenée à la notation canonique de sa colonne normalisée (« 1 000,00 » → « 1000.0 »,
    « 01/03/2025 » → « 2025-03-01 ») ; le filtre ENREGISTRÉ reste celui de l'utilisateur."""
    nc = (t.meta.get("normalisation") or {}).get("colonnes", {}).get(f.get("colonne"))
    raw = f.get("valeur")
    if not nc or raw is None or f.get("op") in ("vide", "non_vide", "contient", "commence_par"):
        return f
    p = parse_number_fr(str(raw)) if nc["type"] == "nombre" else parse_date_fr(str(raw))
    if not p:
        return f
    return dict(f, valeur=_num_text(p[0]) if nc["type"] == "nombre" else p[1])


def _quasi_key(cell: str):
    s = cell.strip()
    if not s:
        return ""
    n = parse_number_fr(s)
    if n:
        return ("n", round(float(n[0]), 6), (n[1] or "").casefold())
    d = parse_date_fr(s)
    if d:
        return ("d", d[1])
    return " ".join(s.split()).casefold()


def quasi_duplicates(t: Table, idx: list[int], ncols: int) -> dict:
    """Quasi-doublons parmi les enregistrements retenus : identiques une fois chaque cellule normalisée (nombre → valeur
    et unité, date → ISO, texte → minuscules et espaces réduits) mais PAS exactement identiques. Signalés, jamais retirés."""
    exact, groups, memo = set(), {}, {}
    for i in idx:
        raw = tuple(x.strip() for x in _raw(t, i)[:ncols])
        if raw in exact:
            continue
        exact.add(raw)
        key = []
        for x in raw:                             # V0.12 : clé calculée une fois par texte distinct
            k = memo.get(x)
            if k is None:
                k = _quasi_key(x)
                if len(memo) < _SHARE_MAX:
                    memo[x] = k
            key.append(k)
        groups.setdefault(tuple(key), []).append(i + 1)
    g = [v for v in groups.values() if len(v) > 1]
    return {"regle": "identiques après normalisation (nombre et unité, date ISO, casse, espaces), pas exactement identiques ; "
                     "signalés, non retirés", "groupes": len(g), "lignes_en_trop": sum(len(v) - 1 for v in g), "exemples": g[:10]}


def duplicate_rows(t: Table, ncols: int) -> list[int]:
    """Indices (base 0) des lignes identiques à une ligne PRÉCÉDENTE sur les `ncols` premières colonnes (colonnes du fichier,
    espaces de bord ignorés, après marqueurs de manquants) : la première occurrence est gardée."""
    seen, dup = set(), []
    for i, r in enumerate(t.rows):
        k = tuple(x.strip() for x in (t.brut[i] if t.brut is not None else r)[:ncols])
        if k in seen:
            dup.append(i)
        else:
            seen.add(k)
    return dup


def prepare(operation: dict, roots: list[Path], limits: Limits, clock: Clock, table: "Table | None" = None):
    """Lecture + marqueurs de manquants + typage + colonnes calculées + filtres + dédoublonnage :
    (table, types, filtres, indices, marqueurs, détections). `table` (V0.12) : table que l'appelant vient de lire avec
    `load` pour la même source (une seule lecture du fichier) ; elle est modifiée en place."""
    t = table if table is not None else load(operation["fichier"], roots, limits, operation.get("feuille"), clock)
    tokens = parse_missing(operation.get("manquants"))
    marks = apply_missing(t, tokens)
    if operation.get("normaliser"):              # V0.11 : nombres et dates « à la française », unités (règles : normalize_fr)
        t.brut = [list(r) for r in t.rows]
        t.meta["normalisation"] = normalize_fr(t, clock)
    types = types_of(t)
    ncols = len(t.columns)
    calcs = apply_calcs(t, operation.get("calculs") or [], types) if operation.get("calculs") else []
    t.meta["calculs"] = calcs
    filters = [f if isinstance(f, dict) else parse_filter(f, t.columns) for f in operation.get("filtres") or []]
    idx = apply_filters(t, [normalize_filter(f, t) for f in filters] if operation.get("normaliser") else filters, types)
    if operation.get("dedoublonner"):
        dup = set(duplicate_rows(t, ncols))
        before = len(idx)
        idx = [i for i in idx if i not in dup]
        t.meta["dedoublonnage"] = {"regle": "lignes identiques sur toutes les colonnes du fichier (espaces de bord ignorés) : "
                                            "première occurrence gardée", "retirees_du_fichier": len(dup),
                                   "retirees_de_la_selection": before - len(idx),
                                   "enregistrements_retires": [i + 1 for i in sorted(dup)][:200]}
    if operation.get("normaliser"):
        t.meta["quasi_doublons"] = quasi_duplicates(t, idx, ncols)
    return t, types, filters, idx, tokens, marks


def anomalies_rows(t: Table, idx: list[int], types: dict, cols: list[str] | None, seuil_z: float, clock: Clock,
                   by_gap: bool = False) -> dict:
    """Valeurs aberrantes par colonne numérique : règle IQR (hors de [Q1 − 1,5 IQR ; Q3 + 1,5 IQR]) et z-score
    (|x − moyenne| / écart-type échantillon > seuil), avec les enregistrements concernés ; doublons exacts et manquants.
    `by_gap` (V0.12) : valeurs du z-score listées par |z| décroissant (à égalité, par numéro) AVANT la troncature à 50 —
    sinon, sur un vrai fichier, les plus fortes peuvent ne jamais être montrées. La liste IQR reste dans l'ordre du fichier."""
    if not 0 < seuil_z <= 10:
        raise DataError("seuil_z : entre 0 et 10")
    names = cols or [c for c in t.columns if types[c][0] in ("entier", "decimal")]
    out = {}
    for c in names:
        if c not in t.columns:
            raise DataError(f"colonne inconnue « {c} »")
        if types[c][0] not in ("entier", "decimal"):
            raise DataError(f"anomalies : « {c} » n'est pas numérique ({types[c][0]})")
        j = t.columns.index(c)
        vals = [(i, value(t.rows[i][j], types[c][0], t.decimal_comma)) for i in idx if t.rows[i][j].strip()]
        d = {"valeurs": len(vals), "manquants": len(idx) - len(vals)}
        iqr = _iqr_outliers(vals)
        if iqr:
            d["iqr"] = dict(iqr, valeurs=[{"enregistrement": i + 1, "valeur": v} for i, v in vals
                                          if v < iqr["borne_basse"] or v > iqr["borne_haute"]][:50])
        if len(vals) > 2:
            xs = [v for _, v in vals]
            m, sd = math.fsum(xs) / len(xs), statistics.stdev(xs)
            z = [{"enregistrement": i + 1, "valeur": v, "z": (v - m) / sd} for i, v in vals if sd and abs(v - m) / sd > seuil_z]
            if by_gap:
                z.sort(key=lambda x: (-abs(x["z"]), x["enregistrement"]))
            d["zscore"] = {"moyenne": m, "ecart_type": sd, "seuil": seuil_z, "compte": len(z), "valeurs": z[:50]}
        out[c] = d
        clock.check()
    seen = {}
    for i in idx:
        seen.setdefault(tuple(x.strip() for x in _raw(t, i)), []).append(i + 1)
    groups = [g for g in seen.values() if len(g) > 1]
    return {"colonnes": out, "doublons": {"lignes_en_trop": sum(len(g) - 1 for g in groups), "groupes": len(groups),
                                          "exemples": groups[:20]}}


def run(operation: dict, roots: list[Path], limits: Limits | None = None, prepared: tuple | None = None) -> dict:
    """Exécute une opération déclarative et retourne un résultat avec provenance. `operation` :
    {"type": "profil" | "groupby" | "lignes" | "pivot" | "graphique", "fichier": chemin, "feuille": nom|None,
     "filtres": [...], "manquants": [...] (défaut MISSING_DEFAULT), "by": [...], "agg": [...], "tri": [...], "top": n,
     "colonnes": [...] (lignes), "lignes"/"colonnes_pivot" (pivot), "genre"/"x"/"y"/"classes" (graphique)}"""
    limits = limits or Limits()
    clock = Clock(limits.delai_s)
    t0 = time.monotonic()
    kind = operation.get("type")
    if kind not in OP_TYPES:
        raise DataError(f"opération inconnue : {kind}")
    # `prepared` : table déjà lue par `prepare` pour la même source (rapport : une seule lecture pour plusieurs opérations)
    t, types, filters, idx, tokens, marks = prepared or prepare(operation, roots, limits, clock)
    op = {"type": kind, "feuille": t.meta.get("feuille"), "filtres": filters, "manquants": tokens}
    if operation.get("normaliser"):              # V0.11 : présent seulement s'il est demandé (résultats antérieurs vérifiables)
        op["normaliser"] = True
    tri = [parse_sort(k) for k in operation.get("tri") or []]
    top = _top(operation.get("top"))
    if kind == "profil":
        res = profile_rows(t, idx, types, clock, marks)
        if t.meta.get("normalisation") is not None:
            res["normalisation"] = t.meta["normalisation"]
            res["quasi_doublons"] = t.meta["quasi_doublons"]
    elif kind == "groupby":
        by = list(operation.get("by") or [])
        aggs = [parse_agg(a) for a in operation.get("agg") or []] or [parse_agg("compte")]
        op.update(by=by, agg=aggs, tri=tri, top=top)
        res = _sorted_top(groupby_rows(t, idx, by, aggs, types, clock), tri, top, t.decimal_comma)
    elif kind == "lignes":
        cols = list(operation.get("colonnes") or []) or None
        op.update(colonnes=cols, tri=tri, top=top)
        res = rows_select(t, idx, None, types)        # tri possible sur une colonne non rendue : projection après
        _sorted_top(res, tri, top, False, res["enregistrements"])
        if cols:
            for c in cols:
                if c not in t.columns:
                    raise DataError(f"colonne inconnue « {c} »")
            js = [t.columns.index(c) for c in cols]
            res["colonnes"], res["lignes"] = cols, [[r[j] for j in js] for r in res["lignes"]]
    elif kind == "pivot":
        a = parse_agg(operation.get("agg") or "compte") if not isinstance(operation.get("agg"), list) else \
            parse_agg((operation["agg"] or ["compte"])[0])
        rl, cl = operation.get("lignes"), operation.get("colonnes_pivot")
        if not rl or not cl:
            raise DataError("pivot : --lignes COLONNE et --colonnes COLONNE requis")
        op.update(lignes=rl, colonnes_pivot=cl, agg=a)
        res = pivot_rows(t, idx, rl, cl, a, types, limits)
    elif kind == "anomalies":
        cols = list(operation.get("colonnes") or []) or None
        seuil = float(3.0 if operation.get("seuil_z") is None else operation["seuil_z"])
        op.update(colonnes=cols, seuil_z=seuil)
        if operation.get("ordre") is not None:   # V0.12 : présent seulement s'il est demandé (résultats antérieurs inchangés)
            if operation["ordre"] != "ecart":
                raise DataError("anomalies : ordre « ecart » seulement (défaut : ordre du fichier)")
            op["ordre"] = "ecart"
        res = anomalies_rows(t, idx, types, cols, seuil, clock, op.get("ordre") == "ecart")
    else:
        spec = {k: operation.get(k) for k in ("genre", "x", "y", "agg", "classes", "top")}
        if spec["agg"] is not None:
            spec["agg"] = parse_agg(spec["agg"][0] if isinstance(spec["agg"], list) else spec["agg"])
        op.update(spec)
        res = chart_series(t, idx, spec, types, limits, clock)
    if marks:
        res["manquants_marques"] = {c: {tok: len(v) for tok, v in d.items()} for c, d in marks.items()}
    # V0.10 : présents seulement s'ils sont demandés (les résultats antérieurs restent vérifiables à l'identique)
    if t.meta.get("calculs"):
        op["calculs"] = [f"{c['nom']} = {c['expression']}" for c in t.meta["calculs"]]
        keep = set(idx)
        res["colonnes_calculees"] = {
            c["nom"]: {"expression": c["expression"], "variables": c["variables"], "type": types[c["nom"]][0],
                       "manquantes_dans_selection": {cause: sum(1 for i in rows if i in keep)
                                                     for cause, rows in t.meta["calculs_manquants"][c["nom"]].items()
                                                     if any(i in keep for i in rows)},
                       "regle": "variable manquante ou division par zéro → valeur calculée manquante (ignorée par les agrégats, comptée)"}
            for c in t.meta["calculs"]}
    if t.meta.get("dedoublonnage"):
        op["dedoublonner"] = True
        res["dedoublonnage"] = t.meta["dedoublonnage"]
    return {"module": VERSION, "provenance": dict(t.provenance, total_enregistrements=len(t.rows), colonnes=t.columns,
                                                  notes=t.meta.get("notes", [])),
            "operation": op, "empreinte_operation": hashlib.sha256(canonical(op).encode()).hexdigest(),
            "limites": asdict(limits), "enregistrements_utilises": _used(idx),
            "resultat": res, "empreinte_resultat": hashlib.sha256(canonical(res).encode()).hexdigest(),
            "calcule_le": datetime.now().isoformat(timespec="seconds"), "secondes": round(time.monotonic() - t0, 3)}


def verify(result: dict, roots: list[Path]) -> dict:
    """Relit le fichier d'origine (mêmes racines autorisées), contrôle son empreinte, recalcule l'opération et compare."""
    derived = []
    if "calculs" in result:                          # journal de calcul de `fygo data analyse` (V0.10)
        items = [c["resultat"] for c in result["calculs"]]
        derived = [c for c in result["calculs"] if c.get("derivation")]
    else:
        items = (result.get("resultats") if "resultats" in result else [result]) + list(result.get("graphiques_resultats") or [])
    checks = []
    for r in items:
        prov, op = r["provenance"], dict(r["operation"])
        if "manquants" not in op:                    # résultat du prototype 0.1 : seules les cellules vides manquaient
            op["manquants"] = []
        known = {f.name for f in fields(Limits)}
        lim = Limits(**{k: v for k, v in r.get("limites", {}).items() if k in known})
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
        same_op = "empreinte_operation" not in r or r["empreinte_operation"] == hashlib.sha256(canonical(r["operation"]).encode()).hexdigest()
        c.update(fichier_identique=same_file, enregistrements_identiques=same_rows, resultat_identique=same_res,
                 operation_identique=same_op, conforme=same_file and same_rows and same_res and same_op)
        if not same_file:
            c["raison"] = "le fichier a changé depuis le calcul"
        elif not same_op:
            c["raison"] = "l'opération enregistrée a été modifiée (empreinte d'opération)"
        elif not same_res:
            c["raison"] = "le résultat enregistré diffère du recalcul (ou a été modifié)"
        checks.append(c)
    if derived:                                      # V0.11 : parts et évolutions recalculées depuis le résultat vérifié
        from .dataanalyse import derive
        for c in derived:
            try:
                ok = canonical(derive(c["derivation"], c["resultat"]["resultat"])) == canonical(c.get("valeurs_cles"))
            except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError):
                ok = False
            checks.append({"calcul": c["id"], "operation": "valeurs dérivées (" + c["derivation"]["fonction"] + ")",
                           "conforme": ok, **({} if ok else {"raison": "valeurs dérivées (parts, évolutions) modifiées"})})
    return {"conforme": all(c["conforme"] for c in checks), "verifications": checks}


def verify_file(path: Path, roots: list[Path]) -> dict:
    """`verify` d'un fichier de résultat ou de journal ; pour un journal d'analyse (V0.12), les livrables du même dossier
    listés dans `livrables.json` (XLSX, PDF, CSV) sont relus et comparés au journal, lui-même recalculé depuis la source."""
    raw = path.read_bytes()
    j = json.loads(raw.decode("utf-8"))
    v = verify(j, roots)
    if "calculs" in j:
        from .datalivrable import verify_folder
        v["verifications"] += verify_folder(path.parent, j, raw)
        v["conforme"] = all(c["conforme"] for c in v["verifications"])
    return v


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


def svg_text(s, width: int = 40) -> str:
    from .datachart import text
    return text(s, width)


def bar_svg(title: str, labels: list, values: list, unit: str = "") -> str:
    """Barres horizontales accessibles (compatibilité : délègue à `fygo.datachart.bar`)."""
    from .datachart import bar
    return bar(title, labels, values, unit=unit)


def histogram_svg(title: str, vals: list, bins: int = 10) -> str:
    from .datachart import histogram as hist_svg
    return hist_svg(title, [list(b) for b in histogram(vals, bins)], column=title)


# --- export des résultats (CSV / JSON / Markdown) -----------------------------------------------------------------------
PROFILE_FIELDS = ["nom", "type", "compte", "manquants", "manquants_detail", "distincts", "min", "max", "etendue", "somme",
                  "moyenne", "mediane", "variance", "ecart_type", "q1", "q3", "valeurs_frequentes"]


def _cell_out(v):
    if isinstance(v, dict):
        return "; ".join(f"« {k} » × {n}" for k, n in v.items() if n)
    if isinstance(v, list):
        return "; ".join(f"{x[0]} ({x[1]})" if isinstance(x, list) and len(x) == 2 else str(x) for x in v)
    return v


def result_table(r: dict) -> tuple[list, list[list]]:
    """En-tête et lignes tabulaires d'un résultat, quel que soit son type (valeurs brutes, non arrondies)."""
    kind, res = r["operation"]["type"], r["resultat"]
    if kind == "profil":
        return (["colonne"] + PROFILE_FIELDS[1:],
                [[_cell_out(c.get(f)) for f in PROFILE_FIELDS] for c in res["colonnes"]])
    if kind == "groupby":
        return res["colonnes"], res["lignes"]
    if kind == "lignes":
        return ["enregistrement"] + res["colonnes"], [[n] + row for n, row in zip(res["enregistrements"], res["lignes"])]
    if kind == "pivot":
        return res["colonnes"], res["lignes"] + [res["total"]]
    if kind == "anomalies":
        return (["colonne", "valeurs", "manquants", "iqr_borne_basse", "iqr_borne_haute", "iqr_compte", "moyenne", "ecart_type",
                 "seuil_z", "z_compte", "enregistrements_z"],
                [[c, d["valeurs"], d["manquants"], d.get("iqr", {}).get("borne_basse"), d.get("iqr", {}).get("borne_haute"),
                  d.get("iqr", {}).get("compte"), d.get("zscore", {}).get("moyenne"), d.get("zscore", {}).get("ecart_type"),
                  d.get("zscore", {}).get("seuil"), d.get("zscore", {}).get("compte"),
                  ", ".join(str(v["enregistrement"]) for v in d.get("zscore", {}).get("valeurs", []))]
                 for c, d in res["colonnes"].items()])
    g = res["genre"]
    if g == "histogramme":
        return ["borne_basse", "borne_haute", "effectif"], res["classes"]
    if g == "barres":
        return [res["x"], res["agregat"]], [list(x) for x in zip(res["etiquettes"], res["valeurs"])]
    if g == "courbe":
        return [res["x"], res["agregat"]], res["points"]
    return [res["x"], res["y"]], res["points"]


def source_line(r: dict) -> str:
    p = r["provenance"]
    return (f"Source : {md_cell(p['fichier'])} — SHA-256 {p['sha256']} — {r['enregistrements_utilises']['compte']} "
            f"enregistrement(s) utilisé(s) sur {p['total_enregistrements']} — opération {md_cell(describe_op(r['operation']))} — "
            f"empreinte du résultat {r['empreinte_resultat']}")


def describe_op(op: dict) -> str:
    parts = [op["type"]]
    if op.get("by") is not None:
        parts.append("par " + (", ".join(op["by"]) or "(global)"))
    if op.get("agg"):
        aggs = op["agg"] if isinstance(op["agg"], list) else [op["agg"]]
        parts.append(", ".join(agg_label(a) for a in aggs))
    if op.get("lignes"):
        parts.append(f"lignes {op['lignes']} × colonnes {op['colonnes_pivot']}")
    if op.get("genre"):
        parts.append(f"{op['genre']} x={op['x']}" + (f" y={op['y']}" if op.get("y") else ""))
    if op.get("filtres"):
        parts.append("filtres " + " ET ".join(f"{f['colonne']} {f['op']} {f.get('valeur') or ''}".strip() for f in op["filtres"]))
    if op.get("tri"):
        parts.append("tri " + ", ".join(f"{k['colonne']} {k['ordre']}" for k in op["tri"]))
    if op.get("top"):
        parts.append(f"top {op['top']}")
    if op.get("calculs"):
        parts.append("calculs " + " ; ".join(op["calculs"]))
    if op.get("dedoublonner"):
        parts.append("doublons exacts retirés")
    if op["type"] == "anomalies":
        parts.append(f"IQR 1,5 et z-score > {op.get('seuil_z')}")
    parts.append("manquants : vides" + (" + " + ", ".join(op["manquants"]) if op.get("manquants") else ""))
    return " ; ".join(parts)


def to_csv_fr(header: list, rows: list[list]) -> str:
    """CSV pour un tableur réglé en français (V0.11) : BOM UTF-8, séparateur « ; », virgule décimale, sans séparateur de
    milliers (relu comme nombre) ; texte neutralisé contre l'injection de formules comme `to_csv`."""
    def cell(x):
        if x is None:
            return ""
        if isinstance(x, float) and not isinstance(x, bool):
            return repr(x).replace(".", ",") if abs(x) < 1e15 else repr(x)
        return neutralize(x)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow([neutralize(h) for h in header])
    for r in rows:
        w.writerow([cell(x) for x in r])
    return "\ufeff" + buf.getvalue()


def export(r: dict, fmt: str) -> str:
    """Résultat → texte JSON (complet, valeurs brutes), CSV (neutralisé) ou Markdown (neutralisé, échappé, + source)."""
    if fmt == "json":
        return json.dumps(r, ensure_ascii=False, indent=2, default=str) + "\n"
    header, rows = result_table(r)
    if fmt == "csv":
        return to_csv(header, rows)
    if fmt == "csv-fr":
        return to_csv_fr(header, rows)
    if fmt == "html":
        return html_page(f"Résultat {r['operation']['type']} — {r['provenance']['fichier']}", [html_table(header, rows)],
                         source_line(r))
    if fmt != "md":
        raise DataError(f"format inconnu : {fmt} (json, csv, csv-fr, md, html)")
    out = [md_table(header, rows), "", source_line(r)]
    res = r["resultat"]
    if r["operation"]["type"] == "profil":
        a = res["anomalies"]
        out += ["", f"Doublons : {a['doublons']['lignes_en_trop']} ligne(s) en trop ; constantes : "
                    f"{md_cell(', '.join(a['constantes'])) or 'aucune'} ; aberrantes (IQR) : "
                    + (md_cell(", ".join(f"{c} ({o['compte']})" for c, o in a["aberrantes"].items())) or "aucune")]
    if res.get("manquants_marques"):
        out += ["", "Marqueurs de valeur manquante reconnus : " + md_cell("; ".join(
            f"{c} : " + ", ".join(f"{t} × {n}" for t, n in d.items()) for c, d in res["manquants_marques"].items()))]
    if res.get("top") and res["top"]["lignes_avant_top"] > res["top"]["lignes_rendues"]:
        out += ["", f"Top {res['top']['n']} : {res['top']['lignes_rendues']} ligne(s) rendue(s) sur {res['top']['lignes_avant_top']}."]
    return "\n".join(out) + "\n"


HTML_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"
HTML_STYLE = ("body{font-family:system-ui,sans-serif;max-width:60rem;margin:1rem auto;padding:0 1rem;color:#111;background:#fff}"
              "table{border-collapse:collapse;margin:.5rem 0}td,th{border:1px solid #bbb;padding:.2rem .5rem;text-align:left}"
              "td.n{text-align:right;font-variant-numeric:tabular-nums}code{font-size:.9em}.src{color:#444;font-size:.85em}"
              "@media (prefers-color-scheme:dark){body{background:#111;color:#eee}td,th{border-color:#555}.src{color:#bbb}}")


def html_table(header: list, rows: list[list]) -> str:
    """Tableau HTML échappé ; nombres alignés à droite ; texte neutralisé comme en CSV."""
    h = "".join(f"<th>{html.escape(str(c))}</th>" for c in header)
    body = []
    for r in rows:
        tds = []
        for v in r:
            num = isinstance(v, (int, float)) and not isinstance(v, bool)
            tds.append(f'<td class="n">{html.escape(_fmt(v))}</td>' if num else f"<td>{html.escape(_fmt(neutralize(v)))}</td>")
        body.append("<tr>" + "".join(tds) + "</tr>")
    return f"<table><thead><tr>{h}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def html_page(title: str, blocks: list[str], source: str = "") -> str:
    """Page HTML autonome : aucun script, aucune ressource externe, CSP stricte. `blocks` : HTML déjà échappé."""
    return ("<!DOCTYPE html>\n<html lang=\"fr\"><head><meta charset=\"utf-8\">"
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"{HTML_CSP}\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{html.escape(title)}</title><style>{HTML_STYLE}</style></head><body><h1>{html.escape(title)}</h1>"
            + "".join(blocks) + (f'<p class="src">{html.escape(source)}</p>' if source else "") + "</body></html>\n")


def _safe_write_bytes(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def _safe_write(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def report(fichier, out_dir, roots: list[Path], limits: Limits | None = None, sheet: str | None = None,
           filters: list | None = None, by: list | None = None, aggs: list | None = None, missing=None) -> dict:
    """Écrit rapport.json (résultats complets et vérifiables, y compris les séries de chaque graphique), rapport.md et des
    graphiques SVG accessibles dans `out_dir`. Le fichier est lu une seule fois."""
    from . import datachart as C
    limits = limits or Limits()
    out = Path(os.path.expanduser(str(out_dir)))
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise Denied(f"dossier de sortie refusé (lien symbolique ou fichier) : {out}")
    out.mkdir(parents=True, exist_ok=True)
    base = {"fichier": fichier, "feuille": sheet, "filtres": filters or [], "manquants": parse_missing(missing)}
    prep = prepare(base, roots, limits, Clock(limits.delai_s))
    results = [run(dict(base, type="profil"), roots, limits, prep)]
    if by or aggs:
        results.append(run(dict(base, type="groupby", by=by or [], agg=aggs or ["compte"]), roots, limits, prep))
    prof = results[0]
    cols = prof["resultat"]["colonnes"]
    specs = []
    for c in cols:
        if c["type"] in ("entier", "decimal") and c["compte"] and sum(1 for g in specs if g["genre"] == "histogramme") < 6:
            specs.append({"genre": "histogramme", "x": c["nom"]})
        elif c["type"] == "texte" and c["compte"] and sum(1 for g in specs if g["genre"] == "barres") < 4:
            specs.append({"genre": "barres", "x": c["nom"], "top": 10})
    dates = [c["nom"] for c in cols if c["type"] == "date" and c["compte"]]
    nums = [c["nom"] for c in cols if c["type"] in ("entier", "decimal") and c["compte"]]
    if dates:
        specs.append({"genre": "courbe", "x": dates[0], "y": nums[0] if nums else None})
    if len(nums) >= 2:
        specs.append({"genre": "nuage", "x": nums[0], "y": nums[1]})
    chart_results, charts = [], []
    for k, spec in enumerate(specs, 1):
        try:
            g = run(dict(base, type="graphique", **spec), roots, limits, prep)
        except LimitError as e:                      # un graphique trop grand est signalé, pas tronqué
            prof.setdefault("graphiques_omis", []).append(f"{spec['genre']} {spec['x']} : {e}")
            continue
        chart_results.append(g)
        name = f"{spec['genre']}_{k:02d}.svg"
        charts.append((name, C_title(g), render_chart(g)))
    if len(results) > 1:
        g = results[1]["resultat"]
        nb = len(results[1]["operation"]["by"])
        labels = [" / ".join(str(x) for x in r[:nb]) or "(global)" for r in g["lignes"][:30]]
        title = f"{g['colonnes'][nb]} par {', '.join(results[1]['operation']['by']) or '(global)'}" + \
            (f" (30 premiers groupes sur {len(g['lignes'])})" if len(g["lignes"]) > 30 else "")
        p = results[1]["provenance"]
        charts.append(("groupby.svg", title, C.bar(title, labels, [r[nb] for r in g["lignes"][:30]], value_label=g["colonnes"][nb],
                                                    category_label=", ".join(results[1]["operation"]["by"]),
                                                    desc=f"{title}. Source : {p['fichier']} (SHA-256 {p['sha256'][:16]}…).")))
    for name, _, svg in charts:
        _safe_write(out / name, svg)
    doc = {"module": VERSION, "resultats": results, "graphiques_resultats": chart_results,
           "graphiques": [n for n, _, _ in charts], "verification": "python3 -m fygo data verify rapport.json"}
    _safe_write(out / "rapport.json", json.dumps(doc, ensure_ascii=False, indent=1, default=str))
    _safe_write(out / "rapport.md", report_md(results, [(n, ttl) for n, ttl, _ in charts]))
    return {"dossier": str(out.resolve()), "fichiers": ["rapport.json", "rapport.md"] + [n for n, _, _ in charts],
            "sha256": prof["provenance"]["sha256"], "empreintes": [r["empreinte_resultat"] for r in results + chart_results]}


def C_title(g: dict) -> str:
    s = g["resultat"]
    return {"histogramme": f"Distribution de {s['x']}", "barres": f"{s.get('agregat')} par {s['x']}",
            "courbe": f"{s.get('agregat')} selon {s['x']}", "nuage": f"{s.get('y')} en fonction de {s['x']}"}[s["genre"]]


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
                                        ["valeurs manquantes", "cellules vides" + (" + marqueurs " + ", ".join(
                                            prof["operation"].get("manquants") or []) if prof["operation"].get("manquants") else "")],
                                        ["calculé le", prof["calcule_le"]], ["empreinte du profil", prof["empreinte_resultat"]]])]
    if p.get("notes"):
        L += ["", "Notes de lecture :", ""] + [f"- {md_cell(n)}" for n in p["notes"]]
    L += ["", "## Colonnes", "",
          md_table(["Colonne", "Type", "Compte", "Manquants", "dont marqueurs", "Distincts", "Min", "Max", "Moyenne", "Médiane",
                    "Écart-type", "Q1", "Q3", "Valeurs fréquentes"],
                   [[c["nom"], c["type"], c["compte"], c["manquants"],
                     ", ".join(f"{k} × {n}" for k, n in c.get("manquants_detail", {}).items() if k != "vides" and n),
                     c["distincts"], c.get("min"), c.get("max"),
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
              f" par {md_cell(', '.join(g['operation']['by']) or '(global)')}", "", md_table(res["colonnes"], res["lignes"]), "",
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
    p = sub.add_parser("data", help="assistant d'analyse de données (EXPÉRIMENTAL) : profile, groupby, rows, pivot, chart, "
                                    "report, verify — CSV / JSON / JSON Lines / XLSX sous les racines autorisées, résultats vérifiables")
    p.add_argument("action", choices=["profile", "groupby", "rows", "pivot", "chart", "report", "verify", "anomalies", "analyse"])
    p.add_argument("fichier", help="fichier de données (verify : rapport.json ou résultat JSON)")
    p.add_argument("--feuille", help="XLSX : nom de la feuille (défaut : la première)")
    p.add_argument("--filtre", action="append", default=[], help="« colonne opérateur valeur » (répétable, ET logique) ; "
                                                                 "opérateurs : " + " ".join(OPS))
    p.add_argument("--manquants", help="marqueurs de valeur manquante séparés par des virgules, casse ignorée (défaut : "
                                       + ",".join(MISSING_DEFAULT) + " ou [data] manquants ; \"\" = seulement les cellules vides)")
    p.add_argument("--by", action="append", default=[], help="groupby / report : colonne de regroupement (répétable ; aucune = global)")
    p.add_argument("--agg", action="append", default=[], help="fonction:COLONNE — " + ", ".join(AGGS) + " (répétable)")
    p.add_argument("--tri", action="append", default=[], help="groupby / rows : COLONNE ou COLONNE:desc (répétable, clés successives)")
    p.add_argument("--top", type=int, help="groupby / rows / chart barres : N premières lignes après tri")
    p.add_argument("--colonne", action="append", default=[], help="rows : colonne à rendre (répétable ; défaut : toutes)")
    p.add_argument("--lignes", help="pivot : colonne dont les valeurs forment les lignes")
    p.add_argument("--colonnes", help="pivot : colonne dont les valeurs forment les colonnes")
    p.add_argument("--genre", choices=list(CHARTS), help="chart : type de graphique")
    p.add_argument("--x", help="chart : colonne en abscisse (catégorie, nombre ou date)")
    p.add_argument("--y", help="chart : colonne en ordonnée (courbe, nuage)")
    p.add_argument("--classes", type=int, help="chart histogramme : nombre de classes (défaut 10)")
    p.add_argument("--format", choices=["json", "md", "csv", "csv-fr", "html"], default="json",
                   help="format de sortie (défaut json ; csv-fr : « ; » et virgule décimale pour un tableur français)")
    p.add_argument("--normaliser", action="store_true", help="nombres « 1 234,50 € », unités et dates JJ/MM/AAAA reconnus "
                                                            "(V0.11 ; toujours actif pour analyse, sauf --brut)")
    p.add_argument("--brut", action="store_true", help="analyse : sans normalisation française (comportement V0.10)")
    p.add_argument("--calcul", action="append", default=[], help="colonne calculée « nom = expression » (répétable ; + - * / "
                                                                "parenthèses, mois() annee() trimestre() jour() defaut() arrondi() abs() ; "
                                                                "aucun eval)")
    p.add_argument("--dedoublonner", action="store_true", help="retirer les lignes exactement identiques (première gardée)")
    p.add_argument("--seuil-z", type=float, default=3.0, help="anomalies : seuil du z-score (défaut 3)")
    p.add_argument("--mesure", help="analyse : « nom = expression » ou colonne numérique existante (ex. « ca = quantite * prix * (1 - remise) »)")
    p.add_argument("--dimension", action="append", default=[], help="analyse : colonne de regroupement (répétable)")
    p.add_argument("--periode", help="analyse : colonne de date pour l'évolution mensuelle")
    p.add_argument("--out", help="report : dossier de sortie ; chart : fichier SVG (le résultat JSON est écrit à côté)")


def cli(a, cfg=None) -> int:
    from .config import Config
    cfg = cfg or Config()
    roots, limits = allowed_roots(cfg), Limits.from_cfg(cfg)
    missing = a.manquants if a.manquants is not None else cfg.get("data.manquants", None)
    apply_memory_limit(limits.memoire_mo)
    try:
        if a.action == "verify":
            p = Path(a.fichier)
            if p.is_symlink() or not p.is_file():
                raise Denied(f"résultat illisible : {p}")
            v = verify_file(p, roots)
            print(json.dumps(v, ensure_ascii=False, indent=2))
            return 0 if v["conforme"] else 2
        base = {"fichier": a.fichier, "feuille": a.feuille, "filtres": a.filtre, "manquants": parse_missing(missing)}
        if a.calcul:
            base["calculs"] = a.calcul
        if a.dedoublonner:
            base["dedoublonner"] = True
        if a.normaliser:
            base["normaliser"] = True
        if a.action == "analyse":
            from . import dataanalyse
            if not a.out or not a.mesure:
                raise DataError("analyse : --mesure et --out DOSSIER requis")
            print(json.dumps(dataanalyse.analyse(a.fichier, a.out, roots, limits, mesure=a.mesure, dimensions=a.dimension,
                                                 periode=a.periode, feuille=a.feuille, filtres=a.filtre, manquants=missing,
                                                 dedoublonner=a.dedoublonner, seuil_z=a.seuil_z, calculs=a.calcul,
                                                 normaliser=not a.brut),
                             ensure_ascii=False, indent=2))
            return 0
        if a.action == "report":
            if not a.out:
                raise DataError("report : --out DOSSIER requis")
            print(json.dumps(report(a.fichier, a.out, roots, limits, a.feuille, a.filtre, a.by or None, a.agg or None, missing),
                             ensure_ascii=False, indent=2))
            return 0
        if a.action == "profile":
            op = dict(base, type="profil")
        elif a.action == "anomalies":
            op = dict(base, type="anomalies", colonnes=a.colonne, seuil_z=a.seuil_z)
        elif a.action == "groupby":
            if not a.by and not a.agg:
                raise DataError("groupby : --by COLONNE et/ou --agg fonction:COLONNE requis (sans --by : agrégation globale)")
            op = dict(base, type="groupby", by=a.by, agg=a.agg, tri=a.tri, top=a.top)
        elif a.action == "rows":
            op = dict(base, type="lignes", colonnes=a.colonne, tri=a.tri, top=a.top)
        elif a.action == "pivot":
            if len(a.agg) > 1:
                raise DataError("pivot : un seul --agg")
            op = dict(base, type="pivot", lignes=a.lignes, colonnes_pivot=a.colonnes, agg=a.agg[0] if a.agg else "compte")
        else:
            if not a.genre:
                raise DataError("chart : --genre requis (" + ", ".join(CHARTS) + ")")
            if len(a.agg) > 1:
                raise DataError("chart : un seul --agg")
            op = dict(base, type="graphique", genre=a.genre, x=a.x, y=a.y, agg=a.agg[0] if a.agg else None,
                      classes=a.classes, top=a.top)
        r = run(op, roots, limits)
        if a.action == "chart" and a.out:
            out = Path(os.path.expanduser(a.out))
            if out.suffix.lower() != ".svg":
                raise DataError("chart : --out doit nommer un fichier .svg")
            if out.is_symlink() or out.with_suffix(".json").is_symlink():
                raise Denied(f"sortie refusée (lien symbolique) : {out}")
            svg = render_chart(r)
            _safe_write(out, svg)
            r["svg"] = {"fichier": out.name, "sha256": hashlib.sha256(svg.encode()).hexdigest()}
            _safe_write(out.with_suffix(".json"), export(r, "json"))
        sys_out(export(r, a.format))
    except (Denied, DataError) as e:
        raise SystemExit(f"fygo data : refusé — {e}")
    except MemoryError:
        raise SystemExit(f"fygo data : refusé — plafond mémoire atteint ({limits.memoire_mo} Mo)")
    return 0


def sys_out(text: str) -> None:
    import sys
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
