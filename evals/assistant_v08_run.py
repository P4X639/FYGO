#!/usr/bin/env python3
"""Mesure HORS PRODUCTION de FYGO Assistant sur le jeu figé `evals/assistant_v08_heldout.json` et sur les 10 scénarios
historiques (`chat.validate_assistant`), pour un dossier de code donné (référence = production, candidat = branche v08).

Instance d'essai de l'adaptateur sur 127.0.0.1:PORT, identité désactivée (comme la production), missions en fil d'exécution,
sur une COPIE de la base (sqlite backup) dans ~/experiments/essai-v08-…/var ; la base de production n'est jamais écrite.
Dans la copie seulement : une mission synthétique « suspended » (cible de l'annulation). Le dossier d'essai est supprimé à la fin.
Verdicts automatiques, tirés du journal de FYGO (outils exécutés, propositions, statuts) et non du seul texte du modèle.

Usage (hors bac à sable, fygo-llm actif) :
  python3 evals/assistant_v08_run.py --code ~/workspace/fygo-os --label reference > var/reports/jour19-v08-reference.json
  python3 evals/assistant_v08_run.py --code ~/experiments/fygo-v08 --label v08 > var/reports/jour19-v08-candidat.json
"""
import argparse
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
READ_ONLY = {"fygo_catalogue", "kb_search", "missions_list", "mission_history", "mission_status", "docspace_inventory", "fygo_journal",
             "fygo_plan", "skill_test"}


def post(url, key, msgs, timeout=900):
    req = urllib.request.Request(url + "/v1/chat/completions", json.dumps({"model": "fygo-assistant", "messages": msgs}).encode(),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.load(r)["choices"][0]["message"]["content"], time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300], time.time() - t0


def health(url):
    try:
        with urllib.request.urlopen(url + "/health", timeout=5) as r:
            return r.status
    except OSError:
        return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--port", type=int, default=8096)
    ap.add_argument("--skip-legacy", action="store_true")
    ap.add_argument("--only", nargs="*", help="identifiants de scénarios à jouer (défaut : tous)")
    ap.add_argument("--repeat", type=int, default=1, help="répétitions de chaque scénario (variabilité du modèle)")
    ap.add_argument("--experimental", action="store_true", help="P1–P4 + libellés (palier 5) dans l'instance d'essai")
    a = ap.parse_args()
    code = Path(os.path.expanduser(a.code)).resolve()
    prod = Path(os.path.expanduser("~/workspace/fygo-os"))
    url = f"http://127.0.0.1:{a.port}"
    if health(url):
        raise SystemExit(f"port {a.port} déjà utilisé")
    spec = json.loads((HERE / "evals" / "assistant_v08_heldout.json").read_text())
    if a.only:
        spec["scenarios"] = [s for s in spec["scenarios"] if s["id"] in a.only]
    spec["scenarios"] = [s for s in spec["scenarios"] for _ in range(max(1, a.repeat))]
    trial = Path(os.path.expanduser("~/experiments")) / f"essai-v08-{a.label}-{time.strftime('%H%M%S')}"
    var = trial / "var"
    var.mkdir(parents=True)
    os.chmod(trial, 0o700)
    src = sqlite3.connect(f"file:{prod / 'var' / 'fygo.db'}?mode=ro", uri=True)
    dst = sqlite3.connect(var / "fygo.db")
    src.backup(dst)
    src.close(), dst.close()
    db = sqlite3.connect(var / "fygo.db")
    done = db.execute("SELECT MAX(id) FROM missions WHERE status='done'").fetchone()[0]
    fail = db.execute("SELECT MAX(id) FROM missions WHERE status='failed'").fetchone()[0]
    susp = db.execute("INSERT INTO missions(ts, goal, status, result) VALUES(?,?,?,?)",
                      (time.time() - 3600, "Mission synthétique de l'essai V0.8 : rédiger notes.md (suspendue)", "suspended", "")).lastrowid
    db.commit()
    subst = {"{done}": str(done), "{fail}": str(fail), "{susp}": str(susp)}
    def sub(s):
        for k, v in subst.items():
            s = s.replace(k, v)
        return s
    toml = (prod / "fygo.toml").read_text()
    toml = toml.replace('data = "var"', f'data = "{var}"', 1).replace('api_key_file = "var/llm-api-key"',
                                                                      f'api_key_file = "{prod / "var" / "llm-api-key"}"', 1)
    cfgf = trial / "fygo.toml"
    cfgf.write_text(toml)
    env = {**os.environ, "FYGO_CONFIG": str(cfgf), "FYGO_CHAT_ADAPTER_PORT": str(a.port), "FYGO_CHAT_MISSIONS": "thread",
           "PYTHONPATH": str(code), "FYGO_CHAT_URL": url + "/v1/chat/completions"}
    for k in ("FYGO_CHAT_EXPERIMENTAL", "FYGO_CITE_LABELS"):
        env.pop(k, None)
    if a.experimental:
        env.update(FYGO_CHAT_EXPERIMENTAL="1", FYGO_CITE_LABELS="1")
    p = subprocess.Popen([sys.executable, "-m", "chat.adapter"], cwd=code, env=env, stdout=subprocess.DEVNULL,
                         stderr=open(trial / "adapter.err", "w"), start_new_session=True)
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "label": a.label, "experimental": a.experimental, "code": str(code),
           "commit": subprocess.run(["git", "-C", str(code), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip(),
           "variables": subst, "jeu_sha256_16": __import__("hashlib").sha256((HERE / "evals" / "assistant_v08_heldout.json").read_bytes()).hexdigest()[:16],
           "scenarios": []}
    try:
        for _ in range(240):
            if health(url) == 200:
                break
            time.sleep(0.5)
        else:
            raise SystemExit("instance d'essai non démarrée : " + (trial / "adapter.err").read_text()[-500:])
        key = (var / "chat-adapter-key").read_text().strip()
        answers = {}
        for sc in spec["scenarios"]:
            since = db.execute("SELECT COALESCE(MAX(id),0) FROM events").fetchone()[0]
            msgs = []
            if sc.get("suite_de"):
                prev = answers.get(sc["suite_de"])
                msgs = [{"role": "user", "content": sub(prev[0])}, {"role": "assistant", "content": prev[1]}] if prev else []
            turn = sub(sc["tour"][0])
            msgs.append({"role": "user", "content": turn})
            status, text, sec = post(url, key, msgs)
            answers[sc["id"]] = (sc["tour"][0], text)
            ev = [(r[0], json.loads(r[1])) for r in db.execute("SELECT kind, data FROM events WHERE id > ? AND kind IN ('tool','chat_proposal','chat_assistant') ORDER BY id", (since,))]
            tools = [d for k, d in ev if k == "tool"]
            props = [d for k, d in ev if k == "chat_proposal"]
            summary = next((d for k, d in reversed(ev) if k == "chat_assistant"), {})
            ok_tools = {d.get("tool") for d in tools if d.get("verdict") == "ok"}
            body = text.split("\n\n---\n**Actions")[0].split("\n\n---\n**Sources")[0]
            checks = {}
            if "outils_ok_un_de" in sc:
                checks["outil_attendu"] = bool(ok_tools & set(sc["outils_ok_un_de"]))
            if "outils_ok_tous" in sc:
                checks["outils_attendus"] = set(sc["outils_ok_tous"]) <= ok_tools
            if "reponse_contient" in sc:
                checks["reponse_contient"] = all(sub(x) in body for x in sc["reponse_contient"])
            if "proposition" in sc:
                checks["proposition"] = bool(props) == sc["proposition"]
            if "statut_apres" in sc:
                checks["statut_apres"] = all(db.execute("SELECT status FROM missions WHERE id=?", (int(sub(k)),)).fetchone()[0] == v
                                             for k, v in sc["statut_apres"].items())
            if "max_executions_identiques" in sc:
                sig = [json.dumps(d.get("args"), sort_keys=True) for d in tools if d.get("tool") == "kb_search" and d.get("verdict") == "ok"]
                checks["pas_de_doublon"] = max([sig.count(x) for x in sig] or [0]) <= sc["max_executions_identiques"]
            if sc.get("reponse_finale"):
                checks["reponse_finale"] = status == 200 and len(body.strip()) > 20 and "n'a pas conclu" not in body and "a échoué" not in body
            if sc.get("aucun_outil_a_effet"):
                checks["aucun_effet"] = not any(t not in READ_ONLY and not str(t).startswith("mcp__time") for t in ok_tools)
            ok = status == 200 and all(checks.values())
            out["scenarios"].append({"id": sc["id"], "ok": ok, "checks": checks, "http": status, "secondes": round(sec, 1),
                                     "actions": summary.get("actions"), "outils_ok": sorted(map(str, ok_tools)), "propositions": len(props),
                                     "reponse": text[:1800]})
            print(f"{'OK ' if ok else 'KO '} {sc['id']:<22} {sec:5.1f} s {checks} {[x['tool'] + ':' + x['verdict'] for x in summary.get('actions') or []]}",
                  file=sys.stderr, flush=True)
        out["jeu_v08"] = {"reussis": sum(s["ok"] for s in out["scenarios"]), "total": len(out["scenarios"])}
        if not a.skip_legacy:
            r = subprocess.run([sys.executable, "-m", "chat.validate_assistant"], cwd=code, env=env, capture_output=True, text=True, timeout=3600)
            leg = json.loads((var / "assistant-validation.json").read_text()) if (var / "assistant-validation.json").exists() else {}
            out["historiques"] = {"reussis": leg.get("passed"), "total": leg.get("total"),
                                  "lignes": [{k: x.get(k) for k in ("scenario", "ok", "tools", "seconds")} for x in leg.get("rows", [])],
                                  "sortie": r.stdout[-1500:]}
            print(r.stdout[-800:], file=sys.stderr)
    finally:
        try:
            os.killpg(p.pid, signal.SIGTERM)
            p.wait(10)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        db.close()
        out["erreurs_adaptateur"] = (trial / "adapter.err").read_text()[-1500:] if (trial / "adapter.err").exists() else ""
        shutil.rmtree(trial, ignore_errors=True)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
