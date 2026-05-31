"""
tool_registry.py — Central registry of all LangChain tools available to the Jarvis agent.

The agent and tool node both import `JARVIS_TOOLS` from here.
Adding a new tool in the future = just add it to this list, nothing else changes.
"""

from app.tools.search_tool import web_search
from app.tools.weather_tool import get_weather
from app.tools.news_tool import get_news
from app.tools.stocks_tool import get_stock_price
from app.tools.memory_tool import remember_fact
from langchain_core.tools import BaseTool

# ── Master tool list ───────────────────────────────────────────────────────────
# Order matters for the LLM's tool-selection display; put most-used first.
JARVIS_TOOLS: list[BaseTool] = [
    get_weather,       # "What's the weather in Mumbai?"
    get_news,          # "Latest tech news"
    get_stock_price,   # "Tesla stock price"
    remember_fact,     # "My name is Krishna"
    web_search,        # Catch-all: sports, events, general facts
]

# ── Convenience: tool name → callable map (used by tool_logger) ───────────────
TOOL_MAP: dict[str, BaseTool] = {tool.name: tool for tool in JARVIS_TOOLS}
