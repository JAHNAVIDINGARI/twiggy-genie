"""Measure how a running backend copes with many users at once.

    cd backend
    uv run python ../scripts/load_test.py --url http://127.0.0.1:8000 --users 20 --seconds 30

Creates evaluation users and places simulated orders, so use a test database. Does not call the
language model. Raise RATE_LIMIT_EVAL_TOKEN on the server if creating users is refused.
"""

import argparse
import asyncio
import statistics
import sys
import time
from collections import Counter, defaultdict

import httpx2


async def use_app(url: str, end: float, times: dict[str, list[float]], errors: Counter) -> None:
    async with httpx2.AsyncClient(base_url=url, timeout=30) as http:

        async def call(name: str, method: str, path: str, **options):
            started = time.perf_counter()
            try:
                response = await http.request(method, path, **options)
            except httpx2.HTTPError as exc:
                errors[f"{name} {type(exc).__name__}"] += 1
                return {}
            times[name].append(time.perf_counter() - started)
            if response.is_error:
                errors[f"{name} {response.status_code}"] += 1
                return {}
            return response.json() if response.content else {}

        user = await call("token", "POST", "/api/eval/token", json={"city": "Bengaluru"})
        if not user:
            return
        http.headers["Authorization"] = f"Bearer {user['token']}"
        while time.monotonic() < end:
            found = await call(
                "search", "GET", "/api/restaurants", params={"query": "dosa", "max_price": 200}
            )
            if not found.get("restaurants"):
                continue
            dish = found["restaurants"][0]["dishes"][0]["dish_id"]
            await call("add", "POST", "/api/cart/items", json={"dish_id": dish})
            preview = await call("preview", "POST", "/api/orders/preview")
            if preview:
                body = {"confirmation_id": preview["confirmation_id"]}
                await call("place", "POST", "/api/orders", json=body)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--users", type=int, default=20)
    parser.add_argument("--seconds", type=float, default=30)
    options = parser.parse_args()
    times: dict[str, list[float]] = defaultdict(list)
    errors: Counter = Counter()
    end = time.monotonic() + options.seconds
    await asyncio.gather(*(use_app(options.url, end, times, errors) for _ in range(options.users)))
    print(f"{options.users} users for {options.seconds:.0f} seconds")
    for name, values in times.items():
        values.sort()
        p95 = values[min(len(values) - 1, int(len(values) * 0.95))]
        median = statistics.median(values)
        print(f"{name:8} {len(values):6} requests  median {median:.2f}s  95% {p95:.2f}s")
    print(f"total {sum(map(len, times.values())) / options.seconds:.0f} requests per second")
    print("errors:", dict(errors) or "none")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
