"""V0.24 (chantier E) — faux serveur de modèles LOCAL (127.0.0.1:PORT), compatible OpenAI, pour l'essai réel d'identité
sans GPU ni modèle : /v1/models, /v1/chat/completions (normal et SSE), /v1/embeddings (vecteurs de hachage, 64 dimensions),
/v1/rerank. Les réponses sont marquées « [ESSAI SANS MODÈLE] » : rien ici n'évalue la qualité, seulement les droits.

Usage : python3 evals/v024_faux_llm.py PORT   (arrêt : GET /arret)
"""
from __future__ import annotations

import hashlib
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8089
NAMES = ["gpt-oss-20b", "qwen3.6-35b-a3b", "gpt-oss-120b", "embed", "rerank"]
ANSWER = "[ESSAI SANS MODÈLE] Réponse factice fondée sur l'extrait [1]."


def vec(text: str, dim: int = 64) -> list[float]:
    v = [0.0] * dim
    for w in text.lower().split():
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % dim] += 1.0
    n = sum(x * x for x in v) ** 0.5 or 1.0
    return [x / n for x in v]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/arret"):
            self._json(200, {"ok": True})
            threading.Thread(target=srv.shutdown, daemon=True).start()
            return
        if self.path.rstrip("/").endswith("/models"):
            return self._json(200, {"object": "list", "data": [{"id": n, "object": "model"} for n in NAMES]})
        if self.path == "/health":
            return self._json(200, {"status": "ok"})
        self._json(404, {"error": "introuvable"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        p = self.path.split("?", 1)[0]
        if p.endswith("/embeddings"):
            inp = body.get("input")
            inp = [inp] if isinstance(inp, str) else inp or []
            return self._json(200, {"data": [{"index": i, "embedding": vec(t)} for i, t in enumerate(inp)]})
        if p.endswith("/rerank"):
            return self._json(200, {"results": [{"index": i, "relevance_score": 1.0 / (i + 1)} for i in range(len(body.get("documents") or []))]})
        if p.endswith("/chat/completions"):
            model = body.get("model", "gpt-oss-20b")
            if not body.get("stream"):
                return self._json(200, {"id": "essai", "object": "chat.completion", "model": model,
                                        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": ANSWER}}],
                                        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for delta, fin in (({"role": "assistant", "content": ANSWER}, None), ({}, "stop")):
                c = {"id": "essai", "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": delta, "finish_reason": fin}]}
                self.wfile.write(f"data: {json.dumps(c)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        self._json(404, {"error": "introuvable"})


srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
print(f"faux serveur de modèles : http://127.0.0.1:{PORT}/v1", flush=True)
srv.serve_forever()
