"""One-shot capacity probe for the registered 60-stream Binance endpoint."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sys

import websockets

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from adapters.live_streamer import BinanceKlineStreamer


async def main() -> None:
    config = json.loads(
        Path("configs/execution/exp0022b_delivery_shadow_60_v1.json").read_text(
            encoding="utf-8"
        )
    )
    symbols = config["htf_model"]["universe_symbols"]
    streamer = BinanceKlineStreamer(
        symbols[0], "1h", symbols=symbols, futures=True
    )
    async with websockets.connect(
        streamer.endpoint,
        open_timeout=20,
        close_timeout=10,
        ping_interval=None,
    ) as connection:
        payload = json.loads(await asyncio.wait_for(connection.recv(), timeout=30))
    stream = str(payload.get("stream", ""))
    print(
        json.dumps(
            {
                "connected": True,
                "configured_streams": len(symbols),
                "endpoint_chars": len(streamer.endpoint),
                "first_stream": stream,
            }
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
