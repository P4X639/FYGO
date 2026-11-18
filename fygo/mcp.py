"""Serveur MCP (Model Context Protocol) de FYGO OS, transport stdio, sans dépendance.

Expose à un client MCP local (Claude Code, un IDE, un autre agent) la mémoire, les
missions, l'état et le routage de FYGO OS. JSON-RPC 2.0, un message par ligne sur
stdin/stdout ; rien d'autre ne doit être écrit sur stdout.

Le serveur n'ouvre aucun port : il n'est joignable que par le processus qui le lance.
Les outils qui modifient l'état (mémoire, missions) passent par les mêmes garde-fous
que la ligne de commande ; chaque appel est journalisé (événement `mcp`).
"""
from __future__ import annotations

import json
import sys

from .version import info as _vinfo


def _version() -> str:
    v = _vinfo()
    return v["stable"] if v["channel"] == "stable" else f"{v['stable']}+dev{v['development'] or ''}.{v['commit'] or ''}"
from .llm import LLMError

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")


def _tool(name: str, desc: str, props: dict, required: list[str] | None = None, read_only: bool = True) -> dict:
    return {"name": name, "description": desc,
            "inputSchema": {"type": "object", "properties": props, "required": required or []},
            "annotations": {"readOnlyHint": read_only}}


TOOLS = [
    _tool("fygo_status", "État de FYGO OS : modèles, scores mesurés, plan de calcul, mémoire, services.", {}),
    _tool("fygo_memory_search", "Recherche hybride (plein texte + vecteurs) dans la mémoire persistante.",
          {"query": {"type": "string"}, "k": {"type": "integer", "default": 5},
           "kind": {"type": "string", "description": "note, lesson, discovery… (facultatif)"}}, ["query"]),
    _tool("fygo_memory_save", "Enregistre une note dans la mémoire persistante.",
          {"text": {"type": "string"}, "kind": {"type": "string", "default": "note"}}, ["text"], read_only=False),
    _tool("fygo_ask", "Question à un modèle local, routée par catégorie et par préférence (qualité ou vitesse).",
          {"question": {"type": "string"},
           "category": {"type": "string", "enum": ["reasoning", "code", "agent"], "default": "reasoning"},
           "prefer": {"type": "string", "enum": ["quality", "speed"], "default": "quality"}}, ["question"]),
    _tool("fygo_mission", "Lance une mission multi-agents (plan, exécution outillée, relecture indépendante). "
          "Peut durer plusieurs minutes. Avec `repo` : travail sur un clone d'un dépôt Git local, tests comme critère "
          "d'arrêt, résultat sous forme de correctif (le dépôt d'origine n'est pas modifié).",
          {"goal": {"type": "string"}, "repo": {"type": "string", "description": "chemin d'un dépôt Git local (facultatif)"},
           "tests": {"type": "string", "description": "commande de tests du dépôt (facultatif)"}}, ["goal"], read_only=False),
    _tool("fygo_missions", "Liste les dernières missions, ou le détail d'une mission (journal compris).",
          {"id": {"type": "integer"}, "limit": {"type": "integer", "default": 10}}),
    _tool("fygo_kb_list", "Bases de connaissances documentaires disponibles (documents, extraits).", {}),
    _tool("fygo_kb_search", "Recherche hybride (lexicale + sémantique, reclassement local) dans les bases de connaissances ; "
          "chaque extrait porte son renvoi exact.",
          {"query": {"type": "string"}, "kbs": {"type": "array", "items": {"type": "string"}, "description": "bases à interroger (toutes par défaut)"},
           "k": {"type": "integer", "default": 5}}, ["query"]),
    _tool("fygo_kb_ask", "Réponse d'un modèle local fondée sur les extraits des bases de connaissances, avec citations vérifiées.",
          {"question": {"type": "string"}, "kbs": {"type": "array", "items": {"type": "string"}}}, ["question"]),
    _tool("fygo_skills", "Catalogue des skills (format Agent Skills) : nom, version, étapes, état, description.", {}),
    _tool("fygo_skill_run", "Exécute le script d'un skill sur un texte (isolé, sans réseau) : anonymisation, extraction, analyse CSV, contrôle…",
          {"name": {"type": "string"}, "text": {"type": "string"}, "params": {"type": "object"}}, ["name", "text"]),
    _tool("fygo_report", "Auto-diagnostic tiré du journal : échecs, refus, modèles non évalués.", {}),
]


class Server:
    def __init__(self, system):
        self.s = system

    # --- outils ---------------------------------------------------------------------
    def call(self, name: str, a: dict):
        s = self.s
        if name == "fygo_status":
            return s.status()
        if name == "fygo_memory_search":
            return s.memory.search(str(a["query"]), k=max(1, min(int(a.get("k", 5)), 20)), kind=a.get("kind") or None)
        if name == "fygo_memory_save":
            return {"id": s.memory.add(str(a.get("kind") or "note"), str(a["text"]), {"source": "mcp"})}
        if name == "fygo_ask":
            r = s.brain.chat(a.get("category", "reasoning"), [{"role": "user", "content": str(a["question"])}],
                             prefer=a.get("prefer", "quality"), actor="mcp")
            return {"answer": r["content"], "model": r["model"], "seconds": round(r["seconds"], 1)}
        if name == "fygo_mission":
            return s.orchestrator.run(str(a["goal"]), repo=a.get("repo") or None, test_cmd=a.get("tests") or None)
        if name == "fygo_missions":
            if a.get("id") is not None:
                rows = s.store.rows("SELECT * FROM missions WHERE id=?", (int(a["id"]),))
                if not rows:
                    raise KeyError(f"mission {a['id']} inconnue")
                return {**rows[0], "events": list(reversed(s.store.events(int(a["id"]), 200)))}
            return s.store.rows("SELECT * FROM missions ORDER BY id DESC LIMIT ?", (max(1, min(int(a.get("limit", 10)), 50)),))
        if name == "fygo_kb_list":
            return s.knowledge.list()
        if name in ("fygo_kb_search", "fygo_kb_ask"):
            known = s.knowledge.names()
            kbs = [str(k) for k in (a.get("kbs") or s.knowledge.auto_names())]
            if set(kbs) - set(known):
                raise KeyError(f"base inconnue : {sorted(set(kbs) - set(known))}")
            if name == "fygo_kb_ask":
                r = s.knowledge.answer(str(a["question"]), kbs)
                return {k: r[k] for k in ("answer", "cited", "invalid_citations", "sources") if k in r}
            hits = s.knowledge.search(str(a["query"]), kbs, k=max(1, min(int(a.get("k", 5)), 12)))["hits"]
            return [{k: h.get(k) for k in ("cite", "kb", "name", "section", "license", "url", "text")} for h in hits]
        if name == "fygo_skills":
            return [{k: c.get(k) for k in ("name", "version", "kind", "stages", "enabled", "description")} for c in s.skills.catalog()]
        if name == "fygo_skill_run":
            r = s.skills.run(str(a["name"]), str(a["text"]), a.get("params") or {})
            return {k: v for k, v in r.items() if k != "private"}          # la table de correspondance d'une anonymisation ne sort jamais
        if name == "fygo_report":
            from .insight import report
            return report(s.store)
        raise KeyError(f"outil inconnu : {name}")

    # --- protocole ------------------------------------------------------------------
    def handle(self, msg: dict) -> dict | None:
        mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
        if mid is None:      # notification : aucune réponse
            return None

        def ok(result):
            return {"jsonrpc": "2.0", "id": mid, "result": result}

        def err(code, text):
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": text}}

        if method == "initialize":
            asked = params.get("protocolVersion")
            return ok({"protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
                       "capabilities": {"tools": {}}, "serverInfo": {"name": "fygo-os", "version": _version()}})
        if method == "ping":
            return ok({})
        if method == "tools/list":
            return ok({"tools": TOOLS})
        if method == "tools/call":
            name, args = params.get("name", ""), params.get("arguments") or {}
            if name not in {t["name"] for t in TOOLS}:
                return err(-32602, f"outil inconnu : {name}")
            try:
                res, failed = self.call(name, args), False
            except (LLMError, KeyError, ValueError, TypeError) as e:
                res, failed = f"{type(e).__name__}: {e}", True
            self.s.store.event("mcp", {"tool": name, "args": {k: str(v)[:200] for k, v in args.items()}, "error": failed}, actor="mcp")
            text = res if isinstance(res, str) else json.dumps(res, ensure_ascii=False, default=str)
            return ok({"content": [{"type": "text", "text": text}], "isError": failed})
        return err(-32601, f"méthode inconnue : {method}")

    def serve(self, rin=None, rout=None) -> None:
        rin, rout = rin or sys.stdin, rout or sys.stdout
        for line in rin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
                resp = self.handle(msg) if isinstance(msg, dict) else \
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "requête invalide"}}
            except json.JSONDecodeError:
                resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON invalide"}}
            if resp is not None:
                rout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                rout.flush()
