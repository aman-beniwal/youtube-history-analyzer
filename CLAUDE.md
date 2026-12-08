@AGENTS.md

## Claude Code specifics

- The privacy rules above are enforced here: `.claude/settings.json` denies reading `private/`, `.env` and any `.parquet` file, and `.claude/hooks/privacy_guard.py` blocks shell commands that could read them. If something is blocked, don't try another route; explain it to the user.
- `uv run yth ...` and `uv sync` are pre-approved, so the user isn't asked each time.
- Start by greeting the user and asking whether they want guided or do-it-for-me mode (see "How to talk to the user").

## Python environment

If `.venv` is missing, run `uv sync --extra local-ai` before use (it rebuilds from `uv.lock`). Removed 8 Dec 2026 to save space.
