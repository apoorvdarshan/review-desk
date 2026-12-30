"""review-desk: every App Store and Google Play review of your apps on one page that runs on your computer.

  review-desk            open the page at http://localhost:6767
  review-desk init       create ~/.review-desk/config.json to fill in with your keys and apps
  review-desk folder     print the folder with the agent instructions (prompts/) and the examples
  review-desk doctor     check the config, keys and access to every app
  review-desk --version

These work as they do with python3 desk.py: sync, check, pending, issue, reply, wait, skip, untranslated, translate.
Keys and reviews stay in ~/.review-desk, or $REVIEW_DESK_DATA. $REVIEW_DESK_PORT changes the port.
"""
import shutil
import sys
from pathlib import Path

try:
    from . import desk, server
except ImportError:      # run from a checkout
    import desk
    import server

HERE = Path(__file__).resolve().parent


def init():
    if desk.CONFIG.exists():
        raise desk.DeskError("%s already exists. Nothing was changed." % desk.CONFIG)
    desk.DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    desk.CONFIG.touch(mode=0o600)
    shutil.copyfile(HERE / "config.example.json", desk.CONFIG)
    print("Created %s. Fill in your keys and apps, then run review-desk doctor." % desk.CONFIG)


def main(args=None):
    args = sys.argv[1:] if args is None else args
    command = args[0] if args else "serve"
    try:
        if command in ("-h", "--help", "help"):
            print(__doc__.strip())
        elif command in ("-V", "--version"):
            from importlib.metadata import version
            print("review-desk", version("review-desk"))
        elif command == "serve" and len(args) < 2:
            server.main()
        elif command == "init":
            init()
        elif command == "folder":
            print(HERE)
        else:
            return desk.main(args)
    except desk.DeskError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
