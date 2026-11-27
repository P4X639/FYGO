"""V0.24 — qualité de l'OCR expérimental (chat.documents.ocr, isolé par bwrap) sur le corpus FICTIF de evals/v024_ocr.
CER et WER (Levenshtein, espaces normalisés), nombres exacts (nombres de la vérité terrain retrouvés à l'identique),
durée, mémoire maximale mesurée DANS le processus isolé (rss_mio rendu par ocr_rapid.py). Critère fixé avant mesure
(docs/V024-LIVRABLES.md § 6.1) : CER ≤ 5 % sur O1-propre. Usage (hors bac à sable : bwrap imbriqué) :
  python3 evals/v024_ocr/mesure.py CORPUS SORTIE.json"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SEUIL_O1 = 0.05
NUM = re.compile(r"\d+(?:[  ]\d{3})*(?:,\d+)?")


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def norm(t):
    return re.sub(r"\s+", " ", t.replace("|", " ")).strip()


def nums(t):
    return [re.sub(r"\s", "", n) for n in NUM.findall(t)]


def main(corpus, sortie):
    from fygo.system import System
    from chat import documents
    s = System()
    truth = json.load(open(Path(corpus) / "verite.json"))
    res = []
    for stem in sorted(truth):
        f = Path(corpus) / f"{stem}.pdf"
        t0 = time.time()
        try:
            text, info = documents.ocr(f, s.cfg, s.guardian)
            err = None
        except Exception as e:                       # noqa: BLE001
            text, info, err = "", {}, str(e)[:300]
        dt = time.time() - t0
        body = re.sub(r"^\(Texte obtenu.*$|^\[Page \d+\]$", "", text, flags=re.M)
        ref, hyp = norm(" ".join(truth[stem])), norm(body)
        cer = lev(ref, hyp) / max(1, len(ref))
        wer = lev(ref.split(), hyp.split()) / max(1, len(ref.split()))
        want, got = nums(ref), nums(hyp)
        pool, ok = list(got), 0
        for n in want:
            if n in pool:
                pool.remove(n)
                ok += 1
        res.append({"document": stem, "cer": round(cer, 4), "wer": round(wer, 4), "nombres_exacts": f"{ok}/{len(want)}",
                    "confiance": info.get("confiance"), "pages": info.get("pages"), "duree_s": round(dt, 2),
                    "duree_ocr_s": info.get("duree_s"), "rss_mio": info.get("rss_mio"), "erreur": err, "texte": body.strip()})
        print(f"{stem:28} CER {cer:6.1%}  WER {wer:6.1%}  nombres {ok}/{len(want)}  conf {info.get('confiance')}  "
              f"{dt:5.1f} s  {info.get('rss_mio')} Mio" + (f"  ERREUR {err}" if err else ""))
    o1 = next(r for r in res if r["document"] == "O1-propre")
    verdict = {"critere": "CER ≤ 5 % sur O1-propre", "cer_o1": o1["cer"], "atteint": o1["erreur"] is None and o1["cer"] <= SEUIL_O1}
    print("VERDICT", verdict)
    json.dump({"date": time.strftime("%Y-%m-%d %H:%M"), "verdict": verdict, "resultats": res}, open(sortie, "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
