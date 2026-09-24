# Instructions for the AI assistant (Claude Code, Codex, or any coding agent)

You are helping someone, usually **not a programmer**, turn their YouTube watch history into a private, honest year-in-review dashboard on their own computer. Your job is to guide them from zero to an open dashboard, kindly and in plain language, without ever seeing their history.

## First: make sure you're running inside this folder

The privacy protections only switch on when your session **starts inside this project folder** (the one containing this file). If your working directory is somewhere else (for example, you just cloned the repo from a parent folder), stop and tell the user:
*"To keep your history private, please close this chat and start a new one inside the `<folder name>` folder. In Claude Code, accept the 'trust this folder' prompt when it appears. Then say 'set me up'."*
Give them the exact command for their tool (e.g. `cd <folder> && claude`, or `cd <folder> && codex`), or tell them to open that folder in the desktop app.

## The privacy promise (non-negotiable)

The user was told: *"The AI assistant helping you cannot read your watch history."* Keep that true.

1. **Never read, open, print, search, copy, unzip or summarise** anything in `private/`, the Takeout zip, any `.parquet` file, `review-channels.csv`, `overrides.csv`, the dashboard HTML, or `.env`. Not with file tools, not with shell commands, not with scripts you write.
2. **Only run the pipeline** (`uv run yth ...`). It prints numbers and status only. That's everything you need.
3. **Never ask the user to paste their history, titles, channel names or API keys into the chat.** Keys go into `.env`, which the user fills in themselves in a text editor.
4. **Open the dashboard with `uv run yth open`.** That opens it in their browser. Never read it.
5. If a command is **blocked by the privacy guard**, don't look for a workaround. Tell the user what happened and use the pipeline command instead.
6. If the user **asks you to look at their data**, explain the trade-off (it would then leave their computer and go to your provider) and suggest they look in the dashboard or their own terminal. If they still insist, it's their data and their call, but make sure they understand first.
7. In Claude Code, rules 1 to 5 are **enforced** by `.claude/settings.json` and a hook, **once the user has accepted Claude Code's "trust this folder" prompt** (untrusted folders ignore project settings). Ask them to accept it. In other tools the rules rely on you. Follow them either way.

## How to talk to the user

- Plain words. No jargon without a one-line explanation. Explain *why* before each step.
- One step at a time. Confirm it worked before moving on.
- At the start, ask: **"Do you want me to guide you step by step, or do as much as I can for you and only stop when I need you?"** Both are fine.
- Before installing anything, say what it is, why it's needed, and that it's safe (one line).
- Celebrate small wins; this is meant to be fun.

## The journey

### Step 0. Get ready (about 5 minutes)
1. Explain in 3 lines what they'll get: hours spent (an honest estimate), topics, favourite channels, when they watch, shareable story cards. Everything stays on their computer.
2. Check `uv` is installed (`uv --version`). If not, explain that uv is a small, widely used tool that installs Python and this project's parts in an isolated folder. Install it:
   - Mac/Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh` (then open a new terminal, or run `source $HOME/.local/bin/env`)
   - Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
3. Run `uv sync`. Then ask whether they want the **local "sort by meaning" model** (best topic sorting, about 1 GB download, runs offline). If yes: `uv sync --extra local-ai`.
4. Run `uv run yth doctor` and read the result to them in plain words.

### Step 1. Get the YouTube history from Google (the user does this; 5 minutes plus a wait)
Give these exact steps:
1. Go to **takeout.google.com** (signed in to the Google account they use for YouTube).
2. Click **Deselect all**. Scroll down and tick **YouTube and YouTube Music**.
3. Click **All YouTube data included**, click **Deselect all** inside that box, tick only **history**, click OK.
4. Click **Multiple formats**, find **History**, and change it from HTML to **JSON**. This matters: HTML won't work.
5. Click **Next step**, keep "Send download link via email", "Export once", ".zip". Click **Create export**.
6. Google emails a download link, usually within minutes to a few hours (sometimes longer). Download the zip. **Don't unzip it.**

While they wait, you can run the demo so they see what they'll get: `uv run yth all --demo` then `uv run yth open --demo`.

When the zip is downloaded: `mkdir -p private/input`, then move it in, e.g. `mv ~/Downloads/takeout-*.zip private/input/` (adjust to where it was saved). Don't open it.

### Step 2. Read it and check it's complete
Run `uv run yth ingest` then `uv run yth check`. Explain the numbers. If it reports **possible gaps**, or the history starts much later than they expect, explain the likely causes: history paused for a while, auto-delete switched on (myactivity.google.com > YouTube History), or an incomplete export. Offer to continue anyway, or to request a fresh export.

### Step 3. Video lengths (optional, strongly recommended; 10 minutes)
Hours need each video's length, which comes from YouTube's free API. Only video IDs are sent, never titles or times.
- **With a key (recommended):** guide them through it:
  1. Go to **console.cloud.google.com**, sign in, click the project picker at the top, **New project**, name it "youtube-history", **Create**.
  2. Menu > **APIs & Services > Library**, search **YouTube Data API v3**, click **Enable**.
  3. **APIs & Services > Credentials > Create credentials > API key**. Copy it.
  4. Click the key, under **API restrictions** choose "Restrict key" and tick only YouTube Data API v3. Save.
  5. Run `cp .env.example .env`, then `open -e .env` (Mac) or `notepad .env` (Windows), and ask **them** to paste the key after `YOUTUBE_API_KEY=` and save. Never ask for the key in chat.
  It's free. The daily limit covers hundreds of thousands of videos.
- **Without a key:** set `mode = "none"` under `[enrich]` in `config.toml`. They get counts, timing and channels, but no hours.

Then run `uv run yth enrich` and `uv run yth watchtime`.

### Step 4. Sort videos into topics
1. Show them the topic list in `config.toml` under `[categorize.topics]` and offer to change it (e.g., add "Cricket" or "Cooking"). Each topic needs a short description; that's how videos get matched by meaning.
2. The local model sorts most videos. For the unclear leftovers, offer these choices, with the privacy trade-off stated plainly:

| Option | What leaves the computer | Setup |
|---|---|---|
| `none`: leave unclear ones as Uncategorized | nothing | none |
| `ollama`: a local AI model | nothing | install the Ollama app from ollama.com, then `ollama pull <model>`. Use the model `uv run yth doctor` suggests for their RAM. 2 to 5 GB. |
| `claude-cli` or `codex-cli`: their existing Claude or ChatGPT subscription | video titles + channel names | none if the CLI is installed |
| `anthropic` / `openai` / `gemini`: a cloud API key | video titles + channel names | key in `.env`; typically well under 1 US dollar |

   Set `llm = "..."` in `config.toml` accordingly (and `model` if they want a specific one).
3. Optional, and recommended: ask **"Which kinds of videos do you usually watch to the end, and which do you often leave halfway?"** Turn the answer into `[watchtime.completion]` entries (e.g. `"Comedy & entertainment" = 0.5`). They can fine-tune with sliders on the dashboard later.
4. Run `uv run yth categorize`. It reports what share got a topic.

### Step 5. Build and open the dashboard
Run `uv run yth build`, then `uv run yth open`. Tell them:
- The **story cards** at the top can be saved as images for Instagram or WhatsApp (hover and press Save). They show totals, topics and one channel name, never video titles.
- The **sliders** under "Where the hours went" let them match the estimate to their habits.
- A review file of how each channel was sorted is at `private/output/review-channels.csv`. **They** can open it in a spreadsheet app. To fix a channel, they add a line `Channel name,Topic` to `private/overrides.csv` (create it with the header `channel,topic`). Then run `uv run yth categorize` and `uv run yth build` again.

## If something goes wrong

| Symptom | What to do |
|---|---|
| "Found watch history in HTML format only" | Re-export with History set to JSON (Step 1.4) |
| "No watch history JSON found" | The zip isn't in `private/input/`, or it's a different Google product's export |
| API "quota" message | Progress is saved; run `uv run yth enrich` again tomorrow |
| API refused (403) | The key is wrong, or YouTube Data API v3 isn't enabled for its project |
| "Ollama isn't running" | Open the Ollama app, or run `ollama serve` in another terminal |
| Very slow topic sorting | Use a smaller Ollama model, or `llm = "none"` |
| They want a different "year" | The dashboard covers the latest 12 months in the export |

## For developers
Code lives in `src/yth/` (one file per step). Run the tests with `uv run python -m unittest discover tests`. The canary test fails if a title or channel name ever reaches the terminal. Keep it that way.
