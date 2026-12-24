"""The review-desk command: python3 -m unittest discover tests"""
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("REVIEW_DESK_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cli  # noqa: E402
import desk  # noqa: E402


class Command(unittest.TestCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_init_makes_a_private_config_and_never_replaces_one(self):
        data = Path(tempfile.mkdtemp()) / "desk"
        with mock.patch.multiple(desk, DATA=data, CONFIG=data / "config.json"):
            self.assertEqual(self.run_cli("init")[0], 0)
            self.assertEqual(stat.S_IMODE(desk.CONFIG.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(data.stat().st_mode), 0o700)
            desk.CONFIG.write_text(json.dumps({"apps": []}))
            code, _, err = self.run_cli("init")
            self.assertEqual(code, 1)
            self.assertIn("already exists", err)
            self.assertEqual(json.loads(desk.CONFIG.read_text()), {"apps": []})

    def test_folder_has_the_agent_instructions(self):
        folder = Path(self.run_cli("folder")[1].strip())
        self.assertTrue((folder / "prompts/daily.md").is_file())
        self.assertTrue((folder / "desk.py").is_file())

    def test_without_a_config_it_says_what_to_do(self):
        data = Path(tempfile.mkdtemp())
        with mock.patch.multiple(desk, DATA=data, CONFIG=data / "config.json"):
            code, _, err = self.run_cli("doctor")
        self.assertEqual(code, 1)
        self.assertIn("review-desk init", err)


if __name__ == "__main__":
    unittest.main()
