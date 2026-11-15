"""Interface de supervision locale (127.0.0.1 uniquement) : état, missions, journal, mesures."""
from __future__ import annotations

import hmac
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .llm import LLMError
from .system import System

PAGE = """<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FYGO OS</title><style>
:root{--bg:#f6f7f9;--card:#fff;--fg:#1c2330;--mut:#667085;--line:#e3e6ec;--ok:#1a7f4b;--ko:#b42318;--acc:#2f5fd0}
@media(prefers-color-scheme:dark){:root{--bg:#12151b;--card:#1b2029;--fg:#e6e9ef;--mut:#98a2b3;--line:#2a313d;--ok:#4cc38a;--ko:#f97066;--acc:#7aa2ff}}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,sans-serif}
main{max-width:1100px;margin:0 auto;padding:16px}h1{font-size:20px;margin:4px 0 14px}h2{font-size:14px;margin:0 0 8px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin-bottom:14px;overflow-x:auto}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--mut);font-weight:600}
.ok{color:var(--ok)}.ko{color:var(--ko)}.mut{color:var(--mut)}.kv span{display:inline-block;margin-right:18px}
form{display:flex;gap:8px}input{flex:1;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg)}
button{padding:8px 14px;border:0;border-radius:8px;background:var(--acc);color:#fff;cursor:pointer}code{font-size:12px;word-break:break-word}
</style><main><h1>FYGO OS — supervision</h1>
<section><h2>Système</h2><div id="sys" class="kv"></div></section>
<section><h2>Modèles</h2><table id="models"></table></section>
<section><h2>Nouvelle mission</h2><form id="f"><input id="goal" placeholder="Objectif de la mission" required><button>Lancer</button></form><div id="msg" class="mut"></div></section>
<section><h2>Missions</h2><table id="missions"></table></section>
<section><h2>Expériences (Evolution)</h2><table id="exps"></table></section>
<section><h2>Journal</h2><table id="events"></table></section></main><script>
const esc=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const t=ts=>new Date(ts*1000).toLocaleTimeString();
const table=(id,head,rows)=>document.getElementById(id).innerHTML='<tr>'+head.map(h=>'<th>'+h+'</th>').join('')+'</tr>'+(rows.length?rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join(''):'<tr><td class="mut" colspan="'+head.length+'">aucune donnée</td></tr>');
async function load(){
 const s=await (await fetch('/api/status')).json(), y=s.system;
 document.getElementById('sys').innerHTML=`<span>Profil <b>${esc(s.profile)}</b></span><span>RAM libre <b>${y.ram_available_gb??'?'} / ${y.ram_total_gb??'?'} Gio</b></span><span>VRAM <b>${y.vram_used_gb??'?'} / ${y.vram_total_gb??'?'} Gio</b></span><span>Disque libre <b>${y.disk_free_gb??'?'} Gio</b></span><span>GPU visible <b class="${y.gpu_device_visible?'ok':'ko'}">${y.gpu_device_visible?'oui':'non'}</b></span>`+Object.entries(s.endpoints).map(([k,v])=>`<span>Point d'accès ${esc(k)} <b class="${v?'ok':'ko'}">${v?'en ligne':'hors ligne'}</b></span>`).join('')+`<span>Souvenirs <b>${s.memories}</b></span>`;
 table('models',['Modèle','Capacités','Disponible','Scores mesurés','Débit (t/s)','Licence'],s.models.map(m=>[esc(m.name),esc(m.capabilities.join(', ')),m.available?'<span class="ok">oui</span>':'<span class="ko">non</span>',Object.keys(m.scores).length?esc(Object.entries(m.scores).map(([k,v])=>k+' '+v).join(' · ')):'<span class="mut">non mesuré (a priori '+m.prior+')</span>',m.tps??'—',esc(m.license)]));
 const ms=await (await fetch('/api/missions')).json();
 table('missions',['#','Heure','Objectif','Statut','Résultat'],ms.map(m=>[m.id,t(m.ts),esc(m.goal),esc(m.status),'<code>'+esc((m.result||'').slice(0,400))+'</code>']));
 const ex=await (await fetch('/api/experiments')).json();
 table('exps',['Nom','Statut','Hypothèse','Verdict'],ex.map(e=>[esc(e.name),esc(e.status),esc(e.hypothesis),esc(e.verdict||'—')]));
 const ev=await (await fetch('/api/events?limit=60')).json();
 table('events',['Heure','Type','Mission','Acteur','Données'],ev.map(e=>[t(e.ts),esc(e.kind),e.mission_id??'',esc(e.actor),'<code>'+esc(JSON.stringify(e.data).slice(0,260))+'</code>']));
}
document.getElementById('f').onsubmit=async e=>{e.preventDefault();const g=document.getElementById('goal');
 const r=await fetch('/api/missions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({goal:g.value})});
 document.getElementById('msg').textContent=r.ok?'Mission lancée.':'Échec du lancement.';g.value='';load()};
load();setInterval(load,5000);
</script></html>"""


ALIASES = {"fygo-auto": "quality", "fygo-fast": "speed"}
CODE_HINT = re.compile(r"```|\b(def|class|function|import|bug|code|python|javascript|sql|regex|compile|stack ?trace|fonction|script)\b", re.I)


def classify(messages: list, tools) -> str:
    """Catégorie de tâche pour le routage : heuristique volontairement simple et transparente."""
    if tools:
        return "agent"
    last = next((m.get("content") for m in reversed(messages) if m.get("role") == "user"), "") or ""
    if isinstance(last, list):  # contenu multi-parties
        last = " ".join(part.get("text", "") for part in last if isinstance(part, dict))
    return "code" if CODE_HINT.search(last) else "reasoning"


def gateway_chat(system: System, body: dict) -> dict:
    """POST /v1/chat/completions : `fygo-auto` / `fygo-fast` sont routés, un nom de modèle du registre est servi tel quel."""
    name = body.get("model") or "fygo-auto"
    messages, tools = body.get("messages") or [], body.get("tools")
    kw = {k: body[k] for k in ("temperature", "max_tokens") if body.get(k) is not None}
    category = classify(messages, tools)
    if name in ALIASES:
        r = system.brain.chat(category, messages, tools=tools, prefer=ALIASES[name], actor="gateway", **kw)
    elif name in system.cfg.models():
        r = system.brain.chat(category, messages, tools=tools, model=name, actor="gateway", **kw)
    else:
        raise KeyError(name)
    msg = {"role": "assistant", "content": r["content"]}
    if r["tool_calls"]:
        msg["tool_calls"] = r["tool_calls"]
    if r["reasoning"]:
        msg["reasoning_content"] = r["reasoning"]
    return {"id": f"fygo-{int(time.time() * 1000)}", "object": "chat.completion", "created": int(time.time()),
            "model": r["model"], "usage": r["usage"], "fygo": {"category": category, "requested": name},
            "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls" if r["tool_calls"] else "stop"}]}


def make_server(system: System, host: str | None = None, port: int | None = None) -> ThreadingHTTPServer:
    host = host or system.cfg.get("ui.host", "127.0.0.1")
    port = system.cfg.get("ui.port", 8090) if port is None else port
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("l'interface ne s'expose que sur la boucle locale")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, body, ctype: str = "application/json"):
            data = body.encode() if isinstance(body, str) else json.dumps(body, ensure_ascii=False, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self) -> bool:
            key = system.cfg.endpoint("local")[1]
            given = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
            return bool(key) and hmac.compare_digest(given, key)

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/v1/models":
                if not self._authorized():
                    return self._send(401, {"error": "clé d'API requise"})
                names = list(ALIASES) + [m.name for m in system.brain.available("chat")]
                return self._send(200, {"object": "list", "data": [{"id": n, "object": "model", "owned_by": "fygo"} for n in names]})
            if u.path == "/":
                return self._send(200, PAGE, "text/html")
            if u.path == "/api/status":
                return self._send(200, system.status())
            if u.path == "/api/missions":
                return self._send(200, system.store.rows("SELECT * FROM missions ORDER BY id DESC LIMIT 50"))
            if u.path == "/api/events":
                mid = int(q["mission"][0]) if "mission" in q else None
                return self._send(200, system.store.events(mid, min(int(q.get("limit", ["100"])[0]), 500)))
            if u.path == "/api/experiments":
                return self._send(200, system.evolution.list())
            if u.path == "/api/bench":
                return self._send(200, system.store.rows("SELECT * FROM bench ORDER BY id DESC LIMIT 100"))
            self._send(404, {"error": "introuvable"})

        def do_POST(self):
            path = urlparse(self.path).path
            if path == "/v1/chat/completions":
                if not self._authorized():
                    return self._send(401, {"error": "clé d'API requise"})
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                    out = gateway_chat(system, body)
                except KeyError as e:
                    return self._send(404, {"error": f"modèle inconnu: {e}"})
                except LLMError as e:
                    return self._send(502, {"error": str(e)})
                except (ValueError, TypeError, AttributeError):
                    return self._send(400, {"error": "requête invalide"})
                if not body.get("stream"):
                    return self._send(200, out)
                # diffusion simulée : la réponse complète est envoyée en un seul fragment SSE
                c = out["choices"][0]
                chunk = {**{k: out[k] for k in ("id", "created", "model")}, "object": "chat.completion.chunk",
                         "choices": [{"index": 0, "delta": c["message"], "finish_reason": c["finish_reason"]}]}
                data = f"data: {json.dumps(chunk, ensure_ascii=False)}\n\ndata: [DONE]\n\n".encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                return self.wfile.write(data)
            if path != "/api/missions":
                return self._send(404, {"error": "introuvable"})
            # les navigateurs n'envoient du JSON inter-origines qu'après pré-vérification CORS,
            # que ce serveur n'accorde pas : exiger ce type bloque les formulaires d'autres sites.
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                return self._send(415, {"error": "Content-Type application/json requis"})
            try:
                goal = str(json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))["goal"]).strip()
                if not goal:
                    raise ValueError
            except Exception:
                return self._send(400, {"error": "champ « goal » requis"})
            threading.Thread(target=system.orchestrator.run, args=(goal,), daemon=True).start()
            self._send(202, {"accepted": True})

    return ThreadingHTTPServer((host, port), H)
