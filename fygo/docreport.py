"""Documents produits par FYGO (phase 4.E, EXPÉRIMENTAL, V0.9) : rapports structurés **reproductibles** en formats ouverts.

`python3 -m fygo report-doc build SPEC.json --out DOSSIER [--date AAAA-MM-JJTHH:MM:SS] [--formats md,html,odt]`
`python3 -m fygo report-doc verify DOSSIER [--rebuild]`

Une spécification JSON décrit le document (titre, résumé, sections) ; chaque section peut tirer son contenu d'un résultat
FYGO : résultat ou rapport de `fygo data` (`"type": "data"`), historique de mission exporté par
`fygo mission --history N > fichier.json` (`"type": "mission"`), mesures en CSV (`"type": "csv"`) ou en JSON
(`"type": "json"`, liste d'objets ou objet). Le document est d'abord construit en **modèle intermédiaire** (blocs), puis
rendu en :

- `rapport.md` + `graphique_NN.svg` (Markdown lisible, images SVG accessibles à côté) ;
- `rapport.html` **autonome** : SVG en ligne, CSS en ligne, **aucun script**, aucune ressource externe, CSP stricte ;
- `tableau_NN.csv` (cellules neutralisées contre l'injection de formules) et `document.json` (modèle complet) ;
- `rapport.odt` (OpenDocument texte, écrit en bibliothèque standard : titres, paragraphes, tableaux typés, images SVG) ;
- `manifeste.json` : empreinte SHA-256 de la spécification, de chaque entrée et de chaque sortie, horodatage **déclaré**.

Reproductibilité : aucune donnée variable n'entre dans les sorties hors l'horodatage déclaré (`--date`, sinon
`SOURCE_DATE_EPOCH`, sinon l'horloge — consigné comme non reproductible) : même spécification + mêmes entrées + même date
→ mêmes octets (ZIP de l'ODT à date fixe, JSON trié, aucun identifiant aléatoire).
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import stat
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from . import dataset as D
from .guardian import Denied

VERSION = "fygo.docreport 0.1"
FORMATS = ("md", "html", "odt")
MAX_INPUT = 20 * 2**20
MAX_TABLE_ROWS = 500            # au-delà : tableau tronqué, troncature écrite dans le document (CSV complet à côté)


_XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffe\uffff]")     # contrôles : retirés de toute sortie texte


class DocError(ValueError):
    pass


# --- entrées ---------------------------------------------------------------------------------------------------------
def _read_input(base: Path, rel: str) -> tuple[Path, bytes]:
    """Entrée sous le dossier de la spécification seulement : ni `..`, ni chemin absolu, ni lien symbolique."""
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts:
        raise Denied(f"entrée refusée (chemin absolu ou « .. ») : {rel}")
    full = base / p
    q = base
    for part in p.parts:
        q = q / part
        if q.is_symlink():
            raise Denied(f"entrée refusée (lien symbolique) : {rel}")
    fd = os.open(full, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise Denied(f"entrée refusée (pas un fichier régulier) : {rel}")
        if st.st_size > MAX_INPUT:
            raise DocError(f"entrée trop grande ({st.st_size} octets > {MAX_INPUT}) : {rel}")
        with os.fdopen(fd, "rb", closefd=False) as f:
            data = f.read(MAX_INPUT + 1)
    finally:
        os.close(fd)
    return full, data


def declared_time(date: str | None) -> tuple[str, str]:
    """(horodatage ISO, origine) : --date, sinon SOURCE_DATE_EPOCH, sinon l'horloge (non reproductible, consigné)."""
    if date:
        try:
            d = datetime.fromisoformat(date)
        except ValueError:
            raise DocError(f"--date illisible : {date} (forme AAAA-MM-JJ ou AAAA-MM-JJTHH:MM:SS)") from None
        return d.isoformat(timespec="seconds"), "--date"
    sde = os.environ.get("SOURCE_DATE_EPOCH")
    if sde and sde.isdigit():
        return datetime.fromtimestamp(int(sde), timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"), "SOURCE_DATE_EPOCH"
    return datetime.now().isoformat(timespec="seconds"), "horloge (non reproductible)"


# --- modèle intermédiaire ------------------------------------------------------------------------------------------------
# Blocs : {"t": "h", "niveau", "texte"} · {"t": "p", "texte"} · {"t": "source", "texte"} ·
#         {"t": "table", "titre", "entete", "lignes", "total_lignes", "csv"} · {"t": "chart", "titre", "svg", "fichier"}
class Builder:
    def __init__(self):
        self.blocks: list[dict] = []
        self.ntab = 0
        self.nchart = 0

    def h(self, level: int, text: str):
        self.blocks.append({"t": "h", "niveau": level, "texte": str(text)})

    def p(self, text: str):
        self.blocks.append({"t": "p", "texte": str(text)})

    def source(self, text: str):
        self.blocks.append({"t": "source", "texte": str(text)})

    def table(self, title: str, header: list, rows: list[list]):
        self.ntab += 1
        self.blocks.append({"t": "table", "titre": str(title), "entete": [str(h) for h in header], "lignes": rows[:MAX_TABLE_ROWS],
                            "total_lignes": len(rows), "csv": f"tableau_{self.ntab:02d}.csv", "_toutes": rows})

    def chart(self, title: str, svg: str):
        self.nchart += 1
        self.blocks.append({"t": "chart", "titre": str(title), "svg": svg, "fichier": f"graphique_{self.nchart:02d}.svg"})


def _data_section(b: Builder, doc: dict, name: str):
    ids = {}
    if "calculs" in doc:                         # journal de calcul de `fygo data analyse` (V0.10) : un bloc par calcul Cxx
        results = [c.get("resultat") for c in doc["calculs"] if isinstance(c, dict)]
        ids = {id(c.get("resultat")): f"[{c.get('id')}] {c.get('libelle')}" for c in doc["calculs"] if isinstance(c, dict)}
    else:
        results = (doc.get("resultats") or []) + (doc.get("graphiques_resultats") or []) if "resultats" in doc else [doc]
    for r in results:
        if not isinstance(r, dict) or "provenance" not in r or "operation" not in r:
            raise DocError(f"{name} : résultat `fygo data` attendu (provenance, operation, resultat)")
        kind = r["operation"]["type"]
        title = {"profil": "Profil des colonnes", "groupby": "Agrégation", "lignes": "Enregistrements", "pivot": "Tableau croisé",
                 "graphique": "Série du graphique", "anomalies": "Valeurs aberrantes"}.get(kind, kind)
        title = ids.get(id(r), title)
        header, rows = D.result_table(r)
        if kind == "graphique":
            b.chart(D.C_title(r), D.render_chart(r))
        b.table(f"{title} — {D.describe_op(r['operation'])}", header, rows)
        if kind == "profil":
            a = r["resultat"]["anomalies"]
            b.p(f"Anomalies : {a['doublons']['lignes_en_trop']} ligne(s) en double ; colonnes constantes : "
                f"{', '.join(a['constantes']) or 'aucune'} ; valeurs aberrantes (IQR) : "
                + (", ".join(f"{c} ({o['compte']})" for c, o in a["aberrantes"].items()) or "aucune") + ".")
        p = r["provenance"]
        b.source(f"Données : {p['fichier']} — SHA-256 {p['sha256']} — {r['enregistrements_utilises']['compte']} enregistrement(s) "
                 f"utilisé(s) sur {p['total_enregistrements']} — empreinte du résultat {r['empreinte_resultat']} — "
                 f"{r.get('module', '?')}, calculé le {r.get('calcule_le', '?')} ; recalculable par `fygo data verify`.")


def _mission_section(b: Builder, doc: dict, name: str):
    need = ("mission_id", "goal", "status", "chronologie")
    if not all(k in doc for k in need):
        raise DocError(f"{name} : historique de mission attendu (sortie de `fygo mission --history N`)")
    tools = doc.get("actions_outils") or {}
    b.table(f"Mission n° {doc['mission_id']}", ["Champ", "Valeur"],
            [["objectif", doc["goal"]], ["statut", f"{doc.get('statut') or doc['status']} ({doc['status']})"],
             ["étapes validées", ", ".join(map(str, doc.get("etapes_validees") or [])) or "aucune"],
             ["actions d'outils", tools.get("total")], ["dont à effet", tools.get("effets")],
             ["actions à confirmer avant reprise", len(doc.get("a_rejouer_avec_effets") or [])]])
    rows = []
    for e in doc["chronologie"]:
        ts = e.get("ts")
        when = datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC") if isinstance(ts, (int, float)) else str(ts)
        detail = {k: v for k, v in e.items() if k not in ("id", "ts", "kind", "actor")}
        rows.append([when, e.get("kind"), e.get("actor"), json.dumps(detail, ensure_ascii=False, sort_keys=True) if detail else ""])
    b.table("Chronologie", ["date", "événement", "acteur", "détail"], rows)


def _csv_section(b: Builder, data: bytes, name: str, title: str):
    import csv
    import io
    text = data.decode("utf-8-sig")
    try:
        delim = csv.Sniffer().sniff(text[:65536], delimiters=",;\t|").delimiter
    except csv.Error:
        delim = ","
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delim))
    if not rows:
        raise DocError(f"{name} : CSV vide")
    b.table(title or name, rows[0], [[_typed(c) for c in r] for r in rows[1:]])


def _typed(c: str):
    s = c.strip()
    if re.fullmatch(r"[+-]?\d{1,15}", s):
        return int(s)
    if re.fullmatch(r"[+-]?(\d+\.\d*|\.\d+)([eE][+-]?\d+)?", s):
        return float(s)
    return c


def _json_section(b: Builder, obj, name: str, title: str):
    if isinstance(obj, dict):
        b.table(title or name, ["clé", "valeur"],
                [[k, v if isinstance(v, (int, float, str)) or v is None else json.dumps(v, ensure_ascii=False, sort_keys=True)]
                 for k, v in obj.items()])
    elif isinstance(obj, list) and all(isinstance(x, dict) for x in obj):
        cols = []
        for x in obj:
            cols += [k for k in x if k not in cols]
        b.table(title or name, cols, [[x.get(k) if isinstance(x.get(k), (int, float, str)) or x.get(k) is None
                                       else json.dumps(x.get(k), ensure_ascii=False, sort_keys=True) for k in cols] for x in obj])
    else:
        raise DocError(f"{name} : JSON attendu = objet ou liste d'objets")


def build_model(spec: dict, base: Path) -> tuple[dict, list[dict]]:
    """(modèle du document, entrées lues avec leur empreinte)."""
    if not isinstance(spec, dict) or not str(spec.get("titre") or "").strip():
        raise DocError("spécification : objet JSON avec au moins « titre »")
    b, inputs = Builder(), []
    if spec.get("resume"):
        b.h(2, "Résumé")
        for t in _paras(spec["resume"]):
            b.p(t)
    for k, sec in enumerate(spec.get("sections") or [], 1):
        if not isinstance(sec, dict):
            raise DocError(f"section {k} : objet attendu")
        b.h(2, sec.get("titre") or f"Section {k}")
        for t in _paras(sec.get("texte")):
            b.p(t)
        src = sec.get("source")
        if not src:
            continue
        kind, rel = src.get("type"), str(src.get("fichier") or "")
        full, data = _read_input(base, rel)
        inputs.append({"fichier": rel, "type": kind, "sha256": hashlib.sha256(data).hexdigest(), "octets": len(data)})
        if kind == "csv":
            _csv_section(b, data, rel, src.get("titre", ""))
        else:
            try:
                obj = json.loads(data.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as e:
                raise DocError(f"{rel} : JSON illisible ({e})") from None
            if kind == "data":
                _data_section(b, obj, rel)
            elif kind == "mission":
                _mission_section(b, obj, rel)
            elif kind == "json":
                _json_section(b, obj, rel, src.get("titre", ""))
            else:
                raise DocError(f"section {k} : type de source inconnu « {kind} » (data, mission, csv, json)")
        b.source(f"Entrée : {rel} — SHA-256 {inputs[-1]['sha256']} — {len(data)} octets")
    model = {"titre": str(spec["titre"]), "auteur": str(spec.get("auteur") or "FYGO OS"), "blocs": b.blocks}
    return model, inputs


def _paras(v) -> list[str]:
    if not v:
        return []
    if isinstance(v, str):
        return [x.strip() for x in v.split("\n\n") if x.strip()]
    return [str(x) for x in v]


# --- rendus ----------------------------------------------------------------------------------------------------------
def _fmt(v) -> str:
    return D._fmt(v)


def _md_text(s: str) -> str:
    return html.escape(_XML_BAD.sub("", str(s)), quote=False)


def render_md(model: dict, stamp: str) -> str:
    L = [f"# {_md_text(model['titre'])}", "", f"_{_md_text(model['auteur'])} — produit le {stamp} par {VERSION} ; "
         "empreintes des entrées et des sorties dans `manifeste.json`._", ""]
    for b in model["blocs"]:
        t = b["t"]
        if t == "h":
            L += ["#" * min(6, b["niveau"]) + " " + _md_text(b["texte"]), ""]
        elif t == "p":
            L += [_md_text(b["texte"]), ""]
        elif t == "source":
            L += [f"> {_md_text(b['texte'])}", ""]
        elif t == "table":
            L += [f"**{_md_text(b['titre'])}**", "", D.md_table(b["entete"], b["lignes"]), ""]
            if b["total_lignes"] > len(b["lignes"]):
                L += [f"_Tableau tronqué : {len(b['lignes'])} lignes sur {b['total_lignes']} ; tableau complet : `{b['csv']}`._", ""]
            else:
                L += [f"_Données du tableau : `{b['csv']}`._", ""]
        elif t == "chart":
            L += [f"![{D.md_cell(b['titre'])}]({b['fichier']})", ""]
    return "\n".join(L).rstrip() + "\n"


CSS = """body{font-family:sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#1a1a1a;background:#fff;line-height:1.5}
table{border-collapse:collapse;margin:.5rem 0 1rem;font-size:.9rem;display:block;overflow-x:auto}
th,td{border:1px solid #bbb;padding:.25rem .5rem;text-align:left;vertical-align:top}th{background:#eef2f7}
td.n{text-align:right;font-variant-numeric:tabular-nums}caption{text-align:left;font-weight:bold;padding:.25rem 0}
blockquote{margin:.5rem 0 1rem;padding:.25rem .75rem;border-left:4px solid #3b6ea5;color:#333;background:#f6f8fb;font-size:.85rem;word-break:break-all}
figure{margin:1rem 0}svg{max-width:100%;height:auto}.meta{color:#555;font-size:.9rem}"""


def render_html(model: dict, stamp: str) -> str:
    e = lambda s: html.escape(_XML_BAD.sub("", str(s)), quote=True)              # noqa: E731
    L = ["<!DOCTYPE html>", '<html lang="fr">', "<head>", '<meta charset="utf-8">',
         '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:">',
         '<meta name="viewport" content="width=device-width, initial-scale=1">', f"<title>{e(model['titre'])}</title>",
         f"<style>{CSS}</style>", "</head>", "<body>", "<main>", f"<h1>{e(model['titre'])}</h1>",
         f'<p class="meta">{e(model["auteur"])} — produit le {e(stamp)} par {e(VERSION)} ; empreintes dans manifeste.json.</p>']
    for b in model["blocs"]:
        t = b["t"]
        if t == "h":
            n = min(6, b["niveau"])
            L.append(f"<h{n}>{e(b['texte'])}</h{n}>")
        elif t == "p":
            L.append(f"<p>{e(b['texte'])}</p>")
        elif t == "source":
            L.append(f"<blockquote>{e(b['texte'])}</blockquote>")
        elif t == "table":
            rows = ["<table>", f"<caption>{e(b['titre'])}</caption>",
                    "<thead><tr>" + "".join(f'<th scope="col">{e(h)}</th>' for h in b["entete"]) + "</tr></thead>", "<tbody>"]
            for r in b["lignes"]:
                rows.append("<tr>" + "".join(
                    f'<td class="n">{e(_fmt(x))}</td>' if isinstance(x, (int, float)) and not isinstance(x, bool)
                    else f"<td>{e(_fmt(x))}</td>" for x in r) + "</tr>")
            rows.append("</tbody></table>")
            L += rows
            if b["total_lignes"] > len(b["lignes"]):
                L.append(f"<p><em>Tableau tronqué : {len(b['lignes'])} lignes sur {b['total_lignes']} ; complet dans {e(b['csv'])}.</em></p>")
        elif t == "chart":
            L.append(f"<figure>{b['svg']}<figcaption>{e(b['titre'])}</figcaption></figure>")   # SVG produit par datachart (échappé)
    L += ["</main>", "</body>", "</html>"]
    return "\n".join(L) + "\n"


_ODT_NS = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
           'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
           'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
           'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
           'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
           'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
           'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" '
           'xmlns:xlink="http://www.w3.org/1999/xlink" '
           'xmlns:dc="http://purl.org/dc/elements/1.1/" '
           'xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0"')


def _x(s) -> str:
    return html.escape(_XML_BAD.sub("", str(s)), quote=True)


def render_odt(model: dict, stamp: str) -> bytes:
    """OpenDocument texte minimal (ODF 1.2) en bibliothèque standard ; ZIP à date fixe → octets reproductibles."""
    body, pics = [], []
    body.append(f'<text:h text:outline-level="1">{_x(model["titre"])}</text:h>')
    body.append(f'<text:p text:style-name="Meta">{_x(model["auteur"])} — produit le {_x(stamp)} par {_x(VERSION)}</text:p>')
    for k, b in enumerate(model["blocs"]):
        t = b["t"]
        if t == "h":
            body.append(f'<text:h text:outline-level="{min(10, b["niveau"])}">{_x(b["texte"])}</text:h>')
        elif t == "p":
            body.append(f"<text:p>{_x(b['texte'])}</text:p>")
        elif t == "source":
            body.append(f'<text:p text:style-name="Source">{_x(b["texte"])}</text:p>')
        elif t == "table":
            body.append(f'<text:p text:style-name="Legende">{_x(b["titre"])}</text:p>')
            n = len(b["entete"])
            rows = [f'<table:table table:name="Tableau{k + 1}"><table:table-column table:number-columns-repeated="{n}"/>',
                    "<table:table-header-rows><table:table-row>" + "".join(
                        f'<table:table-cell office:value-type="string"><text:p>{_x(h)}</text:p></table:table-cell>'
                        for h in b["entete"]) + "</table:table-row></table:table-header-rows>"]
            for r in b["lignes"]:
                cells = []
                for x in (list(r) + [None] * n)[:n]:
                    if isinstance(x, (int, float)) and not isinstance(x, bool):
                        cells.append(f'<table:table-cell office:value-type="float" office:value="{x!r}">'
                                     f"<text:p>{_x(_fmt(x))}</text:p></table:table-cell>")
                    else:
                        cells.append(f'<table:table-cell office:value-type="string"><text:p>{_x(_fmt(x))}</text:p></table:table-cell>')
                rows.append("<table:table-row>" + "".join(cells) + "</table:table-row>")
            rows.append("</table:table>")
            body += rows
            if b["total_lignes"] > len(b["lignes"]):
                body.append(f"<text:p>Tableau tronqué : {len(b['lignes'])} lignes sur {b['total_lignes']} ; complet dans {_x(b['csv'])}.</text:p>")
        elif t == "chart":
            m = re.search(r'width="(\d+)" height="(\d+)"', b["svg"])
            w, h = (int(m[1]), int(m[2])) if m else (720, 400)
            wcm = 16.0
            hcm = round(wcm * h / w, 2)
            pics.append((f"Pictures/{b['fichier']}", b["svg"]))
            body.append(f'<text:p><draw:frame draw:name="{_x(b["fichier"])}" text:anchor-type="as-char" svg:width="{wcm}cm" '
                        f'svg:height="{hcm}cm"><draw:image xlink:href="Pictures/{_x(b["fichier"])}" xlink:type="simple" '
                        f'xlink:show="embed" xlink:actuate="onLoad"/><svg:title>{_x(b["titre"])}</svg:title></draw:frame></text:p>')
            body.append(f'<text:p text:style-name="Legende">{_x(b["titre"])}</text:p>')
    content = (f'<?xml version="1.0" encoding="UTF-8"?><office:document-content {_ODT_NS} office:version="1.2">'
               '<office:automatic-styles/><office:body><office:text>' + "".join(body) +
               "</office:text></office:body></office:document-content>")
    styles = (f'<?xml version="1.0" encoding="UTF-8"?><office:document-styles {_ODT_NS} office:version="1.2"><office:styles>'
              '<style:style style:name="Meta" style:family="paragraph"><style:text-properties fo:font-style="italic" fo:color="#555555"/></style:style>'
              '<style:style style:name="Source" style:family="paragraph"><style:text-properties fo:font-size="8pt" fo:color="#333333"/></style:style>'
              '<style:style style:name="Legende" style:family="paragraph"><style:text-properties fo:font-weight="bold"/></style:style>'
              "</office:styles></office:document-styles>")
    meta = (f'<?xml version="1.0" encoding="UTF-8"?><office:document-meta {_ODT_NS} office:version="1.2"><office:meta>'
            f"<meta:generator>{_x(VERSION)}</meta:generator><dc:title>{_x(model['titre'])}</dc:title>"
            f"<dc:date>{_x(stamp)}</dc:date></office:meta></office:document-meta>")
    manifest = ('<?xml version="1.0" encoding="UTF-8"?><manifest:manifest '
                'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
                '<manifest:file-entry manifest:full-path="/" manifest:version="1.2" manifest:media-type="application/vnd.oasis.opendocument.text"/>'
                '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
                '<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>'
                '<manifest:file-entry manifest:full-path="meta.xml" manifest:media-type="text/xml"/>'
                + "".join(f'<manifest:file-entry manifest:full-path="{_x(p)}" manifest:media-type="image/svg+xml"/>' for p, _ in pics)
                + "</manifest:manifest>")
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        def put(name, data, compress=True):
            zi = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))                    # date fixe : octets reproductibles
            zi.compress_type = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, data)
        put("mimetype", "application/vnd.oasis.opendocument.text", compress=False)   # premier, non compressé (ODF)
        put("META-INF/manifest.xml", manifest)
        put("content.xml", content)
        put("styles.xml", styles)
        put("meta.xml", meta)
        for p, svg in pics:
            put(p, svg)
    return buf.getvalue()


# --- construction, manifeste, vérification ------------------------------------------------------------------------------
def _write(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def render_all(spec_path: Path, stamp: str, origin: str, formats=FORMATS) -> tuple[dict[str, bytes], dict]:
    """(fichiers {nom: octets}, manifeste) — fonction pure des octets d'entrée et de l'horodatage déclaré."""
    for f in formats:
        if f not in FORMATS:
            raise DocError(f"format inconnu : {f} ({', '.join(FORMATS)})")
    spec_path = Path(spec_path)
    raw = spec_path.read_bytes()
    try:
        spec = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise DocError(f"spécification illisible : {e}") from None
    model, inputs = build_model(spec, spec_path.resolve().parent)
    files: dict[str, bytes] = {}
    for b in model["blocs"]:
        if b["t"] == "table":
            files[b["csv"]] = D.to_csv(b["entete"], b.pop("_toutes")).encode("utf-8")
        elif b["t"] == "chart":
            files[b["fichier"]] = b["svg"].encode("utf-8")
    if "md" in formats:
        files["rapport.md"] = render_md(model, stamp).encode("utf-8")
    if "html" in formats:
        files["rapport.html"] = render_html(model, stamp).encode("utf-8")
    if "odt" in formats:
        files["rapport.odt"] = render_odt(model, stamp)
    files["document.json"] = (json.dumps({"generateur": VERSION, "horodatage": stamp, **model}, ensure_ascii=False,
                                         sort_keys=True, indent=1, default=str) + "\n").encode("utf-8")
    manifest = {"generateur": VERSION, "horodatage": stamp, "origine_horodatage": origin,
                "reproductible": origin != "horloge (non reproductible)", "formats": list(formats),
                "specification": {"fichier": spec_path.name, "dossier": str(spec_path.resolve().parent),
                                  "sha256": hashlib.sha256(raw).hexdigest()},
                "entrees": inputs,
                "sorties": [{"fichier": n, "sha256": hashlib.sha256(d).hexdigest(), "octets": len(d)} for n, d in sorted(files.items())],
                "verification": "python3 -m fygo report-doc verify DOSSIER [--rebuild]"}
    files["manifeste.json"] = (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")
    return files, manifest


def build(spec_path, out_dir, date: str | None = None, formats=FORMATS) -> dict:
    stamp, origin = declared_time(date)
    files, manifest = render_all(Path(spec_path), stamp, origin, formats)
    out = Path(os.path.expanduser(str(out_dir)))
    if out.is_symlink() or (out.exists() and not out.is_dir()):
        raise Denied(f"dossier de sortie refusé (lien symbolique ou fichier) : {out}")
    out.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        _write(out / name, data)
    return {"dossier": str(out.resolve()), "fichiers": sorted(files), "horodatage": stamp, "origine_horodatage": origin,
            "manifeste_sha256": hashlib.sha256(files["manifeste.json"]).hexdigest()}


def verify(out_dir, rebuild: bool = False) -> dict:
    """Contrôle les empreintes des sorties et des entrées ; `rebuild` régénère avec la date déclarée et compare les octets."""
    out = Path(out_dir)
    man = json.loads((out / "manifeste.json").read_text(encoding="utf-8"))
    problems = []
    for s in man["sorties"]:
        p = out / s["fichier"]
        if p.is_symlink() or not p.is_file():
            problems.append(f"sortie absente : {s['fichier']}")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != s["sha256"]:
            problems.append(f"sortie modifiée : {s['fichier']}")
    base = Path(man["specification"]["dossier"])
    spec = base / man["specification"]["fichier"]
    if not spec.is_file() or hashlib.sha256(spec.read_bytes()).hexdigest() != man["specification"]["sha256"]:
        problems.append("spécification absente ou modifiée")
    for e in man["entrees"]:
        try:
            _, data = _read_input(base, e["fichier"])
        except (OSError, Denied, DocError) as ex:
            problems.append(f"entrée illisible : {e['fichier']} ({ex})")
            continue
        if hashlib.sha256(data).hexdigest() != e["sha256"]:
            problems.append(f"entrée modifiée : {e['fichier']}")
    res = {"conforme": not problems, "problemes": problems, "sorties": len(man["sorties"]), "entrees": len(man["entrees"])}
    if rebuild and not problems:
        files, _ = render_all(spec, man["horodatage"], man["origine_horodatage"], man.get("formats") or FORMATS)
        diff = [n for n in sorted(files) if n != "manifeste.json" and
                hashlib.sha256(files[n]).hexdigest() != next((s["sha256"] for s in man["sorties"] if s["fichier"] == n), None)]
        if files["manifeste.json"] != (out / "manifeste.json").read_bytes():
            diff.append("manifeste.json")
        res.update(regeneration_identique=not diff, differences=diff, conforme=not diff)
    return res


# --- CLI ---------------------------------------------------------------------------------------------------------------
def add_parser(sub) -> None:
    p = sub.add_parser("report-doc", help="documents produits (EXPÉRIMENTAL) : rapport structuré reproductible en formats "
                                          "ouverts (Markdown + SVG, HTML autonome, ODT, CSV, JSON) à partir de résultats FYGO")
    p.add_argument("action", choices=["build", "verify"])
    p.add_argument("chemin", help="build : spécification JSON ; verify : dossier produit")
    p.add_argument("--out", help="build : dossier de sortie")
    p.add_argument("--date", help="horodatage déclaré (AAAA-MM-JJ[THH:MM:SS]) ; sinon SOURCE_DATE_EPOCH, sinon l'horloge")
    p.add_argument("--formats", default=",".join(FORMATS), help="parmi md,html,odt (CSV, JSON et SVG toujours produits)")
    p.add_argument("--rebuild", action="store_true", help="verify : régénère et compare octet par octet")


def cli(a) -> int:
    try:
        if a.action == "build":
            if not a.out:
                raise DocError("build : --out DOSSIER requis")
            print(json.dumps(build(a.chemin, a.out, a.date, [f.strip() for f in a.formats.split(",") if f.strip()]),
                             ensure_ascii=False, indent=2))
            return 0
        v = verify(a.chemin, a.rebuild)
        print(json.dumps(v, ensure_ascii=False, indent=2))
        return 0 if v["conforme"] else 2
    except (DocError, Denied, D.DataError, OSError) as e:
        raise SystemExit(f"fygo report-doc : refusé — {e}")
