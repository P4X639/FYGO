"""FYGO Creative — édition progressive d'une même image (docs/CREATIVE-EDITION.md).

Un « projet » est un dossier `var/creative/projects/<nom>/` :

    v0.png            original, copié une fois puis en lecture seule (chmod 0444), jamais réécrit
    v1.png, v2.png …  versions produites par une opération, chacune avec un parent
    v1-mask.png …     masque utilisé (blanc = zone régénérée, noir = zone conservée)
    history.json      historique : parent, opération, consigne, masque, graine, force, modèle, empreintes, durée
    compare.html      comparaison avant / après, page statique locale (chemins relatifs, aucune ressource externe)

Opérations, toutes exécutées par le moteur local de `Creative.generate` (stable-diffusion.cpp sous bwrap, sans réseau) :

- `variant`  : image → image sur toute l'image ; la force (0,05 à 1) règle l'écart avec le parent.
- `inpaint`  : régénère la seule zone du masque (zone nommée — bas, haut, gauche, droite, centre — ou masque PNG fourni).
               Avec un modèle texte → image comme Z-Image Turbo, c'est un « img2img masqué » (le moteur mélange les latents
               hors masque), pas un modèle d'inpainting dédié ni une édition guidée par instructions.
- `outpaint` : agrandit la toile d'un côté (toile préparée par FYGO, bande grise) et régénère la bande ajoutée + 32 px de couture.
- `upscale`  : agrandissement Lanczos par le moteur suivi d'un raffinement par diffusion à faible force. **Ce n'est pas une
               super-résolution IA** (ESRGAN n'est pas installé) : les détails ajoutés sont réinventés par le modèle.

Bibliothèque standard seulement : dimensions lues dans les en-têtes PNG / JPEG / WebP, masques écrits en PNG avec zlib.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import struct
import time
import zlib
from pathlib import Path

from .creative import CreativeError

OPS = {"variant": "img2img", "inpaint": "inpaint", "outpaint": "outpaint", "upscale": "upscale"}
REGIONS = ("bas", "haut", "gauche", "droite", "centre")
DIRECTIONS = {"bas": "top", "haut": "bottom", "gauche": "right", "droite": "left"}    # côté agrandi → ancrage de l'original
DEFAULT_STRENGTH = {"variant": 0.5, "inpaint": 1.0, "outpaint": 1.0, "upscale": 0.3}
PROJECT = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
MAX_BYTES = 25 * 1024 * 1024
EXT = {"png": ".png", "jpeg": ".jpg", "webp": ".webp"}


# --- lecture des en-têtes et écriture des masques (stdlib) -------------------------------------------------------------
def image_info(path: Path) -> tuple[str, int, int]:
    """(format, largeur, hauteur) d'après les octets du fichier, pas d'après son extension. PNG, JPEG ou WebP ; sinon erreur."""
    with open(path, "rb") as fh:
        head = fh.read(1 << 16)
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        w, h = struct.unpack(">II", head[16:24])
        return "png", w, h
    if head[:3] == b"\xff\xd8\xff":
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                i += 1
                continue
            marker = head[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            seg = struct.unpack(">H", head[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                return "jpeg", w, h
            i += 2 + seg
        raise CreativeError("JPEG illisible (dimensions introuvables dans les 64 premiers Kio)")
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        kind = head[12:16]
        if kind == b"VP8X":
            return "webp", 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
        if kind == b"VP8L" and head[20] == 0x2F:
            b = int.from_bytes(head[21:25], "little")
            return "webp", 1 + (b & 0x3FFF), 1 + ((b >> 14) & 0x3FFF)
        if kind == b"VP8 " and head[23:26] == b"\x9d\x01\x2a":
            w, h = struct.unpack("<HH", head[26:30])
            return "webp", w & 0x3FFF, h & 0x3FFF
        raise CreativeError("WebP illisible")
    raise CreativeError("format d'image refusé : PNG, JPEG ou WebP seulement (reconnu par son contenu)")


def write_mask(path: Path, w: int, h: int, rects: list[tuple[int, int, int, int]], feather: int = 0) -> None:
    """Masque PNG en niveaux de gris : 255 dans les rectangles (x0, y0, x1, y1 exclus), 0 ailleurs ; `feather` pixels de dégradé
    vers l'intérieur du rectangle, pour adoucir la couture (sauf sur les bords de l'image)."""
    def val(x: int, y: int) -> int:
        best = 0
        for x0, y0, x1, y1 in rects:
            if x0 <= x < x1 and y0 <= y < y1:
                if not feather:
                    return 255
                d = min(x - x0 if x0 > 0 else feather, x1 - 1 - x if x1 < w else feather,
                        y - y0 if y0 > 0 else feather, y1 - 1 - y if y1 < h else feather)
                best = max(best, min(255, int(255 * (d + 1) / (feather + 1))))
        return best
    rows = []
    for y in range(h):
        if feather or len(rects) != 1:
            rows.append(b"\x00" + bytes(val(x, y) for x in range(w)))
        else:                                               # cas courant : un rectangle net, rangée construite d'un bloc
            x0, y0, x1, y1 = rects[0]
            inside = y0 <= y < y1
            rows.append(b"\x00" + (bytes(x0) + b"\xff" * (x1 - x0) + bytes(w - x1) if inside else bytes(w)))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(b"".join(rows), 6)) + chunk(b"IEND", b""))


def _chunk(t: bytes, d: bytes) -> bytes:
    return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)


def png_read_rgb(path: Path) -> tuple[int, int, list[bytearray]]:
    """Décode un PNG 8 bits gris, RVB ou RVBA non entrelacé (sorties de sd-cli) en rangées RVB. Stdlib : sert à préparer la toile
    d'un outpainting. Autres PNG (palette, 16 bits, entrelacés), JPEG, WebP : refusés avec un message clair."""
    b = Path(path).read_bytes()
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        raise CreativeError("outpainting : la version parente doit être un PNG (repartir d'une version produite par FYGO)")
    i, idat, hdr = 8, [], None
    while i < len(b):
        n = struct.unpack(">I", b[i:i + 4])[0]
        t, d = b[i + 4:i + 8], b[i + 8:i + 8 + n]
        if t == b"IHDR":
            hdr = struct.unpack(">IIBBBBB", d)
        elif t == b"IDAT":
            idat.append(d)
        elif t == b"IEND":
            break
        i += 12 + n
    w, h, depth, ctype, _, _, inter = hdr
    if depth != 8 or ctype not in (0, 2, 6) or inter:
        raise CreativeError("outpainting : PNG 8 bits (gris, RVB ou RVBA) non entrelacé attendu")
    bpp = {0: 1, 2: 3, 6: 4}[ctype]
    raw, stride = zlib.decompress(b"".join(idat)), w * bpp
    if len(raw) != h * (stride + 1):
        raise CreativeError("PNG tronqué")
    rows, prev = [], bytearray(stride)
    for y in range(h):
        f, cur = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if f == 1:
            for x in range(bpp, stride):
                cur[x] = (cur[x] + cur[x - bpp]) & 0xFF
        elif f == 2:
            cur = bytearray((c + p) & 0xFF for c, p in zip(cur, prev))
        elif f == 3:
            for x in range(stride):
                cur[x] = (cur[x] + ((cur[x - bpp] if x >= bpp else 0) + prev[x]) // 2) & 0xFF
        elif f == 4:
            for x in range(stride):
                a = cur[x - bpp] if x >= bpp else 0
                c = prev[x - bpp] if x >= bpp else 0
                bb = prev[x]
                pa, pb, pc = abs(bb - c), abs(a - c), abs(a + bb - 2 * c)
                cur[x] = (cur[x] + (a if pa <= pb and pa <= pc else bb if pb <= pc else c)) & 0xFF
        elif f != 0:
            raise CreativeError("PNG : filtre inconnu")
        rows.append(cur)
        prev = cur
    if bpp == 4:
        rows = [bytearray(r[k] for k in range(len(r)) if k % 4 != 3) for r in rows]
    elif bpp == 1:
        rows = [bytearray(v for v in r for _ in range(3)) for r in rows]
    return w, h, rows


def write_canvas(path: Path, parent: Path, w: int, h: int, dx: int, dy: int, fill: bytes = b"\x80\x80\x80") -> None:
    """Toile d'outpainting : PNG RVB w × h rempli de `fill`, image parente collée en (dx, dy)."""
    pw, ph, rows = png_read_rgb(parent)
    blank = fill * w
    out = []
    for y in range(h):
        if dy <= y < dy + ph:
            r = rows[y - dy]
            out.append(b"\x00" + blank[:dx * 3] + bytes(r) + blank[(dx + pw) * 3:])
        else:
            out.append(b"\x00" + blank)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                           + _chunk(b"IDAT", zlib.compress(b"".join(out), 6)) + _chunk(b"IEND", b""))


def region_rect(region: str, w: int, h: int, frac: float = 0.3) -> tuple[int, int, int, int]:
    """Zone nommée → rectangle. `frac` : part de la hauteur (bas, haut) ou de la largeur (gauche, droite) ; centre = frac × 2 au milieu."""
    frac = min(max(float(frac), 0.05), 0.9)
    if region == "bas":
        return 0, h - int(h * frac), w, h
    if region == "haut":
        return 0, 0, w, int(h * frac)
    if region == "gauche":
        return 0, 0, int(w * frac), h
    if region == "droite":
        return w - int(w * frac), 0, w, h
    if region == "centre":
        cw, ch = int(w * min(frac * 2, 0.9)), int(h * min(frac * 2, 0.9))
        return (w - cw) // 2, (h - ch) // 2, (w + cw) // 2, (h + ch) // 2
    raise CreativeError(f"zone inconnue : {region} (bas, haut, gauche, droite, centre, ou un masque PNG)")


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _r16(v: float) -> int:
    return max(256, int(v) // 16 * 16)


# --- projets d'édition -------------------------------------------------------------------------------------------------
class Editor:
    def __init__(self, creative, root: Path | None = None, input_roots: list[Path] | None = None):
        self.cr, cfg = creative, creative.cfg
        self.root = Path(root or cfg.base / str(cfg.get("creative.edit.root", "var/creative/projects"))).resolve()
        # V0.22 : « var/… » désigne le dossier de données (cohérent avec Adapter.media_dir ; identique en production)
        roots = input_roots or [(cfg.data_dir / r[4:]) if r.startswith("var/") else cfg.base / r
                                for r in (cfg.get("creative.edit.input_roots", ["var/creative", "var/media/chat"]) or [])]
        self.input_roots = [Path(os.path.expanduser(str(r))).resolve() for r in roots]

    def _dir(self, name: str) -> Path:
        if not PROJECT.match(name or ""):
            raise CreativeError("nom de projet refusé : minuscules, chiffres, - et _, 48 caractères au plus")
        return self.root / name

    def _confined(self, src: Path) -> Path:
        """Chemin d'entrée résolu (liens suivis) et contenu dans une racine autorisée ; fichier régulier, taille et format vérifiés."""
        p = Path(src).expanduser().resolve()
        if not any(p.is_relative_to(r) for r in self.input_roots):
            raise CreativeError("image d'entrée hors des dossiers autorisés ([creative.edit] input_roots)")
        if not p.is_file():
            raise CreativeError("image d'entrée introuvable")
        if p.stat().st_size > int(self.cr.cfg.get("creative.edit.max_bytes", MAX_BYTES)):
            raise CreativeError("image d'entrée trop lourde")
        return p

    def _check_pixels(self, w: int, h: int) -> None:
        cap = int(self.cr.cfg.get("creative.max_pixels", 1536 * 1536))
        if w * h > cap or min(w, h) < 64:
            raise CreativeError(f"dimensions refusées ({w} × {h}) : {cap} pixels au plus")

    def history(self, name: str) -> dict:
        f = self._dir(name) / "history.json"
        if not f.is_file():
            raise CreativeError(f"projet inconnu : {name}")
        return json.loads(f.read_text())

    def _save(self, d: Path, hist: dict) -> None:
        tmp = d / "history.json.tmp"
        tmp.write_text(json.dumps(hist, ensure_ascii=False, indent=1))
        tmp.replace(d / "history.json")
        (d / "compare.html").write_text(compare_html(hist))

    def start(self, name: str, source: Path, actor: str = "") -> dict:
        """Crée le projet : copie l'image source en v0 (lecture seule). La source elle-même n'est jamais modifiée."""
        d = self._dir(name)
        if d.exists():
            raise CreativeError(f"le projet {name} existe déjà")
        src = self._confined(source)
        fmt, w, h = image_info(src)
        self._check_pixels(w, h)
        d.mkdir(parents=True)
        v0 = d / ("v0" + EXT[fmt])
        shutil.copyfile(src, v0)
        v0.chmod(0o444)
        hist = {"project": name, "created": time.strftime("%Y-%m-%d %H:%M:%S"), "versions": [
            {"id": "v0", "file": v0.name, "parent": None, "op": "original", "source": src.name, "width": w, "height": h,
             "format": fmt, "sha256": _sha(v0)}]}
        self._save(d, hist)
        self.cr.store.event("media_edit_project", {"project": name, "source": src.name, "sha256": hist["versions"][0]["sha256"]}, actor=actor)
        return hist

    def edit(self, name: str, op: str, prompt: str, *, parent: str = "", strength: float | None = None, seed: int = 42,
             region: str = "bas", frac: float = 0.3, mask_file: Path | None = None, direction: str = "bas", pixels: int = 256,
             scale: float = 1.5, steps: int = 0, model: str | None = None, feather: int = 0, actor: str = "",
             mission_id: int | None = None) -> dict:
        if op not in OPS:
            raise CreativeError(f"opération inconnue : {op} ({', '.join(OPS)})")
        d = self._dir(name)
        hist = self.history(name)
        vs = {v["id"]: v for v in hist["versions"]}
        par = vs.get(parent or hist["versions"][-1]["id"])
        if not par:
            raise CreativeError(f"version parente inconnue : {parent}")
        src = d / par["file"]
        if _sha(src) != par["sha256"]:
            raise CreativeError(f"{par['file']} a été modifiée hors de FYGO (empreinte différente) : édition refusée")
        vid = f"v{len(hist['versions'])}"
        while (d / f"{vid}.png").exists():
            vid = f"v{int(vid[1:]) + 1}"
        pw, ph = par["width"], par["height"]
        s = DEFAULT_STRENGTH[op] if strength is None else float(strength)
        mask, pre, entry = None, [], {}
        w, h = _r16(pw), _r16(ph)
        if (w, h) != (pw, ph):
            pre.append(f"target=init,mode=stretch,filter=lanczos,width={w},height={h}")
        if op == "inpaint":
            mask = d / f"{vid}-mask.png"
            if mask_file:
                mf = self._confined(mask_file)
                fmt, mw, mh = image_info(mf)
                if fmt != "png" or (mw, mh) != (pw, ph):
                    raise CreativeError(f"masque : PNG de {pw} × {ph} attendu")
                shutil.copyfile(mf, mask)
                entry["mask"] = {"fourni": mf.name}
            else:
                rect = region_rect(region, pw, ph, frac)
                write_mask(mask, pw, ph, [rect], feather)
                entry["mask"] = {"zone": region, "part": round(float(frac), 2), "rect": list(rect), "fondu_px": feather}
            # le masque suit la géométrie de l'image d'entrée (règle imposée par sd-cli) : pas de règle propre
        elif op == "outpaint":
            if direction not in DIRECTIONS:
                raise CreativeError(f"côté inconnu : {direction} ({', '.join(DIRECTIONS)})")
            px = max(64, int(pixels) // 16 * 16)
            w, h = (w, h + px) if direction in ("bas", "haut") else (w + px, h)
            self.cr.check_size(w, h)
            # toile préparée par FYGO (stdlib) : sd-cli impose au masque la géométrie de l'image d'entrée (« mask geometry
            # conflicts with init ») ; avec --image-preprocess fit-pad, la bande ajoutée devenait « à conserver » (20/11, v4)
            dx = px if direction == "gauche" else 0
            dy = px if direction == "haut" else 0
            canvas = d / f"{vid}-canvas.png"
            write_canvas(canvas, src, w, h, dx, dy)
            src, pre = canvas, []
            entry["toile"] = canvas.name
            ov = 32                                          # recouvrement : la couture est régénérée elle aussi
            rect = {"bas": (0, h - px - ov, w, h), "haut": (0, 0, w, px + ov),
                    "droite": (w - px - ov, 0, w, h), "gauche": (0, 0, px + ov, h)}[direction]
            mask = d / f"{vid}-mask.png"
            write_mask(mask, w, h, [rect], feather)
            entry["mask"] = {"agrandissement": direction, "pixels": px, "recouvrement_px": ov, "rect": list(rect)}
        elif op == "upscale":
            sc = float(scale)
            if not 1.0 < sc <= 4.0:
                raise CreativeError("facteur d'agrandissement hors de ]1 ; 4]")
            w, h = _r16(pw * sc), _r16(ph * sc)
            self.cr.check_size(w, h)
            pre = [f"target=init,mode=stretch,filter=lanczos,width={w},height={h}"]
            entry["methode"] = "Lanczos (moteur) + raffinement par diffusion à faible force ; pas une super-résolution IA"
        else:
            self.cr.check_size(w, h)
        protect = tuple(sorted(p for p in d.iterdir() if p.is_file() and p.name != "history.json" and p.name != "compare.html"))
        try:
            r = self.cr.generate(OPS[op], prompt, d, name=f"{vid}.png", width=w, height=h, steps=steps, seed=seed, model=model,
                                 init_img=src, mask=mask, strength=s, preprocess=tuple(pre), protect=protect, actor=actor,
                                 mission_id=mission_id)
        except Exception:
            if not (d / f"{vid}.png").exists():             # tentative échouée : ni masque ni toile orphelins
                for f in (mask, d / f"{vid}-canvas.png"):
                    if f and f.exists():
                        f.unlink()
            raise
        out = d / f"{vid}.png"
        out.chmod(0o444)
        for f in (mask, d / f"{vid}-canvas.png"):
            if f and f.exists():
                f.chmod(0o444)
        v = {"id": vid, "file": out.name, "parent": par["id"], "op": op, "task": OPS[op], "prompt": prompt[:500], "seed": int(seed),
             "strength": r.get("strength"), "steps": r.get("steps"), "model": r["model"], "license": r.get("license", ""),
             "width": w, "height": h, "format": "png", "sha256": r["sha256"], "parent_sha256": par["sha256"],
             "mask_file": mask.name if mask else None, "mask_sha256": _sha(mask) if mask else None, "seconds": r["seconds"],
             "date": time.strftime("%Y-%m-%d %H:%M:%S"), **entry}
        hist["versions"].append(v)
        self._save(d, hist)
        return {**v, "path": str(out), "project": name, "log_tail": r.get("log_tail", "")}


# --- comparaison avant / après ------------------------------------------------------------------------------------------
def compare_html(hist: dict) -> str:
    e = html.escape
    vs = {v["id"]: v for v in hist["versions"]}
    cards = []
    for v in hist["versions"][1:]:
        p = vs.get(v["parent"], {})
        meta = (f"<b>{e(v['id'])}</b> ← {e(v['parent'])} · {e(v['op'])} · force {e(str(v.get('strength')))} · graine {v.get('seed')} · "
                f"{v.get('width')}×{v.get('height')} · {e(str(v.get('seconds')))} s · {e(v.get('model', ''))}")
        mask = f"<figure><img src='{e(v['mask_file'])}' alt='masque'><figcaption>masque (blanc = régénéré)</figcaption></figure>" if v.get("mask_file") else ""
        note = f"<p class=n>{e(v['methode'])}</p>" if v.get("methode") else ""
        cards.append(f"<section><p>{meta}</p><p class=c>« {e(v.get('prompt', ''))} »</p>{note}<div class=row>"
                     f"<figure><img src='{e(p.get('file', ''))}' alt='avant'><figcaption>avant : {e(p.get('id', ''))}</figcaption></figure>"
                     f"<figure><img src='{e(v['file'])}' alt='après'><figcaption>après : {e(v['id'])}</figcaption></figure>{mask}</div></section>")
    o = hist["versions"][0]
    return f"""<!doctype html><html lang=fr><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Édition {e(hist['project'])}</title><style>
:root{{--bg:#fafafa;--fg:#1a1a1a;--mut:#666;--line:#ddd}}
@media(prefers-color-scheme:dark){{:root{{--bg:#161616;--fg:#e8e8e8;--mut:#9a9a9a;--line:#333}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,sans-serif;margin:0 auto;max-width:1400px;padding:16px}}
section{{border-top:1px solid var(--line);padding:12px 0}} .row{{display:flex;gap:12px;flex-wrap:wrap}}
figure{{margin:0;flex:1 1 280px;max-width:460px}} img{{width:100%;height:auto;border:1px solid var(--line)}}
figcaption,.c,.n{{color:var(--mut);font-size:13px}}</style></head><body>
<h1>Projet d'édition « {e(hist['project'])} »</h1>
<p>Original <b>v0</b> ({e(o.get('source', ''))}, {o['width']}×{o['height']}, sha256 {o['sha256'][:16]}…) conservé en lecture seule.
Historique complet : <code>history.json</code>. Page statique générée par FYGO, sans ressource externe.</p>
{''.join(cards) or '<p>Aucune version éditée pour le moment.</p>'}
</body></html>"""
