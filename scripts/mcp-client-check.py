"""Vérifie le serveur MCP de FYGO OS avec le client officiel (SDK Python `mcp`, MIT).

Usage : ~/upstream/venv-tools/bin/python scripts/mcp-client-check.py
Le SDK n'est pas une dépendance de FYGO OS : il ne sert qu'à ce contrôle d'interopérabilité.
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


async def main() -> int:
    params = StdioServerParameters(command="/usr/bin/python3", args=["-m", "fygo", "mcp"], cwd=str(ROOT))
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        init = await s.initialize()
        print("serveur :", init.server_info.name, init.server_info.version, "— protocole", init.protocol_version)
        tools = (await s.list_tools()).tools
        print("outils  :", ", ".join(t.name for t in tools))
        res = await s.call_tool("fygo_status", {})
        status = json.loads(res.content[0].text)
        print("état    :", ", ".join(sorted(status))[:200])
        res = await s.call_tool("fygo_memory_search", {"query": "llama-server contexte", "k": 2})
        print("mémoire :", len(json.loads(res.content[0].text)), "résultat(s), erreur =", res.is_error)
        res = await s.call_tool("fygo_missions", {"limit": 3})
        print("missions:", [m["id"] for m in json.loads(res.content[0].text)])
        res = await s.call_tool("fygo_missions", {"id": 999999})
        print("erreur attendue :", res.is_error, res.content[0].text[:60])
        assert res.is_error and len(tools) >= 12
        res = await s.call_tool("fygo_kb_list", {})
        print("bases   :", [k["name"] for k in json.loads(res.content[0].text)])
        res = await s.call_tool("fygo_kb_search", {"query": "QLoRA 4-bit quantization memory", "k": 2})
        hits = json.loads(res.content[0].text)
        print("kb      :", [(h["cite"], (h["text"] or "")[:60]) for h in hits], "erreur =", res.is_error)
        res = await s.call_tool("fygo_skills", {})
        print("skills  :", len(json.loads(res.content[0].text)))
        res = await s.call_tool("fygo_skill_run", {"name": "anonymisation", "text": "Écrire à jean.dupont@exemple.fr ou au 06 12 34 56 78."})
        out = json.loads(res.content[0].text)
        print("skill   :", out.get("text"), "| clés :", sorted(out), "erreur =", res.is_error)
        assert "exemple.fr" not in out.get("text", "x@exemple.fr") and "private" not in out and hits
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
