#!/usr/bin/env python3
"""Mesures de conservation d'une édition (docs/CREATIVE-EDITION.md) — outil de mesure, hors de `fygo/` (utilise Pillow, présent
sur la machine pour python3 système ; FYGO lui-même n'en dépend pas).

Pour chaque version d'un projet : écart avec son parent HORS masque (zone censée être conservée) et DANS le masque (zone
régénérée) — PSNR en dB et écart absolu moyen sur 0–255. Pour un outpaint, la zone conservée est l'image parente à sa place
dans la nouvelle toile ; pour un agrandissement, le parent est agrandi en Lanczos avant comparaison. Produit aussi une planche
avant / après (PNG) par version.

    python3 scripts/creative-edit-quality.py var/creative/projects/mouton --out var/reports/creative-v010
"""
import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageStat


def stats(a: Image.Image, b: Image.Image, mask: Image.Image | None) -> dict:
    diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    st = ImageStat.Stat(diff, mask)
    mse = sum(v for v in ImageStat.Stat(diff.point(lambda x: x * x), mask).mean) / 3 if mask is None or mask.getbbox() else 0
    mae = sum(st.mean) / 3
    return {"mae": round(mae, 2), "psnr_db": round(10 * math.log10(255 ** 2 / mse), 1) if mse > 0 else None}


def sheet(images: list[tuple[str, Image.Image]], path: Path, h: int = 640) -> None:
    thumbs = [(t, im.convert("RGB").resize((int(im.width * h / im.height), h), Image.LANCZOS)) for t, im in images]
    W = sum(im.width for _, im in thumbs) + 12 * (len(thumbs) + 1)
    out = Image.new("RGB", (W, h + 40), (150, 150, 150))
    x, d = 12, ImageDraw.Draw(out)
    for t, im in thumbs:
        out.paste(im, (x, 30))
        d.text((x, 8), t, fill="black")
        x += im.width + 12
    out.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d, out = Path(a.project), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    hist = json.loads((d / "history.json").read_text())
    vs = {v["id"]: v for v in hist["versions"]}
    rows = []
    for v in hist["versions"][1:]:
        p = vs[v["parent"]]
        child, par = Image.open(d / v["file"]).convert("RGB"), Image.open(d / p["file"]).convert("RGB")
        row = {"id": v["id"], "parent": p["id"], "op": v["op"], "strength": v.get("strength"), "seed": v.get("seed"), "seconds": v.get("seconds"),
               "size": f"{v['width']}x{v['height']}"}
        mask = Image.open(d / v["mask_file"]).convert("L") if v.get("mask_file") else None
        if v["op"] == "inpaint":
            keep = mask.point(lambda x: 255 if x == 0 else 0)
            row["hors_masque"], row["dans_masque"] = stats(par, child, keep), stats(par, child, mask.point(lambda x: 255 if x else 0))
        elif v["op"] == "outpaint":
            m = v["mask"]
            dx = child.width - par.width if m["agrandissement"] == "gauche" else 0
            dy = child.height - par.height if m["agrandissement"] == "haut" else 0
            canvas = Image.new("RGB", child.size)
            canvas.paste(par, (dx, dy))
            keep = Image.new("L", child.size, 0)
            keep.paste(255, (dx, dy, dx + par.width, dy + par.height))
            keep = ImageChops.subtract(keep, mask)                     # zone d'origine moins la couture régénérée
            row["original_conserve"] = stats(canvas, child, keep)
        else:
            ref = par.resize(child.size, Image.LANCZOS) if par.size != child.size else par
            row["image_entiere"] = stats(ref, child, None)
        imgs = [(f"{p['id']} (parent)", par), (f"{v['id']} {v['op']} f={v.get('strength')}", child)]
        if mask:
            imgs.append(("masque", mask))
        sheet(imgs, out / f"planche-{hist['project']}-{v['id']}.png")
        rows.append(row)
    (out / f"qualite-{hist['project']}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
    print(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
