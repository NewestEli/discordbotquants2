"""
storage.py — persist scraped state to a local JSON file and detect changes.
"""

import json
import logging
import os

logger = logging.getLogger("quant-bot.storage")

STATE_FILE = os.getenv("STATE_FILE", "competition_state.json")


# ── Persistence ───────────────────────────────────────────────────────────────
def load_state() -> dict:
    """Load the previously saved state from disk. Returns {} on first run."""
    if not os.path.exists(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"Could not read state file ({e}); starting fresh.")
        return {}


def save_state(state: dict) -> None:
    """Persist the current state to disk."""
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
    except OSError as e:
        logger.error(f"Could not write state file: {e}")


# ── Change detection ──────────────────────────────────────────────────────────
def detect_changes(old: dict, new: dict) -> list[dict]:
    """
    Compare old and new states and return a list of change dicts.

    Each change dict contains:
        source   – human-readable site name
        url      – site URL
        message  – short description of what changed
        details  – relevant page excerpt (may be empty)
    """
    changes = []

    for site_id, new_data in new.items():
        if not new_data.get("reachable"):
            # Site was unreachable — notify only if it was previously reachable
            old_data = old.get(site_id, {})
            if old_data.get("reachable", True):  # default True so we don't spam on first run
                changes.append({
                    "source":  new_data["source"],
                    "url":     new_data["url"],
                    "message": "⚠️  This site is currently **unreachable**. It may be down or blocking scrapers.",
                    "details": "",
                })
            continue

        old_data = old.get(site_id)

        if old_data is None:
            # First time we've seen this site — just store, no Discord noise
            logger.info(f"[{site_id}] First-time entry, storing baseline.")
            continue

        if not old_data.get("reachable", True) and new_data.get("reachable"):
            # Site came back online
            changes.append({
                "source":  new_data["source"],
                "url":     new_data["url"],
                "message": "✅  This site is **back online** after a previous unreachable state.",
                "details": new_data.get("snippet", ""),
            })
            continue

        if old_data.get("hash") != new_data.get("hash"):
            changes.append({
                "source":  new_data["source"],
                "url":     new_data["url"],
                "message": (
                    "📣  The competition page has been **updated**! "
                    "This could mean registration opened, new rounds were announced, or dates changed. "
                    "Check the site for details."
                ),
                "details": new_data.get("snippet", ""),
            })

    return changes
