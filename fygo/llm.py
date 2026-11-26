"""Client minimal pour API compatible OpenAI (llama-server, ou tout autre fournisseur)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request


class LLMError(RuntimeError):
    pass


def _post(url: str, payload: dict, key: str | None, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        ra = (e.headers.get("Retry-After") if e.headers is not None else None) or ""
        # V0.23 : délai demandé par le serveur (429 / 503), repris par fygo/resilience.py pour l'attente avant nouvel essai
        raise LLMError(f"HTTP {e.code}{f' (retry-after={ra.strip()[:20]})' if ra.strip() else ''}: "
                       f"{e.read()[:500].decode(errors='replace')}") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise LLMError(f"{type(e).__name__}: {e}") from e


def health(base_url: str, timeout: float = 2.0, key: str | None = None) -> bool:
    req = urllib.request.Request(base_url.rstrip("/") + "/models")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def chat(base_url: str, model: str, messages: list, *, tools: list | None = None, key: str | None = None,
         temperature: float = 0.2, max_tokens: int = 2048, timeout: float = 900.0, extra: dict | None = None) -> dict:
    """Retourne {content, reasoning, tool_calls, usage, tps, seconds, model}. `extra` : champs supplémentaires de la requête
    (ex. {"chat_template_kwargs": {"reasoning_effort": "low"}}), jamais les champs ci-dessus."""
    payload = {"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
    if extra:
        payload.update({k: v for k, v in extra.items() if k not in payload and k != "tools"})
    if tools:
        payload["tools"] = tools
    t0 = time.time()
    data = _post(base_url.rstrip("/") + "/chat/completions", payload, key, timeout)
    dt = time.time() - t0
    try:
        choice = data["choices"][0]
        msg = choice["message"]
    except (KeyError, IndexError) as e:
        raise LLMError(f"réponse inattendue: {str(data)[:300]}") from e
    usage = data.get("usage") or {}
    tps = (data.get("timings") or {}).get("predicted_per_second")
    if tps is None and usage.get("completion_tokens") and dt > 0:
        tps = usage["completion_tokens"] / dt
    return {
        "content": msg.get("content") or "",
        "reasoning": msg.get("reasoning_content") or "",
        "tool_calls": msg.get("tool_calls") or [],
        "usage": usage, "tps": tps, "seconds": dt, "model": model,
        # raisonnement qui épuise le budget de jetons : réponse vide, à ne pas confondre avec une réponse fausse
        "truncated": choice.get("finish_reason") == "length" and not msg.get("content") and not msg.get("tool_calls"),
        "prompt_tps": (data.get("timings") or {}).get("prompt_per_second"),
        "finish_reason": choice.get("finish_reason"),
    }


def stream(base_url: str, payload: dict, *, key: str | None = None, timeout: float = 900.0):
    """Ouvre une réponse SSE (`stream: true`) et rend ses lignes brutes au fil de l'eau."""
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions",
                                 data=json.dumps({**payload, "stream": True}).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    if key:
        req.add_header("Authorization", f"Bearer {key}")
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        ra = (e.headers.get("Retry-After") if e.headers is not None else None) or ""
        # V0.23 : délai demandé par le serveur (429 / 503), repris par fygo/resilience.py pour l'attente avant nouvel essai
        raise LLMError(f"HTTP {e.code}{f' (retry-after={ra.strip()[:20]})' if ra.strip() else ''}: "
                       f"{e.read()[:500].decode(errors='replace')}") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise LLMError(f"{type(e).__name__}: {e}") from e

    def lines():
        with r:
            yield from r
    return lines()


def embed(base_url: str, model: str, texts: list[str], *, key: str | None = None, timeout: float = 120.0) -> list[list[float]]:
    data = _post(base_url.rstrip("/") + "/embeddings", {"model": model, "input": texts}, key, timeout)
    return [d["embedding"] for d in sorted(data["data"], key=lambda d: d.get("index", 0))]


def rerank(base_url: str, model: str, query: str, documents: list[str], *, key: str | None = None, timeout: float = 120.0) -> list[float]:
    """Scores de pertinence (un par document, dans l'ordre fourni) par le point d'accès /v1/rerank de llama-server."""
    data = _post(base_url.rstrip("/") + "/rerank", {"model": model, "query": query, "documents": documents}, key, timeout)
    scores = [0.0] * len(documents)
    for r in data.get("results", []):
        scores[r["index"]] = float(r["relevance_score"])
    return scores
