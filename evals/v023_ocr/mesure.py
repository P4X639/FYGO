"""V0.23 — qualité de l'OCR expérimental (chat.documents.ocr, isolé par bwrap) sur un corpus de difficulté croissante.
Taux d'erreur caractère (CER) et mot (WER) contre la vérité terrain, après normalisation des espaces ; temps ; mémoire
maximale du processus OCR (getrusage des enfants, un processus mesuré par fichier). Usage :
  python3 evals/v023_ocr/mesure.py CORPUS SORTIE.json        (hors bac à sable : bwrap imbriqué)"""
import json, re, resource, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


norm = lambda t: re.sub(r"\s+", " ", t.replace("|", " ")).strip()   # noqa: E731


def un(path):
    """Mesure d'UN fichier dans un processus neuf (mémoire maximale de ses enfants = le processus OCR)."""
    sys.path.insert(0, str(ROOT))
    from fygo.system import System
    from chat import documents
    s = System()
    t0 = time.time()
    try:
        text, info = documents.ocr(Path(path), s.cfg, s.guardian)
        err = None
    except Exception as e:
        text, info, err = "", {}, str(e)[:300]
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    print(json.dumps({"texte": text, "info": info, "erreur": err, "duree_s": round(time.time() - t0, 2), "rss_mio": round(rss)},
                     ensure_ascii=False))


def main(corpus, sortie):
    truth = json.load(open(Path(corpus) / "verite.json"))
    res = []
    for f in sorted(Path(corpus).iterdir()):
        if f.stem not in truth:
            continue
        r = json.loads(subprocess.run([sys.executable, __file__, "--un", str(f)], capture_output=True, text=True,
                                      cwd=ROOT).stdout.strip().splitlines()[-1])
        body = re.sub(r"^\(Texte obtenu.*$|^\[Page \d+\]$", "", r["texte"], flags=re.M)
        ref, hyp = norm(" ".join(truth[f.stem])), norm(body)
        cer = lev(ref, hyp) / max(1, len(ref))
        wer = lev(ref.split(), hyp.split()) / max(1, len(ref.split()))
        res.append({"fichier": f.name, "cer": round(cer, 4), "wer": round(wer, 4), "confiance": r["info"].get("confiance"),
                    "pages": r["info"].get("pages"), "duree_s": r["duree_s"], "rss_mio": r["rss_mio"], "erreur": r["erreur"],
                    "texte": body.strip()})
        print(f"{f.name:28} CER {cer:6.1%}  WER {wer:6.1%}  conf {r['info'].get('confiance')}  {r['duree_s']:5.1f} s  {r['rss_mio']} Mio"
              + (f"  ERREUR {r['erreur']}" if r["erreur"] else ""))
    json.dump({"date": time.strftime("%Y-%m-%d %H:%M"), "resultats": res}, open(sortie, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    un(sys.argv[2]) if sys.argv[1] == "--un" else main(sys.argv[1], sys.argv[2])
