"""
search_tool.py — Tavily web search tool for the Jarvis LangGraph agent.

Uses the Tavily Search API to fetch real-time web results for queries that
cannot be answered by the other specialised tools (sports, events, facts, etc.).

Free tier: 1,000 searches/month — https://app.tavily.com
"""

import httpx
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.config import settings


# ── Constants ──────────────────────────────────────────────────────────────────
_TAVILY_URL: str = "https://api.tavily.com/search"
_TIMEOUT_SECONDS: float = 10.0
_MAX_RESULTS: int = 3


# ── Tool Definition ────────────────────────────────────────────────────────────
class SearchInput(BaseModel):
    query: str = Field(description="The exact search query to look up on the web.")

@tool(args_schema=SearchInput)
async def web_search(query: str) -> str:
    """
    Search the web for real-time information using Tavily.
    Use this for sports results, recent events, general facts, or any query
    not handled by weather, news, or stock tools.
    Input: a search query string.
    """
    # ── Guard: key must be configured ─────────────────────────────────────────
    if not settings.tavily_api_key:
        return (
            "Web search is unavailable: TAVILY_API_KEY is not configured. "
            "Please add it to your .env file."
        )

    payload: dict = {
        "api_key": settings.tavily_api_key,
        "query": query.strip(),
        "search_depth": "basic",         # "basic" uses fewer credits than "advanced"
        "max_results": _MAX_RESULTS,
        "include_answer": True,          # Tavily returns a pre-synthesised answer
        "include_raw_content": False,
    }

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.post(_TAVILY_URL, json=payload)

            # ── Rate limit ────────────────────────────────────────────────────
            if response.status_code == 429:
                return "Web search rate limit reached. Please try again later."

            # ── Auth error ────────────────────────────────────────────────────
            if response.status_code == 401:
                return "Web search failed: invalid Tavily API key."

            # ── Other HTTP errors ─────────────────────────────────────────────
            response.raise_for_status()

            data: dict = response.json()

        # ── Parse: use the synthesised answer if available ────────────────────
        answer: str = data.get("answer", "").strip()

        results: list[dict] = data.get("results", [])
        if not results and not answer:
            return f"No web results found for: {query}"

        # ── Build clean output string ─────────────────────────────────────────
        lines: list[str] = []

        if answer:
            lines.append(f"Summary: {answer}")
            lines.append("")

        lines.append(f"Top {min(_MAX_RESULTS, len(results))} results for '{query}':")
        for i, result in enumerate(results[:_MAX_RESULTS], start=1):
            title: str = result.get("title", "No title")
            url: str = result.get("url", "")
            snippet: str = result.get("content", "")[:200].strip()
            lines.append(f"{i}. {title}")
            if snippet:
                lines.append(f"   {snippet}")
            if url:
                lines.append(f"   Source: {url}")

        return "\n".join(lines)

    except httpx.TimeoutException:
        return "Web search timed out. The Tavily service may be slow — try again shortly."

    except httpx.NetworkError:
        return "Web search failed due to a network error. Please check your internet connection."

    except httpx.HTTPStatusError as exc:
        return f"Web search returned an unexpected error (HTTP {exc.response.status_code})."

    except Exception as exc:  # noqa: BLE001
        return f"Web search encountered an unexpected error: {exc}"
