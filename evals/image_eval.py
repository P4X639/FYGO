#!/usr/bin/env python3
"""Banc visuel reproductible (V0.12, chantier 7) — génération et édition par z-image-turbo, instance ISOLÉE seulement
(FYGO_CONFIG = copie d'intégration ; jamais la production). Tout est rejouable : modèle, graine, taille, pas, force,
région, adoucissement sont écrits dans le rapport ; les images restent dans le projet Creative de l'instance.

Mesures automatiques (Pillow, outil d'évaluation seulement) :
  - conservation hors zone : écart moyen absolu (0-255) et part de pixels changés de plus de 24 niveaux, HORS du masque ;
  - changement dans la zone : même écart DANS le masque (une édition qui ne change rien n'est pas une réussite) ;
  - ressemblance globale variante / original (conservation du sujet) : écart moyen sur l'image réduite à 64 × 64 ;
  - agrandissement : dimensions, et netteté (variance du laplacien) comparée à un simple Lanczos ;
  - temps et mémoire GPU utilisée (sysfs amdgpu, lecture seule) avant / pendant.
La fidélité à la consigne est jugée À L'ŒIL (planche contact produite), et notée comme telle.
Usage : FYGO_CONFIG=… flock ~/experiments/.gpu-bench.lock python3 evals/image_eval.py RAPPORT.json"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

ROOT = Path(__file__).resolve().parent.parent
PY = [sys.executable, "-m", "fygo"]
SEED = 20261120
W, H = 768, 512
BASES = [
    ("phare", "Un phare blanc sur une falaise au bord de la mer, coucher de soleil, photographie réaliste"),
    ("chat", "Un chat roux assis sur un fauteuil vert dans un salon, lumière douce, photographie"),
    ("rue", "Une rue pavée d'un village provençal avec des volets bleus, midi, photographie"),
]
# (nom, op, consigne, options) — appliqués à chaque base ; « ajout », « retrait », « zone », « variante », « extension », « agrandissement »
EDITS = {
    "phare": [("ajout", "inpaint", "un voilier blanc sur la mer", {"region": "droite", "frac": 0.35}),
              ("ajout-doux", "inpaint", "un voilier blanc sur la mer", {"region": "droite", "frac": 0.35, "feather": 32}),
              ("retrait", "inpaint", "falaise rocheuse et herbe, sans bâtiment", {"region": "centre", "frac": 0.3}),
              ("variante", "variant", "le même phare, la nuit, ciel étoilé", {"strength": 0.5}),
              ("extension", "outpaint", "suite de la côte et de la mer", {"direction": "droite", "pixels": 256}),
              ("agrandissement", "upscale", "photographie nette et détaillée", {"scale": 1.5})],
    "chat": [("ajout", "inpaint", "une plante verte en pot", {"region": "gauche", "frac": 0.3}),
             ("zone", "inpaint", "un tapis rouge à motifs", {"region": "bas", "frac": 0.25}),
             ("variante", "variant", "le même chat roux, style aquarelle", {"strength": 0.5})],
    "rue": [("retrait", "inpaint", "pavés et mur de pierre, sans personne ni objet", {"region": "centre", "frac": 0.3}),
            ("zone", "inpaint", "une fontaine en pierre", {"region": "bas", "frac": 0.3, "feather": 32})],
}


def run(args: list[str]) -> dict:
    p = subprocess.run(PY + args, capture_output=True, text=True, cwd=ROOT, timeout=1800)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout)[-600:])
    return json.loads(p.stdout)


def vram_gib() -> float | None:
    for d in Path("/sys/class/drm").glob("card*/device/mem_info_vram_used"):
        try:
            return round(int(d.read_text()) / 2**30, 2)
        except OSError:
            pass
    return None


class Peak:
    def __init__(self):
        self.peak, self._stop = vram_gib() or 0.0, threading.Event()

    def __enter__(self):
        self.t = threading.Thread(target=self._loop, daemon=True); self.t.start(); return self

    def _loop(self):
        while not self._stop.wait(0.5):
            v = vram_gib()
            if v is not None:
                self.peak = max(self.peak, v)

    def __exit__(self, *a):
        self._stop.set(); self.t.join()


def diff_stats(a: Image.Image, b: Image.Image, mask: Image.Image | None) -> dict:
    a, b = a.convert("RGB"), b.convert("RGB")
    if a.size != b.size:
        b = b.resize(a.size, Image.LANCZOS)
    d = ImageChops.difference(a, b).convert("L")
    out = {}
    if mask is None:
        st = ImageStat.Stat(d)
        return {"ecart_moyen": round(st.mean[0], 2)}
    m = mask.convert("L").resize(a.size)
    inside = m.point(lambda v: 255 if v >= 128 else 0)
    outside = m.point(lambda v: 255 if v < 128 else 0)
    big = d.point(lambda v: 255 if v > 24 else 0)
    for name, mm in (("hors_zone", outside), ("dans_zone", inside)):
        n = ImageStat.Stat(mm).sum[0] / 255 or 1
        out[f"{name}_ecart_moyen"] = round(ImageStat.Stat(d, mm).mean[0], 2) if n > 1 else None
        out[f"{name}_pixels_changes_pct"] = round(100 * ImageStat.Stat(ImageChops.multiply(big, mm)).sum[0] / 255 / n, 2)
    return out


def sharpness(im: Image.Image) -> float:
    g = im.convert("L").filter(ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], 1, 128))
    return round(ImageStat.Stat(g).var[0], 1)


def main(out_path: str):
    rep = {"date": time.strftime("%Y-%m-%d %H:%M"), "graine": SEED, "taille": [W, H], "bases": {}, "editions": []}
    gen_dir = Path(os.environ.get("FYGO_IMG_DIR", str(ROOT / "var-image-eval"))).resolve()
    gen_dir.mkdir(parents=True, exist_ok=True)
    for name, prompt in BASES:
        t0, v0 = time.time(), vram_gib()
        with Peak() as pk:
            r = run(["creative", "generate", prompt, "--out", str(gen_dir), "--file", f"{name}.png", "--seed", str(SEED),
                     "--width", str(W), "--height", str(H)])
        rep["bases"][name] = {"consigne": prompt, "s": round(time.time() - t0, 1), "vram_avant_gib": v0, "vram_pic_gib": pk.peak,
                              "fichier": str(gen_dir / f"{name}.png"), "modele": r.get("model"), "pas": r.get("steps")}
        proj = f"banc-{name}-{SEED}"
        try:
            run(["creative", "start", "--project", proj, "--source", str(gen_dir / f"{name}.png")])
        except RuntimeError as e:
            if "existe" not in str(e):
                raise
        for ename, op, eprompt, opt in EDITS[name]:
            args = ["creative", "edit", eprompt, "--project", proj, "--op", op, "--parent", "v0", "--seed", str(SEED)]
            for k, v in opt.items():
                args += [f"--{k}", str(v)]
            t0 = time.time()
            item = {"base": name, "cas": ename, "op": op, "consigne": eprompt, "options": opt}
            try:
                with Peak() as pk:
                    r = run(args)
                item.update(s=round(time.time() - t0, 1), vram_pic_gib=pk.peak, version=r.get("id"), fichier=r.get("path") or r.get("file"))
                pdir = Path(r["comparaison"]).parent
                orig = Image.open(pdir / "v0.png")
                new = Image.open(pdir / r["file"]) if "file" in r else None
                mask = pdir / f"{r['id']}-mask.png"
                if new is not None:
                    if op == "inpaint" and mask.exists():
                        item["mesures"] = diff_stats(orig, new, Image.open(mask))
                    elif op == "variant":
                        item["mesures"] = {"ressemblance_64px_ecart": diff_stats(orig.resize((64, 64)), new.resize((64, 64)), None)["ecart_moyen"]}
                    elif op == "upscale":
                        lz = orig.resize(new.size, Image.LANCZOS)
                        item["mesures"] = {"taille": list(new.size), "nettete": sharpness(new), "nettete_lanczos": sharpness(lz),
                                           "ecart_vs_lanczos": diff_stats(lz, new, None)["ecart_moyen"]}
                    elif op == "outpaint":
                        item["mesures"] = {"taille": list(new.size),
                                           "original_conserve_ecart": diff_stats(orig, new.crop((0, 0) + orig.size), None)["ecart_moyen"]}
            except Exception as e:
                item["erreur"] = f"{type(e).__name__}: {str(e)[:400]}"
            rep["editions"].append(item)
            print(name, ename, item.get("s"), item.get("mesures") or item.get("erreur"), file=sys.stderr, flush=True)
            Path(out_path).write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    Path(out_path).write_text(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
