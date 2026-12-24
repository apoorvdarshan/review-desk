"""Opens a post on X with the words and the picture already in it. You read it and press Post yourself.

A link to X can carry words but never a picture. If you have browse (https://github.com/anomalyco/browse), it adds the
picture in your own signed-in browser. Without it the page copies the picture for you to paste. Nothing here presses Post.
"""
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import quote

from desk import DeskError

# X serves two versions of its site, so each part is looked for in both.
TEXT = '[role=dialog][data-composer] textarea, [role=dialog] [data-testid="tweetTextarea_0"]'
FILE = '[role=dialog][data-composer] input[type=file], [role=dialog] input[data-testid="fileInput"]'
PICTURE = '[role=dialog][data-composer] img[src^="blob:"], [role=dialog] [data-testid="attachments"] img'
ACCOUNT = ("(document.querySelector('[aria-label=\"Account menu\"]')?.innerText.match(/@(\\w+)/) || [])[1]?.toLowerCase()"
           " || (/^\\/(login|i\\/flow\\/login|i\\/jf\\/onboarding)/.test(location.pathname) ? '-' : null)")
busy, state = threading.Lock(), {"open": 0, "before": None}


def program():
    return shutil.which("browse") or next((str(p) for p in [Path.home() / ".local/bin/browse"] if p.is_file()), None)


class Browse:
    """One browse session and the tab it works in."""

    def __init__(self):
        self.tab, self.n = None, 0
        self.process = subprocess.Popen([program(), "mcp", "--tools", "plain"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, encoding="utf-8")
        self.ask("initialize", {"protocolVersion": "2025-06-18", "clientInfo": {"name": "review-desk", "version": "1"}, "capabilities": {}})
        self.write({"method": "notifications/initialized"})

    def write(self, message):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        self.process.stdin.flush()

    def ask(self, method, params, seconds=60):
        self.n += 1
        stop = threading.Timer(seconds, self.process.kill)
        stop.start()
        try:
            self.write({"id": self.n, "method": method, "params": params})
            answer = next((m for m in map(json.loads, self.process.stdout) if m.get("id") == self.n), None)
        except (OSError, ValueError):
            answer = None
        finally:
            stop.cancel()
        if not answer or "error" in answer or answer["result"].get("isError"):
            raise DeskError("browse could not finish that step.")
        return answer["result"].get("structuredContent") or {}

    def call(self, name, seconds=60, **args):
        return self.ask("tools/call", {"name": name, "arguments": {**({"tab": self.tab} if self.tab is not None else {}), **args}}, seconds)

    def go(self, url):
        new = {} if self.tab is not None else {"group": "Review desk", "keepOpen": True}
        page = self.call("navigate", url=url, waitUntil="domcontentloaded", timeout=40000, **new)
        self.tab = page.get("tab", self.tab)
        if page.get("challenge"):
            raise DeskError("X wants to check that you are a person. Open x.com once, then try again.")

    def js(self, code):
        return self.call("eval", expression=code).get("value")

    def until(self, code, seconds, problem):
        end = time.time() + seconds
        while time.time() < end:
            try:
                value = self.js(code)
            except DeskError:                         # the page was still changing
                value = None
            if value:
                return value
            time.sleep(.4)
        raise DeskError(problem)

    def account(self):
        name = self.until(ACCOUNT, 25, "X did not load in your browser.")
        if name == "-":
            raise DeskError("You are signed out of X in your browser.")
        return name

    def use(self, account):
        """Switch to another account that is already signed in."""
        if self.account() == account:
            return
        self.call("click", selector='role=button[name="Account menu"]')
        row = ('[role=menuitemradio]:has(img[alt="@%s" i]), button[data-testid="UserCell"][aria-label="Switch to @%s" i]' % (account, account))
        self.until("!!document.querySelector(%s)" % json.dumps(row), 10, "@%s is not signed in to X in your browser." % account)
        try:
            self.call("click", selector=row)
        except DeskError:
            pass                                      # the page reloads under the click
        for _ in range(4):
            time.sleep(4)
            try:
                self.go("https://x.com/home")
                if self.account() == account:
                    return
            except DeskError:
                pass
        raise DeskError("X did not switch to @%s." % account)

    def show(self, message):
        """browse works in the background. Handing the tab to you is what brings it to the front."""
        try:
            self.call("handoff", 30, message=message, timeoutSeconds=3)
        except DeskError:
            pass                                      # it calls the end of those seconds an error

    def close_tab(self):
        if self.tab is None:
            return
        for name, args in (("dialog", {"auto": "accept"}), ("tabs", {"action": "close"})):
            try:
                self.call(name, 15, **args)
            except DeskError:
                pass
        self.tab = None

    def quit(self):
        try:
            self.process.stdin.close()
            self.process.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            self.process.kill()


def fill(browse, text, picture, account):
    """The post, complete but not sent. Returns the account that was active before."""
    url = "https://x.com/intent/post?text=" + quote(text, safe="")
    browse.go(url)
    before = browse.account()
    if account and account != before:
        browse.call("dialog", auto="accept")          # leaving the unsent post
        browse.go("https://x.com/home")               # the open post covers the account menu
        browse.use(account)
        browse.go(url)
    browse.until("!!document.querySelector(%s) && !!document.querySelector(%s)" % (json.dumps(TEXT), json.dumps(FILE)), 25, "X did not open a new post.")
    browse.call("upload", 90, selector=FILE, files=[{"name": "rating.png", "data": picture, "mimeType": "image/png"}])
    browse.until("!!document.querySelector(%s)" % json.dumps(PICTURE), 60, "X did not take the picture.")
    browse.until("(e => (e.value ?? e.innerText).trim().length > 0)(document.querySelector(%s))" % json.dumps(TEXT), 10, "X did not take the words.")
    return before


def watch(browse):
    """When the post is sent or closed, go back to the account that was active before."""
    gone, end = 0, time.time() + 2 * 3600
    while gone < 2 and time.time() < end:
        time.sleep(3)
        try:
            gone = 0 if browse.js("!!document.querySelector(%s)" % json.dumps(TEXT)) else gone + 1
        except DeskError:
            gone += 1
    with busy:
        state["open"] -= 1
        if gone > 1 and not state["open"] and state["before"]:
            browse.tab = None                         # your own tab stays as it is
            try:
                browse.go("https://x.com/home")
                browse.use(state["before"])
            except DeskError:
                pass
            browse.close_tab()
            state["before"] = None
    browse.quit()


def open_post(text, picture, account=None):
    """`picture` is a PNG in base64. `account` is a handle, or None for whichever is active."""
    if not program():
        raise DeskError("browse is not installed.")
    if not picture.startswith("iVBORw0KGgo"):
        raise DeskError("That is not a PNG picture.")
    if not busy.acquire(blocking=False):
        raise DeskError("X is still opening.")
    browse = None
    try:
        browse = Browse()
        if not browse.call("status").get("connected"):
            raise DeskError("browse is not connected to your browser.")
        account = account and account.lstrip("@").lower()
        before = fill(browse, text, picture, account)
        browse.show("Your post is ready. Check it, then press Post.")
        if account and account != before or state["before"]:
            state["before"] = state["before"] or before
            state["open"] += 1
            threading.Thread(target=watch, args=(browse,), daemon=True).start()
        else:
            browse.quit()
    except (DeskError, OSError) as e:
        if browse:
            browse.close_tab()
            browse.quit()
        raise e if isinstance(e, DeskError) else DeskError("browse did not start.")
    finally:
        busy.release()
