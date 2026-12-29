"""Hand one userscript to Firefox: serve it on this computer for a few minutes, then stop.

A userscript extension in Firefox can't read files, but it offers Install for any http address ending
.user.js. So `webapps.open_in_firefox()` runs this on its own (stdlib only, no btweakz import), gives
it the script on stdin, and opens the address it prints. Only this computer can reach it, and only at
an address with a random part, so no other page can go looking for it.

    python3 -I handoff.py NAME.user.js [SECONDS] < script      prints the address, serves, exits
"""
import secrets
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def main() -> None:
    name = sys.argv[1]
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 600
    data = sys.stdin.buffer.read()
    path = f"/{secrets.token_urlsafe(12)}/{name}"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            # The Host check stops a website that points its own name at 127.0.0.1.
            right = self.path == path and self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
            body = data if right else b"not here\n"
            self.send_response(200 if right else 404)
            self.send_header("Content-Type", "text/javascript; charset=utf-8" if right else "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    print(f"http://127.0.0.1:{server.server_port}{path}", flush=True)
    sys.stdout.close()
    stop = threading.Timer(seconds, server.shutdown)
    stop.daemon = True
    stop.start()
    server.serve_forever()


if __name__ == "__main__":
    main()
