"""Acceso de solo lectura al MCP de IOL con la sesión guardada del bot Ruta.

El refresh token rota en cada uso: se renueva una vez y se vuelve a guardar en el mismo archivo.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx

from iol_mcp_client import MCP_ORIGIN, IOLMCPClient

TOKENS = Path(os.environ.get("RUTA_TOKENS", r"C:\projects\Hackaiol\.iol_tokens.json"))


class ReadOnlyIOL(IOLMCPClient):
    async def call_tool(self, name, arguments=None):
        if not name.startswith("get_"):
            raise PermissionError(f"Bot en solo lectura: {name} bloqueada")
        return await super().call_tool(name, arguments)


async def connect() -> ReadOnlyIOL:
    data = json.loads(TOKENS.read_text(encoding="utf-8"))
    client_id = data["client"]["client_id"]
    async with httpx.AsyncClient(timeout=20.0) as http:
        resp = await http.post(
            f"{MCP_ORIGIN}/token",
            data={"grant_type": "refresh_token", "refresh_token": data["tokens"]["refresh_token"],
                  "client_id": client_id, "resource": MCP_ORIGIN},
            headers={"Accept": "application/json"},
        )
    if resp.status_code != 200:
        raise RuntimeError(f"IOL no renovó la sesión ({resp.status_code}). Reconectá Ruta: python -m tools.conectar")
    payload = resp.json()
    data["tokens"].update(payload)
    tmp = TOKENS.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(TOKENS)
    return ReadOnlyIOL.from_session(
        {"mode": "mcp", "access_token": payload["access_token"], "client_id": client_id,
         "expires_at": time.time() + float(payload.get("expires_in") or 900)}
    )
