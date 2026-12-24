"""Exercise the documented Cursor composer snippet on synthetic metadata only."""

import json
import os
import shutil
import subprocess
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/readme-skill/SKILL.md"


def composer_snippet():
    """Return the raw shell snippet and the jq program it feeds."""
    text = SKILL.read_text(encoding="utf-8")
    anchor = text.index("(.allComposers // [])[]")
    program_start = text.rindex("'", 0, anchor) + 1
    program_end = text.index("' 2>/dev/null | head -300", anchor)
    program = text[program_start:program_end]
    block_start = text.rindex("```bash", 0, anchor) + len("```bash")
    block_end = text.index("```", anchor)
    return text[block_start:block_end], program


class CursorWindowTests(unittest.TestCase):
    def setUp(self):
        if shutil.which("jq") is None:
            self.skipTest("jq is required for the documented Cursor snippet")
        self.snippet, self.program = composer_snippet()
        self.env = dict(os.environ, TZ="XXX-8")  # fixed UTC+08:00 on every platform

    def query(self, composers, start="", end=""):
        payload = json.dumps({"allComposers": composers})
        result = subprocess.run(
            ["jq", "-r", self.program, "--arg", "start", start, "--arg", "end", end],
            input=payload,
            env=self.env,
            capture_output=True,
            text=True,
            check=True,
        )
        return [line.split("\t") for line in result.stdout.splitlines()]

    @staticmethod
    def millis(*parts):
        value = datetime(*parts, tzinfo=timezone(timedelta(hours=8)))
        return int(value.timestamp() * 1000)

    def test_window_filters_before_sample_cap(self):
        june = [{"name": "june-%03d" % index, "createdAt": self.millis(2025, 6, 1, 12)}
                for index in range(300)]
        may = {"name": "may", "createdAt": self.millis(2025, 5, 20, 12)}
        windowed = self.query(june + [may], "2025-05-01", "2025-06-01")
        self.assertEqual([row[0] for row in windowed], ["may"])
        self.assertEqual(len(self.query(june + [may])), 301)

    def test_local_midnight_uses_local_date(self):
        early = {"name": "early", "createdAt": self.millis(2026, 5, 1, 0, 30)}
        late = {"name": "late", "createdAt": self.millis(2026, 4, 30, 23, 59)}
        rows = self.query([early, late], "2026-05-01", "2026-06-01")
        self.assertEqual([(row[0], row[2]) for row in rows], [("early", "2026-05-01")])

    def test_exclusive_end_boundary(self):
        inside = {"name": "inside", "createdAt": self.millis(2026, 5, 31, 23, 59)}
        boundary = {"name": "boundary", "createdAt": self.millis(2026, 6, 1, 0, 0)}
        rows = self.query([inside, boundary], "2026-05-01", "2026-06-01")
        self.assertEqual([row[0] for row in rows], ["inside"])

    def test_missing_timestamp_fallback(self):
        missing = {"name": "unknown"}
        self.assertEqual(self.query([missing], "2026-05-01", "2026-06-01"), [])
        rows = self.query([missing])
        self.assertEqual(rows[0][0], "unknown")
        self.assertEqual(rows[0][2], "")

    def test_snippet_filters_before_truncating(self):
        self.assertIn("--arg start", self.snippet)
        self.assertLess(self.snippet.index("select("), self.snippet.index("head -300"))


if __name__ == "__main__":
    unittest.main()
