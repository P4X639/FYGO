"""Lot D — banc reproductible sur le serveur d'inférence déjà en service (aucun nouveau moteur, aucun téléchargement).

Mesures : latence au premier jeton (flux), débit de génération et de lecture du prompt (minutages de llama-server),
mémoire GPU (sysfs) et mémoire système (/proc/meminfo) avant / pendant / après, charge CPU, qualité sur les questions
à vérification automatique de evals/core.json, fidélité RAG sur evals/rag_demo.json (réponse attendue et renvois
valides), stabilité (écart entre répétitions, erreurs). Conditions et résultats bruts conservés dans var/intel.db.
Refusé si une mission, une génération ou un autre banc utilise le modèle.
"""
from __future__ import annotations

import json
import re
import statistics
import threading
import time
from pathlib import Path

from .. import llm
from ..config import ROOT

PROMPTS = [
    ("court", "Explique en trois phrases ce qu'est la quantification d'un modèle de langage."),
    ("long", "Rédige un paragraphe d'environ 250 mots sur les avantages et les limites de l'inférence locale des modèles de langage."),
]


def mem() -> dict:
    from ..compute import _vram_used
    m = {l.split(":")[0]: int(l.split()[1]) for l in Path("/proc/meminfo").read_text().splitlines() if ":" in l}
    return {"gpu_gio": round(_vram_used() / 2**30, 2), "ram_dispo_gio": round(m["MemAvailable"] / 2**20, 2),
            "charge_1min": float(Path("/proc/loadavg").read_text().split()[0])}


class Sampler(threading.Thread):
    """Pics de mémoire GPU et minimum de mémoire disponible pendant la mesure (une lecture toutes les 0,5 s)."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop, self.peak_gpu, self.min_ram, self.max_load = threading.Event(), 0.0, 1e9, 0.0

    def run(self):
        while not self.stop.is_set():
            try:
                m = mem()
                self.peak_gpu, self.min_ram = max(self.peak_gpu, m["gpu_gio"]), min(self.min_ram, m["ram_dispo_gio"])
                self.max_load = max(self.max_load, m["charge_1min"])
            except Exception:
                pass
            self.stop.wait(0.5)


def timed_stream(base: str, key: str | None, model: str, prompt: str, max_tokens: int = 1024) -> dict:
    """Une requête en flux : temps jusqu'au premier jeton (réflexion comprise), puis minutages rendus par llama-server."""
    t0, first, text, timings, usage = time.time(), None, [], {}, {}
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": max_tokens,
               "stream_options": {"include_usage": True}}
    for line in llm.stream(base, payload, key=key, timeout=600):
        if not line.startswith(b"data:") or line.strip() == b"data: [DONE]":
            continue
        try:
            d = json.loads(line[5:])
        except ValueError:
            continue
        delta = ((d.get("choices") or [{}])[0].get("delta") or {})
        if first is None and (delta.get("content") or delta.get("reasoning_content")):
            first = time.time() - t0
        text.append(delta.get("content") or "")
        timings = d.get("timings") or timings
        usage = d.get("usage") or usage
    return {"ttft_s": round(first, 3) if first else None, "total_s": round(time.time() - t0, 2), "texte": "".join(text),
            "gen_tps": timings.get("predicted_per_second"), "prompt_tps": timings.get("prompt_per_second"),
            "jetons": usage.get("completion_tokens") or timings.get("predicted_n")}


def quality_set(n: int = 6) -> list[dict]:
    qs = json.loads((ROOT / "evals" / "core.json").read_text())
    return [q for q in qs if (q.get("check") or {}).get("type") == "regex"][:n]


def run_bench(it, model: str | None = None, repeat: int = 3, label: str = "référence", reco_id: int | None = None,
              rag: int = 3, force: bool = False) -> dict:
    s = it.s
    why = it.busy()
    if why and not force:
        return {"etat": "refusé", "raisons": why}
    models = {n: m for n, m in s.cfg.models().items() if m.file and "chat" in (m.capabilities or [])}
    model = model or s.cfg.get("intel.bench_model", None) or next(iter(models))
    if model not in models:
        return {"etat": "refusé", "raisons": [f"modèle local inconnu : {model}"]}
    inv = it.db.one("SELECT id, sha, data FROM inventory ORDER BY id DESC LIMIT 1")
    eng = next((e for e in (inv["data"]["moteurs"] if inv else []) if e.get("peripheriques")), {})
    cond = {"modele": model, "fichier": models[model].file, "moteur": eng.get("nom"), "version_moteur": eng.get("version"),
            "inventaire": inv["sha"] if inv else None, "profil": __import__("fygo.compute", fromlist=["x"]).effective_profile(s.cfg), "repetitions": repeat,
            "temperature": 0, "occupation_au_depart": why, "avant": mem(), "debut": time.strftime("%Y-%m-%d %H:%M:%S")}
    bid = it.db.execute("INSERT INTO benches(ts, status, label, model, reco_id, conditions) VALUES(?,?,?,?,?,?)",
                        (time.time(), "en cours", label, model, reco_id, json.dumps(cond, ensure_ascii=False))).lastrowid
    base, key = s.cfg.endpoint(models[model].endpoint)
    raw, errors = [], []
    sampler = Sampler()
    sampler.start()
    try:
        timed_stream(base, key, model, "Bonjour.", 16)               # préchauffage : chargement éventuel du modèle, non compté
        for i in range(repeat):
            for name, p in PROMPTS:
                try:
                    r = timed_stream(base, key, model, p)
                    raw.append({"test": name, "essai": i + 1, **{k: v for k, v in r.items() if k != "texte"}, "extrait": r["texte"][:200]})
                except Exception as e:
                    errors.append(f"{name}#{i + 1}: {type(e).__name__}: {str(e)[:120]}")
        qual = []
        for q in quality_set():
            try:
                r = llm.chat(base, model, [{"role": "user", "content": q["prompt"]}], key=key, temperature=0, max_tokens=2048, timeout=600)
                ok = bool(re.search(q["check"]["pattern"], r["content"] or ""))
                qual.append({"id": q["id"], "categorie": q.get("category"), "ok": ok, "reponse": (r["content"] or "")[:160], "secondes": round(r["seconds"], 2)})
            except Exception as e:
                errors.append(f"qualité {q['id']}: {type(e).__name__}")
        ragres = []
        if rag:
            demo = json.loads((ROOT / "evals" / "rag_demo.json").read_text())[:rag]
            for q in demo:
                try:
                    a = s.knowledge.answer(q["q"], ["ia-recherche"], model=model)
                    keys_ok = all(re.search(k, a["answer"]) for k in q["keys"])
                    src_ok = any(q["doc"] in (s_["cite"] or "") for s_ in a["sources"])     # le document attendu est cité
                    ragres.append({"question": q["q"][:90], "reponse_attendue": keys_ok, "document_cite": src_ok,
                                   "renvois_valides": bool(a["cited"]) and not a["invalid_citations"],
                                   "generation_ms": a["timings"].get("generate_ms")})
                except Exception as e:
                    errors.append(f"rag: {type(e).__name__}: {str(e)[:100]}")
    finally:
        sampler.stop.set()
        sampler.join(2)
    after = mem()
    gen = [r["gen_tps"] for r in raw if r.get("gen_tps")]
    ttft = [r["ttft_s"] for r in raw if r.get("ttft_s")]
    ptps = [r["prompt_tps"] for r in raw if r.get("prompt_tps")]
    med = lambda x: round(statistics.median(x), 2) if x else None
    res = {"debit_generation_tps": med(gen), "debit_prompt_tps": med(ptps), "premier_jeton_s": med(ttft),
           "variation_debit_pct": round(100 * statistics.pstdev(gen) / statistics.mean(gen), 1) if len(gen) > 1 else None,
           "qualite": f"{sum(q['ok'] for q in qual)}/{len(qual)}" if qual else None,
           "rag_fidelite": f"{sum(r['reponse_attendue'] and r['renvois_valides'] for r in ragres)}/{len(ragres)}" if ragres else None,
           "rag_document_cite": f"{sum(r['document_cite'] for r in ragres)}/{len(ragres)}" if ragres else None,
           "gpu_pic_gio": round(sampler.peak_gpu, 2), "ram_dispo_min_gio": round(sampler.min_ram, 2) if sampler.min_ram < 1e9 else None,
           "charge_max": sampler.max_load, "erreurs": len(errors), "nature": "mesure locale"}
    cond["apres"] = after
    status = "terminé" if not errors else ("partiel" if raw else "échec")
    it.db.execute("UPDATE benches SET ended=?, status=?, conditions=?, results=?, raw=? WHERE id=?",
                  (time.time(), status, json.dumps(cond, ensure_ascii=False), json.dumps(res, ensure_ascii=False),
                   json.dumps({"generation": raw, "qualite": qual, "rag": ragres, "erreurs": errors}, ensure_ascii=False), bid))
    if reco_id:
        it.db.execute("UPDATE recos SET measured=? WHERE id=?", (json.dumps({"banc": bid, **res}, ensure_ascii=False), reco_id))
    it.db.log("banc", {"id": bid, "modele": model, "etat": status})
    return {"id": bid, "etat": status, "resultats": res, "erreurs": errors[:10]}
