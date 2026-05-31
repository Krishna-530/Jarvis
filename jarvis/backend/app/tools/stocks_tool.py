"""
stocks_tool.py — Alpha Vantage real-time stock quote tool for the Jarvis LangGraph agent.

Fetches the latest stock price, change %, volume, and 52-week range
for any publicly listed ticker symbol (e.g. AAPL, TSLA, RELIANCE.BSE).

Free tier: 25 requests/day, 5/minute — https://www.alphavantage.co
"""

import httpx
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.config import settings


# ── Constants ──────────────────────────────────────────────────────────────────
_AV_BASE_URL: str = "https://www.alphavantage.co/query"
_TIMEOUT_SECONDS: float = 12.0   # AV can be slower than other APIs


# ── Helper ─────────────────────────────────────────────────────────────────────
def _format_volume(volume_str: str) -> str:
    """Format raw volume string (e.g. '54321678') into a human-readable form."""
    try:
        vol = int(volume_str)
        if vol >= 1_000_000:
            return f"{vol / 1_000_000:.2f}M"
        if vol >= 1_000:
            return f"{vol / 1_000:.1f}K"
        return str(vol)
    except (ValueError, TypeError):
        return volume_str


def _change_emoji(change_str: str) -> str:
    """Return 🔺 for positive change, 🔻 for negative, ➡️ for zero."""
    try:
        val = float(change_str)
        if val > 0:
            return "🔺"
        if val < 0:
            return "🔻"
        return "➡️"
    except (ValueError, TypeError):
        return ""


# ── Tool Definition ────────────────────────────────────────────────────────────
class StocksInput(BaseModel):
    symbol: str = Field(
        description="The stock ticker symbol (e.g. 'AAPL', 'MSFT', 'RELIANCE.BSE').",
        pattern=r"^[a-zA-Z0-9\.\-_]+$"
    )

@tool(args_schema=StocksInput)
async def get_stock_price(symbol: str) -> str:
    """
    Get the real-time stock quote for a ticker symbol using Alpha Vantage.
    Use this when the user asks about stock prices, market data, or share values.
    Input: ticker symbol (e.g. 'AAPL' for Apple, 'TSLA' for Tesla, 'GOOGL' for Google).
    """
    # ── Guard: key must be configured ─────────────────────────────────────────
    if not settings.alphavantage_api_key:
        return (
            "Stock service is unavailable: ALPHAVANTAGE_API_KEY is not configured. "
            "Please add it to your .env file."
        )

    symbol_clean: str = symbol.strip().upper()
    if not symbol_clean:
        return "Please provide a valid stock ticker symbol (e.g. AAPL, TSLA)."

    params: dict = {
        "function": "GLOBAL_QUOTE",
        "symbol": symbol_clean,
        "apikey": settings.alphavantage_api_key,
    }

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.get(_AV_BASE_URL, params=params)

            # ── Auth / plan errors ────────────────────────────────────────────
            if response.status_code == 403:
                return "Stock service failed: invalid or expired Alpha Vantage API key."

            # ── Rate limit ────────────────────────────────────────────────────
            if response.status_code == 429:
                return "Stock service rate limit reached. Please try again in a minute."

            response.raise_for_status()
            data: dict = response.json()

        # ── Alpha Vantage returns rate-limit notes inside the JSON body ────────
        if "Note" in data:
            return (
                "Stock service rate limit reached (Alpha Vantage free tier: 5/min, 25/day). "
                "Please try again later."
            )

        if "Information" in data:
            # Also a rate-limit or plan message from AV
            return f"Stock service info: {data['Information']}"

        quote: dict = data.get("Global Quote", {})

        # ── Symbol not found — AV returns an empty Global Quote dict ──────────
        if not quote:
            return (
                f"Stock symbol '{symbol_clean}' not found. "
                "Please check the ticker (e.g. 'AAPL' for Apple, 'TSLA' for Tesla)."
            )

        # ── Parse fields ──────────────────────────────────────────────────────
        price: str = quote.get("05. price", "N/A")
        open_price: str = quote.get("02. open", "N/A")
        high: str = quote.get("03. high", "N/A")
        low: str = quote.get("04. low", "N/A")
        prev_close: str = quote.get("08. previous close", "N/A")
        change: str = quote.get("09. change", "0")
        change_pct: str = quote.get("10. change percent", "0%").replace("%", "")
        volume: str = quote.get("06. volume", "0")
        latest_day: str = quote.get("07. latest trading day", "N/A")

        emoji: str = _change_emoji(change)
        vol_fmt: str = _format_volume(volume)

        # Format price values to 2 decimal places where possible
        def fmt(val: str) -> str:
            try:
                return f"{float(val):.2f}"
            except (ValueError, TypeError):
                return val

        return (
            f"Stock Quote — {symbol_clean} (as of {latest_day}):\n"
            f"  Price       : ${fmt(price)} {emoji}\n"
            f"  Change      : ${fmt(change)} ({fmt(change_pct)}%)\n"
            f"  Open        : ${fmt(open_price)}\n"
            f"  High / Low  : ${fmt(high)} / ${fmt(low)}\n"
            f"  Prev. Close : ${fmt(prev_close)}\n"
            f"  Volume      : {vol_fmt}"
        )

    except httpx.TimeoutException:
        return (
            "Stock service timed out. "
            "Alpha Vantage may be slow — please try again shortly."
        )

    except httpx.NetworkError:
        return (
            "Stock service failed due to a network error. "
            "Please check your internet connection."
        )

    except httpx.HTTPStatusError as exc:
        return (
            f"Stock service returned an unexpected error "
            f"(HTTP {exc.response.status_code})."
        )

    except Exception as exc:  # noqa: BLE001
        return f"Stock lookup encountered an unexpected error: {exc}"
