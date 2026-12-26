"""The page's server: Python's own `http.server`, reachable from this computer only (DECISIONS.md D-070).

- `GET /`: the page, `page.html`. It needs nothing from the internet, and the browser is told to refuse anything of the kind.
- `GET /api/races`: the races and their starters.
- `GET /api/answer?race=ID&driver=ID&place=N[&n=RACES]`: one answer. The page asks with a growing `n`; the races already
  simulated are used again. When the browser hangs up, because something else was clicked or the page was closed, the
  question is dropped.
"""
from __future__ import annotations

import json
import os
import select
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from f1sim.app.answers import Answers
from f1sim.errors import ConfigError

PAGE = Path(__file__).with_name("page.html")
ONLY_ITSELF = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; connect-src 'self'"


class Handler(BaseHTTPRequestHandler):
    server: Server

    def do_GET(self) -> None:
        if (self.headers.get("Host") or "").partition(":")[0] not in ("127.0.0.1", "localhost"):
            return self._send(403, {"error": "only this computer can use this address"})      # a web site posing as this one
        address = urlsplit(self.path)
        if address.path == "/":
            return self._reply(200, "text/html", PAGE.read_bytes(), {"Content-Security-Policy": ONLY_ITSELF})
        if address.path == "/api/races":
            return self._send(200, self.server.answers.overview())
        if address.path != "/api/answer":
            return self._send(404, {"error": f"nothing at {address.path}"})
        asked = dict(parse_qsl(address.query))
        try:
            question = asked["race"], asked["driver"], int(asked["place"]), int(asked["n"]) if "n" in asked else None
        except (KeyError, ValueError):
            return self._send(400, {"error": "a question needs race, driver and place; place and n are whole numbers"})
        try:
            answer = self.server.answers.ask(*question, stop=self._gone)
        except ConfigError as exc:
            return self._send(400, {"error": str(exc)})
        if answer is not None:
            self._send(200, answer)

    def _gone(self) -> bool:
        """Whether the browser has hung up: then nothing is left to read, not even later."""
        try:
            readable, _, _ = select.select([self.connection], [], [], 0)
            return bool(readable) and not self.connection.recv(1, socket.MSG_PEEK)
        except OSError:
            return True

    def _send(self, status: int, content: dict[str, Any]) -> None:
        self._reply(status, "application/json", json.dumps(content, ensure_ascii=False, allow_nan=False).encode("utf-8"))

    def _reply(self, status: int, kind: str, body: bytes, headers: dict[str, str] | None = None) -> None:
        try:
            self.send_response(status)
            for name, value in {"Content-Type": f"{kind}; charset=utf-8", "Content-Length": str(len(body)), "Cache-Control": "no-store",
                                **(headers or {})}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            pass                                       # it hung up in the meantime

    def log_message(self, format: str, *args: Any) -> None:
        pass                                           # the window shows progress and errors, not every request


class Server(ThreadingHTTPServer):
    """Takes the port at once; `answers` must be set before `serve_forever`."""

    answers: Answers
    allow_reuse_address = os.name != "nt"              # on Windows, Python's default lets two programs share a port unnoticed

    def __init__(self, port: int) -> None:
        try:
            super().__init__(("127.0.0.1", port), Handler)
        except (OSError, OverflowError) as exc:
            raise ConfigError(f"cannot use port {port} ({exc}). Is `f1sim app` already running in another window? "
                              "--port picks another port") from None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"
