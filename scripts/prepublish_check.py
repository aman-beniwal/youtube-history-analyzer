"""Run before every push: fails if anything personal could end up on GitHub.

    uv run python scripts/prepublish_check.py

Checks the files git would publish (tracked + untracked, respecting .gitignore):
no private/ or .env, no data files outside demo/, no big files, no API-key-looking
strings, and the privacy tests pass.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY = re.compile(r"AIza[0-9A-Za-z_\-]{35}|sk-[A-Za-z0-9_\-]{20,}|sk-ant-[A-Za-z0-9_\-]{20,}")
problems = []

files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                       capture_output=True, text=True, check=True).stdout.split("\n")
files = [f for f in files if f]
for f in files:
    p = ROOT / f
    if f.startswith("private/") or f == ".env" or f.startswith("demo/out/"):
        problems.append(f"would publish personal/generated output: {f}")
    if p.suffix in (".parquet", ".zip") or (p.suffix == ".json" and not f.startswith(("demo/", ".claude/"))):
        problems.append(f"data file outside demo/: {f}")
    if p.exists() and p.stat().st_size > 8_000_000:
        problems.append(f"large file ({p.stat().st_size // 1_000_000} MB): {f}")
    if p.exists() and p.suffix in (".py", ".md", ".toml", ".json", ".html", ".txt", ".example", ".js"):
        if KEY.search(p.read_text(errors="ignore")):
            problems.append(f"looks like an API key inside: {f}")

ignored = subprocess.run(["git", "check-ignore", "private/x", ".env", "demo/out/x"], cwd=ROOT, capture_output=True, text=True).stdout
for must in ("private/x", ".env", "demo/out/x"):
    if must not in ignored:
        problems.append(f".gitignore does not cover {must.replace('/x', '/')}")

print(f"Checked {len(files)} files that would be published.")
if problems:
    print("\nPROBLEMS:\n  " + "\n  ".join(problems))
    sys.exit(1)
print("No personal data, keys or big files found. Running privacy tests...")
sys.exit(subprocess.run([sys.executable, "-m", "unittest", "discover", "tests"], cwd=ROOT).returncode)
