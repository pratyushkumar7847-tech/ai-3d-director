#!/usr/bin/env python3
"""Remote Streamable HTTP MCP endpoint for AI 3D Director (Bearer auth)."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server as mcp_core  # noqa: E402

MCP_TOKEN = os.environ.get("MCP_TOKEN", "").strip()
PORT = int(os.environ.get("PORT", "8765"))
HOST = os.environ.get("HOST", "0.0.0.0")


class MCPHandler(BaseHTTPRequestHandler):
    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authed(self) -> bool:
        if not MCP_TOKEN:
            return True
        return self.headers.get("Authorization", "") == f"Bearer {MCP_TOKEN}"

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        if self.path in ("/", "/health"):
            return self._json(200, {
                "ok": True,
                "server": mcp_core.SERVER_INFO,
                "tool_count": len(mcp_core.TOOLS),
                "auth_required": bool(MCP_TOKEN),
                "endpoint": "/mcp",
            })
        return self._json(404, {"ok": False, "error": "Not found"})

    def do_POST(self) -> None:
        if self.path != "/mcp":
            return self._json(404, {"ok": False, "error": "Use POST /mcp"})
        if not self._authed():
            return self._json(401, {"ok": False, "error": "Unauthorized"})
        length = int(self.headers.get("Content-Length", "0"))
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return self._json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})

        msg_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}
        if msg_id is None:
            self.send_response(202)
            self._cors()
            self.end_headers()
            return
        try:
            if method == "initialize":
                res = {"protocolVersion": mcp_core.PROTOCOL_VERSION, "capabilities": {"tools": {}}, "serverInfo": mcp_core.SERVER_INFO}
            elif method == "ping":
                res = {}
            elif method == "tools/list":
                res = {"tools": mcp_core.TOOLS}
            elif method == "tools/call":
                payload = mcp_core._call_tool(params.get("name", ""), params.get("arguments") or {})
                res = {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}], "isError": not bool(payload.get("ok", True))}
            else:
                return self._json(200, {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})
            return self._json(200, {"jsonrpc": "2.0", "id": msg_id, "result": res})
        except Exception as exc:
            return self._json(200, {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(exc)}})

    def log_message(self, fmt: str, *args) -> None:
        return


if __name__ == "__main__":
    print(f"AI 3D Director HTTP MCP listening on http://{HOST}:{PORT}/mcp (auth={'ON' if MCP_TOKEN else 'OFF'})", flush=True)
    ThreadingHTTPServer((HOST, PORT), MCPHandler).serve_forever()
