"""Corpus OCR V0.24 (FICTIF), difficulté croissante, en PDF SANS couche texte (numérisation simulée) ; vérité terrain connue.
Usage : ~/upstream/venv-docling/bin/python evals/v024_ocr/gen_corpus.py DOSSIER
O1 propre (2 pages) · O2 bruité + flou · O3 tableau à grille · O4 deux colonnes · O5 tableau bruité et incliné ·
O6 deux colonnes, aspect photocopie. Tout le texte est inventé (aucune donnée réelle)."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
F = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
FS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
W, H = 1654, 2339                                     # A4 à 200 ppp

P1 = ["Note de synthèse n° 7 du service des achats (document fictif).",
      "Au 30 septembre 2026, le montant engagé atteint 126 480 euros,",
      "soit 61,2 % de l'enveloppe annuelle de 206 700 euros.",
      "Trois marchés restent ouverts : fournitures, maintenance et formation.",
      "Le délai moyen de paiement est de 27 jours, contre 34 l'an dernier.",
      "La réunion de suivi est fixée au 12 novembre à 14 h 30, salle Iroise."]
P2 = ["Décisions prises lors de la réunion du comité.",
      "Le lot maintenance est attribué pour 18 mois à compter du 1er janvier.",
      "Une économie de 4 950 euros est attendue sur le poste fournitures.",
      "Rapporteuse : Maëlle Quéré ; diffusion restreinte au comité."]
TAB = [("Article", "Quantité", "Prix unitaire", "Total"),
       ("Ramettes A4", "240", "4,85", "1 164,00"),
       ("Toner noir", "18", "62,40", "1 123,20"),
       ("Classeurs", "75", "3,10", "232,50"),
       ("Agrafeuses", "12", "14,90", "178,80")]
GAUCHE = ["Bilan de la campagne d'essais.", "Les mesures ont été faites", "sur neuf sites entre avril",
          "et juillet, par deux équipes.", "Le protocole a été revu le 3 mai."]
DROITE = ["Résultats principaux.", "Le taux de conformité atteint", "92,4 % sur l'ensemble,",
          "avec un minimum de 81 %", "au site de Landerneau."]


def blank():
    return Image.new("L", (W, H), 255)


def lines(lst, fs=34, x=140, y=180, gap=64, font=F):
    im = blank()
    d, f = ImageDraw.Draw(im), ImageFont.truetype(font, fs)
    for i, s in enumerate(lst):
        d.text((x, y + i * gap), s, fill=0, font=f)
    return im


def table(rows):
    im = blank()
    d, f = ImageDraw.Draw(im), ImageFont.truetype(FS, 32)
    widths = [430, 260, 330, 300]
    for i, r in enumerate(rows):
        x = 120
        for j, v in enumerate(r):
            y0 = 220 + i * 86
            d.rectangle([x, y0, x + widths[j], y0 + 86], outline=0, width=3)
            d.text((x + 20, y0 + 22), v, fill=0, font=f)
            x += widths[j]
    return im


def columns(left, right):
    im = blank()
    d, f = ImageDraw.Draw(im), ImageFont.truetype(F, 34)
    for i, (a, b) in enumerate(zip(left, right)):
        d.text((110, 200 + i * 64), a, fill=0, font=f)
        d.text((880, 200 + i * 64), b, fill=0, font=f)
    return im


def noise(im, s, seed=7):
    a = np.asarray(im).astype(float) + np.random.default_rng(seed).normal(0, s, (im.size[1], im.size[0]))
    return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))


def photocopy(im):
    return noise(Image.eval(im.rotate(1.2, fillcolor=235), lambda v: 45 + v * 170 // 255), 28).filter(ImageFilter.GaussianBlur(0.8))


def pdf(name, pages):
    rgb = [p.convert("RGB") for p in pages]
    rgb[0].save(out / f"{name}.pdf", save_all=True, append_images=rgb[1:], resolution=200)


truth = {}
pdf("O1-propre", [lines(P1), lines(P2)]); truth["O1-propre"] = P1 + P2
pdf("O2-bruite", [noise(lines(P1), 45).filter(ImageFilter.GaussianBlur(1.3)), noise(lines(P2), 45, 8).filter(ImageFilter.GaussianBlur(1.3))])
truth["O2-bruite"] = P1 + P2
pdf("O3-tableau", [table(TAB)]); truth["O3-tableau"] = [" ".join(r) for r in TAB]
pdf("O4-colonnes", [columns(GAUCHE, DROITE)]); truth["O4-colonnes"] = GAUCHE + DROITE
pdf("O5-tableau-bruite-incline", [noise(table(TAB), 40).rotate(2.5, fillcolor=255).filter(ImageFilter.GaussianBlur(1.0))])
truth["O5-tableau-bruite-incline"] = [" ".join(r) for r in TAB]
pdf("O6-colonnes-photocopie", [photocopy(columns(GAUCHE, DROITE))]); truth["O6-colonnes-photocopie"] = GAUCHE + DROITE
json.dump(truth, open(out / "verite.json", "w"), ensure_ascii=False, indent=1)
print(len(truth), "documents")
