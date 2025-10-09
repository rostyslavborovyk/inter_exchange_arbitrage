"""Repository for storing and retrieving playbooks in Redis."""
import redis

from arbitrage_mk3.models import Playbook


class PlaybookRepository:
    """Redis-backed repository for playbook storage."""

    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 0):
        """Initialize Redis connection for storing playbooks."""
        self._redis_client = redis.Redis(host=host, port=port, db=db, decode_responses=True)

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