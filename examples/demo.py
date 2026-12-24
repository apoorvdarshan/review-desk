"""Make-believe apps and reviews, for trying the page and for the screenshots. Nothing here is real.

  python3 examples/demo.py
  REVIEW_DESK_DATA=examples/.demo REVIEW_DESK_PORT=6777 python3 server.py
"""
import datetime as dt
import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent / ".demo"
APPS = [("tidepool", "Tidepool", "#0f7c8a", '<path d="M8 40c8-9 16-9 24 0s16 9 24 0v24H8z" fill="#bff3ec"/><circle cx="40" cy="20" r="7" fill="#ffd166"/>', "discord.gg/example", True),
        ("loaf", "Loaf", "#b5622d", '<path d="M12 44c-6-18 8-28 20-28s26 10 20 28z" fill="#ffe2b8"/><path d="M24 24l4 8M34 22l4 9" stroke="#b5622d" stroke-width="3" stroke-linecap="round"/>', None, True),
        ("nightjar", "Nightjar", "#2c2a6b", '<path d="M42 40A18 18 0 1 1 26 14a15 15 0 0 0 16 26z" fill="#cfd0ff"/>', None, False),
        ("hopper", "Parcel Hopper", "#2f8f4e", '<path d="M16 26l16-9 16 9v18l-16 9-16-9z" fill="#fff3b0"/><path d="M16 26l16 9 16-9M32 35v18" stroke="#2f8f4e" stroke-width="3" fill="none"/>', "discord.gg/example", False)]
PEOPLE = ["Mika", "Jorge Ortega", "saltwater_sam", "Lena Voss", "Kofi A", "Priya", "Odile", "tidewatcher", "Bram", "Yuki", "Hanne L", "Rosa"]
NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
R = random.Random(5)


def at(days):
    return (NOW - dt.timedelta(days=days, minutes=R.randrange(900))).isoformat()


GOOD = [("The calm one", "I log the tide every morning before work. No ads, no nagging, just the pool.", "USA"),
        ("Endlich!", "Genau das, was ich gesucht habe. Schnell und übersichtlich.", "DEU"),
        ("Bakes better than me", "The fold reminders saved my last three loaves.", "GBR"),
        ("Muy buena", "Sencilla y bonita. La uso todos los días.", "MEX"),
        ("Asleep in ten minutes", "The rain on canvas sound is perfect.", "CAN"),
        ("とても良い", "シンプルで使いやすいです。", "JPN"),
        ("My kids fight over it", "Parcel Hopper is the only game we all agree on.", "AUS"),
        ("Parfait", "Rien à redire, bravo au développeur.", "FRA"),
        ("Lovely details", "The little waves move with the real tide. Who does that? Brilliant.", "IRL"),
        ("Simple and quick", "Does one thing and does it well.", "IND")]
SPOKEN = {"DEU": ("de", "Finally!", "Exactly what I was looking for. Fast and clear.", "Thank you! Great that the app helps you."),
          "MEX": ("es", "Very good", "Simple and pretty. I use it every day.", "Thank you so much! I'm glad you use it every day."),
          "JPN": ("ja", "Very good", "Simple and easy to use.", "Thank you! That makes me very happy."),
          "FRA": ("fr", "Perfect", "Nothing to criticise, well done to the developer.", "Thank you, that makes me very happy!")}
PHONES = [("oriole (Pixel 6)", 35), ("e3q (Galaxy S24 Ultra)", 37), ("Asteroids (Nothing Phone (3a))", 36), ("duchamp (POCO X6 Pro 5G)", 34)]
THANKS = ["Thank you, this made my day! Really glad it fits your mornings.", "Vielen Dank! Schön, dass die App dir hilft.",
          "Thank you! Three good loaves is the best review there is.", "¡Muchas gracias! Me alegra que la uses todos los días.",
          "Sleep well, and thank you for writing.", "ありがとうございます！とても嬉しいです。", "Thank you! Say hi to the whole team at home.",
          "Merci beaucoup, ça fait très plaisir !", "Thank you for noticing the waves. They took a while!", "Thank you, that was the goal."]


def review(stars, title, body, days, country="USA", author="Robin K", reply=None, store="ios", **more):
    rec = {"stars": stars, "title": title, "body": body, "date": at(days), "author": author, "country": country, "reply": None, **more}
    if reply:
        rec["reply"] = {"text": reply[1], "by": reply[0], "date": at(max(days - 1, 0)), "state": "live", "lang": "en"}
    if country in SPOKEN:
        lang, t, b, answer = SPOKEN[country]
        rec.update(lang=lang, translation={"to": "en", "title": t if title else "", "body": b})
        rec["reply"].update(lang=lang, translation={"to": "en", "text": answer})
    if store == "android":                            # Google shares the phone and its language, never the country
        phone = R.choice(PHONES)
        rec.update(country=None, language=rec.get("lang", "en"), device=phone[0], android_api=phone[1], version="4.%d" % R.randrange(3))
    return rec


reviews = {}
for n in range(46):
    i = R.randrange(len(GOOD))
    title, body, country = GOOD[i]
    app = ["tidepool", "tidepool", "loaf", "tidepool", "nightjar", "loaf", "hopper", "tidepool", "tidepool", "loaf"][i]
    store = "android" if n % 3 == 1 else "ios"
    reviews["%s:%s:%d" % (app, store, n)] = review(R.choice([5, 5, 5, 5, 4]), "" if store == "android" else title, body, 6 + n * 7 + R.randrange(5), country,
                                                   PEOPLE[n % len(PEOPLE)], (R.choice(["agent", "agent", "you"]), THANKS[i]), store)
reviews["tidepool:android:a"] = review(2, "", "Widget stopped updating after the last update. It shows yesterday's tide until I open the app.", 1, None, "Marta W",
                                       ("agent", "So sorry about this, a tide widget stuck on yesterday is no use at all. I've logged it and it will be taken care of: github.com/example/tidepool/issues/214\nIf you want to follow along or add details, come say hi: discord.gg/example"),
                                       language="en", version="4.2.0", device="oriole (Pixel 6)", android_api=35,
                                       issue={"url": "https://github.com/example/tidepool/issues/214", "public": True, "opened": at(1)})
reviews["loaf:ios:new"] = review(5, "Rye mode please", "Best sourdough timer I've tried. Could you add longer rests for rye? I bake it every Sunday.", 0, "DNK", "Astrid")
reviews["nightjar:ios:old"] = review(1, "Cuts out", "Sound stops after about an hour, every night.", 38, "SWE", "Nils",
                                     ("agent", "Sorry about the broken nights. I've logged this and it will be taken care of. Which sound were you using when it stopped?"),
                                     issue={"url": "https://github.com/example/nightjar/issues/31", "public": False, "opened": at(38)})
reviews["hopper:ios:edit"] = review(3, "Was great, now stuck", "Level 40 can't be finished since the update.", 3, "NZL", "Tui",
                                    before=[{"stars": 5, "title": "So fun", "body": "Can't stop hopping.", "date": at(60)}])
reviews["hopper:ios:edit"]["reply"] = {"text": "Thank you! Happy hopping.", "by": "you", "date": at(59), "state": "live"}

# stars without words: totals per country from Apple, one row per person from Google
by_country = {"tidepool": {"us": [61, 4.8], "de": [24, 4.9], "gb": [19, 4.7], "jp": [17, 4.9], "ie": [9, 5], "fr": [8, 4.6], "ca": [6, 4.3], "au": [3, 5]},
              "loaf": {"us": [22, 4.7], "gb": [14, 4.9], "mx": [11, 4.8], "dk": [7, 5], "se": [4, 4.5]},
              "nightjar": {"ca": [12, 4.4], "us": [9, 4.1], "se": [3, 3.3]}, "hopper": {"au": [16, 4.6], "nz": [5, 3.8], "us": [4, 5]}}
silent = {"reviews/reviews_com.example.%s_202612.csv" % app: {
    str(n): {"stars": R.choice([5] * 14 + [4] * 4 + [3, 2]), "date": at(R.randrange(200)), "language": R.choice(["en", "en", "en", "de", "es", "ja", "fr"]),
             "version": "4.%d" % R.randrange(3), "device": "oriole"} for n in range(many)} for app, many in (("tidepool", 74), ("loaf", 31), ("nightjar", 12))}


def split(count, average):
    """How many of each star would make this average."""
    stars, missing = [0, 0, 0, 0, count], round(count * (5 - average))
    while missing > 0:
        down = min(missing, R.choice([1, 1, 1, 2, 4]))
        stars[4], stars[4 - down], missing = stars[4] - 1, stars[4 - down] + 1, missing - down
    return stars


by_country = {app: {c: [n, avg, split(n, avg)] for c, (n, avg) in lands.items()} for app, lands in by_country.items()}

(OUT / "icons").mkdir(parents=True, exist_ok=True)
for key, _, colour, art, _, _ in APPS:
    (OUT / "icons" / (key + ".svg")).write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" fill="%s"/>%s</svg>' % (colour, art))
(OUT / "config.json").write_text(json.dumps({"demo": True, "sync_minutes": 0, "apps": [
    {"key": k, "name": n, "ios": "0", "android": "com.example." + k, "repo": "example/" + k, **({"community": c} if c else {})}
    for k, n, _, _, c, _ in APPS]}, indent=1))
(OUT / "reviews.json").write_text(json.dumps({"reviews": reviews, "stars": silent, "ratings": {"apps": by_country, "at": NOW.isoformat()}, "synced": {"demo": NOW.isoformat()}, "errors": {}}, ensure_ascii=False, indent=1))
print("Demo data written to", OUT)
