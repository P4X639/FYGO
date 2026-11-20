"""Mesure avant/après du traitement documentaire (V0.12) : chaque étape du parcours fonctionne-t-elle sur le corpus fictif ?

  python3 evals/doc_pipeline_measure.py --code RACINE_DU_CODE --corpus DOSSIER [--out FICHIER.json]

RACINE_DU_CODE : extraction du dépôt à mesurer (avant : `git archive b0c3132`, après : ce clone). Instance jetable : base
SQLite temporaire, faux serveur de modèles des tests (embeddings déterministes, pas de reclassement), convertisseurs réels
(~/upstream/venv-tools). Rien n'est écrit ailleurs que dans un dossier temporaire supprimé à la fin.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

# verdict attendu et mot qui doit figurer dans la raison (cause réelle, pas un refus par accident)
EXPECT = {
    "reglement-atelier.pdf": ("prêt", ""), "procedure-maintenance.docx": ("prêt", ""), "notes-reunion-2026-10.txt": ("prêt", ""),
    "guide-outillage.md": ("prêt", ""), "inventaire-outils.csv": ("prêt", ""), "budget-2026.xlsx": ("prêt", ""),
    "quantification-gguf.md": ("prêt", ""), "fournitures-hiver.txt": ("prêt", ""),
    "guide-outillage-copie.md": ("doublon", "même contenu"), "notes-reunion-2026-10-bis.txt": ("quasi-doublon", "ressemble"),
    "plan-atelier-scanne.pdf": ("sans texte", "scanné"), "rapport-annuel.docx": ("refusé", "piégée"),
    "modele-commande.docx": ("refusé", "macro"), "facture-fournisseur.pdf": ("refusé", "exécutable"),
    "tableau-trompeur.xlsx": ("refusé", "type réel"), "formulaire-actif.pdf": ("refusé", "actif"),
    "consignes-rangement.md": ("suspect", "injection"), "export-ancien-logiciel.txt": ("refusé", "illisible"),
}
QUESTIONS = {   # recherche de contrôle indépendante (formulée à la main) → document attendu
    "Combien de jours dure le prêt d'un outil portatif ?": "reglement-atelier.pdf",
    "Tous les combien faut-il graisser la scie à ruban ?": "procedure-maintenance",
    "Quel budget pour l'aspirateur cyclonique ?": "notes-reunion-2026-10.txt",
    "Quelle lame pour les panneaux mélaminés ?": "guide-outillage.md",
    "Quel est l'état de la ponceuse orbitale OUT-017 ?": "inventaire-outils.csv",
    "Montant des cotisations encaissées dans les recettes": "budget-2026.xlsx",
    "Quelle quantité d'huile de lin commander ?": "fournitures-hiver.txt",
}


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--code", required=True)
    a.add_argument("--corpus", required=True)
    a.add_argument("--out")
    args = a.parse_args()
    code = Path(args.code).resolve()
    sys.path.insert(0, str(code))
    from fygo.kbimport import KbImport
    from fygo.system import System
    from tests.fake import FakeLLM, make_cfg, tmpdir
    corpus = Path(args.corpus).resolve()
    tmp, fake = tmpdir(), FakeLLM(None)
    s = System(make_cfg(tmp.name, fake.url, ingest={"converter_python": os.path.expanduser("~/upstream/venv-tools/bin/python")}))
    s.knowledge.create("atelier", "Documents internes fictifs de l'Atelier de la Brume : règlement, maintenance, inventaire, budget, réunions")
    s.knowledge.create("inference-locale", "Documentation llama.cpp, quantification GGUF, inférence locale")
    tech = Path(tmp.name) / "llama-cpp.md"
    tech.write_text("# llama.cpp\n\nllama-server charge des modèles GGUF quantifiés (Q4_K_M, Q8_0) ; llama-quantize ; perplexité ; Vulkan, ROCm.\n" * 3)
    s.knowledge.add("inference-locale", tech)
    ki = KbImport(s)
    box = ki.inbox("atelier")
    for f in sorted((corpus / "lot1").iterdir()):
        shutil.copy(f, box / f.name)
    t0 = time.time()
    rep = ki.scan("atelier")
    scan_s = time.time() - t0
    rows, ok_v, ok_r = [], 0, 0
    for e in rep["elements"]:
        want, word = EXPECT[e["fichier"]]
        good_v = e["verdict"] == want
        good_r = good_v and (not word or word in (e.get("raison") or ""))
        ok_v += good_v
        ok_r += good_r
        rows.append({"fichier": e["fichier"], "attendu": want, "obtenu": e["verdict"], "verdict_ok": good_v, "cause_ok": good_r,
                     "raison": (e.get("raison") or "")[:160], "type_reel": e.get("type_reel"),
                     "proposition": (e.get("proposition") or {}).get("base"), "confiance": (e.get("proposition") or {}).get("confiance")})
    t0 = time.time()
    res = ki.apply("atelier")
    apply_s = time.time() - t0
    qc = [r for r in res["resultats"] if r.get("controle")]
    # second dépôt : même nom, contenu différent
    shutil.copy(corpus / "lot2" / "procedure-maintenance.docx", box / "procedure-maintenance.docx")
    v2 = next(e for e in ki.scan("atelier")["elements"] if e["fichier"] == "procedure-maintenance.docx")
    names_before = sorted(d["name"] for d in s.knowledge.documents("atelier"))
    accept = ("nouvelle version",) if v2["verdict"] == "nouvelle version" else ("homonyme",)
    try:
        r2 = ki.apply("atelier", accept=accept, only={"procedure-maintenance.docx"})
    except TypeError:
        r2 = ki.apply("atelier", accept=accept)
    names_after = sorted(d["name"] for d in s.knowledge.documents("atelier"))
    found = {}
    for q, doc in QUESTIONS.items():
        hits = s.knowledge.search(q, "atelier", k=5, rerank=False)["hits"]
        stem = doc.rsplit(".", 1)[0] if "." in doc else doc
        found[q] = next((i + 1 for i, h in enumerate(hits) if h["name"].startswith(stem)), None)
    out = {
        "code": str(code), "date": time.strftime("%Y-%m-%d %H:%M"),
        "verdicts_corrects": ok_v, "causes_correctes": ok_r, "fichiers": len(rows),
        "duree_analyse_s": round(scan_s, 2), "duree_indexation_s": round(apply_s, 2),
        "type_reel_rapporte": sum(1 for r in rows if r["type_reel"]), "proposition_de_base": sum(1 for r in rows if r["proposition"]),
        "proposition_inference_locale": next((r["proposition"] for r in rows if r["fichier"] == "quantification-gguf.md"), None),
        "controle_qualite": len(qc), "controle_conforme": sum(1 for r in qc if r["controle"]["verdict"] == "conforme"),
        "indexes": sum(1 for r in res["resultats"] if r.get("extraits") is not None),
        "version2": {"verdict": v2["verdict"], "raison": v2.get("raison", "")[:160], "avant": names_before, "apres": names_after,
                     "ancienne_conservee": "procedure-maintenance.docx" in names_after and len(names_after) == len(names_before) + 1},
        "recherche_questions": {"retrouves_top5": sum(1 for v in found.values() if v), "total": len(found), "rangs": found},
        "fichiers_detail": rows,
    }
    fake.close()
    tmp.cleanup()
    text = json.dumps(out, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text)
    print(json.dumps({k: v for k, v in out.items() if k != "fichiers_detail"}, ensure_ascii=False, indent=1))
    for r in rows:
        print(f"  {'ok ' if r['cause_ok'] else ('~  ' if r['verdict_ok'] else 'NON')} {r['fichier']:32} attendu {r['attendu']:15} obtenu {r['obtenu']:15} {r['raison'][:90]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
