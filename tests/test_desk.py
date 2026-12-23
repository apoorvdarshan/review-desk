"""The rules that keep a public reply from going wrong. No network, no keys: python3 -m unittest discover tests"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["REVIEW_DESK_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import desk  # noqa: E402

OPEN = {"key": "open", "name": "Open", "ios": "1", "android": "com.x", "repo": "me/open", "community": "discord.gg/abc"}
SHUT = {"key": "shut", "name": "Shut", "ios": "2", "repo": "me/shut"}
CFG = {"apps": [OPEN, SHUT]}


def rec(stars=5, reply=None, date="2026-12-01T10:00:00-08:00", **more):
    return {"stars": stars, "title": "Hi", "body": "Nice", "date": date, "author": "Robin", "reply": reply, **more}


class Desk(unittest.TestCase):
    def setUp(self):
        with desk.archive() as data:
            data["reviews"].clear()
        for name, value in {"is_public": lambda repo: repo == "me/open", "call": self.posted}.items():
            p = mock.patch.object(desk, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.sent, self.store = [], {}
        p = mock.patch.dict(desk.FETCH, {s: lambda cfg, app, s=s: iter(self.store.get(app["key"] + ":" + s, [])) for s in ("ios", "android")})
        p.start()
        self.addCleanup(p.stop)

    def posted(self, cfg, store, url, body=None):
        self.sent.append((url, body))
        return {}

    def listed(self, where, rows):
        self.store[where] = rows
        with mock.patch.object(desk, "save_icon"):
            desk.sync(CFG)

    def test_posts_once_and_never_overwrites(self):
        self.listed("shut:ios", [("9", rec())])
        desk.post_reply(CFG, "shut:ios:9", "Thank you, Robin!", "agent")
        self.assertEqual(len(self.sent), 1)
        with self.assertRaisesRegex(desk.DeskError, "already has a reply"):
            desk.post_reply(CFG, "shut:ios:9", "Again", "you")
        self.assertEqual(len(self.sent), 1)

    def test_a_reply_written_elsewhere_meanwhile_is_respected(self):
        self.listed("shut:ios", [("9", rec())])
        self.store["shut:ios"] = [("9", rec(reply={"text": "Mine", "date": "2026-12-02T00:00:00Z", "state": "live"}))]
        with self.assertRaisesRegex(desk.DeskError, "already has a reply"):
            desk.post_reply(CFG, "shut:ios:9", "Thanks!", "agent")
        self.assertEqual(self.sent, [])

    def test_private_repo_never_leaks(self):
        for by_agent in (True, False):
            self.assertIn("links to a private repository",
                          desk.problems(SHUT, "ios", "Logged: https://github.com/me/shut/issues/4", by_agent))
        self.assertTrue(desk.problems(SHUT, "ios", "Logged on GitHub", True))
        self.assertEqual(desk.problems(SHUT, "ios", "Sorry! It's logged and will be taken care of.", True), [])

    def test_public_issue_and_invite_are_allowed(self):
        text = "Sorry! Logged: github.com/me/open/issues/4\nCome say hi: discord.gg/abc"
        self.assertEqual(desk.problems(OPEN, "android", text, True), [])
        self.assertTrue(desk.problems(OPEN, "android", text.replace("me/open", "someone/else"), True))

    def test_agent_rules(self):
        for text in ("Thanks!", "Fixed next week discord.gg/abc", "It is free forever discord.gg/abc",
                     "Please update your rating discord.gg/abc", "See evil.com discord.gg/abc", "x" * 340 + " discord.gg/abc"):
            self.assertTrue(desk.problems(OPEN, "android", text, True), text)
        self.assertTrue(desk.problems(SHUT, "ios", "Join our Discord", True))

    def test_google_reviews_outlive_the_seven_days(self):
        self.listed("open:android", [("a", rec())])
        self.listed("open:android", [])
        self.assertEqual(desk.status(desk.read_archive()["reviews"]["open:android:a"]), "waiting")
        with self.assertRaisesRegex(desk.DeskError, "7 days"):
            desk.post_reply(CFG, "open:android:a", "Hello", "you")

    def test_rating_dropped_after_the_reply_is_flagged_once(self):
        answer = {"text": "Thanks", "date": "2026-12-02T00:00:00Z", "state": "live"}
        self.listed("shut:ios", [("9", rec(reply=dict(answer)))])
        self.listed("shut:ios", [("9", rec(stars=1, reply=dict(answer), date="2026-12-05T00:00:00Z"))])
        self.assertEqual([r["id"] for r in desk.pending(CFG)], ["shut:ios:9"])
        self.assertEqual(desk.read_archive()["reviews"]["shut:ios:9"]["before"][0]["stars"], 5)
        desk.skip(CFG, "shut:ios:9", "told the owner")
        self.assertEqual(desk.pending(CFG), [])

    def test_one_store_failing_leaves_the_other(self):
        def broken(cfg, app):
            raise desk.DeskError("Google Play answered 403: no access")
        self.store["open:ios"] = [("1", rec())]
        with mock.patch.dict(desk.FETCH, {"android": broken}), mock.patch.object(desk, "save_icon"):
            self.assertEqual(list(desk.sync(CFG)), ["open:android"])
        self.assertIn("open:ios:1", desk.read_archive()["reviews"])

    def test_issue_opens_once_and_hides_the_reviewer(self):
        self.listed("shut:ios", [("9", rec(stars=1))])
        body = Path(os.environ["REVIEW_DESK_DATA"]) / "body.md"
        body.write_text("Robin says it crashes")
        with self.assertRaisesRegex(desk.DeskError, "names the reviewer"):
            desk.open_issue(CFG, "shut:ios:9", "Bug: crash", body, False)
        body.write_text("It crashes")
        done = subprocess.CompletedProcess([], 0, "https://github.com/me/shut/issues/4\n", "")
        with mock.patch.object(desk.subprocess, "run", return_value=done) as run:
            for _ in range(2):
                issue = desk.open_issue(CFG, "shut:ios:9", "Bug: crash", body, False)
        self.assertEqual((issue["public"], sum("create" in c.args[0] for c in run.call_args_list)), (False, 1))

    def test_signatures_have_the_right_shape(self):
        for kind, args, elliptic in (("EC", ["-pkeyopt", "ec_paramgen_curve:P-256"], True), ("RSA", [], False)):
            key = subprocess.run(["openssl", "genpkey", "-algorithm", kind, *args], capture_output=True, text=True).stdout
            for _ in range(20):
                token = desk.jwt({"alg": "x"}, {"iss": "me"}, desk.pem(key, "key"), elliptic)
                head, claims, sig = token.split(".")
                raw = base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4))
                self.assertEqual(json.loads(base64.urlsafe_b64decode(claims + "==")), {"iss": "me"})
                self.assertEqual(len(raw), 64 if elliptic else 256)


if __name__ == "__main__":
    unittest.main()
