# 📈 Quant Competition Discord Bot

A Python Discord bot that monitors **7 quantitative finance competition websites** daily and alerts you in a Discord channel whenever a page changes — registration opens, new rounds are announced, deadlines update, etc.

## Tracked Sites

| Site | URL |
|------|-----|
| WorldQuant IQC | worldquant.com/brain/iqc/ |
| IMC Prosperity | prosperity.imc.com |
| Traders@MIT | traders.mit.edu/competition |
| AlgoChallenge Global | algochallenge.org/global/index.html |
| Harvard HUQT | harvarduqt.com/competition |
| SQA | sqa-us.org |
| CFA Research Challenge | cfainstitute.org/insights/events/research-challenge |

---

## Setup

### 1 — Create a Discord bot

1. Go to [discord.com/developers/applications](https://discord.com/developers/applications) and click **New Application**.
2. Name it (e.g. *Quant Tracker*) and go to the **Bot** tab.
3. Click **Reset Token**, copy it — that's your `DISCORD_TOKEN`.
4. Under **Privileged Gateway Intents**, enable **Message Content Intent**.
5. Go to **OAuth2 → URL Generator**, select scopes `bot` and permissions `Send Messages` + `Embed Links`, then open the generated URL to invite the bot to your server.

### 2 — Get your channel ID

1. In Discord: **User Settings → Advanced → Developer Mode** → toggle ON.
2. Right-click the channel you want alerts in → **Copy Channel ID**.

### 3 — Install dependencies

```bash
cd discord-quant-bot
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 4 — Configure environment

```bash
cp .env.example .env
# Edit .env and fill in DISCORD_TOKEN and DISCORD_CHANNEL_ID
```

### 5 — Run the bot

```bash
python bot.py
```

---

## Commands

| Command | Description |
|---------|-------------|
| `!check` | Manually trigger a scrape right now |
| `!status` | Show all tracked sites and last-check times |
| `!help_quant` | List all available commands |

---

## How It Works

1. **Scraping** — On each run, `scrapers.py` fetches every competition page, strips boilerplate (nav, scripts, styles), and computes an MD5 hash of the first 8 000 characters of the cleaned body text.
2. **Diffing** — `storage.py` compares the new hash against the previous run's hash stored in `competition_state.json`.
3. **Alerting** — If the hash changed, the bot posts a Discord embed with a relevant excerpt of the updated page.
4. **Scheduling** — The check runs automatically every day at `CHECK_HOUR_UTC:00` (default 09:00 UTC) via `discord.ext.tasks`.

### First run behaviour

On the very first run the bot silently stores a baseline for every site so you don't get flooded with "new site added" messages. Changes are only reported from the **second run** onward.

---

## Keeping the Bot Running

To run 24/7, use one of:

- **Screen / tmux** on a VPS: `screen -S quant-bot python bot.py`
- **Systemd service** on Linux (see snippet below)
- **Railway / Fly.io / Render** (free tiers available)

### Example systemd service

```ini
[Unit]
Description=Quant Competition Discord Bot
After=network.target

[Service]
WorkingDirectory=/path/to/discord-quant-bot
ExecStart=/path/to/discord-quant-bot/.venv/bin/python bot.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

---

## Adding More Sites

Open `scrapers.py` and add a new entry to the `SITES` list:

```python
{
    "id":       "my_new_site",          # unique snake_case identifier
    "source":   "My Competition Name",  # shown in Discord embeds
    "url":      "https://example.com/competition",
    "keywords": ["register", "open", "deadline"],  # words to extract in snippets
    "ssl":      True,
},
```

No other changes needed — the bot will pick it up automatically on the next run.
