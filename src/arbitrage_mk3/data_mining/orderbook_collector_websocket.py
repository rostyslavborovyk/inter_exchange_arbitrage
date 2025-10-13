"""Order book collector using WebSockets for real-time data collection."""
import asyncio
import datetime
import gzip
import json
import pathlib
import time
from abc import ABC, abstractmethod
from typing import Any

import websockets


class ExchangeWebSocketAdapter(ABC):
    """Abstract base class for exchange-specific WebSocket adapters."""
    id: str

    def __init__(self, symbol: str):
        """
        Initialize the adapter.
        
        Args:
            symbol: Trading symbol (e.g., "XRP", "BTC")
        """
        self.symbol = symbol
        self.last_bid = None
        self.last_bid_size = None
        self.last_ask = None
        self.last_ask_size = None
    
    @abstractmethod
    def get_ws_url(self) -> str:
        """Return the WebSocket URL for this exchange."""
        pass
    
    @abstractmethod
    def get_subscription_message(self) -> dict:
        """Return the subscription message for order book updates."""
        pass
    
    @abstractmethod
    async def handle_message(self, message: bytes | str) -> tuple[float, float | None, float | None, float | None, float | None] | None:
        """
        Handle incoming WebSocket message.
        
        Returns:
            Tuple of (timestamp, bid, bid_size, ask, ask_size) or None if not an order book update
        """
        pass
    
    @abstractmethod
    def get_pair_name(self) -> str:
        """Return the formatted pair name for this exchange."""
        pass


class HTXWebSocketAdapter(ExchangeWebSocketAdapter):
    """HTX (Huobi) WebSocket adapter."""
    id: str = "htx"

    def get_ws_url(self) -> str:
        return "wss://api.huobi.pro/ws"
    
    def get_subscription_message(self) -> dict:
        return {
            "sub": f"market.{self.symbol.lower()}usdt.bbo",
            "id": f"{self.symbol}-bbo"
        }
    
    async def handle_message(self, message: bytes | str) -> tuple[float, float | None, float | None, float | None, float | None] | None:
        try:
            # HTX sends gzip compressed data
            data = json.loads(gzip.decompress(message).decode('utf-8'))
            
            # Handle order book updates (BBO format)
            if 'ch' in data and 'tick' in data:
                tick = data['tick']
                
                # Extract timestamp and order book data
                ts = tick.get('ts', time.time() * 1000) / 1000
                
                current_bid = None
                current_bid_size = None
                current_ask = None
                current_ask_size = None
                
                # Try BBO format first (single best bid/ask)
                if 'bid' in tick:
                    current_bid = tick.get('bid')
                    current_bid_size = tick.get('bidSize')
                elif tick.get('bids'):
                    current_bid = tick['bids'][0][0]
                    current_bid_size = tick['bids'][0][1]
                
                if 'ask' in tick:
                    current_ask = tick.get('ask')
                    current_ask_size = tick.get('askSize')
                elif tick.get('asks'):
                    current_ask = tick['asks'][0][0]
                    current_ask_size = tick['asks'][0][1]
                
                # Update last known values (forward-fill)
                if current_bid is not None:
                    self.last_bid = current_bid
                    self.last_bid_size = current_bid_size
                if current_ask is not None:
                    self.last_ask = current_ask
                    self.last_ask_size = current_ask_size
                
                # Use last known values if current is None
                highest_bid = current_bid if current_bid is not None else self.last_bid
                bid_size = current_bid_size if current_bid_size is not None else self.last_bid_size
                lowest_ask = current_ask if current_ask is not None else self.last_ask
                ask_size = current_ask_size if current_ask_size is not None else self.last_ask_size
                
                return (ts, highest_bid, bid_size, lowest_ask, ask_size)
            
            # Handle ping
            if 'ping' in data:
                return None  # Signal to send pong
        
        except Exception as e:
            raise e
        
        return None
    
    def get_pair_name(self) -> str:
        return f"{self.symbol}/USDT"


class BybitWebSocketAdapter(ExchangeWebSocketAdapter):
    """Bybit WebSocket adapter."""
    id: str = "bybit"

    def get_ws_url(self) -> str:
        return "wss://stream.bybit.com/v5/public/spot"
    
    def get_subscription_message(self) -> dict:
        return {
            "op": "subscribe",
            "args": [f"orderbook.50.{self.symbol}USDC"]
        }
    
    async def handle_message(self, message: bytes | str) -> tuple[float, float | None, float | None, float | None, float | None] | None:
        try:
            data = json.loads(message)
            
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
                    self.last_bid = current_bid
                    self.last_bid_size = current_bid_size
                if current_ask is not None:
                    self.last_ask = current_ask
                    self.last_ask_size = current_ask_size
                
                # Use last known values if current is None
                highest_bid = current_bid if current_bid is not None else self.last_bid
                bid_size = current_bid_size if current_bid_size is not None else self.last_bid_size
                lowest_ask = current_ask if current_ask is not None else self.last_ask
                ask_size = current_ask_size if current_ask_size is not None else self.last_ask_size
                
                return (ts, highest_bid, bid_size, lowest_ask, ask_size)
            
            # Handle pings
            if data.get('op') == 'ping':
                return None  # Signal to send pong
        
        except Exception as e:
            raise e
        
        return None
    
    def get_pair_name(self) -> str:
        return f"{self.symbol}/USDC"


class BinanceWebSocketAdapter(ExchangeWebSocketAdapter):
    """Binance WebSocket adapter using depth stream with 100ms updates."""
    id: str = "binance"
    
    def get_ws_url(self) -> str:
        # Use depth20@100ms for order book updates every 100ms with top 20 levels
        return f"wss://stream.binance.com:9443/ws/{self.symbol.lower()}usdt@depth20@100ms"
    
    def get_subscription_message(self) -> dict:
        # Binance doesn't need explicit subscription for direct stream connections
        return {}
    
    async def handle_message(self, message: bytes | str) -> tuple[float, float | None, float | None, float | None, float | None] | None:
        try:
            data = json.loads(message)
            
            # Handle depth updates - Binance depth stream format
            # Message has: lastUpdateId, bids, asks
            if 'lastUpdateId' in data and 'bids' in data and 'asks' in data:
                ts = time.time()  # Binance depth stream doesn't include timestamp
                
                bids = data.get('bids', [])
                asks = data.get('asks', [])
                
                # Get best bid and ask (first element in each array)
                # Each element is [price, quantity]
                current_bid = float(bids[0][0]) if bids and len(bids[0]) >= 1 else None
                current_bid_size = float(bids[0][1]) if bids and len(bids[0]) >= 2 else None
                current_ask = float(asks[0][0]) if asks and len(asks[0]) >= 1 else None
                current_ask_size = float(asks[0][1]) if asks and len(asks[0]) >= 2 else None
                
                # Update last known values (forward-fill)
                if current_bid is not None:
                    self.last_bid = current_bid
                    self.last_bid_size = current_bid_size
                if current_ask is not None:
                    self.last_ask = current_ask
                    self.last_ask_size = current_ask_size
                
                # Use last known values if current is None
                highest_bid = current_bid if current_bid is not None else self.last_bid
                bid_size = current_bid_size if current_bid_size is not None else self.last_bid_size
                lowest_ask = current_ask if current_ask is not None else self.last_ask
                ask_size = current_ask_size if current_ask_size is not None else self.last_ask_size
                
                return ts, highest_bid, bid_size, lowest_ask, ask_size
        
        except Exception as e:
            raise e
        
        return None
    
    def get_pair_name(self) -> str:
        return f"{self.symbol}/USDT"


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

