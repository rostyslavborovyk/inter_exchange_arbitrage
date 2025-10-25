"""Repository for storing and retrieving playbooks in Redis."""
import redis
from typing import Optional

from arbitrage_mk3.models import Playbook
from arbitrage_mk3.market_data.orderbook_repository import OrderbookRepository


class PlaybookRepository:
    """Redis-backed repository for playbook storage."""

    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 0,
                 orderbook_repo: Optional[OrderbookRepository] = None):
        """Initialize Redis connection for storing playbooks."""
        self._redis_client = redis.Redis(host=host, port=port, db=db, decode_responses=True)
        self._orderbook_repo = orderbook_repo

    def _serialize_playbook(self, playbook: Playbook) -> str:
        """
        Serialize a Playbook object to JSON string using Pydantic.
        
        Args:
            playbook: Playbook to serialize
            
        Returns:
            JSON string representation
        """
        return playbook.model_dump_json()

    def _deserialize_playbook(self, data_str: str) -> Playbook:
        """
        Deserialize a JSON string to Playbook object using Pydantic.
        
        Args:
            data_str: JSON string to deserialize
            
        Returns:
            Playbook object
        """
        return Playbook.model_validate_json(data_str)

    def store(self, playbook: Playbook, ttl: int | None = None) -> None:
        """
        Store a playbook in Redis.

        Args:
            playbook: The Playbook object to store
            ttl: Time to live in seconds (optional)
        """
        key = f"playbook:{playbook.symbol}"
        serialized_data = self._serialize_playbook(playbook)

        if ttl:
            self._redis_client.setex(key, ttl, serialized_data)
        else:
            self._redis_client.set(key, serialized_data)

    def get(self, symbol: str, enrich_with_timeseries: bool = True) -> Playbook | None:
        """
        Retrieve a playbook from Redis by symbol and optionally enrich with latest timeseries data.

        Args:
            symbol: The symbol to retrieve
            enrich_with_timeseries: Whether to enrich the playbook with latest timeseries data

        Returns:
            Playbook object if found, None otherwise
        """
        key = f"playbook:{symbol}"
        data = self._redis_client.get(key)

        if data:
            playbook = self._deserialize_playbook(data)
            
            # Enrich with latest timeseries data if requested and timeseries repo is available
            if enrich_with_timeseries and self._orderbook_repo:
                # Get all exchanges from the timeseries data
                # We need to know which exchanges have data for this symbol
                # For now, we'll try common exchanges - this could be improved
                common_exchanges = ["binance", "bybit", "htx"]
                latest_data_all = self._orderbook_repo.get_latest_orderbook_data_all_exchanges(
                    symbol, common_exchanges
                )
                
                # Use the first available exchange's data for enrichment
                if latest_data_all:
                    first_exchange_data = next(iter(latest_data_all.values()))
                    playbook.latest_data = first_exchange_data
            
            return playbook
        return None

    def delete(self, symbol: str) -> bool:
        """
        Delete a playbook from Redis.

        Args:
            symbol: The symbol to delete

        Returns:
            True if deleted, False if not found
        """
        key = f"playbook:{symbol}"
        return bool(self._redis_client.delete(key))

    def get_all_symbols(self) -> list[str]:
        """
        Get all symbols that have playbooks stored.

        Returns:
            List of symbols
        """
        keys = self._redis_client.keys("playbook:*")
        return [key.replace("playbook:", "") for key in keys]