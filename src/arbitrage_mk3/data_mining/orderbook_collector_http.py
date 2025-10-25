import asyncio
import datetime
import pathlib

import time

from ccxt.async_support import Exchange
from dependency_injector.wiring import Provide

from arbitrage_mk3.core.di import Container
from arbitrage_mk3.market_data.exchanges import CustomHTXAsync, CustomBYBITAsync, CustomBinanceAsync


class OrderbookCollector:
    def __init__(self, duration: int = 1200, exchange1_name: str = "exchange1", exchange2_name: str = "exchange2"):
        """
        Initialize the order book collector.
        
        Args:
            duration: Collection duration in seconds (default: 1200 = 20 minutes)
            exchange1_name: Name for the first exchange (used in filenames)
            exchange2_name: Name for the second exchange (used in filenames)
        """
        self._slug = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        self._duration = duration
        self._server_timestamp = True
        self._exchange1_name = exchange1_name
        self._exchange2_name = exchange2_name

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

    async def run_exchanges(self, symbol: str, exchange1: Exchange, exchange2: Exchange) -> None:
        """
        Run order book collection for both exchanges concurrently.
        
        Args:
            symbol: Trading symbol (e.g., "BTC", "XRP")
            exchange1: First CCXT exchange instance
            exchange2: Second CCXT exchange instance
        """
        await asyncio.gather(*[
            self.run(self._exchange1_name, exchange1, symbol),
            self.run(self._exchange2_name, exchange2, symbol),
        ])

async def main(
    htx_exchange: CustomHTXAsync = Provide[Container.htx_exchange_async],
    bybit_exchange: CustomBYBITAsync = Provide[Container.bybit_exchange_async],
    binance_exchange: CustomBinanceAsync = Provide[Container.binance_exchange_async],
) -> None:
    """
    Main entry point for HTTP-based order book collection.
    
    Configure the exchanges and symbols you want to collect below.
    """
    print("="*70)
    print("🔥 HTTP Order Book Collector")
    print("="*70)
    
    # ====== CONFIGURATION ======
    # Choose which exchanges to use (uncomment the pair you want)
    exchange1 = htx_exchange
    # exchange2 = bybit_exchange
    exchange2 = binance_exchange

    # Alternative configurations:
    # exchange1, exchange1_name = htx_exchange, "htx"
    # exchange2, exchange2_name = binance_exchange, "binance"
    
    # exchange1, exchange1_name = bybit_exchange, "bybit"
    # exchange2, exchange2_name = binance_exchange, "binance"
    
    # Symbols to collect
    symbols = ["BTC"]  # Can be extended: ["AAVE", "ADA", "APT", "AVAX", "CRV", "DOGE", "DOT"]
    
    # Collection duration in seconds
    duration = 60
    # ===========================
    
    print(f"\n📊 Configuration:")
    print(f"   Exchange 1: {exchange1.id}")
    print(f"   Exchange 2: {exchange2.id}")
    print(f"   Symbols: {symbols}")
    print(f"   Duration: {duration} seconds ({duration/60:.1f} minutes)")
    print()
    
    print("🔄 Started warmup...")
    start = time.time()

    await asyncio.gather(exchange1.fetch_markets(), exchange2.fetch_markets())

    time_spent = time.time() - start
    print(f"✅ Warmup completed, time spent: {time_spent:.2f}s\n")

    for s in symbols:
        print(f"🎯 Symbol warmup for {s}...")
        await asyncio.gather(
            exchange1.fetch_order_book(exchange1.get_pair(s), limit=5),
            exchange2.fetch_order_book(exchange2.get_pair(s), limit=5)
        )

        print(f"{'='*70}")
        print(f"🚀 Started scanning {s}")
        print(f"{'='*70}\n")
        
        collector = OrderbookCollector(duration, exchange1.id, exchange2.id)
        await collector.run_exchanges(s, exchange1, exchange2)
        
        print(f"\n✅ Completed {s}\n")
    
    print("="*70)
    print("🏁 All collections completed!")
    print("="*70)


# todo: maybe sum the top offers from order book until it is greater than some amount. To avoid low volume best offers
if __name__ == '__main__':
    container = Container()
    container.wire(modules=[__name__])

    asyncio.run(main())
