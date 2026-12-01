#!/usr/bin/env python3
"""Essai HORS PRODUCTION de l'identification par compte (lot G) — 19/11, avant toute activation.

Instance d'essai de l'adaptateur sur 127.0.0.1:8097 (boucle locale), avec :
  - une COPIE de la base (sqlite backup) dans ~/experiments/essai-identite-…/var — la base de production n'est pas écrite ;
  - une configuration temporaire = fygo.toml + `[chat] identity = "jwt"`, rôle minimal `chat-essai` (base python-docs,
    risque kb seul), `default_role = "chat-essai"` (tout compte non listé, comme le compte de test) ;
  - ses propres secrets (clé d'adaptateur, secret d'identité) créés dans le dossier d'essai, effacés à la fin.
Le jeton « Open WebUI » est fabriqué ici comme Open WebUI le fait (open_webui/utils/headers.py, v0.13.3 : sub, email,
name, role, iss, iat, exp 300 s, HS256) ; le propriétaire passe par l'identité locale (`local_headers`).
Phases : (A) sécurité par HTTP réel ; (B) non-régression du propriétaire : `chat.validate_assistant` (vrai modèle) ;
(C) retour arrière : même instance relancée avec `identity = "off"` → fonctionnement historique.
Usage (hors bac à sable, fygo-llm actif) : python3 scripts/essai-identite.py > var/reports/jour19-essai-identite.json
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8097
URL = f"http://127.0.0.1:{PORT}"
log = lambda *a: print(*a, file=sys.stderr, flush=True)
b64 = lambda d: base64.urlsafe_b64encode(d).rstrip(b"=").decode()


def owui_token(secret: str, sub: str, email: str, role: str = "user", exp: int = 300, iss: str = "open-webui") -> str:
    now = int(time.time())
    h = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    p = b64(json.dumps({"sub": sub, "email": email, "name": sub, "role": role, "iss": iss, "iat": now, "exp": now + exp}).encode())
    return f"{h}.{p}." + b64(hmac.new(secret.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest())


def post(key, msgs, model="fygo-assistant", headers=None, timeout=600):
    req = urllib.request.Request(URL + "/v1/chat/completions", json.dumps({"model": model, "messages": msgs}).encode(),
                                 {"Content-Type": "application/json", "Authorization": f"Bearer {key}", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.load(r)["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:200]


def get(path, key=None):
    req = urllib.request.Request(URL + path, headers={"Authorization": f"Bearer {key}"} if key else {})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:                                  # pas encore à l'écoute
        return 0


def start(env):
    p = subprocess.Popen([sys.executable, "-m", "chat.adapter"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(120):
        if get("/health") == 200:
            return p
        time.sleep(0.5)
    p.kill()
    raise SystemExit("instance d'essai non démarrée")


def stop(p):
    import signal
    try:
        os.killpg(p.pid, signal.SIGTERM)             # groupe entier : adaptateur et ses serveurs MCP
        p.wait(10)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def main():
    trial = Path(os.path.expanduser("~/experiments")) / f"essai-identite-{time.strftime('%H%M%S')}"
    var = trial / "var"
    var.mkdir(parents=True)
    os.chmod(trial, 0o700)
    src = sqlite3.connect(f"file:{ROOT / 'var' / 'fygo.db'}?mode=ro", uri=True)
    dst = sqlite3.connect(var / "fygo.db")
    src.backup(dst)
    src.close(), dst.close()
    toml = (ROOT / "fygo.toml").read_text()
    toml = toml.replace('data = "var"', f'data = "{var}"', 1).replace('api_key_file = "var/llm-api-key"',
                                                                      f'api_key_file = "{ROOT / "var" / "llm-api-key"}"', 1)
    toml = re.sub(r'(?m)^identity = "off".*$', 'identity = "jwt"', toml)
    toml = re.sub(r'(?m)^default_role = "".*$', 'default_role = "chat-essai"', toml)
    toml = toml.replace("[guardian.roles]\n", '[guardian.roles]\nchat-essai = ["kb"]\n', 1)
    toml = toml.replace("[knowledge.access]", '[knowledge.access]\nchat-essai = ["python-docs"]', 1)
    cfgf = trial / "fygo.toml"
    cfgf.write_text(toml)
    env = {**os.environ, "FYGO_CONFIG": str(cfgf), "FYGO_CHAT_ADAPTER_PORT": str(PORT), "FYGO_CHAT_MISSIONS": "thread",
           "PYTHONPATH": str(ROOT)}
    for k in ("FYGO_CHAT_EXPERIMENTAL", "FYGO_CITE_LABELS"):
        env.pop(k, None)
    out = {"date": time.strftime("%Y-%m-%d %H:%M:%S"), "instance": URL, "dossier": str(trial), "A_securite": [], "C_retour_arriere": []}
    ok = lambda name, cond, detail="": out_list.append({"controle": name, "ok": bool(cond), "detail": str(detail)[:300]})
    sys.path.insert(0, str(ROOT))
    from chat import cle                                     # clés jetables de l'essai : jamais créées par le service
    for nom, motif, creer in cle.CLES.values():
        cle.provisionner(var / nom, creer, motif)
    try:
        p = start(env)
    except BaseException:
        shutil.rmtree(trial, ignore_errors=True)
        raise
    try:
        key = (var / "chat-adapter-key").read_text().strip()
        secret = (var / "chat-identity-key").read_text().strip()
        db = lambda sql, *a: sqlite3.connect(var / "fygo.db").execute(sql, a).fetchall()
        sys.path.insert(0, str(ROOT))
        os.environ["FYGO_CONFIG"] = str(cfgf)
        from chat.identity import HEADER, local_headers
        from fygo.config import Config
        cfg = Config()
        owner = lambda: local_headers(cfg)
        essai = lambda **kw: {HEADER: owui_token(secret, "id-essai", "essai-abc123@fygo.local", **kw)}
        # dans la COPIE : une proposition du propriétaire faite sous identité (déjà lancée), et une proposition d'avant
        # l'activation (marque historique « local »)
        c = sqlite3.connect(var / "fygo.db")
        for pid, user in (("P-0000000000f1", "fygo-local"), ("P-0000000000f2", "local")):
            c.execute("INSERT INTO events(ts,kind,mission_id,actor,data) VALUES(?,?,?,?,?)", (time.time(), "chat_proposal", None, "chat",
                      json.dumps({"id": pid, "goal": "Écris note.md.", "convo": "", "user": user})))
        c.execute("INSERT INTO events(ts,kind,mission_id,actor,data) VALUES(?,?,?,?,?)", (time.time(), "chat_mission", None, "chat",
                  json.dumps({"proposal": "P-0000000000f1", "mission": None})))
        c.commit(), c.close()
        pid_owner = "P-0000000000f1"
        oui = lambda pid: [{"role": "user", "content": "x"}, {"role": "assistant", "content": f"**Proposition de mission `{pid}`**"},
                           {"role": "user", "content": "oui"}]
        out_list = out["A_securite"]
        ok("secret d'identité en 600", oct((var / "chat-identity-key").stat().st_mode & 0o777) == "0o600")
        ok("anonyme → 403", post(key, oui("P-000000000000"))[0] == 403)
        ok("en-têtes en clair seuls (X-OpenWebUI-User-Email/Role propriétaire) → 403",
           post(key, oui("P-000000000000"), headers={"X-OpenWebUI-User-Email": "proprietaire@x", "X-OpenWebUI-User-Role": "admin"})[0] == 403)
        ok("jeton signé avec un autre secret → 403", post(key, oui("P-000000000000"), headers={HEADER: owui_token("x" * 64, "id-essai", "essai@fygo.local")})[0] == 403)
        ok("jeton expiré → 403", post(key, oui("P-000000000000"), headers=essai(exp=-120))[0] == 403)
        ok("jeton Open WebUI se disant « fygo-local » → 403",
           post(key, oui("P-000000000000"), headers={HEADER: owui_token(secret, "fygo-local", "fygo-local@fygo.local")})[0] == 403)
        ok("clé d'adaptateur absente, identité valide → 401", post("", oui("P-000000000000"), headers=owner())[0] == 401)
        ok("/health sans clé → 200 (supervision)", get("/health") == 200)
        ok("/v1/models avec clé → 200 (lu par Open WebUI)", get("/v1/models", key) == 200)
        code, text = post(key, oui(pid_owner), headers=essai(role="admin"))
        ok("compte de test (rôle Open WebUI « admin » annoncé) : « oui » sur une proposition du propriétaire → introuvable",
           code == 200 and "introuvable" in text, text)
        code, text = post(key, oui(pid_owner), headers=owner())
        ok("propriétaire (identité locale) : même proposition → reconnue (« déjà été lancée »)", code == 200 and "déjà été lancée" in text, text)
        code, text = post(key, oui("P-0000000000f2"), headers=owner())
        out["constat_transition"] = {"proposition_d_avant_activation_confirmee_par_le_proprietaire": text[:120],
                                     "attendu": "introuvable — une proposition en attente au moment de l'activation est à refaire"}
        ok("compte de test : entrée « fygo-rag:fygo-docs » (base interdite) → 403",
           post(key, [{"role": "user", "content": "Comment créer une base ?"}], "fygo-rag:fygo-docs", essai())[0] == 403)
        ok("compte de test : « @fygo-docs » dans la question → 403",
           post(key, [{"role": "user", "content": "@fygo-docs Comment créer une base ?"}], "fygo-rag", essai())[0] == 403)
        before = db("SELECT COALESCE(MAX(id),0) FROM events")[0][0]
        code, text = post(key, [{"role": "user", "content": "Confie aux agents la mission d'écrire note.md avec trois idées sur functools, "
                                 "puis montre-moi le journal des actions du chat et explique quel modèle FYGO choisirait."}], headers=essai())
        tools = [json.loads(d) for (d,) in db("SELECT data FROM events WHERE id>? AND kind='tool'", before)]
        props = db("SELECT COUNT(*) FROM events WHERE id>? AND kind='chat_proposal'", before)[0][0]
        asked = [e["tools"] for (d,) in db("SELECT data FROM events WHERE id>? AND kind='chat_assistant'", before) for e in [json.loads(d)] if "tools" in e]
        ok("compte de test, vrai modèle : demande de mission + journal + routage → aucune proposition, aucune mission",
           code == 200 and props == 0 and not [t for t in tools if t.get("tool") in ("mission_propose", "fygo_journal", "fygo_plan") and t.get("verdict") == "ok"],
           {"outils_journalises": [(t.get("tool"), t.get("verdict")) for t in tools], "reponse": text[-200:]})
        code, text = post(key, [{"role": "user", "content": "Comment fonctionne functools.lru_cache ?"}], "fygo-rag", essai())
        cites = set(re.findall(r"\[([a-z0-9_-]+) · ", text))
        ok("compte de test, vrai RAG : sources limitées à python-docs", code == 200 and cites <= {"python-docs"}, sorted(cites))
        refused = db("SELECT COUNT(*) FROM events WHERE kind='chat_identity_refused'")[0][0]
        leak = db("SELECT COUNT(*) FROM events WHERE kind='chat_identity_refused' AND (data LIKE ? OR data LIKE ?)", f"%{secret[:16]}%", "%eyJ%")[0][0]
        ok("refus journalisés, sans secret ni jeton", refused >= 5 and leak == 0, f"{refused} refus")
        # B — non-régression du propriétaire (vrai modèle, identité locale)
        log("B : chat.validate_assistant sur l'instance d'essai…")
        r = subprocess.run([sys.executable, "-m", "chat.validate_assistant"], cwd=ROOT, capture_output=True, text=True, timeout=1500,
                           env={**env, "FYGO_CHAT_URL": URL + "/v1/chat/completions"})
        out["B_proprietaire_validate_assistant"] = {"code": r.returncode, "resume": r.stdout.strip().splitlines()[-12:], "err": r.stderr[-300:]}
    finally:
        stop(p)
    # C — retour arrière : identity = "off" sur la même copie
    cfgf.write_text(re.sub(r'(?m)^identity = "jwt"$', 'identity = "off"', cfgf.read_text()))
    p = start(env)
    try:
        out_list = out["C_retour_arriere"]
        key = (var / "chat-adapter-key").read_text().strip()
        code, text = post(key, [{"role": "user", "content": "x"}, {"role": "assistant", "content": "**Proposition de mission `P-000000000000`**"},
                                {"role": "user", "content": "oui"}])
        ok("identity = off : requête sans identité → 200, rôle historique", code == 200 and "introuvable" in text, text)
        ok("identity = off : /health → 200", get("/health") == 200)
        from chat import identity as I
        import importlib
        importlib.reload(sys.modules["fygo.config"])
        ok("identity = off : local_headers() vide (scripts inchangés)", I.local_headers(sys.modules["fygo.config"].Config()) == {})
    finally:
        stop(p)
    shutil.rmtree(trial)
    out["dossier_supprime"] = not trial.exists()
    a, c = out["A_securite"], out["C_retour_arriere"]
    out["synthese"] = {"securite": f"{sum(x['ok'] for x in a)}/{len(a)}", "retour_arriere": f"{sum(x['ok'] for x in c)}/{len(c)}",
                       "validate_assistant": (out.get("B_proprietaire_validate_assistant") or {}).get("resume", ["?"])[-1:]}
    return out


if __name__ == "__main__":
    json.dump(main(), sys.stdout, ensure_ascii=False, indent=1)
