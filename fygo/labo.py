"""Laboratoire de modèles (V0.9, EXPÉRIMENTAL) — comparaison des modèles locaux à partir des MESURES ENREGISTRÉES.

Lecture seule. Aucune mesure n'est lancée d'ici : la page /labo et `GET /api/labo` relisent
- la base du noyau : tables `bench` (llama-bench), `model_scores` (qualité par catégorie), évènements `eval` ;
- la base de veille `intel.db` : bancs « complets » (`fygo intel bench`) ;
- les rapports `var/reports/` : concurrence (`jour19-concurrence*.json`), stabilité (`labo-stabilite-*.json`), journal du
  llama-server (`labo-journal-llm.json`), mémoire estimée par le routeur (`labo-memoire-routeur.json`) ;
- le plan de calcul `var/compute-plan.json` (fygo autotune).
Chaque chiffre porte sa source et sa date. Les deux derniers rapports sont produits par `fygo labo --collecte`
(lectures seules du journal systemd et de `GET /models`, aucune génération).

docs/LABO-MODELES.md.
"""
from __future__ import annotations

import json
import sqlite3
import statistics
import time
from pathlib import Path

GIB = 2**30


def _m(valeur, unite: str, source: str, date, n: int | None = None, dispersion: float | None = None, note: str = "") -> dict:
    d = {"valeur": valeur, "unite": unite, "source": source, "date": date}
    if n is not None:
        d["n"] = n
    if dispersion is not None:
        d["cv_pct"] = dispersion
    if note:
        d["note"] = note
    return d


def _ro(path: Path):
    if not path.exists():
        return None
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def _cv(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    if len(xs) < 2 or not statistics.mean(xs):
        return None
    return round(100 * statistics.pstdev(xs) / statistics.mean(xs), 1)


def _ts(s: str):
    try:
        return time.mktime(time.strptime(s[:19], "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return None


def payload(system) -> dict:
    cfg, store = system.cfg, system.store
    data = cfg.data_dir
    rep = data / "reports"
    models = {n: m for n, m in cfg.models().items() if not system.brain.remote(m) and m.file}
    out = {n: {"nom": n, "capacites": list(m.capabilities), "fichier": m.file, "contexte": m.ctx, "licence": m.license,
               "mesures": {}} for n, m in models.items()}

    def add(model, key, item):
        if model in out:
            out[model]["mesures"].setdefault(key, []).append(item)
    sources = []

    # 1. llama-bench (table bench) : débit pur du moteur, répété → dispersion entre mesures
    rows = store.rows("SELECT model, test, value, unit, ts, backend FROM bench ORDER BY ts")
    grp: dict = {}
    for r in rows:
        grp.setdefault((r["model"], r["test"]), []).append(r)
    for (model, test), rs in grp.items():
        vals = [r["value"] for r in rs]
        key = {"generation_p0_n128": "generation_tps", "prompt_p512_n0": "lecture_invite_tps"}.get(test)
        if key:
            add(model, key, _m(round(statistics.median(vals), 1), "t/s", f"llama-bench {test} ({rs[-1]['backend']}), table bench",
                               rs[-1]["ts"], len(vals), _cv(vals)))
    sources.append({"source": "table bench (llama-bench)", "lignes": len(rows)})

    # 2. qualité mesurée par catégorie (table model_scores)
    for r in store.rows("SELECT model, category, score, n, suite, ts FROM model_scores ORDER BY ts"):
        add(r["model"], "qualite", _m(round(r["score"], 3), f"score {r['category']}", f"évaluation {r['suite']} ({r['n']} tâches)", r["ts"], r["n"]))
    # durée des évaluations (évènements eval) : latence d'un usage agentique réel
    for r in store.rows("SELECT ts, data FROM events WHERE kind='eval' ORDER BY id"):
        d = json.loads(r["data"])
        if d.get("seconds") and d.get("n"):
            add(d.get("model"), "latence_tache_s", _m(round(d["seconds"] / d["n"], 1), "s par tâche", f"évaluation {d.get('suite')} ({d['n']} tâches)", r["ts"], d["n"]))

    # 3. bancs complets (intel.db)
    c = _ro(data / "intel.db")
    if c:
        try:
            for b in c.execute("SELECT * FROM benches WHERE status IN ('terminé','partiel') ORDER BY id"):
                res, cond = json.loads(b["results"] or "{}"), json.loads(b["conditions"] or "{}")
                src = f"banc n° {b['id']} « {b['label']} » ({cond.get('profil', '?')}, {cond.get('moteur', '?')} {cond.get('version_moteur', '')})".strip()
                stt = res.get("stats") or {}
                g = stt.get("generation_tps") or {}
                if res.get("debit_generation_tps"):
                    add(b["model"], "generation_tps", _m(res["debit_generation_tps"], "t/s", src, b["ts"], g.get("n"), g.get("cv_pct")))
                if res.get("premier_jeton_s"):
                    f = stt.get("premier_jeton_s") or {}
                    add(b["model"], "premier_jeton_s", _m(res["premier_jeton_s"], "s", src, b["ts"], f.get("n"), f.get("cv_pct")))
                if res.get("gpu_hausse_gio") is not None:
                    add(b["model"], "memoire_gio", _m(res["gpu_hausse_gio"], "Gio (hausse GPU pendant le banc)", src, b["ts"],
                                                      note=f"pic {res.get('gpu_pic_gio')} Gio"))
                for k, lib in (("qualite", "questions vérifiées"), ("rag_fidelite", "RAG fidélité"), ("aiguille", "aiguille long contexte")):
                    if res.get(k):
                        add(b["model"], "qualite", _m(res[k], lib, src, b["ts"]))
            sources.append({"source": "intel.db, table benches", "lignes": c.execute("SELECT COUNT(*) FROM benches").fetchone()[0]})
        finally:
            c.close()

    # 4. plan de calcul (fygo autotune)
    plan = _json(data / "compute-plan.json")
    if plan:
        when = _ts(plan.get("measured_at", ""))
        for n, p in (plan.get("models") or {}).items():
            if p.get("latency_s"):
                add(n, "latence_s", _m(p["latency_s"], "s (échange type)", f"fygo autotune ({p.get('backend')})", when))
            if p.get("peak_vram_gb"):
                add(n, "memoire_gio", _m(p["peak_vram_gb"], "Go (pic VRAM, autotune)", f"fygo autotune ({p.get('backend')})", when))
        sources.append({"source": "var/compute-plan.json", "date": when})

    # 5. concurrence (evals/concurrency_bench.py)
    conc = []
    for f in sorted(rep.glob("jour19-concurrence*.json")) + sorted(rep.glob("concurrence-*.json")):
        d = _json(f)
        if not d:
            continue
        when = _ts(d.get("date", ""))
        for n, m in (d.get("modeles") or {}).items():
            for lvl, v in (m.get("niveaux") or {}).items():
                s = v.get("synthese") or {}
                conc.append({"modele": n, "n": int(lvl), "premier_jeton_median_s": s.get("premier_jeton_median_s"),
                             "premier_jeton_max_s": s.get("premier_jeton_max_s"), "debit_agrege_tps": s.get("debit_agrege_median_tps"),
                             "debit_par_requete_tps": s.get("debit_par_requete_median_tps"), "erreurs": s.get("erreurs"),
                             "source": f.name, "date": when})
                if lvl == "1" and s.get("duree_requete_mediane_s"):
                    add(n, "latence_s", _m(s["duree_requete_mediane_s"], f"s ({d.get('max_tokens')} jetons, seul)", f.name, when))
        if d.get("mix"):
            s = d["mix"]["synthese"]
            conc.append({"modele": " + ".join(d["mix"]["modeles"]), "n": len(d["mix"]["modeles"]), "mix": True,
                         "premier_jeton_median_s": s.get("premier_jeton_median_s"), "premier_jeton_max_s": s.get("premier_jeton_max_s"),
                         "debit_agrege_tps": s.get("debit_agrege_median_tps"), "par_modele_tps": s.get("par_modele_tps"),
                         "erreurs": s.get("erreurs"), "source": f.name, "date": when})
        sources.append({"source": f"var/reports/{f.name}", "date": when})

    # 6. stabilité (bancs courts répétés)
    for f in sorted(rep.glob("labo-stabilite-*.json")):
        d = _json(f)
        if not d:
            continue
        for n, m in (d.get("modeles") or {}).items():
            if m.get("saute"):
                add(n, "stabilite", _m(None, "", f.name, d.get("ts"), note=m["saute"]))
                continue
            g, t = m.get("generation_tps") or {}, m.get("premier_jeton_s") or {}
            add(n, "generation_tps", _m(g.get("mediane"), "t/s", f"{f.name} ({d.get('max_tokens')} jetons)", d.get("ts"), g.get("n"), g.get("cv_pct")))
            add(n, "premier_jeton_s", _m(t.get("mediane"), "s", f.name, d.get("ts"), t.get("n"), t.get("cv_pct")))
            add(n, "stabilite", _m(g.get("cv_pct"), "% (CV du débit)", f"{f.name}, {g.get('n')} répétitions", d.get("ts"), g.get("n"),
                                   note=f"débit {g.get('min')}–{g.get('max')} t/s ; premier jeton {t.get('min')}–{t.get('max')} s"))
        sources.append({"source": f"var/reports/{f.name}", "date": d.get("ts")})

    # 7. journal du llama-server (production réelle)
    j = _json(rep / "labo-journal-llm.json")
    if j:
        src = "journal du llama-server de production"
        for n, m in (j.get("modeles") or {}).items():
            for key, field, unit in (("generation_tps", "generation_tps", "t/s"), ("lecture_invite_tps", "lecture_invite_tps", "t/s"),
                                     ("chargement_s", "chargement_s", "s"), ("reveil_s", "reveil_s", "s (sortie de veille)")):
                s = m.get(field)
                if s:
                    add(n, key, _m(s["mediane"], unit, f"{src} (p10 {s['p10']} – p90 {s['p90']})", j.get("date"), s["n"], s.get("cv_pct")))
            g = m.get("generation_tps")
            if g:
                add(n, "stabilite", _m(g.get("cv_pct"), "% (CV du débit, requêtes réelles)", src, j.get("date"), g["n"],
                                       note=f"p10 {g['p10']} – p90 {g['p90']} t/s"))
            add(n, "exploitation", _m(m.get("requetes"), "requêtes", src, j.get("date"),
                                      note=f"{m.get('veilles', 0)} mises en veille, {m.get('evictions', 0)} évictions"))
        sources.append({"source": "var/reports/labo-journal-llm.json", "date": j.get("date"), "periode": j.get("periode")})

    # 8. mémoire estimée par le routeur llama-server (GET /models, champ memory)
    r = _json(rep / "labo-memoire-routeur.json")
    if r:
        for n, m in (r.get("modeles") or {}).items():
            if m.get("gpu_gio") is not None:
                add(n, "memoire_gio", _m(m["gpu_gio"], f"Gio GPU (contexte {m.get('n_ctx')})", "routeur llama-server, GET /models (memory)",
                                         r.get("date"), note=f"hôte {m.get('hote_gio')} Gio ; état {m.get('etat')}"))
        sources.append({"source": "var/reports/labo-memoire-routeur.json", "date": r.get("date")})

    for v in out.values():
        for lst in v["mesures"].values():
            lst.sort(key=lambda x: -(x.get("date") or 0))
    absent = {n: [k for k in ("generation_tps", "premier_jeton_s", "memoire_gio", "latence_s", "qualite", "stabilite", "chargement_s")
                  if k not in v["mesures"]] for n, v in out.items()}
    return {"genere": time.time(), "lecture_seule": True, "modeles": list(out.values()), "concurrence": conc,
            "sources": sources, "mesures_absentes": {k: v for k, v in absent.items() if v},
            "regle": "toute recommandation de modèle renvoie à une mesure locale datée et reproductible ; aucune mesure n'est lancée par cette page"}


def router_memory(cfg, timeout: float = 3.0) -> dict:
    """Mémoire par modèle telle que l'estime le routeur llama-server (GET /models, champ memory) : aucune génération."""
    import urllib.request
    base, key = cfg.endpoint("local")
    root = base.rstrip("/").removesuffix("/v1")
    req = urllib.request.Request(root + "/models", headers={"Authorization": f"Bearer {key}"} if key else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    out = {}
    for m in d.get("data", []):
        mem = m.get("memory") or {}
        eff = mem.get("effective") or mem.get("max") or {}
        dev = sum((x.get("model", 0) + x.get("context", 0) + x.get("compute", 0)) for x in eff.get("devices", []) if x.get("kind") == "device")
        host = sum((x.get("model", 0) + x.get("context", 0) + x.get("compute", 0)) for x in eff.get("devices", []) if x.get("kind") == "host")
        out[m["id"]] = {"etat": (m.get("status") or {}).get("value"), "estimation": mem.get("status"),
                        "base": "effective" if mem.get("effective") else "max", "n_ctx": eff.get("n_ctx"),
                        "gpu_gio": round(dev / GIB, 2) if dev else None, "hote_gio": round(host / GIB, 2) if host else None}
    return {"date": time.time(), "source": "GET /models du llama-server (lecture seule)", "modeles": out}


def collect(system, since: str = "14 days ago") -> dict:
    """`fygo labo --collecte` : relit le journal du llama-server et la mémoire estimée par le routeur (aucune génération)."""
    from .llmjournal import collect as jcollect
    rep = system.cfg.data_dir / "reports"
    rep.mkdir(parents=True, exist_ok=True)
    res = {}
    try:
        j = jcollect(since)
        (rep / "labo-journal-llm.json").write_text(json.dumps(j, ensure_ascii=False, indent=1))
        res["journal"] = {"modeles": len(j["modeles"]), "periode": j["periode"]}
    except OSError as e:
        res["journal"] = {"erreur": str(e)[:200]}
    try:
        r = router_memory(system.cfg)
        (rep / "labo-memoire-routeur.json").write_text(json.dumps(r, ensure_ascii=False, indent=1))
        res["memoire"] = {"modeles": len(r["modeles"])}
    except Exception as e:                       # noqa: BLE001
        res["memoire"] = {"erreur": f"{type(e).__name__}: {str(e)[:150]}"}
    return res
