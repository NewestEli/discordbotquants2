"""
scrapers.py — one scraper per competition site.

Each scraper returns a dict with:
    id           – unique site identifier
    source       – human-readable name
    url          – canonical URL
    hash         – MD5 of the relevant page content (used for change detection)
    snippet      – short excerpt of the most relevant text found
    last_checked – ISO-8601 timestamp
    reachable    – True/False (False when the request failed)
"""

import hashlib
import datetime
import logging

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger("quant-bot.scrapers")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}
TIMEOUT = 25  # seconds


# ── Site definitions ──────────────────────────────────────────────────────────
SITES = [
    {
        "id":       "worldquant_iqc",
        "source":   "WorldQuant IQC",
        "url":      "https://www.worldquant.com/brain/iqc/",
        "keywords": ["registration", "apply", "open", "deadline", "round", "start", "2026", "2027"],
        "ssl":      True,
    },
    {
        "id":       "imc_prosperity",
        "source":   "IMC Prosperity",
        "url":      "https://prosperity.imc.com",
        "keywords": ["sign-up", "registration", "open", "closed", "round", "apply", "2026", "2027"],
        "ssl":      True,
    },
    {
        "id":       "traders_mit",
        "source":   "Traders@MIT",
        "url":      "https://traders.mit.edu/competition",
        "keywords": ["applications open", "applications closed", "apply", "registration", "deadline", "2026", "2027"],
        "ssl":      True,
    },
    {
        "id":       "algochallenge",
        "source":   "AlgoChallenge Global",
        "url":      "https://algochallenge.org/global/index.html",
        "keywords": ["register", "open", "deadline", "apply", "2026", "2027"],
        "ssl":      False,   # SSL certificate issues on this host
    },
    {
        "id":       "harvard_huqt",
        "source":   "Harvard HUQT",
        "url":      "https://www.harvarduqt.com/competition",
        "keywords": ["apply", "registration", "open", "deadline", "2026", "2027"],
        "ssl":      True,
    },
    {
        "id":       "sqa",
        "source":   "SQA — Society of Quantitative Analysts",
        "url":      "https://www.sqa-us.org",
        "keywords": ["competition", "open", "register", "deadline", "apply", "challenge"],
        "ssl":      True,
    },
    {
        "id":       "cfa_research_challenge",
        "source":   "CFA Institute Research Challenge",
        "url":      "https://www.cfainstitute.org/insights/events/research-challenge",
        "keywords": ["registration", "open", "deadline", "apply", "2026", "2027"],
        "ssl":      True,
    },
    {
        "id":       "kaxanuk_knhack",
        "source":   "KaxaNuk — KN Hack",
        "url":      "https://www.kaxanuk.mx/kn-hack",
        "keywords": ["register", "apply", "open", "deadline", "inscripcion", "registro", "convocatoria", "2026", "2027"],
        "ssl":      True,
    },
    {
        "id":       "quantconnect_league",
        "source":   "QuantConnect Quant League",
        "url":      "https://www.quantconnect.com/league/",
        "keywords": ["open", "quarter", "registration", "deadline", "submit", "season", "2026", "2027"],
        "ssl":      True,
    },
    {
        "id":       "berkeley_trading",
        "source":   "Berkeley Trading Competition",
        "url":      "https://traders.studentorg.berkeley.edu/competition.html",
        "keywords": ["applications open", "apply", "registration", "deadline", "closed", "2026", "2027"],
        "ssl":      True,
    },
]


# ── Utilities ─────────────────────────────────────────────────────────────────
def _now() -> str:
    return datetime.datetime.utcnow().isoformat()


def _md5(text: str) -> str:
    return hashlib.md5(text.encode("utf-8", errors="replace")).hexdigest()


def _fetch(url: str, ssl: bool = True) -> str | None:
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT, verify=ssl)
        r.raise_for_status()
        return r.text
    except requests.exceptions.SSLError:
        # Retry without SSL verification if the site is known to have issues
        try:
            r = requests.get(url, headers=HEADERS, timeout=TIMEOUT, verify=False)
            r.raise_for_status()
            return r.text
        except Exception as e:
            logger.warning(f"SSL-fallback fetch failed for {url}: {e}")
            return None
    except Exception as e:
        logger.warning(f"Fetch failed for {url}: {e}")
        return None


def _clean_soup(soup: BeautifulSoup) -> BeautifulSoup:
    """Remove boilerplate tags to reduce noise in the hash."""
    for tag in soup(["script", "style", "noscript", "nav", "footer",
                      "header", "aside", "meta", "link", "img"]):
        tag.decompose()
    return soup


def _extract_snippet(text: str, keywords: list[str], window: int = 300) -> str:
    """Return up to 3 short excerpts centered on keyword occurrences."""
    lower = text.lower()
    snippets, seen = [], set()

    for kw in keywords:
        idx = lower.find(kw.lower())
        if idx == -1:
            continue
        start = max(0, idx - 80)
        end   = min(len(text), idx + window)
        chunk = text[start:end].strip()
        key   = chunk[:40]
        if key not in seen:
            seen.add(key)
            snippets.append(chunk)
        if len(snippets) >= 3:
            break

    if snippets:
        return " … ".join(snippets)
    # Fallback: first 500 chars
    return text[:500]


# ── Per-site scraper ──────────────────────────────────────────────────────────
def _scrape_site(site: dict) -> dict:
    url = site["url"]
    logger.info(f"  → Scraping {site['source']} ({url})")

    html = _fetch(url, ssl=site.get("ssl", True))
    if html is None:
        return {
            "id":           site["id"],
            "source":       site["source"],
            "url":          url,
            "hash":         "",
            "snippet":      "",
            "last_checked": _now(),
            "reachable":    False,
        }

    soup    = _clean_soup(BeautifulSoup(html, "html.parser"))
    body    = soup.get_text(" ", strip=True)
    snippet = _extract_snippet(body, site["keywords"])

    # Hash the first 8 000 chars of cleaned body — enough to catch any update
    content_hash = _md5(body[:8_000])

    return {
        "id":           site["id"],
        "source":       site["source"],
        "url":          url,
        "hash":         content_hash,
        "snippet":      snippet[:900],
        "last_checked": _now(),
        "reachable":    True,
    }


# ── Public entry point ────────────────────────────────────────────────────────
def scrape_all() -> dict[str, dict]:
    """Scrape every site and return a dict keyed by site id."""
    results = {}
    for site in SITES:
        data = _scrape_site(site)
        results[site["id"]] = data
    return results
