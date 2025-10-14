"""Order book collector using WebSockets for real-time data collection."""
import asyncio
import datetime
import gzip
import json
import pathlib
import time
from typing import Any

import websockets

from arbitrage_mk3.exchanges import (
    ExchangeWebSocketAdapter,
    HTXWebSocketAdapter,
    BybitWebSocketAdapter,
    BinanceWebSocketAdapter,
)


class OrderbookCollectorWebSocket:
    """Collects order book data from exchanges using WebSocket connections."""
    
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
        self._exchange1_name = exchange1_name
        self._exchange2_name = exchange2_name
        
        # Data buffers for each exchange
        self._exchange1_data: list[list[Any]] = []
        self._exchange2_data: list[list[Any]] = []
        
        # Collection state
        self._running = False
        self._start_time = 0.0
        
        self.save_slug()
    
    def save_slug(self) -> None:
        """Save the collection slug to slugs.txt."""
        path = pathlib.Path("data")
        if not path.exists():
            path.mkdir(parents=True)
        
        slug_path = path / "slugs.txt"
        with open(slug_path, "a+") as f:
            f.write(self._slug + "\n")
    
    def save_to_file(self, exchange_name: str, symbol: str, data: list[list[Any]]) -> None:
        """
        Save order book data to CSV file.
        
        Args:
            exchange_name: Name of the exchange (htx or bybit)
            symbol: Trading symbol
            data: List of data rows to save
        """
        pair_name = symbol.replace("/", "_").lower()
        path_dir = pathlib.Path(f"data/{exchange_name}")
        if not path_dir.exists():
            path_dir.mkdir(parents=True)
        
        path = path_dir / f"{self._slug}_{pair_name}.csv"
        
        with open(path, "a+") as f:
            for line in data:
                f.write(",".join([str(item) for item in line]) + "\n")
    
    async def _connect_exchange(self, exchange_name: str, adapter: ExchangeWebSocketAdapter) -> None:
        """
        Connect to exchange WebSocket and collect order book data.
        
        Args:
            exchange_name: Name of the exchange (for logging and file saving)
            adapter: Exchange-specific WebSocket adapter
        """
        # Initialize data with header
        data = [['timestamp', 'highest_bid', 'bid_size', 'lowest_ask', 'ask_size']]
        
        it = 0
        
        while self._running and (time.time() - self._start_time < self._duration):
            try:
                print(f"🔌 [{exchange_name}] Connecting to WebSocket for {adapter.symbol}...")
                async with websockets.connect(adapter.get_ws_url()) as ws:
                    print(f"✅ [{exchange_name}] Connected")
                    
                    # Subscribe to order book updates
                    sub_msg = adapter.get_subscription_message()
                    if sub_msg:  # Some exchanges (like Binance) don't need subscription
                        await ws.send(json.dumps(sub_msg))
                        print(f"📊 [{exchange_name}] Subscribed to {adapter.get_pair_name()}")
                    
                    # Handle incoming messages
                    async for message in ws:
                        if not self._running or (time.time() - self._start_time >= self._duration):
                            break
                        
                        try:
                            result = await adapter.handle_message(message)
                            
                            # Handle pings (None result signals ping)
                            if result is None:
                                # Check if it's a ping by looking at the original message
                                try:
                                    msg_data = json.loads(gzip.decompress(message).decode('utf-8') if isinstance(message, bytes) and message[:2] == b'\x1f\x8b' else message)
                                    if 'ping' in msg_data:
                                        await ws.send(json.dumps({'pong': msg_data['ping']}))
                                    elif msg_data.get('op') == 'ping':
                                        await ws.send(json.dumps({'op': 'pong'}))
                                except:
                                    pass
                                continue
                            
                            # Add data point
                            ts, bid, bid_size, ask, ask_size = result
                            data.append([ts, bid, bid_size, ask, ask_size])
                            
                            print(f"[{exchange_name}] it {it}")
                            it += 1
                            
                            # Save data in batches
                            if len(data) >= 10:
                                self.save_to_file(exchange_name, adapter.get_pair_name(), data)
                                data = []
                                remaining = self._duration - (time.time() - self._start_time)
                                print(f"[{exchange_name}] {remaining:.1f} more seconds...")
                        
                        except Exception as e:
                            print(f"⚠️  [{exchange_name}] Message processing error: {e}")
                            continue
            
            except websockets.exceptions.ConnectionClosed:
                print(f"⚠️  [{exchange_name}] Connection closed, reconnecting in 2s...")
                await asyncio.sleep(2)
            except Exception as e:
                print(f"❌ [{exchange_name}] Error: {e}, reconnecting in 2s...")
                await asyncio.sleep(2)
        
        # Save remaining data
        if len(data) > 1:  # More than just header
            self.save_to_file(exchange_name, adapter.get_pair_name(), data)
        
        print(f"✅ [{exchange_name}] Collection completed for {adapter.symbol}")
    
    async def run_exchanges(self, adapter1: ExchangeWebSocketAdapter, adapter2: ExchangeWebSocketAdapter) -> None:
        """
        Run order book collection for both exchanges concurrently.
        
        Args:
            adapter1: First exchange WebSocket adapter
            adapter2: Second exchange WebSocket adapter
        """
        self._running = True
        self._start_time = time.time()
        
        print(f"\n{'='*70}")
        print(f"🚀 Starting WebSocket Order Book Collection")
        print(f"   Exchanges: {self._exchange1_name} & {self._exchange2_name}")
        print(f"   Symbol: {adapter1.symbol}")
        print(f"   Duration: {self._duration} seconds ({self._duration/60:.1f} minutes)")
        print(f"   Slug: {self._slug}")
        print(f"{'='*70}\n")
        
        # Run both exchange collectors concurrently
        tasks = [
            asyncio.create_task(self._connect_exchange(self._exchange1_name, adapter1)),
            asyncio.create_task(self._connect_exchange(self._exchange2_name, adapter2))
        ]

        # Wait for collection to complete
        await asyncio.gather(*tasks, return_exceptions=True)

        self._running = False
        
        print(f"\n{'='*70}")
        print(f"✅ Collection completed for {adapter1.symbol}")
        print(f"   Total time: {time.time() - self._start_time:.1f} seconds")
        pair1_name = adapter1.get_pair_name().replace("/", "_").lower()
        pair2_name = adapter2.get_pair_name().replace("/", "_").lower()
        print(f"   Data saved to: data/{self._exchange1_name}/{self._slug}_{pair1_name}.csv")
        print(f"   Data saved to: data/{self._exchange2_name}/{self._slug}_{pair2_name}.csv")
        print(f"{'='*70}\n")


async def main() -> None:
    """
    Main entry point for the WebSocket order book collector.
    
    Configure the exchanges and symbols you want to collect below.
    """
    print("="*70)
    print("🔥 WebSocket Order Book Collector")
    print("="*70)
    
    # ====== CONFIGURATION ======
    # Choose which exchange adapters to use
    # Available adapters: HTXWebSocketAdapter, BybitWebSocketAdapter, BinanceWebSocketAdapter
    
    adapter1_class = HTXWebSocketAdapter
    adapter2_class = BinanceWebSocketAdapter

    # Alternative configurations:
    # adapter1_class, exchange1_name = HTXWebSocketAdapter, "htx"
    # adapter2_class, exchange2_name = BinanceWebSocketAdapter, "binance"
    
    # adapter1_class, exchange1_name = BybitWebSocketAdapter, "bybit"
    # adapter2_class, exchange2_name = BinanceWebSocketAdapter, "binance"
    
    # Symbols to collect
    symbols = ["BTC"]  # Can be extended: ["AAVE", "ADA", "APT", "AVAX", "CRV", "DOGE", "DOT", "XRP"]
    
    # Collection duration in seconds
    duration = 300  # 5 minutes
    # ===========================
    
    print(f"\n📊 Configuration:")
    print(f"   Exchange 1: {adapter1_class.id} ({adapter1_class.__name__})")
    print(f"   Exchange 2: {adapter2_class.id} ({adapter2_class.__name__})")
    print(f"   Symbols: {symbols}")
    print(f"   Duration: {duration} seconds ({duration/60:.1f} minutes)\n")

    for symbol in symbols:
        print(f"🎯 Starting collection for {symbol}...")
        
        # Create exchange adapters for this symbol
        adapter1 = adapter1_class(symbol)
        adapter2 = adapter2_class(symbol)
        
        # Create collector
        collector = OrderbookCollectorWebSocket(duration=duration, 
                                               exchange1_name=adapter1_class.id,
                                               exchange2_name=adapter2_class.id)

        # Run collection
        await collector.run_exchanges(adapter1, adapter2)
        
        print(f"✅ Completed {symbol}\n")
    
    print("="*70)
    print("🏁 All collections completed!")
    print("="*70)


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⏹️  Collection interrupted by user")
    except Exception as e:
        print(f"\n\n❌ Collection failed with error: {e}")
        import traceback
        traceback.print_exc()

