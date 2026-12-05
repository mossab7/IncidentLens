"""Deterministic, test-only Ollama-compatible embedding HTTP fixture."""

from __future__ import annotations

import hashlib
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from math import sqrt

DIMENSIONS = 768
RETRY_SENTINEL = "incidentlens-e2e-provider-unavailable-once"
failed_sentinels: set[str] = set()


def embed(text: str) -> list[float]:
    """Produce stable token-hash vectors so Compose tests need no model download."""
    vector = [0.0] * DIMENSIONS
    tokens = re.findall(r"[\w.-]+", text.casefold())
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % DIMENSIONS
        vector[index] += 1.0 if digest[4] & 1 else -1.0
    magnitude = sqrt(sum(value * value for value in vector))
    if magnitude:
        vector = [value / magnitude for value in vector]
    return vector


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 - stdlib handler API
        if self.path != "/healthz":
            self.send_error(404)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def do_POST(self) -> None:  # noqa: N802 - stdlib handler API
        if self.path != "/api/embed":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 2_000_000:
                self.send_error(413)
                return
            payload = json.loads(self.rfile.read(length))
            inputs = payload.get("input") if isinstance(payload, dict) else None
            if not isinstance(inputs, list) or not 1 <= len(inputs) <= 128:
                self.send_error(422)
                return
            if any(
                not isinstance(value, str) or not value or len(value) > 8000 for value in inputs
            ):
                self.send_error(422)
                return
            if (
                any(RETRY_SENTINEL in value for value in inputs)
                and RETRY_SENTINEL not in failed_sentinels
            ):
                failed_sentinels.add(RETRY_SENTINEL)
                self.send_error(503)
                return
            body = json.dumps({"embeddings": [embed(value) for value in inputs]}).encode("utf-8")
        except (ValueError, json.JSONDecodeError):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *_args: object) -> None:
        # Test content may be sensitive; do not log request bodies or paths.
        return


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 11434), Handler).serve_forever()
