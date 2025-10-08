"""Repository for storing and retrieving playbooks in Redis."""
import dataclasses
import datetime
import json

import redis

from arbitrage_mk3.models import Playbook, PlaybookData


class PlaybookRepository:
    """Redis-backed repository for playbook storage."""

    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 0):
        """Initialize Redis connection for storing playbooks."""
        self._redis_client = redis.Redis(host=host, port=port, db=db, decode_responses=True)

    def _serialize_playbook(self, playbook: Playbook) -> str:
        """Serialize a Playbook object to JSON string."""
        # Convert strategy to dict if it's a dataclass
        strategy_dict = None
        if playbook.strategy is not None:
            if dataclasses.is_dataclass(playbook.strategy):
                strategy_dict = dataclasses.asdict(playbook.strategy)
            else:
                strategy_dict = playbook.strategy

        data = {
            "id": playbook.id,
            "symbol": playbook.symbol,
            "data": {
                "htx": playbook.data.htx,
                "bybit": playbook.data.bybit,
                "created_at": playbook.data.created_at.isoformat(),
                "updated_at": playbook.data.updated_at.isoformat(),
            },
            "strategy": strategy_dict,
        }
        return json.dumps(data)

    def _deserialize_playbook(self, data_str: str) -> Playbook:
        """Deserialize a JSON string to Playbook object."""
        data = json.loads(data_str)
        playbook_data = PlaybookData(
            htx=data["data"]["htx"],
            bybit=data["data"]["bybit"],
            created_at=datetime.datetime.fromisoformat(data["data"]["created_at"]),
            updated_at=datetime.datetime.fromisoformat(data["data"]["updated_at"]),
        )
        return Playbook(
            id=data["id"],
            symbol=data["symbol"],
            data=playbook_data,
            strategy=data.get("strategy"),
        )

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

    def get(self, symbol: str) -> Playbook | None:
        """
        Retrieve a playbook from Redis by symbol.

        Args:
            symbol: The symbol to retrieve

        Returns:
            Playbook object if found, None otherwise
        """
        key = f"playbook:{symbol}"
        data = self._redis_client.get(key)

        if data:
            return self._deserialize_playbook(data)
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

