#!/usr/bin/env python3
"""Review desk page: every App Store and Google Play review and its reply, at http://localhost:6767

Reads the archive that desk.py keeps in ~/.review-desk and refreshes it from the stores every hour
("sync_minutes" in config.json, 0 turns it off). It only listens on this machine. Replies you write on
the page go through the same checks as desk.py: nothing is overwritten and no private repo is linked.
"""
import json
import mimetypes
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

try:
    from . import desk        # installed with pip, uv or Homebrew
except ImportError:
    import desk               # run from a checkout

PORT = int(os.environ.get("REVIEW_DESK_PORT", "6767"))
HERE = Path(__file__).resolve().parent
STATIC = {"/logo.svg": HERE / "icons/logo.svg", "/favicon.svg": HERE / "icons/favicon.svg"}
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
syncing = threading.Lock()
ready = {}                                            # the last answer, kept until something changes


def stamp():
    """Changes whenever the page would. The page asks every minute, and an unchanged stamp costs neither side any work."""
    files = (desk.ARCHIVE, desk.CONFIG, desk.ICONS, HERE / "templates/replies.json", Path(__file__))
    return '"%s-%d"' % ("-".join("%x" % f.stat().st_mtime_ns if f.exists() else "0" for f in files), syncing.locked())


def payload():
    cfg = desk.config()
    data = desk.read_archive()
    icons = {f.stem: "/icons/" + f.name for f in desk.ICONS.glob("*.*")} if desk.ICONS.is_dir() else {}
    apps = [{"key": a["key"], "name": a["name"], "icon": icons.get(a["key"]), "art": icons.get("large-" + a["key"]), "community": a.get("community"),
             "stores": [s for s in ("ios", "android") if a.get(s)]} for a in cfg.get("apps", [])]
    known = {a["key"] for a in apps}
    reviews = []
    for rid, rec in data["reviews"].items():
        key, store, _ = rid.split(":", 2)
        if key in known:
            reviews.append({"id": rid, "app": key, "store": store, "status": desk.status(rec), "solved": desk.solved(rec),
                            **{k: v for k, v in rec.items() if k != "seen_change"}})
    reviews.sort(key=lambda r: desk.when(r["date"]), reverse=True)
    templates = json.loads((HERE / "templates/replies.json").read_text())
    return {"apps": apps, "reviews": reviews, "ratings": desk.ratings(cfg, data), "quiet": desk.quiet(cfg, data)[:2000],
            "errors": data["errors"], "limits": desk.LIMIT, "templates": templates,
            "synced": max(data["synced"].values(), default=None), "syncing": syncing.locked()}


STARS_AGE = 6 * 3600 - 300                            # App Store stars (175 countries) every six hours, new reviews every time


def run_sync(age=600, wait=False):
    if not syncing.acquire(blocking=wait):
        return
    try:
        desk.sync(desk.config(), age)
    except desk.DeskError as e:
        with desk.archive() as data:
            data["errors"] = {"config": str(e)}
    finally:
        syncing.release()


def keep_synced():
    while True:
        try:
            minutes = desk.config().get("sync_minutes", 60)
        except desk.DeskError:
            minutes = 0
        if minutes:
            run_sync(STARS_AGE)
        time.sleep(max(minutes, 5) * 60)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json; charset=utf-8", cache="no-store", tag=None):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        if tag:
            self.send_header("ETag", tag)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        """Only this page may ask: the request must come from this origin, on this machine."""
        host, origin = self.headers.get("Host") or "", self.headers.get("Origin")
        return host in ("localhost:%d" % PORT, "127.0.0.1:%d" % PORT) and (not origin or urlsplit(origin).netloc == host)

    def do_GET(self):
        path = urlsplit(self.path).path
        if not self.local():
            return self.reply(403, {"error": "This page only answers on this machine"})
        if path == "/":
            return self.reply(200, (HERE / "page.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/reviews":
            tag = stamp()                             # before reading, so a change in between is picked up next time
            if self.headers.get("If-None-Match") == tag:
                self.send_response(304)
                return self.end_headers()
            try:
                if ready.get("tag") != tag:
                    ready.update(tag=tag, body=json.dumps(payload(), ensure_ascii=False).encode())
                return self.reply(200, ready["body"], tag=tag)
            except desk.DeskError as e:
                return self.reply(200, {"setup": str(e)})
        file = STATIC.get("/favicon.svg" if path == "/favicon.ico" else path)
        if path.startswith("/icons/"):
            file = desk.ICONS / Path(path).name       # the name only, so nothing outside icons/ can be read
        if file and file.is_file() and file.suffix in (".svg", ".png", ".jpg", ".jpeg", ".webp"):
            return self.reply(200, file.read_bytes(), mimetypes.guess_type(file.name)[0], "max-age=3600")
        self.reply(404, {"error": "Not found"})

    def do_POST(self):
        if not self.local() or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.reply(403, {"error": "This page only answers on this machine"})
        try:
            body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 65536)) or b"{}")
            path = urlsplit(self.path).path
            if path == "/api/sync" and body.get("wait"):          # for a scheduled job: answers once the new reviews are in
                run_sync(STARS_AGE, wait=True)
            elif path == "/api/sync":
                threading.Thread(target=run_sync, daemon=True).start()
                time.sleep(.2)
            elif path == "/api/reply":
                desk.post_reply(desk.config(), str(body["id"]), str(body["text"]), "you")
            elif path == "/api/skip":
                desk.skip(desk.config(), str(body["id"]), "Set aside on the page")
            else:
                return self.reply(404, {"error": "Not found"})
            self.reply(200, payload())
        except desk.DeskError as e:
            self.reply(400, {"error": re.sub(r"^Refused: ", "", str(e))})
        except (ValueError, KeyError):
            self.reply(400, {"error": "The request was not understood"})

    def log_message(self, *args):
        pass


def main():
    print("Review desk at http://localhost:%d (data: %s)" % (PORT, desk.DATA), flush=True)
    threading.Thread(target=keep_synced, daemon=True).start()
    try:
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
