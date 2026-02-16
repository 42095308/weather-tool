import argparse
import sys

from .client import WeatherToolError, format_weather, get_current_weather


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="查询当前天气")
    parser.add_argument("city", help="城市名，例如: Beijing / Shanghai / San Francisco")
    parser.add_argument("--timeout", type=int, default=8, help="请求超时秒数，默认 8")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        data = get_current_weather(args.city, timeout=args.timeout)
        print(format_weather(args.city, data))
        return 0
    except WeatherToolError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
