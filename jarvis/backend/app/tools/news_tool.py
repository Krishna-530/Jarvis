"""
news_tool.py — NewsAPI top headlines tool for the Jarvis LangGraph agent.

Fetches the latest news headlines filtered by topic keyword and/or country.
Returns the top 5 articles with title, source, and a brief description.

Free tier: 100 requests/day — https://newsapi.org
"""

import httpx
from enum import Enum
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.config import settings


# ── Constants ──────────────────────────────────────────────────────────────────
_NEWSAPI_URL: str = "https://newsapi.org/v2/top-headlines"
_TIMEOUT_SECONDS: float = 10.0
_MAX_ARTICLES: int = 5

# NewsAPI accepts ISO 3166-1 alpha-2 country codes.
# This set covers the most common ones for validation.
_VALID_COUNTRIES: frozenset[str] = frozenset({
    "ae", "ar", "at", "au", "be", "bg", "br", "ca", "ch", "cn",
    "co", "cu", "cz", "de", "eg", "fr", "gb", "gr", "hk", "hu",
    "id", "ie", "il", "in", "it", "jp", "kr", "lt", "lv", "ma",
    "mx", "my", "ng", "nl", "no", "nz", "ph", "pl", "pt", "ro",
    "rs", "ru", "sa", "se", "sg", "si", "sk", "th", "tr", "tw",
    "ua", "us", "ve", "za",
})


# ── Tool Definition ────────────────────────────────────────────────────────────
class CountryCode(str, Enum):
    US = "us"
    IN = "in"
    GB = "gb"
    CA = "ca"
    AU = "au"
    AE = "ae"
    SG = "sg"
    ZA = "za"

class NewsInput(BaseModel):
    topic: str = Field(description="The main topic or keyword to search for (e.g. 'technology', 'sports', 'AI').")
    country: CountryCode = Field(default=CountryCode.US, description="The 2-letter ISO country code (e.g. 'us', 'in', 'gb').")

@tool(args_schema=NewsInput)
async def get_news(topic: str, country: CountryCode = CountryCode.US) -> str:
    """
    Fetch the latest top news headlines for a topic using NewsAPI.
    Use this when the user asks about news, current events, or recent headlines.
    Input: topic (e.g. 'technology', 'sports', 'AI') and optional country code (default 'us').
    """
    # ── Guard: key must be configured ─────────────────────────────────────────
    if not settings.newsapi_key:
        return (
            "News service is unavailable: NEWSAPI_KEY is not configured. "
            "Please add it to your .env file."
        )

    topic_clean: str = topic.strip()
    country_clean: str = country.strip().lower()

    if not topic_clean:
        return "Please provide a topic to search news for."

    # Silently fall back to 'us' if an unrecognised country code is given
    if country_clean not in _VALID_COUNTRIES:
        country_clean = "us"

    params: dict = {
        "apiKey": settings.newsapi_key,
        "q": topic_clean,
        "country": country_clean,
        "pageSize": _MAX_ARTICLES,
        "language": "en",
    }

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.get(_NEWSAPI_URL, params=params)

            # ── Auth error ────────────────────────────────────────────────────
            if response.status_code == 401:
                return "News service failed: invalid NewsAPI key."

            # ── Rate limit ────────────────────────────────────────────────────
            if response.status_code == 429:
                return "News service rate limit reached. Please try again later."

            response.raise_for_status()
            data: dict = response.json()

        # ── NewsAPI returns status in body, not only HTTP code ─────────────────
        if data.get("status") != "ok":
            message: str = data.get("message", "Unknown error from NewsAPI.")
            return f"News service error: {message}"

        articles: list[dict] = data.get("articles", [])
        total_results: int = data.get("totalResults", 0)

        if not articles or total_results == 0:
            return (
                f"No news headlines found for '{topic_clean}'. "
                "Try a broader topic or different keyword."
            )

        # ── Build clean output string ─────────────────────────────────────────
        lines: list[str] = [
            f"Top {min(_MAX_ARTICLES, len(articles))} headlines for '{topic_clean}':\n"
        ]

        for i, article in enumerate(articles[:_MAX_ARTICLES], start=1):
            title: str = article.get("title") or "No title"
            source: str = (article.get("source") or {}).get("name", "Unknown source")
            description: str = (article.get("description") or "").strip()
            url: str = article.get("url", "")

            # Trim description to keep output token-efficient
            if len(description) > 180:
                description = description[:177] + "..."

            lines.append(f"{i}. {title}")
            lines.append(f"   Source: {source}")
            if description:
                lines.append(f"   {description}")
            if url:
                lines.append(f"   Read more: {url}")
            lines.append("")  # blank line between articles

        return "\n".join(lines).rstrip()

    except httpx.TimeoutException:
        return (
            "News service timed out. "
            "NewsAPI may be slow — please try again shortly."
        )

    except httpx.NetworkError:
        return (
            "News service failed due to a network error. "
            "Please check your internet connection."
        )

    except httpx.HTTPStatusError as exc:
        return (
            f"News service returned an unexpected error "
            f"(HTTP {exc.response.status_code})."
        )

    except Exception as exc:  # noqa: BLE001
        return f"News lookup encountered an unexpected error: {exc}"
