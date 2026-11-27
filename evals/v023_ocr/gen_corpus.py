"""Corpus OCR V0.23, difficulté croissante, vérité terrain connue (texte français rendu, puis dégradé). Usage : gen_corpus.py DOSSIER"""
import json, random, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import numpy as np
out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
F = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
TXT = ["Compte rendu de la réunion du 14 octobre 2026.",
       "Le budget révisé s'élève à 48 270 euros, soit une hausse de 3,5 %.",
       "La livraison du prototype est reportée à la mi-décembre.",
       "Prochaine étape : valider l'étude d'impact avec l'équipe de Lorient.",
       "Responsable : Élise Garnier ; échéance : 9 janvier 2027."]
def page(lines, size=(1654, 2339), fs=34, x=140, y=180, gap=62, font=F):
    im = Image.new("L", size, 255); d = ImageDraw.Draw(im); f = ImageFont.truetype(font, fs)
    for i, l in enumerate(lines): d.text((x, y + i * gap), l, fill=0, font=f)
    return im
def noise(im, s):
    a = np.asarray(im).astype(float) + np.random.default_rng(7).normal(0, s, (im.size[1], im.size[0]))
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))
random.seed(7); truth = {}
im = page(TXT); im.save(out / "n1-net.png"); truth["n1-net"] = TXT
noise(im, 40).filter(ImageFilter.GaussianBlur(1.2)).save(out / "n2-bruit-flou.png"); truth["n2-bruit-flou"] = TXT
im.rotate(3, fillcolor=255, expand=False).save(out / "n3-incline-3.png"); truth["n3-incline-3"] = TXT
im.rotate(8, fillcolor=255, expand=False).save(out / "n4-incline-8.png"); truth["n4-incline-8"] = TXT
small = im.resize((827, 1170)); small.save(out / "n5-basse-resolution.jpg", quality=30); truth["n5-basse-resolution"] = TXT
# deux colonnes : lecture attendue colonne gauche puis droite
L = ["Colonne gauche : les essais", "ont porté sur douze sites", "entre mars et juin."]
R = ["Colonne droite : le taux", "de réussite atteint 87 %", "sur l'ensemble des sites."]
c = Image.new("L", (1654, 2339), 255); d = ImageDraw.Draw(c); f = ImageFont.truetype(F, 34)
for i, (a, b) in enumerate(zip(L, R)): d.text((120, 200 + i * 62), a, fill=0, font=f); d.text((900, 200 + i * 62), b, fill=0, font=f)
c.save(out / "n6-colonnes.png"); truth["n6-colonnes"] = L + R
# tableau à grille
rows = [("Site", "Mesures", "Taux"), ("Brest", "412", "91 %"), ("Quimper", "387", "84 %"), ("Vannes", "295", "88 %")]
t = Image.new("L", (1654, 2339), 255); d = ImageDraw.Draw(t)
for i, r in enumerate(rows):
    for j, v in enumerate(r):
        x0, y0 = 150 + j * 420, 200 + i * 90; d.rectangle([x0, y0, x0 + 420, y0 + 90], outline=0, width=3); d.text((x0 + 25, y0 + 22), v, fill=0, font=f)
t.save(out / "n7-tableau.png"); truth["n7-tableau"] = [" ".join(r) for r in rows]
# PDF numérisé de 3 pages (images seules, aucune couche texte)
pages = [page(TXT[:2]), noise(page(TXT[2:4]), 25), page(TXT[4:]).rotate(2, fillcolor=255)]
pages[0].convert("RGB").save(out / "n8-pdf-numerise-3p.pdf", save_all=True, append_images=[p.convert("RGB") for p in pages[1:]], resolution=200)
truth["n8-pdf-numerise-3p"] = TXT
json.dump(truth, open(out / "verite.json", "w"), ensure_ascii=False, indent=1); print(len(truth))
# Niveaux durs (ajoutés avant toute mesure sur eux) : bruit fort, rotation forte, petite police, faible contraste,
# poivre et sel, compression extrême, page d'aspect « photocopie ».
im9 = noise(im, 85).filter(ImageFilter.GaussianBlur(2.0)); im9.save(out / "n9-bruit-fort.png"); truth["n9-bruit-fort"] = TXT
im.rotate(15, fillcolor=255, expand=True).save(out / "n10-incline-15.png"); truth["n10-incline-15"] = TXT
page(TXT, fs=14, gap=24).resize((827, 1170)).save(out / "n11-petite-police.png"); truth["n11-petite-police"] = TXT
lc = Image.eval(page(TXT), lambda v: 150 + v * 60 // 255); lc.save(out / "n12-faible-contraste.png"); truth["n12-faible-contraste"] = TXT
a = np.asarray(im).copy(); rng = np.random.default_rng(3); m = rng.random(a.shape)
a[m < 0.06] = 0; a[m > 0.94] = 255; Image.fromarray(a).save(out / "n13-poivre-sel.png"); truth["n13-poivre-sel"] = TXT
page(TXT).resize((620, 877)).save(out / "n14-compression-extreme.jpg", quality=8); truth["n14-compression-extreme"] = TXT
ph = noise(Image.eval(page(TXT).rotate(1.5, fillcolor=235), lambda v: 40 + v * 175 // 255), 30).filter(ImageFilter.GaussianBlur(0.8))
ph.save(out / "n15-photocopie.jpg", quality=40); truth["n15-photocopie"] = TXT
json.dump(truth, open(out / "verite.json", "w"), ensure_ascii=False, indent=1); print(len(truth))
