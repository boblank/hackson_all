#!/usr/bin/env python3
"""Serve the live catalog locally, or export a standalone snapshot."""
import argparse
import mimetypes
from pathlib import Path
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import webbrowser

from render import ROOT, PUBLIC, page, export
import worker
FILES = {"model.js", "app.js", "globe.js", "style.css", "img/hack.jpg", "img/expo.jpg", "img/study.jpg"}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path.lstrip("/")
        if path in ("", "index.html"):
            body = page(worker_active=worker.is_active()).encode()
            content_type = "text/html; charset=utf-8"
        elif path in FILES:
            body = (PUBLIC / path).read_bytes()
            content_type = mimetypes.guess_type(path)[0]
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="Write one offline HTML file and exit")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-crawl", action="store_true", help="Only serve saved records")
    parser.add_argument("--open", action="store_true", help="Open the local site in a browser")
    args = parser.parse_args()
    if args.export:
        export(args.export)
        return
    url = "http://127.0.0.1:" + str(args.port) + "/"
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        child = None
        try:
            if not args.no_crawl:
                child = subprocess.Popen([sys.executable, str(ROOT / "scripts/worker.py")])
            print("会集 Event Atlas  " + url, flush=True)
            if args.open:
                webbrowser.open(url)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if child:
                child.terminate()
                child.wait()


if __name__ == "__main__":
    main()
