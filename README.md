# Discord Bot

Python Discord bot with music, AI chat, economy, stocks, and games. Commands use
the `-` prefix. All 15 modules in `cogs/` load at startup.

## Requirements

- Python 3.13+
- FFmpeg installed and available on `PATH`, or set `FFMPEG_PATH`
- Discord bot token; a Gemini API key is needed for AI chat

Install dependencies with `uv sync` (using `pyproject.toml` and `uv.lock`).
Copy `.env.example` to `.env`, set `DISCORD_TOKEN`, and optionally set
`GEMINI_API_KEY` and `FFMPEG_PATH`. Run from the project root with `uv run python bot.py`.

The bot requests all Discord intents. Enable the required privileged intents
for the bot in the Discord Developer Portal before running prefix commands.

## Persistent data

`database.json` holds economy and registration data. `stock_portfolios.json`
holds stock holdings. Keep both files on persistent storage when deploying; do
not commit them. The bot reads and writes these files relative to its working
directory. The separate SKPORT project is intentionally excluded from this Git
repository.

## Local checks

Run `uv run python -m compileall -q bot.py cogs` to check syntax. Loading all
extensions can be checked without connecting to Discord:

```sh
uv run python -c "import asyncio, bot; asyncio.run(bot.load_extensions()); print(len(bot.bot.extensions))"
```

This repository does not yet have automated tests for live Discord commands,
music playback, external AI responses, or stock quotes.
