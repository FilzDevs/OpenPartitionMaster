"""Start the local OpenPartitionMaster interface."""
import argparse
import hmac
import json
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import storage

ROOT = Path(__file__).resolve().parent
TOKEN = secrets.token_urlsafe(32)
CHANGE_LOCK = threading.Lock()
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}

class Handler(BaseHTTPRequestHandler):
    def trusted_host(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def respond(self, status, content, mimetype="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", mimetype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(content)

    def json(self, status, payload):
        self.respond(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def authenticated(self):
        return self.trusted_host() and hmac.compare_digest(self.headers.get("X-Session", ""), TOKEN)

    def do_GET(self):
        if not self.trusted_host():
            self.send_error(403)
        elif self.path in ASSETS:
            filename, mimetype = ASSETS[self.path]
            self.respond(200, (ROOT / "ui" / filename).read_bytes(), mimetype)
        elif self.path == "/api/disks" and self.authenticated():
            try:
                self.json(200, {"disks": storage.disks(), "windows": storage.WINDOWS})
            except Exception as error:
                self.json(400, {"error": str(error)})
        else:
            self.send_error(404)

    def do_POST(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        if self.path != "/api/apply" or not self.authenticated() or self.headers.get("Origin") != origin:
            self.send_error(403)
            return
        if not CHANGE_LOCK.acquire(blocking=False):
            self.json(409, {"error": "Eine Aktion läuft bereits."})
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            storage.require(0 < length <= 64 * 1024, "Ungültige Anfragegröße.")
            operation = json.loads(self.rfile.read(length))
            self.json(200, {"output": storage.apply(operation)})
        except Exception as error:
            self.json(400, {"error": str(error)})
        finally:
            CHANGE_LOCK.release()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="Nur die lokale URL ausgeben")
    config = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/#{TOKEN}"
        print(url, flush=True)
        if not config.no_browser:
            threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    main()
