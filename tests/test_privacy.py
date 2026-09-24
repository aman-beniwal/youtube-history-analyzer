"""Privacy tests. Run: uv run python -m unittest discover tests

1. Canary test: run the whole pipeline on the demo data, whose titles and channel
   names contain planted CANARY markers, and fail if any marker reaches the terminal.
2. Guard test: the Claude Code hook blocks commands that could read private data.
"""
import importlib.util
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("guard", ROOT / ".claude/hooks/privacy_guard.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class CanaryTest(unittest.TestCase):
    def test_pipeline_output_has_no_titles_or_channels(self):
        r = subprocess.run(["uv", "run", "yth", "all", "--demo"], cwd=ROOT, capture_output=True, text=True, timeout=900)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        out = r.stdout + r.stderr
        self.assertNotIn("CANARY", out.upper(), "a title or channel name leaked into the terminal output")
        self.assertIn("Dashboard ready", out)


class GuardTest(unittest.TestCase):
    BLOCK = [
        "cat private/work/events.parquet", "head -50 private/input/watch-history.json",
        "unzip -l private/input/takeout.zip", "less .env", "cat .env",
        "python3 -c \"import pandas; print(pandas.read_parquet('private/work/categories.parquet'))\"",
        "uv run python -c 'print(1)'", "grep -r CANARY .", "rg title", "cd private && cat *",
        "uv run yth all; cat private/output/my-youtube-year.html", "sqlite3 x.db",
        "find . -name '*.json' -exec cat {} +", "cp private/output/my-youtube-year.html /tmp/x.html",
        "bash -c 'cat private/work/events.parquet'", "strings demo/../private/work/videos.parquet",
    ]
    ALLOW = [
        "uv run yth all", "uv run yth check", "uv run yth doctor", "uv sync --extra local-ai",
        "mkdir -p private/input", "ls private/input", "ls -la private/input/",
        "mv ~/Downloads/takeout-20260923T101010Z-001.zip private/input/",
        "open private/output/my-youtube-year.html", "cp .env.example .env", "open -e .env",
        "git status", "ollama pull qwen3:4b", "brew install ollama",
    ]

    def test_blocks(self):
        for c in self.BLOCK:
            with self.subTest(c=c):
                self.assertFalse(guard.check(c), f"should block: {c}")

    def test_allows(self):
        for c in self.ALLOW:
            with self.subTest(c=c):
                self.assertTrue(guard.check(c), f"should allow: {c}")


if __name__ == "__main__":
    unittest.main()
