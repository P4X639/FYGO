"""Fournisseur distant SIMULÉ : un faux service compatible OpenAI, local, pour démontrer et tester l'orchestration hybride.

Il ne contacte aucun service extérieur et ne coûte rien. Ses réponses commencent toujours par « [SIMULATION] » et
ses prix (déclarés dans le registre de modèles) sont fictifs : ils servent à exercer le gestionnaire de budgets.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def serve(host: str = "127.0.0.1", port: int = 0, name: str = "fournisseur simulé") -> ThreadingHTTPServer:
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, obj, code=200):
            data = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._json({"object": "list", "data": [{"id": "simulated", "object": "model"}]})

        def do_POST(self):
            p = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            msgs = p.get("messages", [])
            last = str(msgs[-1].get("content", "")) if msgs else ""
            text = (f"[SIMULATION] Réponse du {name} (modèle « {p.get('model')} »). Aucun modèle distant réel n'a été appelé : ce texte "
                    f"démontre le circuit d'escalade, de réservation et de comptabilisation. Demande reçue ({len(last)} caractères) : « {last[:160]} »")
            tin = sum(len(str(m.get("content") or "")) for m in msgs) // 4
            self._json({"model": p.get("model"), "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": tin, "completion_tokens": len(text) // 4, "total_tokens": tin + len(text) // 4}})

    srv = ThreadingHTTPServer((host, port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
