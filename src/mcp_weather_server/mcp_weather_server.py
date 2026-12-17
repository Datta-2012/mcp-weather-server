import ssl
import httpx
import truststore
from fastmcp import FastMCP

mcp = FastMCP("Weather Service")

# Use the Windows certificate store (fixes the corporate-proxy SSL error)
SSL_CONTEXT = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow",
    80: "Slight rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
    95: "Thunderstorm", 96: "Thunderstorm with slight hail", 99: "Thunderstorm with heavy hail",
}


# ───────────── HELPERS ─────────────

async def _geocode(city: str) -> dict:
    """Find coordinates for any city worldwide (uses the first match)."""
    name = city.split(",")[0].strip()  # "Pune, India" -> "Pune"
    async with httpx.AsyncClient(timeout=15, verify=SSL_CONTEXT) as client:
        r = await client.get(GEOCODE_URL, params={"name": name, "count": 1})
        r.raise_for_status()
        results = r.json().get("results")
    if not results:
        raise ValueError(f"City '{city}' not found")
    return results[0]


# ───────────── TOOLS (actions the model calls) ─────────────

@mcp.tool()
async def search_location(name: str, count: int = 5) -> list[dict]:
    """Find places worldwide matching a name, so the right one can be picked
    (use when a city name could be ambiguous, e.g. Springfield)."""
    count = max(1, min(count, 10))
    async with httpx.AsyncClient(timeout=15, verify=SSL_CONTEXT) as client:
        r = await client.get(GEOCODE_URL, params={"name": name, "count": count})
        r.raise_for_status()
        results = r.json().get("results") or []
    return [
        {
            "name": p["name"],
            "region": p.get("admin1"),
            "country": p.get("country"),
            "latitude": p["latitude"],
            "longitude": p["longitude"],
        }
        for p in results
    ]


@mcp.tool()
async def get_current_weather(city: str) -> dict:
    """Get the current weather for any city (temperature in °C, wind in km/h)."""
    place = await _geocode(city)
    params = {
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,"
                   "precipitation,weather_code,wind_speed_10m",
        "timezone": "auto",
    }
    async with httpx.AsyncClient(timeout=15, verify=SSL_CONTEXT) as client:
        r = await client.get(FORECAST_URL, params=params)
        r.raise_for_status()
        cur = r.json()["current"]

    return {
        "city": place["name"],
        "country": place.get("country"),
        "time": cur["time"],
        "temperature_c": cur["temperature_2m"],
        "feels_like_c": cur["apparent_temperature"],
        "humidity_percent": cur["relative_humidity_2m"],
        "precipitation_mm": cur["precipitation"],
        "wind_kmh": cur["wind_speed_10m"],
        "condition": WEATHER_CODES.get(cur["weather_code"], f"Code {cur['weather_code']}"),
    }


@mcp.tool()
async def get_forecast(city: str, days: int = 3) -> dict:
    """Get a daily weather forecast for any city (1 to 7 days)."""
    days = max(1, min(days, 7))
    place = await _geocode(city)
    params = {
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
                 "precipitation_sum,precipitation_probability_max",
        "forecast_days": days,
        "timezone": "auto",
    }
    async with httpx.AsyncClient(timeout=15, verify=SSL_CONTEXT) as client:
        r = await client.get(FORECAST_URL, params=params)
        r.raise_for_status()
        d = r.json()["daily"]

    forecast = []
    for i, date in enumerate(d["time"]):
        forecast.append({
            "date": date,
            "condition": WEATHER_CODES.get(d["weather_code"][i], f"Code {d['weather_code'][i]}"),
            "max_c": d["temperature_2m_max"][i],
            "min_c": d["temperature_2m_min"][i],
            "precipitation_mm": d["precipitation_sum"][i],
            "rain_chance_percent": d["precipitation_probability_max"][i],
        })
    return {"city": place["name"], "country": place.get("country"), "forecast": forecast}


# ───────────── RESOURCES (read-only data) ─────────────

@mcp.resource("weather://codes")
def weather_codes() -> dict:
    """Lookup table: weather code number -> description."""
    return {str(code): text for code, text in WEATHER_CODES.items()}


@mcp.resource("weather://location/{city}")
async def city_location(city: str) -> dict:
    """Coordinates, country and timezone for any city worldwide."""
    place = await _geocode(city)
    return {
        "name": place["name"],
        "country": place.get("country"),
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "timezone": place.get("timezone"),
    }


# ───────────── PROMPTS (reusable instruction templates) ─────────────

@mcp.prompt()
def weather_report(city: str) -> str:
    """Ask for a short, friendly weather report for a city."""
    return (
        f"Use the weather tools to get the current weather and a 3 day forecast for {city}. "
        "Then write a short report with: current conditions, what to expect over the next "
        "3 days, and one practical tip (umbrella, sunscreen, jacket, etc.)."
    )


@mcp.prompt()
def trip_planner(city: str, days: str = "3") -> str:   # CHANGED: days is text (MCP sends strings)
    """Plan what to pack and do for a trip based on the forecast."""
    return (
        f"I am travelling to {city} for {days} days. Get the {days} day forecast with the "
        "weather tools, then suggest what to pack and which days are best for outdoor "
        "activities versus indoor plans."
    )


@mcp.prompt()
def compare_cities(city_a: str, city_b: str) -> str:
    """Compare today's weather between two cities."""
    return (
        f"Get the current weather for {city_a} and {city_b} with the weather tools. "
        "Compare temperature, humidity, rain and wind in a short table, and say which "
        "city is more comfortable right now."
    )


if __name__ == "__main__":
    mcp.run()  # stdio for local use