"""The rules that keep a public reply from going wrong. No network, no keys: python3 -m unittest discover tests"""
import base64
import csv
import io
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
import x_post  # noqa: E402

OPEN = {"key": "open", "name": "Open", "ios": "1", "android": "com.x", "repo": "me/open", "community": "discord.gg/abc"}
SHUT = {"key": "shut", "name": "Shut", "ios": "2", "repo": "me/shut"}
CFG = {"apps": [OPEN, SHUT]}


def rec(stars=5, reply=None, date="2026-12-01T10:00:00-08:00", **more):
    return {"stars": stars, "title": "Hi", "body": "Nice", "date": date, "author": "Robin", "reply": reply, **more}


class Desk(unittest.TestCase):
    def setUp(self):
        with desk.archive() as data:
            data["reviews"].clear()
            for name in ("reports", "stars", "ratings"):
                data.pop(name, None)
        for name, value in {"is_public": lambda repo: repo == "me/open", "call": self.posted}.items():
            p = mock.patch.object(desk, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.sent, self.store = [], {}
        p = mock.patch.object(desk, "fetch_ratings")
        self.fetch_ratings, _ = desk.fetch_ratings, p.start()
        self.addCleanup(p.stop)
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

    def test_older_google_reviews_come_from_the_monthly_files(self):
        link = "http://play.google.com/console/developers/1/app/2/user-feedback/review-details?reviewId=%s&corpus=PUBLIC_REVIEWS"
        head = ["Review Link", "Star Rating", "Review Title", "Review Text", "Reviewer Language", "Review Last Update Date and Time",
                "Developer Reply Text", "Developer Reply Date and Time", "App Version Name", "Device", "Review Submit Millis Since Epoch"]
        rows = [[link % "old", "4", "", "Sehr gut", "de", "2026-05-02T10:00:00Z", "Danke", "2026-05-03T10:00:00Z", "1.0", "oriole", "1"],
                [link % "erased", "5", "", "Nice", "en", "2026-05-04T10:00:00Z", "", "", "1.0", "oriole", "2"],
                ["", "5", "", "", "en", "2026-05-05T10:00:00Z", "", "", "1.0", "oriole", "3"]]
        text = io.StringIO()
        csv.writer(text).writerows([head] + rows)
        name, asked = "reviews/reviews_com.x_202605.csv", []

        def google(cfg, store, url, body=None, raw=False):
            asked.append(url)
            if raw:
                return text.getvalue().encode("utf-16")
            if store == "reports":
                return {"items": [{"name": name, "updated": "1"}, {"name": "reviews/reviews_com.other_202605.csv", "updated": "1"}]}
            if "/erased" in url:
                refused = desk.DeskError("Google Play answered 404")
                refused.code = 404
                raise refused
            return {"reviewId": "old", "authorName": "Lena", "comments": [{"userComment": {
                "text": "\tVery good", "originalText": "\tSehr gut", "starRating": 4, "reviewerLanguage": "de", "lastModified": {"seconds": "1777716000"}}},
                {"developerComment": {"text": "Danke", "lastModified": {"seconds": "1777802400"}}}]}
        cfg = {**CFG, "google": {"reports_bucket": "gs://pubsite_prod_1/reviews/"}}
        with mock.patch.object(desk, "call", google), mock.patch.object(desk, "save_icon"):
            self.assertEqual(desk.sync(cfg), {})
            reviews = desk.read_archive()["reviews"]
            old = reviews["open:android:old"]
            self.assertEqual((old["author"], old["body"], old["translation"]["body"], old["reply"]["text"]), ("Lena", "Sehr gut", "Very good", "Danke"))
            self.assertTrue(old["link"].startswith("https://play.google.com/"))
            self.assertNotIn("before", old)
            self.assertEqual(desk.status(reviews["open:android:erased"]), "removed")
            self.assertEqual(len(reviews), 2)                     # no star-only row, no other app
            data = desk.read_archive()
            self.assertEqual([r["stars"] for r in desk.quiet(cfg, data)], [5])
            self.assertEqual(desk.ratings(cfg, data)["open"]["android"], {"count": 2, "sum": 9, "split": [0, 0, 0, 1, 1]})   # the deleted one doesn't count
            asked.clear()
            desk.sync(cfg)
            self.assertEqual(len(asked), 1)                       # an unchanged file is not read again

    def test_app_store_stars_add_up_over_countries_and_survive_a_failure(self):
        self.listed("shut:ios", [("9", rec(stars=4))])

        def store(name, req):
            country = req.full_url[-2:]
            if country == "fr" and self.broken:
                raise desk.DeskError("no")
            return {"results": [{"trackId": 2, "userRatingCount": {"us": 3, "fr": 1}[country], "averageUserRating": 5}] if country in ("us", "fr") else []}
        for self.broken in (False, True):
            with mock.patch.object(desk, "send", store):
                self.fetch_ratings(CFG, 600)
            with desk.archive() as data:
                self.assertEqual(desk.ratings(CFG, data)["shut"]["ios"], {"count": 4, "sum": 20, "split": [0, 0, 0, 0, 4],
                                                                               "by": {"us": [3, 5, [0, 0, 0, 0, 3]], "fr": [1, 5, [0, 0, 0, 0, 1]]}})
                data["ratings"]["at"] = None
        self.broken = False
        with mock.patch.object(desk, "send", store):
            self.fetch_ratings(CFG, 600)
        with mock.patch.object(desk, "send", side_effect=AssertionError("asked again too soon")) as asked:
            self.fetch_ratings(CFG, 600)
            asked.assert_not_called()
            self.assertRaises(AssertionError, self.fetch_ratings, CFG, 0)      # a run that wants fresh stars gets them

    def test_star_split_comes_from_the_store_page_and_waits_for_a_page_that_agrees(self):
        with mock.patch.object(desk, "send", return_value=b'x"ratingCounts":[2,0,1,0,1]x'):
            self.assertEqual(desk.star_split(2, "es", 4, 3.5), [1, 0, 1, 0, 2])      # the page lists 5 stars first
            self.assertIsNone(desk.star_split(2, "es", 5, 3.4))                      # one rating newer than the page
        with mock.patch.object(desk, "send", return_value=b"no such thing"):
            self.assertIsNone(desk.star_split(2, "es", 4, 3.5))

    def test_unanswered_old_google_reviews_are_not_given_to_the_agent(self):
        self.listed("open:android", [("a", rec(date="2020-01-01T00:00:00Z"))])
        self.assertEqual(desk.pending(CFG), [])

    def test_translations_are_kept_until_the_text_changes(self):
        self.listed("shut:ios", [("9", rec(body="Gut", reply={"text": "Danke", "date": "2026-12-02T00:00:00Z", "state": "live"}))])
        self.assertEqual(desk.untranslated(CFG)[0]["reply"], "Danke")
        with self.assertRaisesRegex(desk.DeskError, "missing a part"):
            desk.translate(CFG, [{"id": "shut:ios:9", "lang": "de", "title": "Hi"}])
        desk.translate(CFG, [{"id": "shut:ios:9", "lang": "de", "title": "Hi", "body": "Good", "reply_lang": "de", "reply": "Thanks"}])
        self.assertEqual(desk.untranslated(CFG), [])
        self.listed("shut:ios", [("9", rec(body="Gut", reply={"text": "Danke", "date": "2026-12-02T00:00:00Z", "state": "live"}))])
        kept = desk.read_archive()["reviews"]["shut:ios:9"]
        self.assertEqual((kept["translation"]["body"], kept["reply"]["translation"]["text"]), ("Good", "Thanks"))
        self.listed("shut:ios", [("9", rec(body="Schlecht", stars=2))])
        self.assertEqual(desk.untranslated(CFG)[0]["body"], "Schlecht")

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


class FakeBrowse:
    """Stands in for the browser. `fails` names the step that breaks."""
    def __init__(self, fails=None):
        self.steps, self.active, self.fails, self.tab = [], "me", fails, 1

    def step(self, name, seconds=60, **args):
        self.steps.append((name, args))
        if name == self.fails:
            raise desk.DeskError("broke")
        return {"connected": True}

    call = step
    go = lambda self, url: self.step("go", url=url)
    until = lambda self, code, seconds, problem: self.step("until")
    show = lambda self, message: self.step("show")
    close_tab = lambda self: self.steps.append(("closed", {}))
    quit = lambda self: self.steps.append(("quit", {}))
    account = lambda self: self.active

    def use(self, account):
        self.active = account


class SharingOnX(unittest.TestCase):
    def share(self, account=None, picture="iVBORw0KGgoAAA", **how):
        fake = FakeBrowse(**how)
        with mock.patch.object(x_post, "Browse", lambda: fake), mock.patch.object(x_post, "program", lambda: "browse"), \
                mock.patch.object(x_post, "watch", lambda b: fake.steps.append(("watched", {}))):
            try:
                x_post.open_post("Loaf is at 4.8 \u2605 & more", picture, account)
                problem = None
            except desk.DeskError as e:
                problem = str(e)
        x_post.state.update(open=0, before=None)
        return fake, [name for name, _ in fake.steps], problem

    def test_the_post_is_filled_in_and_shown_but_never_sent(self):
        fake, steps, problem = self.share()
        self.assertIsNone(problem)
        self.assertEqual(steps[-2:], ["show", "quit"])
        self.assertNotIn("click", steps)
        self.assertIn("text=Loaf%20is%20at%204.8%20%E2%98%85%20%26%20more", fake.steps[1][1]["url"])

    def test_another_account_is_used_and_the_old_one_remembered(self):
        fake, steps, _ = self.share("@Other")
        self.assertEqual((fake.active, steps[-1]), ("other", "watched"))
        self.assertNotIn("watched", self.share("me")[1])

    def test_a_failure_closes_its_tab_and_lets_you_try_again(self):
        _, steps, problem = self.share(fails="upload")
        self.assertEqual((problem, steps[-2:]), ("broke", ["closed", "quit"]))
        self.assertIsNone(self.share()[2])
        self.assertEqual(self.share(picture="R0lGOD")[2], "That is not a PNG picture.")


if __name__ == "__main__":
    unittest.main()
