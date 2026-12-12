# AI Signal Trading Bot

A Telegram bot that generates trading signals for forex and OTC assets. It combines technical analysis (TradingView indicators, OANDA candles, Fibonacci levels) with an OpenAI vision model that reads a rendered chart, and wraps everything in a guided user flow: registration with a broker partner, automatic account verification via postback, and a workspace for requesting signals.

Try it: [@AiSignal_GPTBot](https://t.me/AiSignal_GPTBot)

<p>
  <img width="320" alt="Workspace" src="https://github.com/user-attachments/assets/acff7845-bd51-4585-9690-2736bc46363c" />
  <img width="320" alt="Signal" src="https://github.com/user-attachments/assets/fedc2f4f-e750-419f-866c-e83f8c510a50" />
</p>

## Features

- **Activation flow**: step-by-step registration instructions, trader ID input, verification of registration and minimum deposit through the broker's postback, re-check button and reminders
- **Postback server** (aiohttp): receives broker events, validates a shared secret and stores user statuses
- **Workspace**: choose a currency pair → expiration time → get a signal with direction, win probability and indicator summary, optionally with a chart screenshot
- **Analysis backends**: TradingView technical ratings (15+ indicators), OANDA candles with Fibonacci levels, or an offline stub for development
- **AI layer**: chart image from Chart-Img API is sent to an OpenAI vision model, which returns a structured JSON signal; falls back to rule-based output on errors
- **Admin tools**: `/broadcast` with preview, `/add <id>` to approve a user manually
- **Ops**: JSON logs of every AI request, local caches, Docker image that runs the bot and the postback server together

## Architecture

```
Telegram ─► aiogram routers (start, activation, workspace, broadcast)
                    │
                    ├─► analysis: TradingView / OANDA / stub ─► Fibonacci hints
                    ├─► Chart-Img API ─► OpenAI vision ─► signal JSON
                    └─► JSON stores (users, approvals)
Broker postback ─► aiohttp server ─► pocketoption store
```

## Tech stack

Python 3.12, aiogram 3, aiohttp, pydantic-settings, tradingview-ta, OANDA REST API, Chart-Img API, OpenAI API, Docker.

## Run locally

```bash
git clone https://github.com/prokhorzsk/AiSignal_GPTBot.git
cd AiSignal_GPTBot
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # set BOT_TOKEN; other keys are optional
python -m bot.main                 # Telegram bot
python -m bot.services.pocketoption.postback   # optional: postback server
```

With `ANALYZER_BACKEND=stub` the bot works without any external market-data keys. Set `ANALYZER_BACKEND=tradingview` and fill in `OPENAI_API_KEY`, `CHARTIMG_API_KEY` and `OANDA_API_TOKEN` to enable real analysis and AI signals. To skip broker verification during local testing, add your Telegram ID to `BOT_ADMIN_IDS` and approve yourself with `/add <your_id>`.

### Docker

```bash
cp .env.example .env
docker compose up -d --build
```

`start.sh` launches both the postback server and the bot inside one container; data is stored in `./data`.

## Security

- **Postback server hardening** (`bot/services/pocketoption/postback.py`):
  - shared secret (16+ characters, required to start) compared in constant time with `hmac.compare_digest`
  - optional IP allowlist for the broker (`POCKETOPTION_POSTBACK_ALLOWED_IPS`, IPs or CIDR)
  - per-IP rate limit (HTTP 429) and a 16 KB request body limit
  - strict validation of trader IDs and deposit amounts (finite, positive, bounded); secrets are never written to logs
- **Anti-flood middleware** (`bot/throttling.py`): signals call TradingView, Chart-Img and OpenAI, so requests are rate-limited per user; admins are exempt
- **Admin commands** (`/broadcast`, `/add`) check `BOT_ADMIN_IDS`
- **Secrets** only in environment variables
- Tests: `pytest tests/`

## Configuration

All settings are documented in [`.env.example`](.env.example) and loaded by [`bot/config.py`](bot/config.py). The most important ones:

| Variable | Description |
|---|---|
| `BOT_TOKEN` | Bot token from @BotFather |
| `SUPPORT_USERNAME` | Support contact shown to users |
| `BOT_ADMIN_IDS` | Comma-separated Telegram IDs of admins |
| `ANALYZER_BACKEND` | `stub` or `tradingview` |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | OpenAI credentials |
| `CHARTIMG_API_KEY` | Chart-Img API key for chart screenshots |
| `OANDA_API_TOKEN`, `OANDA_ENV` | OANDA candles |
| `POCKETOPTION_POSTBACK_SECRET`, `POCKETOPTION_POSTBACK_PORT` | Postback server settings |

## Disclaimer

The project is an engineering demo. Signals are generated automatically and are not financial advice.

## License

MIT — see [LICENSE](LICENSE).
