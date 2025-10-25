"""Custom exchange implementations."""
import abc
import gzip
import json
import time

import requests
from ccxt.async_support import htx, bybit, binance, Exchange
from ccxt.base.types import Any
from urllib3.exceptions import InsecureRequestWarning

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)


class ExchangeWebSocketAdapter(abc.ABC):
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
    
    @abc.abstractmethod
    def get_ws_url(self) -> str:
        """Return the WebSocket URL for this exchange."""
        pass
    
    @abc.abstractmethod
    def get_subscription_message(self) -> dict:
        """Return the subscription message for order book updates."""
        pass
    
    @abc.abstractmethod
    async def handle_message(self, message: bytes | str) -> tuple[float, float | None, float | None, float | None, float | None] | None:
        """
        Handle incoming WebSocket message.
        
        Returns:
            Tuple of (timestamp, bid, bid_size, ask, ask_size) or None if not an order book update
        """
        pass
    
    @abc.abstractmethod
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


class CustomExchangeAsync(abc.ABC, Exchange):
    websocket_adapter: type[ExchangeWebSocketAdapter]

    def get_pair(self, symbol: str) -> str:
        ...


class CustomHTXAsync(htx, CustomExchangeAsync):
    """Custom HTX exchange with SSL verification disabled."""
    verify = False
    websocket_adapter = HTXWebSocketAdapter

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDT"


class CustomBYBITAsync(bybit, CustomExchangeAsync):
    """Custom Bybit exchange configured for EU hostname."""
    websocket_adapter = BybitWebSocketAdapter

    def describe(self) -> Any:
        data = super().describe()
        data["hostname"] = "bybit.eu"
        return data

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDC"


class CustomBinanceAsync(binance, CustomExchangeAsync):
    """Custom Binance exchange."""
    websocket_adapter = BinanceWebSocketAdapter

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDT"
