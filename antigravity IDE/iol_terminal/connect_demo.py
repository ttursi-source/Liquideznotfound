"""One-time login that lets the deployed app show the team's simulated account.

    python "antigravity IDE/iol_terminal/connect_demo.py"

Opens IOL's official OAuth page, then writes IOL_DEMO_CLIENT_ID and IOL_DEMO_REFRESH_TOKEN
to .env.demo at the repository root (ignored by git). Copy both into the host's secrets.
The script never prints the token.
"""

from __future__ import annotations

import asyncio
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from iol_mcp_client import IOLMCPClient

PORT = 8766
REDIRECT_URI = f"http://localhost:{PORT}/callback"
ENV_FILE = Path(__file__).resolve().parents[2] / ".env.demo"
params: dict = {}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = parse_qs(urlparse(self.path).query)
        if "code" in query or "error" in query:
            params.update({k: v[0] for k, v in query.items()})
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Listo. Podes cerrar esta pestana.")

    def log_message(self, *args):  # the query string carries the OAuth code
        pass


def save(client_id: str, token: str) -> None:
    ENV_FILE.write_text(f"IOL_DEMO_CLIENT_ID={client_id}\nIOL_DEMO_REFRESH_TOKEN={token}\n", encoding="utf-8")


async def main() -> None:
    client = IOLMCPClient()
    flow = await client.start_oauth_flow(REDIRECT_URI)
    server = HTTPServer(("localhost", PORT), Handler)
    print("Abriendo IOL. Si no se abre, entrá a:\n" + flow["authorize_url"], flush=True)
    webbrowser.open(flow["authorize_url"])
    while not params:
        server.handle_request()
    server.server_close()
    if "error" in params:
        raise SystemExit(f"IOL devolvió un error: {params['error']}")
    await client.complete_oauth_callback(params["code"], params["state"])

    if not client._refresh_token:
        raise SystemExit("IOL no devolvió refresh token.")
    bal = await client.call_tool("get_balance", {})
    ars = (((bal.get("arg_ars") or {}).get("totals") or {}).get("t0")) or 0
    usd = (((bal.get("arg_usd") or {}).get("totals") or {}).get("t0")) or 0
    print(f"Cuenta conectada: ARS {ars:,.2f} · USD {usd:,.2f}")
    save(client._client_id, client._refresh_token)
    print(f"Guardado en {ENV_FILE}")
    print("El token sirve una sola vez: usalo en un solo lugar (tu PC o el deploy), no en los dos.")


if __name__ == "__main__":
    asyncio.run(main())
