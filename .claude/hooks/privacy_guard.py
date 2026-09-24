#!/usr/bin/env python3
"""Privacy guard for Claude Code: runs before every shell command the assistant wants to run.

Blocks commands that could show the assistant your watch history. The pipeline
itself (uv run yth ...) is allowed because it only prints numbers.
Exit code 2 = blocked (Claude Code shows the reason to the assistant).
"""
import json
import re
import shlex
import sys

SENSITIVE = re.compile(r"private|\.parquet|watch-history|takeout|my-youtube-year\.html|review-channels|overrides\.csv|\.env\b", re.I)
CHAINING = re.compile(r"[;&|`<>]|\$\(")
INLINE_CODE = re.compile(r"\b(python3?|node|ruby|perl|php|deno|bun)\b[^|;]*\s-(c|e|r)\b|\buv run (--\S+ )*python\b|\bsqlite3\b|\bduckdb\b")
RECURSIVE_SEARCH = re.compile(r"\b(grep|egrep|fgrep)\b[^|;]*\s-[a-zA-Z]*[rR]|\b(rg|ag|ack)\b|\bfind\b[^|;]*-exec")

REASON = ("Blocked by the privacy guard: this command could show your watch history to the AI assistant. "
          "Use the pipeline commands instead (uv run yth ...), which only print numbers. "
          "If you want to look at your data yourself, run the command in your own terminal.")


def allowed_exception(cmd: str) -> bool:
    """Safe commands that mention the private folder without reading anything in it."""
    if CHAINING.search(cmd):
        return False
    try:
        t = shlex.split(cmd)
    except ValueError:
        return False
    if not t:
        return False
    if t[:3] == ["uv", "run", "yth"]:
        return True
    if t[0] == "mkdir" and all(a.startswith("-") or a.startswith("private") for a in t[1:]):
        return True
    if t[0] == "ls" and all(a.startswith("-") or a.rstrip("/") in ("private", "private/input", "private/output") for a in t[1:]):
        return True  # file names only
    if t[0] in ("mv", "cp") and len(t) >= 3 and t[-1].rstrip("/") == "private/input":
        return True  # moving the Takeout zip in, without opening it
    if t[0] in ("open", "xdg-open", "start") and len(t) == 2 and t[1].endswith("my-youtube-year.html"):
        return True  # opens in the browser; the assistant never sees the contents
    if t == ["cp", ".env.example", ".env"] or t in (["open", "-e", ".env"], ["open", "-t", ".env"], ["notepad", ".env"]):
        return True  # create the key file, or open it in a text editor for YOU to paste into
    return False


def check(cmd: str) -> bool:
    """Return True if the command may run."""
    if INLINE_CODE.search(cmd) or RECURSIVE_SEARCH.search(cmd):
        return False
    if SENSITIVE.search(cmd):
        return allowed_exception(cmd)
    return True


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit(0)
    cmd = (event.get("tool_input") or {}).get("command", "")
    if not check(cmd):
        print(REASON, file=sys.stderr)
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
