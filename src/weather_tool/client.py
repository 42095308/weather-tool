import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict


class WeatherToolError(Exception):
    """Weather tool domain error."""


def get_current_weather(city: str, timeout: int = 8) -> Dict[str, Any]:
    """Fetch current weather data from wttr.in.

    Args:
        city: City name, e.g. "Beijing" or "San Francisco".
        timeout: Request timeout in seconds.

    Returns:
        Parsed JSON dictionary.

    Raises:
        WeatherToolError: For network/data issues.
    """
    city = city.strip()
    if not city:
        raise WeatherToolError("城市不能为空")

    errors = []
    try:
        return _get_current_weather_wttr(city, timeout)
    except WeatherToolError as exc:
        errors.append(f"wttr.in: {exc}")

    try:
        return _get_current_weather_open_meteo(city, timeout)
    except WeatherToolError as exc:
        errors.append(f"Open-Meteo: {exc}")

    raise WeatherToolError("；".join(errors))


def _get_current_weather_wttr(city: str, timeout: int) -> Dict[str, Any]:
    encoded_city = urllib.parse.quote(city)
    url = f"https://wttr.in/{encoded_city}?format=j1"

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "weather-tool/1.0 (+https://wttr.in)",
            "Accept": "application/json",
        },
    )

    data = _request_json(req, timeout)

    if "current_condition" not in data or not data["current_condition"]:
        raise WeatherToolError("未获取到当前天气数据 (wttr.in)")

    return data


def format_weather(city: str, data: Dict[str, Any]) -> str:
    """Convert wttr.in payload to human-friendly text."""
    current = data["current_condition"][0]
    weather_desc = "未知"
    if current.get("weatherDesc"):
        weather_desc = current["weatherDesc"][0].get("value", "未知")

    feels_like = current.get("FeelsLikeC", "?")
    temp_c = current.get("temp_C", "?")
    humidity = current.get("humidity", "?")
    wind_kph = current.get("windspeedKmph", "?")

    area = city
    nearest = data.get("nearest_area") or []
    if nearest and nearest[0].get("areaName"):
        area = nearest[0]["areaName"][0].get("value", city)

    return (
        f"城市: {area}\n"
        f"天气: {weather_desc}\n"
        f"温度: {temp_c}°C\n"
        f"体感: {feels_like}°C\n"
        f"湿度: {humidity}%\n"
        f"风速: {wind_kph} km/h"
    )


def _request_json(req: urllib.request.Request, timeout: int) -> Dict[str, Any]:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                raise WeatherToolError(f"天气服务返回异常状态码: {resp.status}")
            payload = resp.read()
    except urllib.error.URLError as exc:
        raise WeatherToolError(f"网络请求失败: {exc}") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise WeatherToolError("请求超时，请稍后重试") from exc

    if not payload or not payload.strip():
        raise WeatherToolError("天气服务返回空响应")

    text = payload.decode("utf-8", errors="replace")
    if not text.lstrip().startswith("{"):
        preview = text.strip().replace("\n", " ")[:80] or "<empty>"
        raise WeatherToolError(f"天气服务返回了非 JSON 数据: {preview}")

    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise WeatherToolError("天气服务返回了无法解析的数据") from exc


def _get_current_weather_open_meteo(city: str, timeout: int) -> Dict[str, Any]:
    geocode_url = (
        "https://geocoding-api.open-meteo.com/v1/search?"
        f"name={urllib.parse.quote(city)}&count=1&language=zh&format=json"
    )
    geocode_req = urllib.request.Request(
        geocode_url,
        headers={"User-Agent": "weather-tool/1.0", "Accept": "application/json"},
    )
    geocode_data = _request_json(geocode_req, timeout)

    results = geocode_data.get("results") or []
    if not results:
        raise WeatherToolError("未找到该城市")

    location = results[0]
    latitude = location.get("latitude")
    longitude = location.get("longitude")
    if latitude is None or longitude is None:
        raise WeatherToolError("地理编码结果不完整")

    weather_url = (
        "https://api.open-meteo.com/v1/forecast?"
        f"latitude={latitude}&longitude={longitude}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m"
        "&timezone=auto"
    )
    weather_req = urllib.request.Request(
        weather_url,
        headers={"User-Agent": "weather-tool/1.0", "Accept": "application/json"},
    )
    weather_data = _request_json(weather_req, timeout)

    current = weather_data.get("current")
    if not current:
        raise WeatherToolError("未获取到当前天气数据")

    desc = _weather_code_to_text(current.get("weather_code"))
    area_name = location.get("name") or city
    country = location.get("country")
    if country:
        area_name = f"{area_name}, {country}"

    return {
        "current_condition": [
            {
                "weatherDesc": [{"value": desc}],
                "FeelsLikeC": _to_int_str(current.get("apparent_temperature")),
                "temp_C": _to_int_str(current.get("temperature_2m")),
                "humidity": _to_int_str(current.get("relative_humidity_2m")),
                "windspeedKmph": _to_int_str(current.get("wind_speed_10m")),
            }
        ],
        "nearest_area": [{"areaName": [{"value": area_name}]}],
    }


def _to_int_str(value: Any) -> str:
    if value is None:
        return "?"
    try:
        return str(int(round(float(value))))
    except (TypeError, ValueError):
        return "?"


def _weather_code_to_text(code: Any) -> str:
    code_map = {
        0: "晴",
        1: "大部晴朗",
        2: "局部多云",
        3: "阴",
        45: "雾",
        48: "冻雾",
        51: "毛毛雨",
        53: "中等毛毛雨",
        55: "浓密毛毛雨",
        56: "冻毛毛雨",
        57: "强冻毛毛雨",
        61: "小雨",
        63: "中雨",
        65: "大雨",
        66: "冻雨",
        67: "强冻雨",
        71: "小雪",
        73: "中雪",
        75: "大雪",
        77: "雪粒",
        80: "阵雨",
        81: "中等阵雨",
        82: "强阵雨",
        85: "阵雪",
        86: "强阵雪",
        95: "雷暴",
        96: "雷暴伴小冰雹",
        99: "雷暴伴大冰雹",
    }
    return code_map.get(code, "未知")
