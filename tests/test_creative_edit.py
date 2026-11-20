"""Édition progressive d'une image (fygo/creative_edit.py) : moteur factice qui recopie l'image d'entrée.
Le test porte sur les versions, l'historique, les masques, le confinement et les refus — pas sur la qualité (mesurée en réel,
docs/CREATIVE-EDITION.md)."""
import json
import os
import stat
import struct
import zlib
from pathlib import Path

from fygo.creative import Creative, CreativeError
from fygo.creative_edit import Editor, image_info, region_rect, write_mask

from tests.test_core import Base


def read_gray_png(p: Path) -> tuple[int, int, list[bytes]]:
    b = p.read_bytes()
    w, h = struct.unpack(">II", b[16:24])
    i, data = 8, b""
    while i < len(b):
        n = struct.unpack(">I", b[i:i + 4])[0]
        if b[i + 4:i + 8] == b"IDAT":
            data += b[i + 8:i + 8 + n]
        i += 12 + n
    raw = zlib.decompress(data)
    return w, h, [raw[y * (w + 1) + 1:(y + 1) * (w + 1)] for y in range(h)]


class TestImageHelpers(Base):
    def test_mask_and_headers(self):
        d = Path(self.tmp.name)
        write_mask(d / "m.png", 64, 48, [region_rect("bas", 64, 48, 0.25)])
        self.assertEqual(image_info(d / "m.png"), ("png", 64, 48))
        w, h, rows = read_gray_png(d / "m.png")
        self.assertEqual((rows[0][0], rows[35][10], rows[36][10], rows[47][63]), (0, 0, 255, 255))     # 48 − 12 = 36
        write_mask(d / "f.png", 64, 48, [(0, 24, 64, 48)], feather=4)
        _, _, rows = read_gray_png(d / "f.png")
        self.assertTrue(0 < rows[24][10] < rows[26][10] < 255 and rows[40][10] == 255)               # dégradé vers l'intérieur
        jpg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xc0\x00\x11\x08\x01\xe0\x02\x80\x03"
        (d / "a.jpg").write_bytes(jpg + b"\x00" * 32)
        self.assertEqual(image_info(d / "a.jpg"), ("jpeg", 640, 480))
        (d / "a.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBPVP8X\x0a\x00\x00\x00\x00\x00\x00\x00" + (639).to_bytes(3, "little") + (479).to_bytes(3, "little"))
        self.assertEqual(image_info(d / "a.webp"), ("webp", 640, 480))
        (d / "x.png").write_text("#!/bin/sh\necho pas une image")
        with self.assertRaises(CreativeError):
            image_info(d / "x.png")                                    # reconnu par le contenu, pas par l'extension
        for z in ("bas", "haut", "gauche", "droite", "centre"):
            x0, y0, x1, y1 = region_rect(z, 832, 1216, 0.3)
            self.assertTrue(0 <= x0 < x1 <= 832 and 0 <= y0 < y1 <= 1216, z)
        with self.assertRaises(CreativeError):
            region_rect("ciel", 10, 10)


class TestEditor(Base):
    def setUp(self):
        super().setUp()
        d = Path(self.tmp.name) / "engine"
        d.mkdir()
        self.calls = Path(self.tmp.name) / "calls.txt"
        fake = d / "sd-cli"                                            # recopie -i vers -o ; note les arguments
        fake.write_text(f"#!/bin/sh\necho \"$@\" >> {self.calls}\nwhile [ $# -gt 0 ]; do case $1 in -o) out=$2;; -i) inp=$2;; esac; shift; done\n"
                        "if [ -n \"$inp\" ]; then cat \"$inp\" > \"$out\"; else printf PNG > \"$out\"; fi\n")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        (d / "w.gguf").write_text("x")
        self.sys.cfg.raw["creative"] = {"enabled": True, "max_pixels": 1536 * 1536, "engines": {"fake": {"bin": str(fake)}}, "models": {
            "m1": {"engine": "fake", "tasks": ["txt2img", "img2img", "inpaint", "outpaint", "upscale"], "license": "Apache-2.0",
                   "memory_gb": 4, "steps": 8, "files": {"diffusion-model": str(d / "w.gguf")}}}}
        self.cr = Creative(self.sys.cfg, self.sys.store)
        self.sandboxes = []
        self.cr._sandbox = lambda eng, models, out, protect=(): self.sandboxes.append((out, protect)) or []
        self.inbox = Path(self.tmp.name) / "entrees"                  # jamais le var/ du dépôt
        self.inbox.mkdir()
        self.src = self.inbox / "mouton.png"
        write_mask(self.src, 832, 1216, [(100, 100, 300, 300)])      # une « image » PNG valide de 832 × 1216
        self.ed = Editor(self.cr, root=Path(self.tmp.name) / "projets", input_roots=[self.inbox])

    def test_versions_history_and_original_kept(self):
        before = self.src.read_bytes()
        h = self.ed.start("mouton", self.src)
        d = self.ed.root / "mouton"
        v0 = d / "v0.png"
        self.assertEqual((h["versions"][0]["op"], oct(v0.stat().st_mode & 0o777)), ("original", "0o444"))
        r1 = self.ed.edit("mouton", "inpaint", "add flowers", region="bas", frac=0.3, seed=11)
        self.assertEqual((r1["id"], r1["parent"], r1["strength"], r1["mask_file"], r1["mask"]["zone"]), ("v1", "v0", 1.0, "v1-mask.png", "bas"))
        args = self.calls.read_text().splitlines()[-1]
        self.assertIn(f"-i {v0}", args)
        self.assertIn(f"--mask {d / 'v1-mask.png'}", args)
        self.assertIn("--strength 1.00", args)
        _, _, rows = read_gray_png(d / "v1-mask.png")
        self.assertEqual((rows[850][0], rows[852][0]), (0, 255))      # 1216 − int(1216 × 0,3) = 852
        self.assertIn(v0, self.sandboxes[-1][1])                       # versions précédentes en lecture seule dans bwrap
        r2 = self.ed.edit("mouton", "variant", "same sheep, golden hour", strength=0.4)
        self.assertEqual((r2["id"], r2["parent"], r2["strength"], r2["mask_file"]), ("v2", "v1", 0.4, None))
        r3 = self.ed.edit("mouton", "variant", "winter", parent="v0")
        self.assertEqual(r3["parent"], "v0")
        hist = self.ed.history("mouton")
        self.assertEqual([v["id"] for v in hist["versions"]], ["v0", "v1", "v2", "v3"])
        self.assertEqual(hist["versions"][2]["parent_sha256"], hist["versions"][1]["sha256"])
        self.assertEqual(v0.read_bytes(), before)
        self.assertEqual(self.src.read_bytes(), before)
        page = (d / "compare.html").read_text()
        self.assertTrue(all(f"src='{f}'" in page for f in ("v0.png", "v1.png", "v1-mask.png", "v2.png")))
        self.assertNotIn("http", page.split("<body>")[1])               # page statique, aucune ressource externe
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='media_generated'")
        self.assertEqual(json.loads(ev[0]["data"])["init_sha256"], hist["versions"][0]["sha256"])

    def test_outpaint_and_upscale_geometry(self):
        self.ed.start("p", self.src)
        r = self.ed.edit("p", "outpaint", "more meadow", direction="bas", pixels=256)
        self.assertEqual((r["width"], r["height"], r["mask"]["pixels"]), (832, 1472, 256))
        args = self.calls.read_text().splitlines()[-1]
        self.assertNotIn("--image-preprocess", args)                   # sd-cli impose au masque la géométrie de l'entrée
        self.assertIn(f"-i {self.ed.root / 'p' / 'v1-canvas.png'}", args)
        from fygo.creative_edit import png_read_rgb
        w, h, rows = png_read_rgb(self.ed.root / "p" / "v1-canvas.png")
        self.assertEqual((w, h, bytes(rows[1300][:3]), bytes(rows[150][300:303])), (832, 1472, b"\x80\x80\x80", b"\xff\xff\xff"))
        self.assertEqual(image_info(self.ed.root / "p" / r["mask_file"])[1:], (832, 1472))
        r = self.ed.edit("p", "upscale", "sharp photo", scale=1.2, parent="v0")
        self.assertEqual((r["width"], r["height"], r["strength"]), (992, 1456, 0.3))
        self.assertIn("pas une super-résolution", r["methode"])
        with self.assertRaises(CreativeError):
            self.ed.edit("p", "upscale", "x", scale=2.0, parent="v0")   # 1664 × 2432 : au-delà de max_pixels
        with self.assertRaises(CreativeError):
            self.ed.edit("p", "outpaint", "x", direction="ciel")

    def test_refusals_and_confinement(self):
        outside = Path(self.tmp.name) / "ailleurs.png"
        write_mask(outside, 64, 64, [(0, 0, 8, 8)])
        for name, src in (("a", outside), ("../evade", self.src), ("B", self.src)):
            with self.assertRaises(CreativeError):
                self.ed.start(name, src)
        link = self.inbox / "lien.png"
        os.symlink(outside, link)
        with self.assertRaises(CreativeError):
            self.ed.start("lien", link)                                # lien qui sort de la racine autorisée
        (self.inbox / "faux.png").write_text("pas une image")
        with self.assertRaises(CreativeError):
            self.ed.start("faux", self.inbox / "faux.png")
        self.ed.start("ok", self.src)
        with self.assertRaises(CreativeError):
            self.ed.start("ok", self.src)                              # projet existant : jamais réinitialisé
        for kw in ({"op": "dessine"}, {"op": "variant", "strength": 1.5}, {"op": "variant", "parent": "v9"}, {"op": "inpaint", "region": "ciel"}):
            op = kw.pop("op")
            with self.assertRaises(CreativeError):
                self.ed.edit("ok", op, "x", **kw)
        self.assertEqual([v["id"] for v in self.ed.history("ok")["versions"]], ["v0"])
        self.assertFalse(list((self.ed.root / "ok").glob("v1*")))       # pas de masque orphelin après un refus
        v0 = self.ed.root / "ok" / "v0.png"
        v0.chmod(0o644)
        v0.write_bytes(v0.read_bytes() + b"x")
        with self.assertRaises(CreativeError):
            self.ed.edit("ok", "variant", "x")                          # original altéré hors de FYGO : refus

    def test_generate_guards(self):
        out = Path(self.tmp.name) / "out"
        out.mkdir()
        with self.assertRaises(CreativeError):
            self.cr.generate("img2img", "x", out, width=832, height=1216, init_img=self.src)        # entrée hors du dossier de travail
        with self.assertRaises(CreativeError):
            self.cr.generate("img2img", "x", out, width=832, height=1216)                            # pas d'image d'entrée
        with self.assertRaises(CreativeError):
            self.cr.generate("txt2img", "x", out, width=512, height=512, init_img=self.src)          # txt2img n'en prend pas
        (out / "in.png").write_bytes(self.src.read_bytes())
        (out / "o.png").write_bytes(b"deja")
        with self.assertRaises(CreativeError):
            self.cr.generate("img2img", "x", out, name="o.png", width=832, height=1216, init_img=out / "in.png")   # pas d'écrasement
        with self.assertRaises(CreativeError):
            self.cr.generate("img2img", "x", out, name="p.png", width=832, height=1216, init_img=out / "in.png", preprocess=("a;rm -rf",))


class TestPngDecoder(Base):
    def test_matches_pillow_on_all_filters(self):
        try:
            from PIL import Image
        except ImportError:                                            # Pillow n'est pas une dépendance de FYGO
            self.skipTest("Pillow absent")
        import random
        from fygo.creative_edit import png_read_rgb
        rnd = random.Random(3)
        im = Image.new("RGB", (37, 23))
        im.putdata([(rnd.randrange(256), (x * 7) % 256, (x * y) % 256) for y in range(23) for x in range(37)] and
                   [(rnd.randrange(256), (i * 7) % 256, (i // 37 * 11) % 256) for i in range(37 * 23)])
        for mode in ("RGB", "RGBA"):
            p = Path(self.tmp.name) / f"t-{mode}.png"
            im.convert(mode).save(p, optimize=True)                   # optimize : Pillow choisit les filtres 0 à 4 par rangée
            w, h, rows = png_read_rgb(p)
            self.assertEqual((w, h, b"".join(rows)), (37, 23, im.tobytes()), mode)
