
#!/usr/bin/env python3
"""AIIA Web Studio Server.

Serves the web studio UI and proxies API requests to the AIIA
HTTP SSE server. The AIIA server must already be running.
"""

import http.server
import socketserver
import threading
import urllib.request
import urllib.error
import json
import sys
import os
from pathlib import Path

PORT = 8080
WEB_DIR = Path(__file__).parent / "static"
HTML_FILE = WEB_DIR / "index.html"
AIIA_HOST = "127.0.0.1"
AIIA_PORT = 9877
AIIA_URL = None  # set in main


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class WebStudioHandler(http.server.BaseHTTPRequestHandler):
    """Serves static files and proxies AIIA API requests."""

    def log_message(self, fmt, *args):
        """Minimal logging to stderr."""
        sys.stderr.write("[WS] %s\n" % (fmt % args,))

    # ── Helpers ──────────────────────────────────────────────
    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, code, data):
        self._send(code, json.dumps(data), "application/json")

    def _proxy(self, method=None, path=None, body=None, extra_headers=None):
        """Proxy a request to the AIIA server. Streams SSE responses."""
        if method is None:
            method = self.command
        if path is None:
            path = self.path

        url = f"{AIIA_URL}{path}"
        headers = {}
        for k, v in self.headers.items():
            if k.lower() not in ("host", "content-length"):
                headers[k] = v
        if extra_headers:
            headers.update(extra_headers)

        req_data = body if body is not None else b""
        req = urllib.request.Request(url, data=req_data, headers=headers, method=method)

        # SSE streams need indefinite timeout; regular API calls use 120s
        is_sse_path = path.split("?")[0] in ("/events", "/chat") or path.startswith("/events") or path.startswith("/chat")
        timeout = None if is_sse_path else 120

        resp = None
        try:
            resp = urllib.request.urlopen(req, timeout=timeout)
            resp_code = resp.getcode()
            ctype = resp.headers.get("Content-Type", "")
            # Stream SSE / chunked responses instead of buffering
            is_stream = "text/event-stream" in ctype or is_sse_path
            if is_stream:
                self.send_response(resp_code)
                # Copy safe headers
                for hk, hv in resp.headers.items():
                    lk = hk.lower()
                    if lk in ("content-length", "connection", "transfer-encoding"):
                        continue
                    self.send_header(hk, hv)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    while True:
                        chunk = resp.read(8192)
                        if not chunk:
                            break
                        try:
                            self.wfile.write(chunk)
                            self.wfile.flush()
                        except (BrokenPipeError, ConnectionResetError, OSError):
                            break
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                except Exception:
                    pass
                finally:
                    try:
                        resp.close()
                    except Exception:
                        pass
                return
            resp_body = resp.read()
            resp_type = resp.headers.get("Content-Type", "application/json")
            self._send(resp_code, resp_body, resp_type)
        except urllib.error.HTTPError as e:
            # Try to stream error body as well
            try:
                resp_body = e.read()
            except Exception:
                resp_body = b""
            ctype = e.headers.get("Content-Type", "application/json") if hasattr(e, 'headers') and e.headers else "application/json"
            if "text/event-stream" in ctype:
                self.send_response(e.code)
                for hk, hv in e.headers.items():
                    if hk.lower() in ("content-length", "connection", "transfer-encoding"):
                        continue
                    self.send_header(hk, hv)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                if resp_body:
                    try:
                        self.wfile.write(resp_body)
                    except Exception:
                        pass
                return
            self._send(e.code, resp_body, ctype)
        except Exception as e:
            # Don't send 502 if we already sent headers for streaming
            try:
                self._send(502, json.dumps({"error": str(e)}))
            except Exception:
                pass
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass

    def do_OPTIONS(self):
        """CORS preflight for proxied API."""
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Project-Path, X-Client-Id")
        self.send_header("Access-Control-Max-Age", "86400")
        self.end_headers()

    # ── GET routes ───────────────────────────────────────────
    def do_GET(self):
        p = self.path.split("?")[0]

        if p in ("/", "/index.html", ""):
            self._serve_html()
        elif p.startswith("/static/"):
            self._serve_static(p[len("/static/"):])
        elif p in ("/health", "/health/"):
            self._send_json(200, {"status": "ok", "service": "web_studio",
                                  "aiia": AIIA_URL or "not configured"})
        elif p in ("/favicon.ico", "/favicon.png"):
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        elif p in ("/events", "/events/"):
            self._proxy(method="GET")
        elif p in ("/history",):
            self._proxy(method="GET")
        elif p in ("/api/files/list",):
            self._proxy(method="GET")
        elif p in ("/api/files/read",):
            self._proxy(method="GET")
        elif p.startswith("/api/personas") or p.startswith("/api/persona"):
            self._proxy(method="GET")
        elif p.startswith("/api/stats") or p.startswith("/api/config") or p.startswith("/api/models"):
            self._proxy(method="GET")
        else:
            self._send(404, "Not Found", "text/plain")

    # ── POST routes ──────────────────────────────────────────
    def do_POST(self):
        p = self.path.split("?")[0]
        length = int(self.headers.get("Content-Length", 0) or 0)
        body = self.rfile.read(length) if length else b""

        if p == "/chat" or p.startswith("/chat"):
            self._proxy(method="POST", body=body)
        elif p.startswith("/api/persona") or p.startswith("/api/personas"):
            self._proxy(method="POST", body=body)
        elif p.startswith("/api/config") or p.startswith("/api/stats"):
            self._proxy(method="POST", body=body)
        elif p in ("/api/files/write",):
            self._proxy(method="POST", body=body)
        elif p in ("/api/files/append",):
            self._proxy(method="POST", body=body)
        elif p in ("/api/files/replace",):
            self._proxy(method="POST", body=body)
        elif p in ("/execute",):
            self._proxy(method="POST", body=body)
        elif p in ("/history/clear",):
            self._proxy(method="POST", body=body)
        elif p in ("/register",):
            self._proxy(method="POST", body=body)
        elif p in ("/unregister",):
            self._proxy(method="POST", body=body)
        else:
            self._send(404, "Not Found", "text/plain")

    # ── DELETE routes ────────────────────────────────────────
    def do_DELETE(self):
        p = self.path.split("?")[0]
        if p in ("/api/files/delete",):
            self._proxy(method="DELETE")
        else:
            self._send(404, "Not Found", "text/plain")

    # ── Static file serving ──────────────────────────────────
    def _serve_html(self):
        try:
            with open(HTML_FILE, "rb") as f:
                data = f.read()
        except FileNotFoundError:
            self._send(404, "HTML file not found", "text/plain")
            return
        self._send(200, data, "text/html; charset=utf-8")

    def _serve_static(self, rel_path):
        global WEB_DIR
        fp = (WEB_DIR / rel_path).resolve()
        web_root = WEB_DIR.resolve()
        if not fp.is_relative_to(web_root):
            self._send(403, "Forbidden", "text/plain")
            return
        if not fp.is_file():
            self._send(404, "File not found", "text/plain")
            return
        mime = {
            "css": "text/css", "js": "application/javascript",
            "png": "image/png", "jpg": "image/jpeg",
            "svg": "image/svg+xml", "json": "application/json",
        }.get(fp.suffix.lstrip("."), "application/octet-stream")
        with open(fp, "rb") as f:
            data = f.read()
        self._send(200, data, mime)


def main():
    global AIIA_URL, PORT, WEB_DIR

    import argparse
    ap = argparse.ArgumentParser(description="AIIA Web Studio Server")
    ap.add_argument("--port", type=int, default=8080, help="Studio server port (default 8080)")
    ap.add_argument("--aiia-host", default="127.0.0.1", help="AIIA server host")
    ap.add_argument("--aiia-port", type=int, default=9877, help="AIIA server port (default 9877)")
    args = ap.parse_args()

    PORT = args.port
    AIIA_HOST = args.aiia_host
    AIIA_PORT = args.aiia_port
    AIIA_URL = f"http://{AIIA_HOST}:{AIIA_PORT}"
    WEB_DIR = Path(__file__).resolve().parent / "static"
    HTML_FILE = WEB_DIR / "index.html"

    # Verify HTML exists
    if not HTML_FILE.exists():
        print(f"ERROR: {HTML_FILE} not found", file=sys.stderr)
        sys.exit(1)

    print(f"\n{'='*56}")
    print(f"  AIIA Web Studio")
    print(f"  Studio : http://localhost:{PORT}")
    print(f"  AIIA   : {AIIA_URL}")
    print(f"{'='*56}\n")

    try:
        server = ThreadingHTTPServer(("0.0.0.0", PORT), WebStudioHandler)
    except OSError as e:
        print(f"ERROR: cannot bind port {PORT}: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        print("\nWeb Studio stopped.")
        server.shutdown()


if __name__ == "__main__":
    main()
