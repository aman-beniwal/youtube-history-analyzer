# YouTube History Analyzer: the numbers YouTube Recap doesn't show you

**How many hours did you actually spend on YouTube this year, and on what?** YouTube's Recap gives you top channels and a personality type. It doesn't tell you how much time you spent watching videos.

YouTube History Analyzer turns your own watch history into an honest, private year-in-review: estimated hours, topics sorted by meaning (Hindi and Hinglish too), favourite channels, when you watch, and shareable story cards. **It runs on your computer, and your AI assistant sets it up for you without being able to see your history.**

![Story cards from the demo data](docs/demo-stories.png)

*Screenshots use 100% synthetic demo data.*

## What you get

- **Hours, honestly estimated.** YouTube's export has no minutes watched, so each video counts once at a share you choose (70% by default), capped per video. You get a likely range, not a fake-precise number, and **sliders per topic**: if you finish business podcasts but abandon comedy halfway, set it and the hours update live.
- **Topics by meaning, not by YouTube's labels.** A local multilingual model sorts videos by what they're about. Unclear ones stay "Uncategorized" instead of being forced into a box. Optionally, an AI model sorts the leftovers.
- **Channels with a twist:** ride-or-die (watched in the most months), new this year, and "rediscover" (loved, then stopped).
- **Behaviour:** a day-by-hour heatmap, binges, late-night autoplay chains, how fresh videos are when you watch them, Shorts vs long-form (each estimated separately), and language mix.
- **Six story cards** in a Wrapped-style design, saved as images in one click. They show totals and topics, never video titles.
- **One HTML file** that opens offline and stays yours.

## Get started (no coding needed)

You need [Claude Code](https://claude.com/claude-code) or [Codex](https://openai.com/codex), and a Google account.

1. Ask your assistant: *"Download https://github.com/aman-beniwal/youtube-history-analyzer into my home folder."*
2. **Start a new session inside that folder** (e.g. `cd ~/youtube-history-analyzer && claude`). In Claude Code, accept the "trust this folder" prompt. This is what switches on the privacy protections.
3. Say **"set me up"**.

The assistant follows [AGENTS.md](AGENTS.md): it walks you through exporting your history from Google Takeout, checks the export is complete, helps you (optionally) get a free YouTube API key for video lengths, picks a topic-sorting option that fits your computer, and opens your dashboard. Guided step by step, or done for you. Your choice.

Want a preview first? `uv run yth all --demo && uv run yth open --demo`

## Privacy, precisely

```mermaid
flowchart LR
  subgraph PC["Your computer"]
    T[Takeout export] --> P[yth] --> D[(private/)] --> H[Dashboard]
    P -- "numbers only" --> A[AI assistant]
  end
  P -- "video IDs, if you add a key" --> Y[YouTube API]
  P -. "titles + channels, only if you choose an online model" .-> C[Online AI]
```

| What | Stays on your computer | Sent anywhere? |
|---|---|---|
| Your history, titles, channels, timestamps, dashboard | Yes | No |
| Video IDs | Yes | Only to YouTube's API, if you add a key (to get video lengths) |
| Titles + channel names | Yes | Only if you pick an online AI model for sorting leftovers (you're told first) |
| Aggregate numbers (counts, %, dates) | Yes | Shown to your AI assistant while it helps you |

**How the assistant is kept out:** every pipeline step prints only numbers. In Claude Code, project settings deny reading `private/`, `.env` and data files, and a hook blocks shell commands that could read them. A test plants marker words in the demo data's titles and fails if any reach the terminal.

**Honest limits:** in Claude Code the protections are enforced once you trust the folder. In Codex and other tools, they're instructions the assistant follows, not locks. An assistant with shell access could still read files if you explicitly approve it. We make that hard and visible, not impossible.

## How it works

```mermaid
flowchart LR
  A[Takeout zip] --> B[Read + dedupe] --> C{Complete?}
  C --> D[Video lengths<br/>YouTube API, optional]
  D --> E[Shorts vs long-form<br/>streams removed]
  E --> F[Topics: local embeddings,<br/>then optional AI for leftovers]
  F --> G[Insights] --> H[One offline HTML dashboard]
```

Cheapest method first: a multilingual embedding model on your machine sorts most videos. Only the unclear ones go to an AI model, and only if you choose one: local (Ollama), your existing Claude or ChatGPT subscription, or a cloud API (typically under 1 US dollar).

## What YouTube Recap could add

YouTube's first Recap (Dec 2025) was a good start. Based on YouTube's own help pages, it covers January to late October, is deleted at year end, doesn't count paused history, and shows no total time spent watching videos. This project is a working prototype of what could come next: time estimates with the method shown, topic shares, a Shorts split, and a version that runs on your device.

Sources: [YouTube blog, 2 Dec 2025](https://blog.youtube/news-and-events/youtube-recap-2025/), [YouTube Help: Find & share your Recap](https://support.google.com/youtube/answer/16723638).

## For developers

```bash
uv sync --extra local-ai        # core + local embedding model
uv run yth doctor            # check your setup
uv run yth all               # ingest > check > enrich > watchtime > categorize > build
uv run python -m unittest discover tests
```

Settings live in `config.toml` (topics, completion rates, cap, sorting model). Your data lives in `private/` (gitignored). The code is in `src/yth/`, one file per step.

## Credits

MIT licensed. Bundles [modern-screenshot](https://github.com/qq15725/modern-screenshot) (MIT) for image export, and the fonts Bricolage Grotesque and DM Mono (SIL Open Font License). Built by [Aman Beniwal](https://aman-beniwal.github.io).
