"""Faux serveur compatible OpenAI pour tester sans modèle."""
from __future__ import annotations

import hashlib
import json
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fygo.config import Config


def fake_embedding(text: str, dim: int = 64) -> list[float]:
    v = [0.0] * dim
    for w in text.lower().split():
        v[int(hashlib.md5(w.encode()).hexdigest(), 16) % dim] += 1.0
    return v


class FakeLLM:
    """responder(payload) -> dict message ({"content": ...} et/ou {"tool_calls": [...]})."""

    def __init__(self, responder=None):
        self.responder = responder or (lambda p: {"content": "ok"})
        self.embed_requests: list = []
        self.requests: list[dict] = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, obj):
                data = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self._json({"data": []})

            def do_POST(self):
                p = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path.endswith("/embeddings"):
                    outer.embed_requests.append(p)
                    return self._json({"data": [{"index": i, "embedding": fake_embedding(t)} for i, t in enumerate(p["input"])]})
                outer.requests.append(p)
                msg = {"role": "assistant", "content": "", **outer.responder(p)}
                if msg.get("_drop"):        # V0.23 : coupure de connexion simulée (aucune réponse)
                    self.close_connection = True
                    return self.connection.shutdown(2)
                if msg.get("_http"):        # V0.23 : erreur HTTP simulée (429 quota, 503…), avec en-têtes facultatifs
                    body = json.dumps({"error": {"message": msg.get("content") or "erreur simulée"}}).encode()
                    self.send_response(int(msg["_http"]))
                    for k, v in (msg.get("_headers") or {}).items():
                        self.send_header(k, str(v))
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    return self.wfile.write(body)
                if p.get("stream"):     # deux fragments puis [DONE], comme llama-server
                    text = msg["content"]
                    parts = [text[:len(text) // 2], text[len(text) // 2:]]
                    data = "".join("data: " + json.dumps({"model": p["model"], "choices": [{"index": 0, "delta": {"content": c}}]}) + "\n\n"
                                   for c in parts)
                    if (p.get("stream_options") or {}).get("include_usage"):
                        data += "data: " + json.dumps({"model": p["model"], "choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
                                                       "timings": {"predicted_per_second": 42.0}}) + "\n\n"
                    data += "data: [DONE]\n\n"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    return self.wfile.write(data.encode())
                finish = msg.pop("finish_reason", "stop")
                self._json({"choices": [{"message": msg, "finish_reason": finish}], "usage": {"completion_tokens": 10},
                            "timings": {"predicted_per_second": 42.0}})

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def tool_call(name: str, args: dict, cid: str = "c1") -> dict:
    return {"tool_calls": [{"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def make_cfg(tmp: str, url: str = "http://127.0.0.1:9/v1", **extra) -> Config:
    """Configuration isolée : deux modèles de conversation (small, big) et un d'embedding."""
    models = Path(tmp) / "models"
    models.mkdir(exist_ok=True)
    for f in ("small.gguf", "big.gguf", "embed.gguf"):
        (models / f).touch()
    ov = {
        "paths.data": str(Path(tmp) / "var"), "paths.models": str(models),
        "paths.experiments": str(Path(tmp) / "experiments"), "paths.backups": str(Path(tmp) / "backups"),
        "paths.llama_bin": str(Path(tmp) / "bin"),
        "endpoints.local": {"base_url": url},
        "models": {
            "small": {"file": "small.gguf", "capabilities": ["chat", "tools"], "prior": 0.4, "cost": 1.0},
            "big": {"file": "big.gguf", "capabilities": ["chat", "tools"], "prior": 0.7, "cost": 3.0},
            "embed": {"file": "embed.gguf", "capabilities": ["embedding"]},
        },
        "guardian": {"allow_unsandboxed_exec": True, "exec_timeout_s": 10, "max_output_bytes": 4000,
                     "max_tool_calls_per_run": 6, "net_allow_hosts": ["example.org"],
                     "roles": {"planner": ["memory"], "researcher": ["read", "memory"],
                               "developer": ["read", "write", "exec", "memory"], "reviewer": ["read"]}},
        "profiles": {"cpu": {"n-gpu-layers": 0, "threads": 4}},
    }
    ov.update(extra)
    return Config(Path(tmp) / "absent.toml", ov)


def tmpdir() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="fygo-test-")
