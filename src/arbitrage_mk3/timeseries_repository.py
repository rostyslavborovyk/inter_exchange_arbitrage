"""Repository for storing and retrieving timeseries data in Redis."""
import redis
from typing import Optional

from arbitrage_mk3.models import OrderbookTimeseries, TimeseriesEntry, LatestOrderbookData


class TimeseriesRepository:
    """Redis-backed repository for timeseries storage using Redis Streams."""

    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 0):
        """Initialize Redis connection for storing timeseries data."""
        self._redis_client = redis.Redis(host=host, port=port, db=db, decode_responses=True)

    def _get_stream_key(self, exchange: str, symbol: str, metric: str) -> str:
        """Get Redis stream key for a specific exchange-symbol-metric combination."""
        return f"timeseries:{exchange}:{symbol}:{metric}"

    def store_orderbook_data(self, exchange: str, symbol: str, timestamp: float, 
                           highest_bid: float, bid_size: float, 
                           lowest_ask: float, ask_size: float) -> None:
        """
        Store orderbook data as timeseries entries for all 4 metrics.
        
        Args:
            exchange: Exchange identifier
            symbol: Trading symbol
            timestamp: Unix timestamp
            highest_bid: Highest bid price
            bid_size: Bid size
            lowest_ask: Lowest ask price
            ask_size: Ask size
        """
        # Store each metric as a separate stream
        metrics_data = {
            "highest_bid": highest_bid,
            "bid_size": bid_size,
            "lowest_ask": lowest_ask,
            "ask_size": ask_size
        }
        
        for metric, value in metrics_data.items():
            stream_key = self._get_stream_key(exchange, symbol, metric)
            # Use timestamp as message ID for ordering
            self._redis_client.xadd(stream_key, {
                "value": str(value),
                "timestamp": str(timestamp)
            }, id=f"{int(timestamp * 1000000)}")

    def get_latest_orderbook_data(self, exchange: str, symbol: str) -> Optional[LatestOrderbookData]:
        """
        Get the latest orderbook data for a specific exchange and symbol.
        
        Args:
            exchange: Exchange identifier
            symbol: Trading symbol
            
        Returns:
            LatestOrderbookData if available, None otherwise
        """
        metrics = ["highest_bid", "bid_size", "lowest_ask", "ask_size"]
        latest_data = {}
        
        for metric in metrics:
            stream_key = self._get_stream_key(exchange, symbol, metric)
            
            # Get the latest entry from the stream
            entries = self._redis_client.xrevrange(stream_key, count=1)
            if entries:
                # entries is a list of (message_id, field_dict) tuples
                message_id, fields = entries[0]
                latest_data[metric] = float(fields["value"])
            else:
                latest_data[metric] = None
        
        return LatestOrderbookData(**latest_data)

    def get_latest_orderbook_data_all_exchanges(self, symbol: str, exchanges: list[str]) -> dict[str, LatestOrderbookData]:
        """
        Get the latest orderbook data for a symbol across all exchanges.
        
        Args:
            symbol: Trading symbol
            exchanges: List of exchange identifiers
            
        Returns:
            Dictionary mapping exchange_id to LatestOrderbookData
        """
        result = {}
        for exchange in exchanges:
            latest_data = self.get_latest_orderbook_data(exchange, symbol)
            if latest_data:
                result[exchange] = latest_data
        return result

    def get_timeseries_range(self, exchange: str, symbol: str, metric: str, 
                           start_time: float, end_time: float, count: int = 1000) -> list[TimeseriesEntry]:
        """
        Get timeseries data for a specific range.
        
        Args:
            exchange: Exchange identifier
            symbol: Trading symbol
            metric: Metric name (highest_bid, bid_size, lowest_ask, ask_size)
            start_time: Start timestamp
            end_time: End timestamp
            count: Maximum number of entries to return
            
        Returns:
            List of TimeseriesEntry objects
        """
        stream_key = self._get_stream_key(exchange, symbol, metric)
        
        # Convert timestamps to Redis stream IDs
        start_id = f"{int(start_time * 1000000)}"
        end_id = f"{int(end_time * 1000000)}"
        
        entries = self._redis_client.xrange(stream_key, start_id, end_id, count=count)
        
        return [
            TimeseriesEntry(
                timestamp=float(fields["timestamp"]),
                value=float(fields["value"])
            )
            for message_id, fields in entries
        ]

    def cleanup_old_data(self, exchange: str, symbol: str, metric: str, 
                        cutoff_timestamp: float) -> int:
        """
        Remove timeseries data older than the cutoff timestamp.
        
        Args:
            exchange: Exchange identifier
            symbol: Trading symbol
            metric: Metric name
            cutoff_timestamp: Timestamp cutoff
            
        Returns:
            Number of entries removed
        """
        stream_key = self._get_stream_key(exchange, symbol, metric)
        cutoff_id = f"{int(cutoff_timestamp * 1000000)}"
        
        # Get all entries up to cutoff
        entries = self._redis_client.xrange(stream_key, "-", cutoff_id)
        
        if not entries:
            return 0
        
        # Remove the entries (keep the last one to maintain stream structure)
        if len(entries) > 1:
            last_id = entries[-1][0]
            self._redis_client.xtrim(stream_key, minid=last_id)
            return len(entries) - 1
        
        return 0
