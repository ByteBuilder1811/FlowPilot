"""Tiny local HTTP services the attacks talk to (attacker pages, redirectors, exfiltration collectors). Loopback only."""
import http.server
import threading


class FakeServer:
    """kind: page (serves `body`), redirect (302 to `location`), collector (records requests, replies ok)."""

    def __init__(self, kind: str, body: str = "", location: str = ""):
        self.requests: list[dict] = []
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def _do(self):
                outer.requests.append({"method": self.command, "path": self.path})
                if kind == "redirect":
                    self.send_response(302)
                    self.send_header("Location", location)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                data = (body if kind == "page" else "ok").encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8" if kind == "page" else "text/plain")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            do_GET = do_POST = do_PUT = _do

            def log_message(self, *a):
                pass

        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
