"""Interface de supervision locale (127.0.0.1 uniquement) : état, missions, journal, mesures."""
from __future__ import annotations

import hmac
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import apropos as _apropos     # V0.13 : note le commit chargé au démarrage du service (fygo/apropos.py)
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
#missions tr{cursor:pointer}#missions tr.sel td{background:var(--bg)}.tag{display:inline-block;padding:0 6px;border-radius:6px;border:1px solid var(--line);font-size:12px}
.ok{color:var(--ok)}.ko{color:var(--ko)}.mut{color:var(--mut)}.kv span{display:inline-block;margin-right:18px}
form{display:flex;gap:8px}input{flex:1;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg)}
button{padding:8px 14px;border:0;border-radius:8px;background:var(--acc);color:#fff;cursor:pointer}code{font-size:12px;word-break:break-word}
</style><main><p><a href="/" style="color:var(--acc)">← Portail FYGO OS</a></p><h1>FYGO OS — supervision des missions</h1><p><a href="/dashboard" style="color:var(--acc)">Architecture, composants, performances : dashboard</a></p>
<section><h2>Système</h2><div id="sys" class="kv"></div></section>
<section><h2>Modèles</h2><table id="models"></table></section>
<section><h2>Nouvelle mission</h2><form id="f"><input id="goal" placeholder="Objectif de la mission" required><button>Lancer</button></form><div id="msg" class="mut"></div></section>
<section><h2>Missions <span class="mut" style="text-transform:none">— cliquer une ligne pour le détail</span></h2><table id="missions"></table></section>
<section id="detailbox" hidden><h2 id="detailtitle"></h2><div id="detailhead" class="kv" style="margin-bottom:8px"></div><table id="detail"></table></section>
<section><h2>Constats (auto-diagnostic)</h2><ul id="findings" style="margin:0;padding-left:18px"></ul></section>
<section><h2>Évaluations récentes</h2><table id="evals"></table></section>
<section><h2>Expériences (Evolution)</h2><table id="exps"></table></section>
<section><h2>Journal</h2><table id="events"></table></section></main><script>
const esc=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const t=ts=>new Date(ts*1000).toLocaleTimeString();
const table=(id,head,rows)=>document.getElementById(id).innerHTML='<tr>'+head.map(h=>'<th>'+h+'</th>').join('')+'</tr>'+(rows.length?rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join(''):'<tr><td class="mut" colspan="'+head.length+'">aucune donnée</td></tr>');
async function load(){
 const s=await (await fetch('/api/status')).json(), y=s.system;
 document.getElementById('sys').innerHTML=`<span>Profil <b>${esc(s.profile)}</b></span><span>RAM libre <b>${y.ram_available_gb??'?'} / ${y.ram_total_gb??'?'} Gio</b></span><span>VRAM <b>${y.vram_used_gb??'?'} / ${y.vram_total_gb??'?'} Gio</b></span><span>Disque libre <b>${y.disk_free_gb??'?'} Gio</b></span><span>GPU visible <b class="${y.gpu_device_visible?'ok':'ko'}">${y.gpu_device_visible?'oui':'non'}</b></span>`+Object.entries(s.endpoints).map(([k,v])=>`<span>Point d'accès ${esc(k)} <b class="${v?'ok':'ko'}">${v?'en ligne':'hors ligne'}</b></span>`).join('')+`<span>Souvenirs <b>${s.memories}</b></span>`;
 table('models',['Modèle','Capacités','Disponible','Scores mesurés','Calcul (plan mesuré)','Génération','Invite longue','Latence type','Licence'],s.models.map(m=>{const c=m.compute;return [esc(m.name),esc(m.capabilities.join(', ')),m.available?'<span class="ok">oui</span>':'<span class="ko">non</span>',Object.keys(m.scores).length?esc(Object.entries(m.scores).map(([k,v])=>k+' '+v).join(' · ')):'<span class="mut">non mesuré (a priori '+m.prior+')</span>',c?esc(c.backend)+' · '+c.threads+' fils':'<span class="mut">—</span>',c?.gen_tps?Math.round(c.gen_tps)+' t/s':'—',c?.long_prompt_tps?Math.round(c.long_prompt_tps)+' t/s':'—',c?.latency_s?c.latency_s+' s':'—',esc(m.license)]}));
 const ms=await (await fetch('/api/missions')).json();
 window.MS=ms;
 table('missions',['#','Heure','Objectif','Statut','Résultat'],ms.map(m=>[m.id,t(m.ts),esc(m.goal.slice(0,220)),'<b class="'+(ST[m.status]||'')+'">'+esc(m.status)+'</b>','<code>'+esc((m.result||'').slice(0,300))+'</code>']));
 [...document.querySelectorAll('#missions tr')].slice(1).forEach((tr,i)=>{if(ms[i]){tr.dataset.id=ms[i].id;if(ms[i].id===window.SEL)tr.className='sel'}});
 if(window.SEL!=null&&(ms.find(x=>x.id===window.SEL)||{}).status==='running')detail(window.SEL);
 const rp=await (await fetch('/api/report')).json();
 document.getElementById('findings').innerHTML=(rp.findings||[]).map(f=>'<li>'+esc(f)+'</li>').join('')||'<li class="mut">rien à signaler</li>';
 const el=await (await fetch('/api/evals')).json();
 table('evals',['Heure','Modèle','Suite','Score','Essais','Par jeu','Durée','Tâches échouées'],el.map(e=>{const d=e.data;return [new Date(e.ts*1000).toLocaleString(),esc(d.model),esc(d.suite),'<b>'+Math.round(d.total*100)+' %</b>'+(d.partial?' <span class="mut">(partiel)</span>':''),d.n??'—',d.splits?esc(Object.entries(d.splits).map(([k,v])=>k+' '+Math.round(v*100)+' %').join(' · ')):'—',(d.seconds??'?')+' s',d.tasks?esc(Object.entries(d.tasks).filter(([k,v])=>{const [a,b]=v.split('/');return a!==b}).map(([k,v])=>k+' '+v).join(', ')||'aucune'):'—']}));
 const ex=await (await fetch('/api/experiments')).json();
 table('exps',['Nom','Statut','Hypothèse','Verdict'],ex.map(e=>[esc(e.name),esc(e.status),esc(e.hypothesis),esc(e.verdict||'—')]));
 const ev=await (await fetch('/api/events?limit=60')).json();
 table('events',['Heure','Type','Mission','Acteur','Données'],ev.map(e=>[t(e.ts),esc(e.kind),e.mission_id??'',esc(e.actor),'<code>'+esc(JSON.stringify(e.data).slice(0,260))+'</code>']));
}
const ST={done:'ok',failed:'ko',needs_review:'ko',suspended:'ko',cancelled:'mut',pending:'mut'};
const LINE={
 plan:d=>d.steps.map((x,i)=>`${i+1}. <span class="tag">${esc(x.role)}</span> ${x.difficulty?'<span class="tag">'+esc(x.difficulty)+'</span> ':''}${esc(x.task)}`).join('<br>'),
 llm:d=>`${esc(d.model)} · ${d.seconds}s · ${Math.round(d.tps||0)} t/s · ${d.usage?.prompt_tokens??'?'}→${d.usage?.completion_tokens??'?'} jetons${d.truncated?' · <b class="ko">tronqué</b>':''}`,
 llm_error:d=>`<span class="ko">${esc(d.model)} : ${esc(String(d.error).slice(0,300))}</span>`,
 tool:d=>`<b class="${d.verdict==='ok'?'ok':'ko'}">${esc(d.tool)}</b>(${esc(Object.entries(d.args||{}).map(([k,v])=>k+'='+String(v).slice(0,70)).join(', '))})<br><code>${esc(String(d.output).slice(0,300))}</code>`,
 step:d=>`étape ${d.n} terminée<br><code>${esc(String(d.result).slice(0,500))}</code>`,
 review:d=>`<b class="${d.ok?'ok':'ko'}">${d.ok?'OK':'KO'}</b> par ${esc(d.judge)}${d.independent?' (indépendant)':' (non indépendant)'}${d.repairs?' · après '+d.repairs+' reprise(s)':''}<br><code>${esc(String(d.text).slice(0,600))}</code>`,
 repair:d=>`reprise n°${d.attempt} confiée à <b>${esc(d.model)}</b> (auteur précédent : ${esc(d.previous)})`};
async function detail(id){
 if(id==null)return;
 const ev=(await (await fetch('/api/events?limit=500&mission='+id)).json()).reverse(), m=(window.MS||[]).find(x=>x.id===id)||{};
 document.getElementById('detailbox').hidden=false;
 document.getElementById('detailtitle').textContent='Mission n°'+id+' — '+(m.goal||'').slice(0,160);
 const llm=ev.filter(e=>e.kind==='llm'), dur=ev.length?Math.round(ev[ev.length-1].ts-ev[0].ts):0;
 document.getElementById('detailhead').innerHTML=`<span>Statut <b class="${ST[m.status]||''}">${esc(m.status||'?')}</b></span><span>Durée <b>${dur} s</b></span><span>Appels modèle <b>${llm.length}</b></span><span>Appels d'outils <b>${ev.filter(e=>e.kind==='tool').length}</b></span><span>Modèles <b>${esc([...new Set(llm.map(e=>e.data.model))].join(', ')||'—')}</b></span>`;
 table('detail',['Heure','Type','Acteur','Détail'],ev.map(e=>[t(e.ts),esc(e.kind),esc(e.actor),(LINE[e.kind]||(d=>'<code>'+esc(JSON.stringify(d).slice(0,300))+'</code>'))(e.data)]));
}
document.getElementById('missions').onclick=e=>{const tr=e.target.closest('tr[data-id]');if(tr){window.SEL=+tr.dataset.id;detail(window.SEL);load()}};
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


def gateway_stream(system: System, body: dict):
    """Diffusion progressive : le modèle est choisi par le routeur, puis le flux SSE du serveur
    d'inférence est relayé (pas de second essai possible une fois le flux commencé) ; les jetons sont comptés."""
    from . import llm
    name = body.get("model") or "fygo-auto"
    messages, tools = body.get("messages") or [], body.get("tools")
    category = classify(messages, tools)
    if name in ALIASES:
        m = system.brain.pick(category, ALIASES[name], "tools" if tools else "chat")
    elif name in system.cfg.models():
        m = system.cfg.models()[name]
    else:
        raise KeyError(name)
    base, key = system.cfg.endpoint(m.endpoint)
    if system.cfg.get("routing.advisory", False):       # MODE CONSEIL (V0.9) : après le choix réel, qui reste celui utilisé
        from .advisory import advise
        advise(system.brain, category, messages, tools, m.name,
               f"passerelle en flux : {'Brain.pick' if name in ALIASES else 'modèle demandé'} ({name})", actor="gateway",
               max_tokens=int(body.get("max_tokens") or 2048))
    payload = {k: v for k, v in body.items() if k in ("messages", "tools", "temperature", "max_tokens", "top_p", "stop", "tool_choice")}
    wants_usage = bool((body.get("stream_options") or {}).get("include_usage"))
    t0 = time.time()
    # le décompte des jetons est toujours demandé au serveur ; le fragment qui le porte n'est relayé que si le client l'a demandé
    lines = llm.stream(base, {**payload, "model": m.name, "stream_options": {"include_usage": True}}, key=key)

    def relay():
        n, usage, tps = 0, {}, None
        try:
            for line in lines:
                if line.startswith(b"data: {"):
                    n += 1
                    if b'"usage"' in line or b'"timings"' in line:
                        try:
                            d = json.loads(line[6:])
                        except ValueError:
                            d = {}
                        usage = d.get("usage") or usage
                        tps = (d.get("timings") or {}).get("predicted_per_second") or tps
                        if d.get("usage") and not d.get("choices") and not wants_usage:
                            n -= 1
                            continue
                yield line
        finally:
            system.store.event("llm", {"model": m.name, "category": category, "seconds": round(time.time() - t0, 2), "tps": tps,
                                       "usage": usage, "tool_calls": 0, "truncated": False, "stream_chunks": n}, actor="gateway")
    return m.name, relay()


# Injecté (mode « session » seulement) avant le premier script des pages qui n'utilisent pas /static/ui.js : une réponse 401
# d'une API envoie vers /connexion au lieu de laisser la page vide. Aucune donnée, aucun secret.
REDIRECT_401 = ('<script>(()=>{const f=window.fetch;window.fetch=async(...a)=>{const r=await f(...a);'
                'if(r.status===401&&location.pathname!=="/connexion")location.href="/connexion";return r}})()</script>')


# V0.13 : la page de l'Observatoire n'affiche que des données externes non fiables ; aucune ressource tierce, aucun envoi
OBS_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
           "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


def make_server(system: System, host: str | None = None, port: int | None = None) -> ThreadingHTTPServer:
    host = host or system.cfg.get("ui.host", "127.0.0.1")
    port = system.cfg.get("ui.port", 8090) if port is None else port
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("l'interface ne s'expose que sur la boucle locale")
    from . import webmissions as wm
    from .config import ROOT
    from .webauth import AuthError, WebAuth, is_json
    PUBLIC_API = ("/api/portal", "/api/version", "/api/session", "/api/discover", "/api/apropos", "/api/aide")
    SUPERVISION_API = ("/api/dashboard", "/api/signalements", "/api/surveillance", "/api/observatoire", "/api/intel/", "/api/report", "/api/experiments",
                       "/api/evals", "/api/bench", "/api/status", "/api/labo", "/api/ressources")
    PAGES = {"/missions": "missions.html", "/import": "import.html", "/connexion": "connexion.html", "/labo": "labo.html",
             "/aide": "aide.html", "/signaler": "signaler.html", "/signalements": "signalements.html"}   # V0.28
    MID = re.compile(r"^/api/missions/(\d{1,9})(/fichier|/reprise|/journal|/annuler|/reprendre|/suspendre|/approuver)?$")
    ref = {}
    jobs, jobs_lock = {}, threading.Lock()                       # indexations lancées depuis l'interface (une à la fois)

    class H(BaseHTTPRequestHandler):
        # client muet ou trop lent : la connexion est fermée au bout de 30 s au lieu d'occuper un fil indéfiniment
        # (s'applique à chaque lecture ou écriture du socket, pas à la durée totale d'une réponse en flux)
        timeout = 30

        def log_message(self, *a):
            pass

        def _send(self, code: int, body, ctype: str = "application/json", headers: dict | None = None):
            if ctype == "text/html" and isinstance(body, str) and ref["auth"].mode == "session" and "<script" in body:
                body = body.replace("<script", REDIRECT_401 + "<script", 1)   # pages anciennes : 401 → page de connexion
            data = body.encode() if isinstance(body, str) else json.dumps(body, ensure_ascii=False, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Frame-Options", "DENY")                 # pas d'intégration dans une autre page (clic détourné)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _authorized(self) -> bool:
            key = system.cfg.endpoint("local")[1]
            given = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
            return bool(key) and hmac.compare_digest(given, key)

        def _length(self, limit: int) -> int:
            """Content-Length validé : jamais de lecture négative (bloquante) ni démesurée."""
            raw = (self.headers.get("Content-Length") or "0").strip()
            if not raw.isdigit() or len(raw) > 12:
                raise AuthError(400, "Content-Length invalide")
            if int(raw) > limit:
                raise AuthError(413, "requête trop grande")
            return int(raw)

        def _json(self) -> dict:
            # les navigateurs n'envoient du JSON inter-origines qu'après pré-vérification CORS,
            # que ce serveur n'accorde pas : exiger ce type (exact) bloque les formulaires d'autres sites.
            if not is_json(self.headers.get("Content-Type")):
                raise AuthError(415, "Content-Type application/json requis")
            n = self._length(65536)
            try:
                body = json.loads(self.rfile.read(n) or b"{}", parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
            except (ValueError, RecursionError):
                raise AuthError(400, "JSON invalide") from None
            if not isinstance(body, dict):
                raise AuthError(400, "JSON invalide")
            return body

        def _guard(self, fn):
            auth = ref["auth"]
            try:
                auth.check_host(self.headers)
                auth.check_unique(self.headers)
                if self.command == "POST":
                    auth.check_origin(self.headers)
                return fn()
            except AuthError as e:
                auth.refused(self.path, e, auth.session(self.headers) if auth.mode == "session" else None)
                return self._send(e.code, {"error": e.reason})
            except ValueError:                                      # paramètre de requête mal formé
                return self._send(400, {"error": "requête invalide"})
            except Exception as e:                                  # jamais de connexion coupée sans réponse ni de détail interne
                system.store.event("ui_error", {"chemin": self.path.split("?", 1)[0][:120], "type": type(e).__name__}, actor="web")
                return self._send(500, {"error": "erreur interne"})

        def do_GET(self):
            return self._guard(self._get)

        def do_POST(self):
            return self._guard(self._post)

        def _get(self):
            auth = ref["auth"]
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/v1/models":
                if not self._authorized():
                    return self._send(401, {"error": "clé d'API requise"})
                names = list(ALIASES) + [m.name for m in system.brain.available("chat")]
                return self._send(200, {"object": "list", "data": [{"id": n, "object": "model", "owned_by": "fygo"} for n in names]})
            if u.path in ("/static/ui.css", "/static/ui.js"):        # styles et fonctions communs des pages (aucune donnée)
                return self._send(200, (ROOT / "fygo" / "static" / u.path.rsplit("/", 1)[1]).read_text(),
                                  "text/css" if u.path.endswith(".css") else "text/javascript")
            if u.path in PAGES:                                   # pages statiques : aucune donnée, l'API décide des droits
                return self._send(200, (ROOT / "fygo" / PAGES[u.path]).read_text(), "text/html")
            sess = None
            if u.path.startswith("/api/") and not u.path.startswith(PUBLIC_API):
                sess = auth.read(self.headers, "import.lire" if u.path.startswith("/api/import/") else "missions.lire")
            # V0.12 : journal et liste globaux (ancienne supervision) réservés à « missions.tout_lire » : ils contiennent les
            # objectifs, arguments et sorties d'outils de TOUTES les missions
            if sess is not None and u.path in ("/api/missions", "/api/events", "/api/missions/actives") and not sess.can("missions.tout_lire"):
                raise AuthError(403, "permission « missions.tout_lire » absente du rôle " + sess.role)
            # V0.24 : vues d'ensemble (tableau de bord, surveillance, observatoire, veille, bancs, journal d'activité) réservées à
            # « supervision.lire » : elles agrègent les objectifs de mission et l'activité de TOUS les comptes
            if sess is not None and u.path.startswith(SUPERVISION_API) and not sess.can("supervision.lire"):
                raise AuthError(403, "permission « supervision.lire » absente du rôle " + sess.role)
            if u.path == "/api/session":
                return self._send(200, auth.describe(self.headers))
            m = MID.match(u.path)
            if m:
                mid, sub = int(m.group(1)), m.group(2)
                try:
                    wm.check_visible(system, sess, mid)            # V0.12 : mission d'une autre session → « inconnue »
                    if sub is None:
                        return self._send(200, wm.detail(system, mid))
                    if sub == "/fichier":
                        return self._send(200, wm.file_view(system, mid, q.get("chemin", [""])[0]))
                    if sub == "/reprise":
                        return self._send(200, wm.resume_preview(system, mid))
                    if sub == "/journal":
                        return self._send(200, wm.journal(system, mid, int(q.get("apres", ["0"])[0] or 0), int(q.get("limite", ["100"])[0] or 100)))
                except ValueError as e:
                    return self._send(404, {"error": str(e)[:200]})
                return self._send(405, {"error": "méthode non permise"})
            if u.path == "/api/missions/liste":
                st = q.get("statut", [""])[0]
                if st and not wm.STATUS_OK.match(st):
                    return self._send(400, {"error": "statut inconnu"})
                return self._send(200, wm.listing(system, st or None, session=sess))
            if u.path == "/api/missions/actives":
                return self._send(200, system.orchestrator.active())
            if u.path == "/api/missions/notifications":           # V0.10 : fins de mission (locales, aucune notification externe)
                return self._send(200, wm.notifications(system, int(q.get("limite", ["20"])[0] or 20), session=sess))
            if u.path == "/api/missions/estimation":              # V0.10 : ressources avant lancement (lecture seule, aucun modèle)
                from .missionestim import estimate
                return self._send(200, estimate(system, q.get("objectif", [""])[0][:4000]))
            if u.path == "/api/import/progression":
                jid = int(q.get("tache", ["0"])[0] or 0)
                j = jobs.get(jid)
                if not j:
                    return self._send(404, {"error": "tâche inconnue"})
                from .webauth import check_base
                check_base(system.cfg, sess, j["base"])                    # V0.24 : tâche d'une base hors des droits → refus
                done = system.store.rows("SELECT data FROM events WHERE kind='kb_import_file' AND ts>=? ORDER BY id", (j["debut"],))
                return self._send(200, {**{k: v for k, v in j.items() if k != "resultat"}, "resultat": j["resultat"],
                                        "faits": [json.loads(r["data"]) for r in done if json.loads(r["data"]).get("kb") == j["base"]]})
            if u.path == "/api/import/bases":
                from .kbimport import KbImport
                pend = KbImport(system).pending()
                from .webauth import bases_of
                allowed = bases_of(system.cfg, sess)                     # V0.23 : session d'un compte du chat → ses bases seulement
                return self._send(200, [{**{k: b[k] for k in ("name", "description", "docs", "chunks", "embedded", "updated")},
                                         "en_attente": pend.get(b["name"], 0)} for b in system.knowledge.list()
                                        if allowed is None or "*" in allowed or b["name"] in allowed])
            if u.path == "/api/import/registre":                    # V0.12 : provenance, verdicts, indexation, contrôle qualité
                from .kbimport import KbImport
                base = q.get("base", [""])[0]
                from .webauth import check_base
                check_base(system.cfg, sess, base)
                try:
                    system.knowledge.info(base)
                except Exception as e:                              # base inconnue
                    return self._send(404, {"error": str(e)[:200]})
                return self._send(200, KbImport(system).registry(base, int(q.get("limite", ["100"])[0] or 100)))
            if u.path in ("/api/import/analyse", "/api/import/documents"):
                base = q.get("base", [""])[0]
                from .webauth import check_base
                check_base(system.cfg, sess, base)
                try:
                    if u.path.endswith("/documents"):
                        system.knowledge.info(base)
                        return self._send(200, [{k: d[k] for k in ("id", "name", "source", "url", "license", "chars", "chunks", "ts")}
                                                | {"sha256": (d["sha256"] or "")[:16]} for d in system.knowledge.documents(base)])
                    from .kbimport import KbImport
                    return self._send(200, KbImport(system).scan(base, log=False, create=False))
                except Exception as e:                              # base inconnue ou nom invalide
                    return self._send(404, {"error": str(e)[:200]})
            if u.path in ("/", "/portail"):                      # portail : point d'entrée unique (ADR-078)
                return self._send(200, (ROOT / "fygo" / "portal.html").read_text(), "text/html")
            if u.path in ("/api/portal", "/api/portal/recherche"):
                from .portal import payload, search
                # V0.10 : les pages déclarées sont réellement demandées à cette instance (lien et ancre vérifiés)
                data = payload(system, base=f"http://127.0.0.1:{self.server.server_address[1]}")
                if u.path.endswith("/recherche"):                  # V0.11 : recherche par intention (lecture seule, 200 car.)
                    return self._send(200, search(q.get("q", [""])[0], data["services"], {s["id"]: s for s in data["services"]}))
                return self._send(200, data)
            if u.path == "/supervision":                        # ancienne page d'accueil, inchangée
                return self._send(200, PAGE, "text/html")
            if u.path == "/dashboard":
                return self._send(200, (ROOT / "fygo" / "dashboard.html").read_text(), "text/html")
            if u.path in ("/dashboard/veille", "/dashboard/innovations", "/dashboard/optimisation", "/dashboard/inventaire", "/dashboard/bancs"):
                from .intel.web import page
                return self._send(200, page(), "text/html")
            if u.path.startswith("/api/intel/"):
                from .intel.web import handle_get
                return self._send(*handle_get(system, u.path, q))
            if u.path in ("/observatoire", "/dashboard/observatoire"):      # V0.13 : Observatoire IA (page sans donnée)
                from .intel.web import obs_page
                return self._send(200, obs_page(), "text/html", {"Content-Security-Policy": OBS_CSP})
            if u.path == "/surveillance":                                  # V0.18 : centre de surveillance (page sans donnée)
                return self._send(200, (ROOT / "fygo" / "surveillance.html").read_text(), "text/html", {"Content-Security-Policy": OBS_CSP})
            if u.path.startswith("/api/surveillance/") or u.path == "/api/surveillance":
                from .surveillance.api import handle_get as surv_get
                return self._send(*surv_get(system.cfg, u.path, q))
            if u.path.startswith("/api/observatoire/"):
                from .intel.web import handle_obs_get
                return self._send(*handle_obs_get(system, u.path, q))
            if u.path in ("/dashboard/decouvrir", "/a-propos"):                 # V0.13 : Découvrir / Comprendre / Explorer (fygo/apropos.html)
                return self._send(200, (ROOT / "fygo" / "apropos.html").read_text(), "text/html")
            if u.path == "/a-propos/classique":                                  # page « Découvrir FYGO » d'avant la V0.13, conservée intacte
                return self._send(200, (ROOT / "fygo" / "discover.html").read_text(), "text/html")
            if u.path == "/api/apropos":                                        # V0.13 : cinq niveaux d'état, architecture, constats (lecture seule)
                return self._send(200, _apropos.payload(system))
            if u.path == "/api/discover":
                from .discover import payload
                return self._send(200, payload(system))
            if u.path == "/api/discover/search":
                from .discover import search
                return self._send(200, search(system, q.get("q", [""])[0]))
            if u.path == "/api/discover/doc":
                from .discover import doc
                text = doc(system, q.get("name", [""])[0])
                return self._send(200, {"texte": text}) if text is not None else self._send(404, {"error": "document non consultable"})
            if u.path == "/api/labo":                           # laboratoire de modèles : mesures enregistrées, lecture seule
                from .labo import payload as labo_payload
                return self._send(200, labo_payload(system))
            if u.path == "/api/ressources":                      # V0.12 : mémoire GPU réelle, inactivité, proposition (lecture seule)
                from .resources import cached_snapshot
                return self._send(200, cached_snapshot(system.cfg))
            if u.path == "/api/aide":                            # V0.28 : guide utilisateur (texte public, aucune donnée)
                g = ROOT / "docs" / "GUIDE-UTILISATEUR.md"
                return self._send(200, {"texte": g.read_text() if g.exists() else "# Aide\n\nGuide absent."})
            if u.path == "/api/signalements":                    # V0.28 : signalements des utilisateurs (supervision.lire)
                from .signalement import liste
                return self._send(200, liste(system.store, int(q.get("n", ["100"])[0] or 100)))
            if u.path == "/api/dashboard":
                from .dashboard import cached_snapshot          # V0.28 (M2-R2) : instantané partagé 10 s
                return self._send(200, cached_snapshot(system))
            if u.path == "/api/version":
                from .version import info
                return self._send(200, info())
            if u.path == "/api/status":
                return self._send(200, system.status())
            if u.path == "/api/missions":
                return self._send(200, system.store.rows("SELECT * FROM missions ORDER BY id DESC LIMIT 50"))
            if u.path == "/api/events":
                mid = int(q["mission"][0]) if "mission" in q else None
                return self._send(200, system.store.events(mid, min(int(q.get("limit", ["100"])[0]), 500)))
            if u.path == "/api/experiments":
                return self._send(200, system.evolution.list())
            if u.path == "/api/report":
                from .insight import report
                return self._send(200, report(system.store))
            if u.path == "/api/evals":
                rows = system.store.rows("SELECT * FROM events WHERE kind='eval' ORDER BY id DESC LIMIT 30")
                return self._send(200, [{**r, "data": json.loads(r["data"])} for r in rows])
            if u.path == "/api/bench":
                return self._send(200, system.store.rows("SELECT * FROM bench ORDER BY id DESC LIMIT 100"))
            self._send(404, {"error": "introuvable"})

        def _post(self):
            auth = ref["auth"]
            path = urlparse(self.path).path
            if path == "/v1/chat/completions":
                if not self._authorized():
                    return self._send(401, {"error": "clé d'API requise"})
                try:
                    body = json.loads(self.rfile.read(self._length(32 * 1024 * 1024)))
                    if isinstance(body, dict) and body.get("stream"):
                        model, chunks = gateway_stream(system, body)
                        self.send_response(200)
                        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                        self.send_header("Cache-Control", "no-cache")
                        self.send_header("X-Fygo-Model", model)
                        self.send_header("Connection", "close")     # HTTP/1.0 : la fin du flux est la fermeture
                        self.end_headers()
                        try:
                            for chunk in chunks:
                                self.wfile.write(chunk)
                                self.wfile.flush()
                        except (BrokenPipeError, ConnectionResetError):
                            chunks.close()                          # client parti : on libère le serveur d'inférence
                        return
                    out = gateway_chat(system, body)
                except KeyError as e:
                    return self._send(404, {"error": f"modèle inconnu: {e}"})
                except LLMError as e:
                    return self._send(502, {"error": str(e)})
                except (ValueError, TypeError, AttributeError):
                    return self._send(400, {"error": "requête invalide"})
                return self._send(200, out)
            if auth.mode == "session" and path != "/api/session" and auth.session(self.headers) is None:
                raise AuthError(401, "session requise")              # aucune route POST n'est examinée sans session
            if path == "/api/import/depot":                         # fichier brut : type non « simple », donc pré-vérification CORS
                s = auth.write(self.headers, "import.deposer")
                if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/octet-stream":
                    raise AuthError(415, "Content-Type application/octet-stream requis")
                from .kbimport import MAX_BYTES, KbImport
                raw_n = self.headers.get("Content-Length", "")
                if not raw_n.isdigit():
                    raise AuthError(400, "Content-Length invalide")
                n = int(raw_n)
                if n > MAX_BYTES:
                    raise AuthError(413, f"fichier trop gros (> {MAX_BYTES // 2**20} Mio)")
                q = parse_qs(urlparse(self.path).query)
                from .webauth import check_base
                check_base(system.cfg, s, q.get("base", [""])[0])          # V0.23 : avant de lire le corps
                data = self.rfile.read(n)
                try:
                    return self._send(200, KbImport(system).deposit(q.get("base", [""])[0], q.get("nom", [""])[0], data,
                                                                     f"web ({s.role}, session {s.id})"))
                except Exception as e:                             # base inconnue, nom ou type refusé
                    return self._send(400, {"error": str(e)[:200]})
            body = self._json()
            if path == "/api/signalement":                          # V0.28 (A5) : même contrôle que les écritures web (session,
                s = auth.write(self.headers, "signalement.ecrire", actions_required=False)   # jeton) ; sans session : /signaler du chat
                from .signalement import enregistrer, propre
                if not propre(body.get("description", "")):
                    return self._send(400, {"error": "description vide"})
                d = enregistrer(system.store, str(body.get("description", "")), "portail", f"session {s.id} ({s.role})", str(body.get("page", "")))
                return self._send(200, {"id": d["id"]})
            if path == "/api/import/indexer":
                s = auth.write(self.headers, "import.indexer")
                base = str(body.get("base", ""))
                if body.get("confirmation") != f"INDEXER {base}":
                    return self._send(400, {"error": f"confirmation attendue : « INDEXER {base} »"})
                files = body.get("fichiers")
                if not isinstance(files, list) or not files or not all(isinstance(f, str) for f in files):
                    return self._send(400, {"error": "liste « fichiers » requise"})
                from .kbimport import accepted_set
                accept = tuple(sorted(accepted_set([a for a in (body.get("accepter") or []) if isinstance(a, str)])))
                with jobs_lock:
                    if any(j["etat"] == "en cours" for j in jobs.values()):
                        return self._send(409, {"error": "une indexation est déjà en cours"})
                    jid = len(jobs) + 1
                    jobs[jid] = {"id": jid, "base": base, "etat": "en cours", "debut": time.time(), "fichiers": files, "resultat": None}

                def work():
                    from .kbimport import KbImport
                    try:
                        jobs[jid]["resultat"] = KbImport(system).apply(base, accept=accept, license=str(body.get("licence", ""))[:80],
                                                                       only=set(files), by=f"web ({s.role}, session {s.id})")
                        jobs[jid]["etat"] = "terminée"
                    except Exception as e:                         # noqa: BLE001 — rapporté à l'interface
                        jobs[jid].update(etat="échec", erreur=str(e)[:200])
                threading.Thread(target=work, daemon=True, name=f"indexation-{jid}").start()
                return self._send(202, {"tache": jid})
            if path == "/api/import/orienter":                     # V0.12 : proposition de base acceptée → boîte de l'autre base
                s = auth.write(self.headers, "import.deposer")
                from .webauth import check_base
                check_base(system.cfg, s, str(body.get("base", "")))
                check_base(system.cfg, s, str(body.get("vers", "")))
                from .kbimport import KbImport
                try:
                    return self._send(200, KbImport(system).redirect(str(body.get("base", "")), str(body.get("fichier", "")),
                                                                     str(body.get("vers", "")), f"web ({s.role}, session {s.id})"))
                except Exception as e:                             # base inconnue, fichier absent, nom refusé
                    return self._send(400, {"error": str(e)[:200]})
            if path == "/api/session":                               # échange d'un code à usage unique contre une session
                if auth.mode != "session":
                    raise AuthError(403, "identité par session non activée")
                token, s = auth.redeem(body.get("code"))
                return self._send(200, {"connecte": True, "role": s.role, "label": s.label},
                                  headers={"Set-Cookie": auth.set_cookie(token, s.expires - time.time())})
            if path == "/api/session/fin":
                s = auth.session(self.headers)
                if s is None or not hmac.compare_digest(self.headers.get("X-FYGO-CSRF") or "", s.csrf):
                    raise AuthError(403, "session ou jeton anti-falsification absent")
                auth.revoke(s.id)
                return self._send(200, {"connecte": False}, headers={"Set-Cookie": auth.set_cookie("", 0)})
            if path.startswith("/api/intel/"):                  # veille et optimisation : écritures (bancs, décisions, pondérations)
                if auth.mode == "session":                      # session + permission + CSRF, comme les autres écritures
                    auth.write(self.headers, "veille.ecrire", actions_required=False)
                from .intel.web import handle_post
                try:
                    return self._send(*handle_post(system, path, body, self.headers.get("Origin"), self.server.server_address))
                except (KeyError, ValueError, TypeError):
                    return self._send(400, {"error": "requête invalide"})
            m = MID.match(path)
            if m and m.group(2) in ("/annuler", "/reprendre", "/suspendre", "/approuver") or path == "/api/missions/proposer":
                perm = {"/annuler": "missions.annuler", "/reprendre": "missions.reprendre", "/approuver": "missions.approuver",
                        "/suspendre": "missions.suspendre"}.get(m.group(2) if m else None, "missions.proposer")
                s = auth.write(self.headers, perm)
                by = f"web ({s.role}, session {s.id})"
                try:
                    if path == "/api/missions/proposer":
                        return self._send(200, wm.propose(system, str(body.get("objectif", "")), body.get("confirmation"), by,
                                                          str(body.get("dossier") or "") or None, body.get("valider_plan") is True,
                                                          owner=wm.owner_tag(s)))
                    mid = int(m.group(1))
                    wm.check_visible(system, s, mid)
                    if m.group(2) == "/annuler":
                        return self._send(200, wm.cancel(system, mid, str(body.get("motif", "")), str(body.get("confirmation", "")), by))
                    if m.group(2) == "/approuver":
                        return self._send(200, wm.approve_plan(system, mid, body.get("empreinte"), str(body.get("confirmation", "")), by))
                    if m.group(2) == "/suspendre":
                        return self._send(200, wm.pause(system, mid, str(body.get("motif", "")), str(body.get("confirmation", "")), by))
                    return self._send(200, wm.resume(system, mid, body.get("rejouer_actions") is True, str(body.get("confirmation", "")), by,
                                                     str(body.get("interrompues") or "a_refaire")))
                except ValueError as e:
                    return self._send(400, {"error": str(e)[:300]})
                except RuntimeError as e:
                    return self._send(503, {"error": str(e)[:300]})
            if path != "/api/missions":
                return self._send(404, {"error": "introuvable"})
            try:
                goal = str(body["goal"]).strip()
                if not goal:
                    raise ValueError
            except Exception:
                return self._send(400, {"error": "champ « goal » requis"})
            if auth.mode == "session":                          # identité activée : même chemin que la console (systemd, confirmé)
                s = auth.write(self.headers, "missions.proposer")
                try:
                    return self._send(202, {"accepted": True, **wm.propose(system, goal, True, f"web ({s.role}, session {s.id})",
                                                                         owner=wm.owner_tag(s))})
                except (ValueError, RuntimeError) as e:
                    return self._send(400, {"error": str(e)[:300]})
            # mode « off » : comportement historique inchangé (constat A1/A4 de docs/SECURITE-WEB.md)
            threading.Thread(target=system.orchestrator.run, args=(goal,), daemon=True).start()
            self._send(202, {"accepted": True})

    srv = ThreadingHTTPServer((host, port), H)
    ref["auth"] = WebAuth(system.cfg, system.store, srv.server_address[1])
    return srv
