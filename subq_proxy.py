import json
import os
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UP_HOST = "api.subq.ai"
UP_PORT = 443
PORT = int(os.environ.get("PORT", "10000"))


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _forward(self, body):
        try:
            req = json.loads(body) if body else {}
        except Exception:
            req = {}
        if "chat/completions" in self.path and req:
            req["temperature"] = 1
            if str(req.get("reasoning_effort", "")).lower() == "none":
                req["reasoning_effort"] = "low"
            # SubQ burns tokens on reasoning before answering; enforce a floor
            # so the final content always has room after reasoning.
            try:
                mt = int(req.get("max_tokens") or 0)
            except (TypeError, ValueError):
                mt = 0
            if mt < 4096:
                req["max_tokens"] = 4096
        newbody = json.dumps(req).encode()
        c = http.client.HTTPSConnection(UP_HOST, UP_PORT, timeout=300)
        hdrs = {k: v for k, v in self.headers.items()
                if k.lower() not in ("host", "connection", "content-length", "transfer-encoding")}
        hdrs["Content-Length"] = str(len(newbody)) if body else "0"
        hdrs["Accept"] = "application/json, text/event-stream"
        c.request("POST", self.path, body=newbody, headers=hdrs)
        r = c.getresponse()
        data = r.read()
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() in ("content-type", "cache-control", "x-request-id"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
        c.close()

    def do_GET(self):
        if self.path in ("/", "/healthz"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok":true}')
            return
        try:
            self._forward(b"")
        except Exception:
            self.send_error(502)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        try:
            self._forward(body)
        except Exception:
            self.send_error(502)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
