"""Local HTTP fixture that represents an unavailable configured decision provider."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    server_version = "IncidentLensDemoUnavailableDecisionProvider/1"

    def _send(self, status: int, body: bytes, content_type: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/healthz":
            self._send(200, b'{"status":"ready"}')
            return
        self._send(404, b'{"detail":"not found"}')

    def do_POST(self) -> None:  # noqa: N802
        # Do not echo the prompt or request headers into logs or error content.
        self._send(503, b'{"error":"configured demo decision provider is unavailable"}')

    def log_message(self, _format: str, *_args: object) -> None:
        return


def main() -> None:
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()


if __name__ == "__main__":
    main()
