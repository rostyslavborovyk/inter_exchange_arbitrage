"""Repository for storing and retrieving timeseries data in RedisTimeSeries (TS.*)."""
import redis
from typing import Optional

from arbitrage_mk3.models import TimeseriesEntry, LatestOrderbookData


class TimeseriesRepository:
    """Redis-backed repository for timeseries storage using RedisTimeSeries."""

    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 0,
                 retention_ms: int | None = None):
        """Initialize Redis connection for storing timeseries data.

        Args:
            host: Redis host
            port: Redis port
            db: Redis DB index
            retention_ms: Optional retention policy in milliseconds for series
        """
        self._redis_client = redis.Redis(host=host, port=port, db=db, decode_responses=True)
        self._retention_ms = retention_ms

    def _series_key(self, exchange: str, symbol: str, metric: str) -> str:
        """Get RedisTimeSeries key for a specific exchange-symbol-metric combination."""
        return f"timeseries:{exchange}:{symbol}:{metric}"

    def _ensure_series(self, exchange: str, symbol: str, metric: str) -> None:
        """Create a TS series if it does not already exist."""
        key = self._series_key(exchange, symbol, metric)
        try:
            # TS.INFO will throw if the key does not exist or is not a TS
            self._redis_client.execute_command("TS.INFO", key)
            # Ensure duplicate policy is non-blocking for upserts
            try:
                self._redis_client.execute_command("TS.ALTER", key, "DUPLICATE_POLICY", "LAST")
            except Exception:
                pass
        except Exception:
            args: list[str] = ["TS.CREATE", key]
            if self._retention_ms is not None:
                args += ["RETENTION", str(self._retention_ms)]
            # Add helpful labels for filtering/grouping
            args += [
                "LABELS", "exchange", exchange, "symbol", symbol, "metric", metric
            ]
            # Set duplicate policy to LAST to avoid BLOCK mode errors
            args += ["DUPLICATE_POLICY", "LAST"]
            self._redis_client.execute_command(*args)

    def store_orderbook_data(self, exchange: str, symbol: str, timestamp: float,
                             highest_bid: float, bid_size: float,
                             lowest_ask: float, ask_size: float) -> None:
        """Store orderbook data as TS entries for all 4 metrics."""
        metrics_data = {
            "highest_bid": highest_bid,
            "bid_size": bid_size,
            "lowest_ask": lowest_ask,
            "ask_size": ask_size,
        }

        ts_ms = int(timestamp * 1000)
        for metric, value in metrics_data.items():
            key = self._series_key(exchange, symbol, metric)
            self._ensure_series(exchange, symbol, metric)
            # TS.ADD key timestamp value [ON_DUPLICATE LAST]
            try:
                self._redis_client.execute_command("TS.ADD", key, ts_ms, float(value), "ON_DUPLICATE", "LAST")
            except Exception:
                # Fallback for older RedisTimeSeries without ON_DUPLICATE
                self._redis_client.execute_command("TS.ADD", key, ts_ms, float(value))

    def get_latest_orderbook_data(self, exchange: str, symbol: str) -> Optional[LatestOrderbookData]:
        """Get the latest orderbook data for a specific exchange and symbol."""
        metrics = ["highest_bid", "bid_size", "lowest_ask", "ask_size"]
        latest_data: dict[str, float | None] = {}
        for metric in metrics:
            key = self._series_key(exchange, symbol, metric)
            try:
                result = self._redis_client.execute_command("TS.GET", key)
            except Exception:
                result = None
            if result is None:
                latest_data[metric] = None
            else:
                # TS.GET returns [timestamp, value]
                _, value = result
                latest_data[metric] = float(value)
        return LatestOrderbookData(**latest_data)

    def get_latest_orderbook_data_all_exchanges(self, symbol: str, exchanges: list[str]) -> dict[str, LatestOrderbookData]:
        """Get the latest orderbook data for a symbol across all exchanges."""
        result: dict[str, LatestOrderbookData] = {}
        for exchange in exchanges:
            latest_data = self.get_latest_orderbook_data(exchange, symbol)
            if latest_data:
                result[exchange] = latest_data
        return result

    def get_timeseries_range(self, exchange: str, symbol: str, metric: str,
                             start_time: float, end_time: float, count: int = 1000) -> list[TimeseriesEntry]:
        """Get timeseries data for a specific range using TS.RANGE."""
        key = self._series_key(exchange, symbol, metric)
        from_ts = int(start_time * 1000)
        to_ts = int(end_time * 1000)
        # TS.RANGE key fromTimestamp toTimestamp COUNT count
        args = ["TS.RANGE", key, from_ts, to_ts]
        if count:
            args += ["COUNT", count]
        try:
            entries = self._redis_client.execute_command(*args)
        except Exception:
            entries = []
        return [
            TimeseriesEntry(timestamp=ts / 1000.0, value=float(val))
            for ts, val in entries
        ]

    def cleanup_old_data(self, exchange: str, symbol: str, metric: str,
                         cutoff_timestamp: float) -> int:
        """Trim data older than cutoff by recreating retention policy if set, otherwise TS.DEL."""
        key = self._series_key(exchange, symbol, metric)
        from_ts = 0
        to_ts = int(cutoff_timestamp * 1000)
        try:
            # TS.DEL key fromTimestamp toTimestamp returns number of samples deleted
            deleted = self._redis_client.execute_command("TS.DEL", key, from_ts, to_ts)
            return int(deleted) if deleted is not None else 0
        except Exception:
            return 0
