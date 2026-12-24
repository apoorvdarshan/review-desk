"""Stop a release whose files are not exactly the public ones: python3 tests/check_dist.py dist

Everyone who installs the package gets every file in it, so nothing from this computer may slip in.
"""
import re
import sys
import tarfile
import zipfile
from pathlib import Path

ALLOWED = re.compile(r"(cli|server|desk)\.py|page\.html|config\.example\.json|icons/(logo|favicon)\.svg|templates/replies\.json|prompts/(daily|setup)\.md|launchd/com\.example\.review-desk\.plist")
EXTRA = re.compile(r"README\.md|LICENSE|PKG-INFO|pyproject\.toml|\.gitignore")
PRIVATE = re.compile(rb"/Users/(?!you/|YOU/)\w+|/home/\w+|BEGIN [A-Z ]*PRIVATE KEY|(?:npm_|ghp_|pypi-|sk-)[A-Za-z0-9_-]{20,}"
                     rb"|[\w.+-]+@(?!example\.)[\w-]+\.(?:com|app|org|net|dev)\b")


def files(path):
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if ".dist-info/" not in name:
                    yield name.partition("/")[2], z.read(name)
    else:
        with tarfile.open(path) as t:
            for m in t:
                if m.isfile():
                    yield m.name.partition("/")[2], t.extractfile(m).read()


def problems(path):
    found = list(files(path))
    bad = [name for name, _ in found if not (ALLOWED.fullmatch(name) or path.suffix != ".whl" and EXTRA.fullmatch(name))]
    bad += ["%s contains %s" % (name, hit.group().decode()[:12] + "...") for name, data in found for hit in PRIVATE.finditer(data)]
    return bad if found else ["no files"]


if __name__ == "__main__":
    built = sorted(p for p in Path(sys.argv[1]).iterdir() if p.suffix in (".whl", ".gz"))
    if len(built) != 2:
        sys.exit("Expected one wheel and one source archive, found %d" % len(built))
    for path in built:
        wrong = problems(path)
        if wrong:
            sys.exit("%s:\n  %s" % (path.name, "\n  ".join(wrong)))
        print("ok", path.name, len(list(files(path))), "files")
