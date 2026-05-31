import re

def update_tool_file(filename, schema_code, tool_func_name, original_def, new_def):
    with open(filename, "r", encoding="utf-8") as f:
        content = f.read()

    # Add pydantic import if missing
    if "from pydantic import BaseModel, Field" not in content:
        content = content.replace("from langchain_core.tools import tool", 
                                  "from langchain_core.tools import tool\nfrom pydantic import BaseModel, Field")

    # Insert schema before tool definition
    if schema_code not in content:
        content = content.replace(original_def, schema_code + "\n\n" + new_def)
    
    with open(filename, "w", encoding="utf-8") as f:
        f.write(content)


# --- 1. News Tool ---
schema_news = '''class NewsInput(BaseModel):
    topic: str = Field(description="The main topic or keyword to search for (e.g. 'technology', 'sports', 'AI').")
    country: str = Field(default="us", description="The 2-letter ISO country code (e.g. 'us', 'in', 'gb').")'''

orig_news = '@tool\nasync def get_news(topic: str, country: str = "us") -> str:'
new_news = '@tool(args_schema=NewsInput)\nasync def get_news(topic: str, country: str = "us") -> str:'

update_tool_file("app/tools/news_tool.py", schema_news, "get_news", orig_news, new_news)


# --- 2. Weather Tool ---
schema_weather = '''class WeatherInput(BaseModel):
    city: str = Field(description="The name of the city to get weather for (e.g. 'Mumbai', 'New York', 'London').")'''

orig_weather = '@tool\nasync def get_weather(city: str) -> str:'
new_weather = '@tool(args_schema=WeatherInput)\nasync def get_weather(city: str) -> str:'

update_tool_file("app/tools/weather_tool.py", schema_weather, "get_weather", orig_weather, new_weather)


# --- 3. Search Tool ---
schema_search = '''class SearchInput(BaseModel):
    query: str = Field(description="The exact search query to look up on the web.")'''

orig_search = '@tool\nasync def web_search(query: str) -> str:'
new_search = '@tool(args_schema=SearchInput)\nasync def web_search(query: str) -> str:'

update_tool_file("app/tools/search_tool.py", schema_search, "web_search", orig_search, new_search)


# --- 4. Stocks Tool ---
schema_stocks = '''class StocksInput(BaseModel):
    symbol: str = Field(description="The stock ticker symbol (e.g. 'AAPL', 'MSFT', 'RELIANCE.BSE').")'''

orig_stocks = '@tool\nasync def get_stock_price(symbol: str) -> str:'
new_stocks = '@tool(args_schema=StocksInput)\nasync def get_stock_price(symbol: str) -> str:'

update_tool_file("app/tools/stocks_tool.py", schema_stocks, "get_stock_price", orig_stocks, new_stocks)

print("Tool schemas updated.")
