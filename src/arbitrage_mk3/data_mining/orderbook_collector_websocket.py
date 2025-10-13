"""Order book collector using WebSockets for real-time data collection."""
import asyncio
import datetime
import gzip
import json
import pathlib
import time
from typing import Any

import websockets


class OrderbookCollectorWebSocket:
    """Collects order book data from exchanges using WebSocket connections."""
    
    def __init__(self, duration: int = 1200):
        """
        Initialize the order book collector.
        
        Args:
            duration: Collection duration in seconds (default: 1200 = 20 minutes)
        """
        self._slug = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        self._duration = duration
        
        # WebSocket URLs
        self._htx_ws_url = "wss://api.huobi.pro/ws"
        self._bybit_ws_url = "wss://stream.bybit.com/v5/public/spot"
        
        # Data buffers for each exchange
        self._htx_data: list[list[Any]] = []
        self._bybit_data: list[list[Any]] = []
        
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
    
    async def _connect_htx(self, symbol: str) -> None:
        """
        Connect to HTX WebSocket and collect order book data.
        
        Args:
            symbol: Trading symbol (e.g., "XRP")
        """
        # Initialize data with header
        self._htx_data = [['timestamp', 'highest_bid', 'bid_size', 'lowest_ask', 'ask_size']]
        
        # Track last known values for forward-fill
        last_bid = None
        last_bid_size = None
        last_ask = None
        last_ask_size = None
        
        it = 0
        
        while self._running and (time.time() - self._start_time < self._duration):
            try:
                print(f"🔌 [HTX] Connecting to WebSocket for {symbol}...")
                async with websockets.connect(self._htx_ws_url) as ws:
                    print(f"✅ [HTX] Connected")
                    
                    # Subscribe to BBO (Best Bid/Offer) for real-time updates
                    # Note: BBO is much faster than depth.step0 (10-100+ updates/sec vs 1/sec)
                    sub_msg = {
                        "sub": f"market.{symbol.lower()}usdt.bbo",
                        "id": f"{symbol}-bbo"
                    }
                    await ws.send(json.dumps(sub_msg))
                    print(f"📊 [HTX] Subscribed to {symbol}/USDT BBO (Best Bid/Offer)")
                    
                    # Handle incoming messages
                    async for message in ws:
                        if not self._running or (time.time() - self._start_time >= self._duration):
                            break
                        
                        try:
                            # HTX sends gzip compressed data
                            data = json.loads(gzip.decompress(message).decode('utf-8'))
                            
                            # Handle ping
                            if 'ping' in data:
                                await ws.send(json.dumps({'pong': data['ping']}))
                                continue
                            
                            # Handle order book updates (BBO format)
                            if 'ch' in data and 'tick' in data:
                                tick = data['tick']
                                
                                # Extract timestamp and order book data
                                ts = tick.get('ts', time.time() * 1000) / 1000
                                
                                # BBO format: { "bid": price, "bidSize": size, "ask": price, "askSize": size }
                                # Also supports legacy array format: bids/asks arrays
                                current_bid = None
                                current_bid_size = None
                                current_ask = None
                                current_ask_size = None
                                
                                # Try BBO format first (single best bid/ask)
                                if 'bid' in tick:
                                    current_bid = tick.get('bid')
                                    current_bid_size = tick.get('bidSize')
                                elif tick.get('bids'):
                                    # Fallback to array format
                                    current_bid = tick['bids'][0][0]
                                    current_bid_size = tick['bids'][0][1]
                                
                                if 'ask' in tick:
                                    current_ask = tick.get('ask')
                                    current_ask_size = tick.get('askSize')
                                elif tick.get('asks'):
                                    # Fallback to array format
                                    current_ask = tick['asks'][0][0]
                                    current_ask_size = tick['asks'][0][1]
                                
                                # Update last known values (forward-fill)
                                if current_bid is not None:
                                    last_bid = current_bid
                                    last_bid_size = current_bid_size
                                if current_ask is not None:
                                    last_ask = current_ask
                                    last_ask_size = current_ask_size
                                
                                # Use last known values if current is None
                                highest_bid = current_bid if current_bid is not None else last_bid
                                bid_size = current_bid_size if current_bid_size is not None else last_bid_size
                                lowest_ask = current_ask if current_ask is not None else last_ask
                                ask_size = current_ask_size if current_ask_size is not None else last_ask_size
                                
                                self._htx_data.append([ts, highest_bid, bid_size, lowest_ask, ask_size])
                                
                                print(f"[HTX] it {it}")
                                it += 1
                                
                                # Save data in batches
                                if len(self._htx_data) >= 10:
                                    self.save_to_file("htx", f"{symbol}/USDT", self._htx_data)
                                    self._htx_data = []
                                    remaining = self._duration - (time.time() - self._start_time)
                                    print(f"[HTX] {remaining:.1f} more seconds...")
                        
                        except Exception as e:
                            print(f"⚠️  [HTX] Message processing error: {e}")
                            continue
            
            except websockets.exceptions.ConnectionClosed:
                print(f"⚠️  [HTX] Connection closed, reconnecting in 2s...")
                await asyncio.sleep(2)
            except Exception as e:
                print(f"❌ [HTX] Error: {e}, reconnecting in 2s...")
                await asyncio.sleep(2)
        
        # Save remaining data
        if len(self._htx_data) > 1:  # More than just header
            self.save_to_file("htx", f"{symbol}/USDT", self._htx_data)
        
        print(f"✅ [HTX] Collection completed for {symbol}")
    
    async def _connect_bybit(self, symbol: str) -> None:
        """
        Connect to Bybit WebSocket and collect order book data.
        
        Args:
            symbol: Trading symbol (e.g., "XRP")
        """
        # Initialize data with header
        self._bybit_data = [['timestamp', 'highest_bid', 'bid_size', 'lowest_ask', 'ask_size']]
        
        # Track last known values for forward-fill
        last_bid = None
        last_bid_size = None
        last_ask = None
        last_ask_size = None
        
        it = 0
        
        while self._running and (time.time() - self._start_time < self._duration):
            try:
                print(f"🔌 [Bybit] Connecting to WebSocket for {symbol}...")
                async with websockets.connect(self._bybit_ws_url) as ws:
                    print(f"✅ [Bybit] Connected")
                    
                    # Subscribe to order book depth updates
                    sub_msg = {
                        "op": "subscribe",
                        "args": [f"orderbook.50.{symbol}USDC"]
                    }
                    await ws.send(json.dumps(sub_msg))
                    print(f"📊 [Bybit] Subscribed to {symbol}/USDC depth")
                    
                    # Handle incoming messages
                    async for message in ws:
                        if not self._running or (time.time() - self._start_time >= self._duration):
                            break
                        
                        try:
                            data = json.loads(message)
                            
                            # Handle pings
                            if data.get('op') == 'ping':
                                await ws.send(json.dumps({'op': 'pong'}))
                                continue
                            
                            # Handle order book updates
                            if data.get('topic', '').startswith('orderbook'):
                                orderbook_data = data.get('data', {})
                                
                                # Extract timestamp and order book data
                                ts = orderbook_data.get('t', time.time() * 1000) / 1000
                                
                                bids = orderbook_data.get('b', [])
                                asks = orderbook_data.get('a', [])
                                
                                # Get current values (may be None for incremental updates)
                                current_bid = float(bids[0][0]) if bids else None
                                current_bid_size = float(bids[0][1]) if bids else None
                                current_ask = float(asks[0][0]) if asks else None
                                current_ask_size = float(asks[0][1]) if asks else None
                                
                                # Update last known values (forward-fill)
                                if current_bid is not None:
                                    last_bid = current_bid
                                    last_bid_size = current_bid_size
                                if current_ask is not None:
                                    last_ask = current_ask
                                    last_ask_size = current_ask_size
                                
                                # Use last known values if current is None
                                highest_bid = current_bid if current_bid is not None else last_bid
                                bid_size = current_bid_size if current_bid_size is not None else last_bid_size
                                lowest_ask = current_ask if current_ask is not None else last_ask
                                ask_size = current_ask_size if current_ask_size is not None else last_ask_size
                                
                                self._bybit_data.append([ts, highest_bid, bid_size, lowest_ask, ask_size])
                                
                                print(f"[Bybit] it {it}")
                                it += 1
                                
                                # Save data in batches
                                if len(self._bybit_data) >= 10:
                                    self.save_to_file("bybit", f"{symbol}/USDC", self._bybit_data)
                                    self._bybit_data = []
                                    remaining = self._duration - (time.time() - self._start_time)
                                    print(f"[Bybit] {remaining:.1f} more seconds...")
                        
                        except Exception as e:
                            print(f"⚠️  [Bybit] Message processing error: {e}")
                            continue
            
            except websockets.exceptions.ConnectionClosed:
                print(f"⚠️  [Bybit] Connection closed, reconnecting in 2s...")
                await asyncio.sleep(2)
            except Exception as e:
                print(f"❌ [Bybit] Error: {e}, reconnecting in 2s...")
                await asyncio.sleep(2)
        
        # Save remaining data
        if len(self._bybit_data) > 1:  # More than just header
            self.save_to_file("bybit", f"{symbol}/USDC", self._bybit_data)
        
        print(f"✅ [Bybit] Collection completed for {symbol}")
    
    async def run_exchanges(self, symbol: str) -> None:
        """
        Run order book collection for both exchanges.
        
        Args:
            symbol: Trading symbol (e.g., "XRP")
        """
        self._running = True
        self._start_time = time.time()
        
        print(f"\n{'='*70}")
        print(f"🚀 Starting WebSocket Order Book Collection")
        print(f"   Symbol: {symbol}")
        print(f"   Duration: {self._duration} seconds ({self._duration/60:.1f} minutes)")
        print(f"   Slug: {self._slug}")
        print(f"{'='*70}\n")
        
        # Run both exchange collectors concurrently
        tasks = [
            asyncio.create_task(self._connect_htx(symbol)),
            asyncio.create_task(self._connect_bybit(symbol))
        ]

        # Wait for collection to complete
        await asyncio.gather(*tasks, return_exceptions=True)

        self._running = False
        
        print(f"\n{'='*70}")
        print(f"✅ Collection completed for {symbol}")
        print(f"   Total time: {time.time() - self._start_time:.1f} seconds")
        print(f"   Data saved to: data/htx/{self._slug}_{symbol.lower()}_usdt.csv")
        print(f"   Data saved to: data/bybit/{self._slug}_{symbol.lower()}_usdc.csv")
        print(f"{'='*70}\n")


async def main() -> None:
    """Main entry point for the WebSocket order book collector."""
    print("🔥 WebSocket Order Book Collector")
    print("=" * 70)
    
    # List of symbols to collect
    symbols = ["BTC"]  # Can be extended: ["AAVE", "ADA", "APT", "AVAX", "CRV", "DOGE", "DOT"]
    duration = 300

    for symbol in symbols:
        print(f"\n🎯 Starting collection for {symbol}...")
        
        # Create collector with 120 second (2 minute) duration
        collector = OrderbookCollectorWebSocket(duration=duration)

        # Run collection
        await collector.run_exchanges(symbol)
        
        print(f"✅ Completed {symbol}\n")
    
    print("\n" + "=" * 70)
    print("🏁 All collections completed!")
    print("=" * 70)


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⏹️  Collection interrupted by user")
    except Exception as e:
        print(f"\n\n❌ Collection failed with error: {e}")
        import traceback
        traceback.print_exc()

