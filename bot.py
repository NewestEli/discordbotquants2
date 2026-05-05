import os
import asyncio
import datetime
import logging

import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv

from scrapers import scrape_all
from storage import load_state, save_state, detect_changes

# ── Setup ─────────────────────────────────────────────────────────────────────
load_dotenv()

TOKEN      = os.getenv("DISCORD_TOKEN")
CHANNEL_ID = int(os.getenv("DISCORD_CHANNEL_ID"))
CHECK_HOUR = int(os.getenv("CHECK_HOUR_UTC", "9"))   # 09:00 UTC by default

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("quant-bot")

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

# ── Helpers ───────────────────────────────────────────────────────────────────
def build_embed(change: dict) -> discord.Embed:
    embed = discord.Embed(
        title=f"🚨  {change['source']}",
        url=change["url"],
        description=change["message"],
        color=discord.Color.gold(),
        timestamp=datetime.datetime.utcnow(),
    )
    if change.get("details"):
        # Truncate to avoid Discord's 1024-char field limit
        details = change["details"][:1000] + ("…" if len(change["details"]) > 1000 else "")
        embed.add_field(name="📋 Relevant excerpt", value=details, inline=False)
    embed.set_footer(text="Quant Competition Tracker • updates daily")
    return embed


async def run_check(channel: discord.TextChannel | None = None):
    """Core logic: scrape, diff, notify."""
    if channel is None:
        channel = bot.get_channel(CHANNEL_ID)
    if channel is None:
        logger.error("Discord channel not found — check DISCORD_CHANNEL_ID in .env")
        return

    old_state = load_state()
    new_state = scrape_all()
    changes   = detect_changes(old_state, new_state)
    save_state(new_state)

    if not changes:
        logger.info("Daily check complete — no changes detected.")
        return

    logger.info(f"Detected {len(changes)} change(s); posting to Discord.")
    for change in changes:
        await channel.send(embed=build_embed(change))


# ── Scheduled task ────────────────────────────────────────────────────────────
check_time = datetime.time(hour=CHECK_HOUR, minute=0, tzinfo=datetime.timezone.utc)

@tasks.loop(time=check_time)
async def daily_check():
    logger.info("Running scheduled daily check…")
    await run_check()


# ── Events ────────────────────────────────────────────────────────────────────
@bot.event
async def on_ready():
    logger.info(f"Logged in as {bot.user} (id={bot.user.id})")
    logger.info(f"Scheduled daily check at {CHECK_HOUR:02d}:00 UTC")
    if not daily_check.is_running():
        daily_check.start()


# ── Commands ──────────────────────────────────────────────────────────────────
@bot.command(name="check", help="Manually trigger a competition check right now.")
async def cmd_check(ctx: commands.Context):
    msg = await ctx.send("🔍  Checking all competition sites… (this may take a moment)")
    await run_check(ctx.channel)
    await msg.edit(content="✅  Check complete! Any updates have been posted above.")


@bot.command(name="status", help="Show all tracked sites and when they were last checked.")
async def cmd_status(ctx: commands.Context):
    state = load_state()
    if not state:
        await ctx.send("ℹ️  No data yet — run `!check` to do the first scan.")
        return

    embed = discord.Embed(
        title="📊  Competition Tracker — Tracked Sites",
        color=discord.Color.blurple(),
        timestamp=datetime.datetime.utcnow(),
    )
    for site_id, data in state.items():
        last = data.get("last_checked", "unknown")[:19].replace("T", " ")
        status_icon = "✅" if data.get("reachable", True) else "❌"
        embed.add_field(
            name=f"{status_icon}  {data.get('source', site_id)}",
            value=f"[Visit site]({data.get('url', '#')}) | Last checked: `{last} UTC`",
            inline=False,
        )
    embed.set_footer(text="Quant Competition Tracker")
    await ctx.send(embed=embed)


@bot.command(name="help_quant", help="Show all available bot commands.")
async def cmd_help(ctx: commands.Context):
    embed = discord.Embed(
        title="📖  Quant Competition Bot — Commands",
        color=discord.Color.green(),
    )
    embed.add_field(name="`!check`",       value="Manually scrape all sites and post any changes.", inline=False)
    embed.add_field(name="`!status`",      value="List all tracked sites and their last-check timestamps.", inline=False)
    embed.add_field(name="`!help_quant`",  value="Show this message.", inline=False)
    embed.set_footer(text=f"Automatic check runs daily at {CHECK_HOUR:02d}:00 UTC")
    await ctx.send(embed=embed)


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("❌  DISCORD_TOKEN is not set in your .env file.")
    bot.run(TOKEN)
