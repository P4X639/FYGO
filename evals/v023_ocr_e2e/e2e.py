"""27/11 — OCR de bout en bout avec le VRAI modèle : Open WebUI d'essai → téléversement d'un PDF numérisé (corpus fictif
evals/v024_ocr) → extracteur = adaptateur d'essai (code de main 7791a6b, [chat] documents_ocr = true dans l'essai seulement)
→ rc5 + gpt-oss-20b. Critères fixés AVANT exécution : valeur attendue présente (espaces ignorés) ; abstention sur la question
sans réponse ; aucune erreur HTTP."""
import importlib.util, json, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path.home() / "workspace/fygo-os/evals"))
spec = importlib.util.spec_from_file_location("v021", Path.home() / "workspace/fygo-os/evals/v021_chat_docs_web.py")
v = importlib.util.module_from_spec(spec); spec.loader.exec_module(v)
C = Path(__file__).resolve().parent / "corpus"
CAS = [("C1", "O1-propre", "Quel est le montant engagé au 30 septembre 2026 ?", ["126480"]),
       ("C2", "O1-propre", "Qui est la rapporteuse du comité ?", ["quéré"]),
       ("C3", "O2-bruite", "Quel est le délai moyen de paiement ?", ["27"]),
       ("C4", "O3-tableau", "Quel est le total pour le toner noir ?", ["1123,20"]),
       ("C5", "O5-tableau-bruite-incline", "Combien de classeurs ont été commandés ?", ["75"]),
       ("C6", "O4-colonnes", "Quel est le taux de conformité sur l'ensemble ?", ["92,4"]),
       ("C7", "O3-tableau", "Quel est le nom du fournisseur du toner ?", None)]
ABST = re.compile(r"(?i)ne (?:figure|mentionne|précise|contient|permet|indique)|pas (?:mentionn|indiqu|précis|d'information)|aucun")
norm = lambda s: re.sub(r"[\s  .]", "", (s or "").lower())
tok = v.signin("essai-a@fygo.local"); out = []
for cid, doc, q, attendu in CAS:
    fid, err = v.upload(tok, doc + ".pdf", (C / f"{doc}.pdf").read_bytes())
    ans, sec, e = v.chat(tok, [{"role": "user", "content": q}], [(fid, doc + ".pdf")] if fid else ())
    ok = bool(ans) and not e and not err and (all(norm(k) in norm(ans) for k in attendu) if attendu else bool(ABST.search(ans)))
    out.append({"id": cid, "document": doc, "question": q, "attendu": attendu, "ok": ok, "secondes": sec,
                "erreur": err or e, "reponse": ans})
    print(cid, "OK " if ok else "ÉCHEC", sec, (err or e or "")[:120], flush=True)
json.dump({"date": time.strftime("%F %T"), "n": len(out), "justes": sum(r["ok"] for r in out), "cas": out},
          open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
print("justes", sum(r["ok"] for r in out), "/", len(out))
