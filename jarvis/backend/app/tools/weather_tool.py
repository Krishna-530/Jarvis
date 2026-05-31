"""
weather_tool.py — OpenWeatherMap current weather tool for the Jarvis LangGraph agent.

Fetches real-time weather conditions for any city worldwide.
Returns temperature (°C), feels-like, condition, humidity, wind speed, and visibility.

Free tier: 1,000 calls/day — https://openweathermap.org/api
"""

import httpx
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.config import settings


# ── Constants ──────────────────────────────────────────────────────────────────
_OWM_BASE_URL: str = "https://api.openweathermap.org/data/2.5/weather"
_TIMEOUT_SECONDS: float = 10.0


# ── Helper ─────────────────────────────────────────────────────────────────────
def _wind_direction(degrees: float) -> str:
    """Convert wind bearing in degrees to a compass direction label."""
    directions = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    index = round(degrees / 45) % 8
    return directions[index]


# ── Tool Definition ────────────────────────────────────────────────────────────
class WeatherInput(BaseModel):
    city: str = Field(
        min_length=2,
        description="The name of the city to get weather for (e.g. 'Mumbai', 'New York', 'London').",
        pattern=r"^[A-Za-z\s\-',]+$"
    )

@tool(args_schema=WeatherInput)
async def get_weather(city: str) -> str:
    """
    Get the current weather for a city using OpenWeatherMap.
    Use this when the user asks about weather, temperature, or climate conditions.
    Input: city name (e.g. 'Mumbai', 'New York', 'London').
    """
    # ── Guard: key must be configured ─────────────────────────────────────────
    if not settings.openweather_api_key:
        return (
            "Weather service is unavailable: OPENWEATHER_API_KEY is not configured. "
            "Please add it to your .env file."
        )

    city_clean: str = city.strip()
    if not city_clean:
        return "Please provide a valid city name to get the weather."

    params: dict = {
        "q": city_clean,
        "appid": settings.openweather_api_key,
        "units": "metric",          # Celsius; use "imperial" for Fahrenheit
        "lang": "en",
    }

    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.get(_OWM_BASE_URL, params=params)

            # ── City not found ────────────────────────────────────────────────
            if response.status_code == 404:
                return (
                    f"City '{city_clean}' not found. "
                    "Please check the spelling or try a nearby major city."
                )

            # ── Auth error ────────────────────────────────────────────────────
            if response.status_code == 401:
                return "Weather service failed: invalid OpenWeatherMap API key."

            # ── Rate limit ────────────────────────────────────────────────────
            if response.status_code == 429:
                return "Weather service rate limit reached. Please try again later."

            response.raise_for_status()
            data: dict = response.json()

        # ── Parse response fields ─────────────────────────────────────────────
        city_name: str = data.get("name", city_clean)
        country: str = data.get("sys", {}).get("country", "")

        main: dict = data.get("main", {})
        temp: float = main.get("temp", 0.0)
        feels_like: float = main.get("feels_like", 0.0)
        humidity: int = main.get("humidity", 0)
        pressure: int = main.get("pressure", 0)

        weather_list: list = data.get("weather", [{}])
        condition: str = weather_list[0].get("description", "unknown").capitalize()

        wind: dict = data.get("wind", {})
        wind_speed: float = wind.get("speed", 0.0)           # metres/sec
        wind_speed_kmh: float = round(wind_speed * 3.6, 1)   # convert to km/h
        wind_deg: float = wind.get("deg", 0.0)
        wind_dir: str = _wind_direction(wind_deg)

        visibility_m: int = data.get("visibility", 0)
        visibility_km: float = round(visibility_m / 1000, 1)

        clouds: int = data.get("clouds", {}).get("all", 0)    # cloud cover %

        # ── Build clean output string ─────────────────────────────────────────
        location_label: str = f"{city_name}, {country}" if country else city_name

        return (
            f"Weather in {location_label}:\n"
            f"  Condition   : {condition}\n"
            f"  Temperature : {temp:.1f}°C (feels like {feels_like:.1f}°C)\n"
            f"  Humidity    : {humidity}%\n"
            f"  Wind        : {wind_speed_kmh} km/h {wind_dir}\n"
            f"  Visibility  : {visibility_km} km\n"
            f"  Cloud cover : {clouds}%\n"
            f"  Pressure    : {pressure} hPa"
        )

    except httpx.TimeoutException:
        return (
            "Weather service timed out. "
            "OpenWeatherMap may be slow — please try again shortly."
        )

    except httpx.NetworkError:
        return (
            "Weather service failed due to a network error. "
            "Please check your internet connection."
        )

    except httpx.HTTPStatusError as exc:
        return (
            f"Weather service returned an unexpected error "
            f"(HTTP {exc.response.status_code})."
        )

    except Exception as exc:  # noqa: BLE001
        return f"Weather lookup encountered an unexpected error: {exc}"
