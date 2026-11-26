"""V0.23 (expérimental, désactivé par défaut) — OCR d'une image ou d'un PDF numérisé par RapidOCR (moteur torch, CPU).

Ce fichier n'est PAS importé par FYGO : son texte est exécuté par l'interpréteur de `[chat] ocr_python` (venv-docling, où
RapidOCR 3.x, torch CPU et les modèles PP-OCRv6 sont déjà installés), sous bwrap sans réseau, document monté en lecture
seule (`fygo.ingest.isolated`). Les pages d'un PDF sont rendues par `pdftoppm` (poppler, déjà présent) dans le /tmp privé
du bac à sable. `MAXP` et `DPI` sont fixés par l'appelant (préfixe du script). Sortie : JSON sur la sortie standard.

Ordre de lecture : boîtes regroupées en lignes (ordonnée), puis de gauche à droite ; une page à deux colonnes de TEXTE (deux
groupes de boîtes larges séparés par une gouttière verticale libre) est lue colonne gauche puis colonne droite. Un tableau
(cellules étroites alignées) reste lu ligne par ligne, cellules séparées par « | ».
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MAXP = globals().get("MAXP", 20)
DPI = globals().get("DPI", 200)


def _x0(b):
    return min(p[0] for p in b)


def _x1(b):
    return max(p[0] for p in b)


def _y0(b):
    return min(p[1] for p in b)


def _slope(items) -> float:
    """V0.24 : inclinaison de la page (pente médiane du bord supérieur des boîtes), pour regrouper les cellules d'un tableau
    numérisé de travers (O5 : à 2,5°, la dérive sur la largeur dépassait la hauteur d'une ligne et mélangeait les rangées)."""
    sl = sorted((b[1][1] - b[0][1]) / (b[1][0] - b[0][0]) for b, _, _ in items if len(b) >= 2 and b[1][0] - b[0][0] > 20)
    s = sl[len(sl) // 2] if sl else 0.0
    return s if abs(s) <= 0.2 else 0.0                 # au-delà de ~11° : estimation non fiable, ordre d'origine


def _rows(items, tol, slope=0.0):
    """Regroupe des boîtes en lignes : même ligne si le haut des boîtes (redressé de la pente `slope`) diffère de moins
    de `tol` pixels."""
    key = lambda it: _y0(it[0]) - slope * _x0(it[0])   # noqa: E731
    items = sorted(items, key=key)
    rows, cur, ref = [], [], None
    for it in items:
        y = key(it)
        if ref is not None and abs(y - ref) > tol:
            rows.append(sorted(cur, key=lambda it: _x0(it[0])))
            cur = []
        if not cur:
            ref = y
        cur.append(it)
    if cur:
        rows.append(sorted(cur, key=lambda it: _x0(it[0])))
    return rows


def _gutter(items, width):
    """Abscisse d'une gouttière qui sépare deux colonnes de texte, ou None. Exige : aucune boîte ne la traverse, au moins
    deux boîtes de chaque côté, et des boîtes larges (> 20 % de la page) des deux côtés — sinon c'est un tableau."""
    if len(items) < 4 or not width:
        return None
    for g in range(int(width * 0.35), int(width * 0.65), 10):
        left = [it for it in items if _x1(it[0]) < g]
        right = [it for it in items if _x0(it[0]) > g]
        if len(left) + len(right) != len(items) or len(left) < 2 or len(right) < 2:
            continue
        wide = lambda side: sum((_x1(b) - _x0(b)) > 0.2 * width for b, _, _ in side) >= len(side) / 2   # noqa: E731
        if wide(left) and wide(right):
            return g
    return None


def lire(eng, image) -> dict:
    r = eng(str(image))
    items = list(zip(r.boxes, r.txts, r.scores)) if r.txts else []
    try:
        from PIL import Image
        width, height = Image.open(image).size
    except Exception:
        width, height = 0, 0
    hs = sorted(max(p[1] for p in b) - _y0(b) for b, _, _ in items)
    tol = max(3, int(hs[len(hs) // 2] * 0.5)) if hs else 15      # moitié de la hauteur médiane d'une ligne
    g = _gutter(items, width)
    blocs = ([it for it in items if _x1(it[0]) < g], [it for it in items if _x0(it[0]) > g]) if g else (items,)
    lignes = []
    for bloc in blocs:
        for row in _rows(bloc, tol, _slope(bloc)):
            sep = " | " if len(row) > 1 and g is None and any((_x0(b[0]) - _x1(a[0])) > 60 for a, b in zip(row, row[1:])) else " "
            lignes.append(sep.join(t for _, t, _ in row))
    sc = [s for _, _, s in items]
    return {"texte": "\n".join(lignes), "confiance": round(sum(sc) / len(sc), 3) if sc else 0.0,
            "colonnes": 2 if g else 1, "boites": len(items)}


def main(src: Path) -> dict:
    t0 = time.time()
    from rapidocr import EngineType, RapidOCR
    eng = RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error",
                           "Det.engine_type": EngineType.TORCH, "Rec.engine_type": EngineType.TORCH})
    with tempfile.TemporaryDirectory() as d:
        if src.suffix.lower() == ".pdf":
            n = subprocess.run(["pdfinfo", str(src)], capture_output=True, text=True, timeout=30).stdout
            total = next((int(x.split()[-1]) for x in n.splitlines() if x.startswith("Pages:")), 0)
            subprocess.run(["pdftoppm", "-r", str(DPI), "-gray", "-png", "-l", str(MAXP), str(src), d + "/p"],
                           check=True, timeout=120, capture_output=True)
            imgs = sorted(Path(d).glob("p*.png"))
        else:
            imgs, total = [src], 1
        pages = []
        for i, im in enumerate(imgs[:MAXP], 1):
            pages.append({"page": i, **lire(eng, im)})
    import resource                                  # V0.24 : mémoire maximale mesurée DANS le processus isolé
    rss = max(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    return {"pages": pages, "pages_document": total, "tronque": total > MAXP, "duree_s": round(time.time() - t0, 2),
            "rss_mio": round(rss / 1024)}


if __name__ == "__main__":
    if sys.argv[1:2] in (["-h"], ["--help"], ["--version"]):         # aide sans aucun effet (audit V0.22)
        print(__doc__)
        sys.exit(0)
    print(json.dumps(main(Path(sys.argv[1])), ensure_ascii=False))
