"""M9 1,000-WebSocket load & 400-SELL burst verification script."""
import argparse
import asyncio
import json
import random
import time
import uuid

try:
    import websockets
except ImportError:
    websockets = None

try:
    import httpx
except ImportError:
    httpx = None


async def ws_client(idx: int, url: str, duration: int, stats: dict):
    end_time = time.monotonic() + duration
    attempt = 0
    while time.monotonic() < end_time:
        try:
            async with websockets.connect(url) as ws:
                attempt = 0
                stats["connected"] += 1
                while time.monotonic() < end_time:
                    await ws.send(json.dumps({"type": "PING"}))
                    await asyncio.wait_for(ws.recv(), timeout=15.0)
                    stats["pongs"] += 1
                    await asyncio.sleep(15.0)
        except Exception:
            stats["errors"] += 1
            attempt += 1
            delay = min(1.0 * (2 ** attempt), 10.0) + random.random() * 2.0
            await asyncio.sleep(delay)


async def sell_burst(api_url: str, tokens: list[str], symbol: str, burst_count: int = 400):
    if httpx is None:
        raise RuntimeError("Install 'httpx' to run sell_burst")
    async with httpx.AsyncClient(base_url=api_url, timeout=10.0) as client:
        async def _send(i: int):
            tok = tokens[i % len(tokens)]
            return await client.post(
                "/api/v1/orders",
                headers={"Authorization": f"Bearer {tok}"},
                json={
                    "client_order_id": str(uuid.uuid4()),
                    "symbol": symbol,
                    "action": "SELL",
                    "qty": 1,
                },
            )
        results = await asyncio.gather(*(_send(i) for i in range(burst_count)), return_exceptions=True)
        ok = sum(1 for r in results if not isinstance(r, Exception) and r.status_code == 200)
        print(f"SELL burst: {ok}/{burst_count} HTTP 200")


async def main(url: str, clients: int, duration: int):
    if websockets is None:
        raise RuntimeError("Install 'websockets' to run ws_1000.py")
    stats = {"connected": 0, "pongs": 0, "errors": 0}
    tasks = [asyncio.create_task(ws_client(i, url, duration, stats)) for i in range(clients)]
    await asyncio.gather(*tasks)
    print(f"Load test complete: {stats}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="ws://localhost:8000/ws?token=<JWT>")
    parser.add_argument("--clients", type=int, default=1000)
    parser.add_argument("--duration", type=int, default=60)
    args = parser.parse_args()
    asyncio.run(main(args.url, args.clients, args.duration))
