import asyncio
import datetime
import pathlib

import time

from ccxt.async_support import Exchange
from dependency_injector.wiring import Provide

from arbitrage_mk3.di import Container
from arbitrage_mk3.exchanges import CustomHTXAsync, CustomBYBITAsync, CustomBinanceAsync


class OrderbookCollector:
    def __init__(self, duration: int = 1200):
        self._slug = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        self._duration = duration
        self._server_timestamp = True

        self.save_slug()

    def save_to_file(self, exchange_name: str, exchange: Exchange, symbol: str, data: list[list[str]]) -> None:
        pair_name = exchange.get_pair(symbol).replace("/", "_").lower()
        path_dir = pathlib.Path(f"data/{exchange_name}")
        if not path_dir.exists():
            path_dir.mkdir(parents=True)

        path = path_dir / f"{self._slug}_{pair_name}.csv"

        with open(path, "a+") as f:
            for line in data:
                f.writelines(",".join([str(item) for item in line]) + "\n")

    def save_slug(self) -> None:
        path = pathlib.Path(f"data/slugs.txt")

        with open(path, "a+") as f:
            f.write(self._slug + "\n")


    async def run(self, exchange_name: str, exchange: Exchange, symbol: str):
        data = [['timestamp', 'highest_bid', 'bid_size', 'lowest_ask', 'ask_size']]

        it = 0
        start_time = time.time()

        while time.time() - start_time < self._duration:
            start = time.time()
            try:
                order_book = await exchange.fetch_order_book(exchange.get_pair(symbol), limit=5)
            except Exception as e:
                print(f"{exchange_name} it {it} skipping because of error: {e}")
                time_spent = time.time() - start
                await asyncio.sleep(max(1 - time_spent, 0))
                continue

            time_spent = time.time() - start
            print(f"{exchange_name} it {it} time spent: {time_spent}")

            # ts = time.time()
            if self._server_timestamp:
                ts = time.time()
            else:
                ts = order_book["timestamp"] / 1000

            # Get best bid and ask (top of the book)
            highest_bid = order_book['bids'][0][0] if order_book['bids'] else None
            lowest_ask = order_book['asks'][0][0] if order_book['asks'] else None
            bid_size = order_book['bids'][0][1] if order_book['bids'] else None
            ask_size = order_book['asks'][0][1] if order_book['asks'] else None

            data.append([ts, highest_bid, bid_size, lowest_ask, ask_size])
            await asyncio.sleep(max(1 - time_spent, 0))

            it += 1

            if len(data) == 10:
                self.save_to_file(exchange_name, exchange, symbol, data)
                data = []
                print(f"{self._duration - time.time() + start_time:.1f} more seconds...")

    async def run_exchanges(self, symbol: str, htx_exchange: Exchange, binance_exchange: Exchange) -> None:
        await asyncio.gather(*[
            self.run("htx", htx_exchange, symbol),
            self.run("binance", binance_exchange, symbol),
        ])

async def main(
    htx_exchange: CustomHTXAsync = Provide[Container.htx_exchange_async],
    binance_exchange_async: CustomBinanceAsync = Provide[Container.binance_exchange_async],
) -> None:
    print("Started warmup...")
    start = time.time()
    interval = 60

    await asyncio.gather(htx_exchange.fetch_markets(), binance_exchange_async.fetch_markets())

    time_spent = time.time() - start
    print(f"Warmup completed, time spent: {time_spent}")

    # symbols = ["AAVE", "ADA", "APT", "AVAX", "CRV", "DOGE", "DOT"]
    symbols = ["BTC"]
    for s in symbols:
        print("Symbol warmup ", s)
        await asyncio.gather(
            htx_exchange.fetch_order_book(htx_exchange.get_pair(s), limit=5),
            binance_exchange_async.fetch_order_book(binance_exchange_async.get_pair(s), limit=5)
        )

        print(f"==== started scanning {s} ====")
        await OrderbookCollector(interval).run_exchanges(s, htx_exchange, binance_exchange_async)


# todo: maybe sum the top offers from order book until it is greater than some amount. To avoid low volume best offers
if __name__ == '__main__':
    container = Container()
    container.wire(modules=[__name__])

    asyncio.run(main())
