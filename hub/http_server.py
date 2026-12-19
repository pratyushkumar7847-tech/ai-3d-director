#!/usr/bin/env python3
"""Hardened Remote Streamable HTTP MCP endpoint for AI 3D Director."""
import hmac
import json
import os
import secrets
import sys
import time
from collections import defaultdict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server as mcp_core  # noqa: E402

MCP_TOKEN = os.environ.get("MCP_TOKEN", "").strip()
PORT = int(os.environ.get("PORT", "8765"))
HOST = os.environ.get("HOST", "127.0.0.1")
REMOTE_DENY_TOOLS = {"blender_run_python"}
RATE_LIMIT_PER_MIN = int(os.environ.get("MCP_RATE_LIMIT", "60"))
LOG_FILE = Path(os.environ.get("MCP_AUDIT_LOG", "/tmp/ai_3d_director_audit.log"))
_REQ_LOG = defaultdict(deque)
_SESSIONS = set()


def _audit(event: dict) -> None:
    event["ts"] = round(time.time(), 2)
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
    except OSError:
        pass


def _rate_ok(ip: str) -> bool:
    now = time.time()
    q = _REQ_LOG[ip]
    while q and now - q[0] > 60.0:
        q.popleft()
    if len(q) >= RATE_LIMIT_PER_MIN:
        return False
    q.append(now)
    return True


def _remote_tools() -> list:
    return [t for t in mcp_core.TOOLS if t["name"] not in REMOTE_DENY_TOOLS]


class MCPHandler(BaseHTTPRequestHandler):
    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", os.environ.get("MCP_ALLOW_ORIGIN", "null"))
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, Mcp-Session-Id, MCP-Protocol-Version")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _json(self, code: int, obj: dict, session_id: str = "") -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self._cors()
        if session_id:
            self.send_header("Mcp-Session-Id", session_id)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authed(self) -> bool:
        if not MCP_TOKEN or len(MCP_TOKEN) < 32:
            return False
        got = self.headers.get("Authorization", "")
        expected = f"Bearer {MCP_TOKEN}"
        return hmac.compare_digest(got, expected)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        if self.path == "/health":
            return self._json(200, {
                "ok": True,
                "server": mcp_core.SERVER_INFO,
                "tool_count": len(_remote_tools()),
                "auth_configured": len(MCP_TOKEN) >= 32,
                "endpoint": "/mcp",
            })
        if self.path == "/mcp":
            return self._json(405, {"ok": False, "error": "Use POST /mcp (SSE GET stream disabled)"})
        return self._json(404, {"ok": False, "error": "Not found"})

    def do_POST(self) -> None:
        ip = self.client_address[0]
        if self.path != "/mcp":
            return self._json(404, {"ok": False, "error": "Use POST /mcp"})
        if not _rate_ok(ip):
            _audit({"ip": ip, "event": "rate_limited"})
            return self._json(429, {"ok": False, "error": "Rate limit exceeded"})
        if not self._authed():
            _audit({"ip": ip, "event": "unauthorized"})
            return self._json(401, {"ok": False, "error": "Unauthorized (set MCP_TOKEN >= 32 chars)"})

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

        sid = ""
        try:
            if method == "initialize":
                sid = secrets.token_hex(16)
                _SESSIONS.add(sid)
                res = {"protocolVersion": mcp_core.PROTOCOL_VERSION, "capabilities": {"tools": {}}, "serverInfo": mcp_core.SERVER_INFO}
                _audit({"ip": ip, "method": method})
            elif method == "ping":
                res = {}
            elif method == "tools/list":
                res = {"tools": _remote_tools()}
            elif method == "tools/call":
                tname = str(params.get("name", ""))
                if tname in REMOTE_DENY_TOOLS:
                    _audit({"ip": ip, "method": method, "tool": tname, "blocked": True})
                    return self._json(403, {"ok": False, "error": f"Tool disabled on remote HTTP: {tname}"})
                _audit({"ip": ip, "method": method, "tool": tname})
                payload = mcp_core._call_tool(tname, params.get("arguments") or {})
                res = {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}], "isError": not bool(payload.get("ok", True))}
            else:
                return self._json(200, {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})
            return self._json(200, {"jsonrpc": "2.0", "id": msg_id, "result": res}, session_id=sid)
        except Exception as exc:
            _audit({"ip": ip, "method": method, "error": str(exc)})
            return self._json(200, {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32603, "message": str(exc)}})

    def log_message(self, fmt: str, *args) -> None:
        return


if __name__ == "__main__":
    if len(MCP_TOKEN) < 32:
        print("WARNING: Set MCP_TOKEN with >= 32 random chars (e.g. openssl rand -hex 32)", flush=True)
    print(f"AI 3D Director Hardened HTTP MCP listening on http://{HOST}:{PORT}/mcp (remote_tools={len(_remote_tools())})", flush=True)
    ThreadingHTTPServer((HOST, PORT), MCPHandler).serve_forever()
