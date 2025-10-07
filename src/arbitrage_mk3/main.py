import dataclasses
import datetime
import json

import ccxt
import redis
import requests
from ccxt.base.types import Any, OrderBook
from urllib3.exceptions import InsecureRequestWarning

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)


class CustomHTX(ccxt.htx):
    verify = False


class CustomBYBIT(ccxt.bybit):
    def describe(self) -> Any:
        data = super().describe()
        data["hostname"] = "bybit.eu"
        return data


@dataclasses.dataclass
class OrderBookCollection:
    # dict[symbol, OrderBook]
    htx: dict[str, OrderBook]
    bybit: dict[str, OrderBook]


@dataclasses.dataclass
class PlaybookData:
    htx: OrderBook
    bybit: OrderBook

    created_at: datetime.datetime
    updated_at: datetime.datetime


@dataclasses.dataclass
class PlaybookStrategy:
    pass


@dataclasses.dataclass
class Playbook:
    symbol: str
    data: PlaybookData
    strategy: PlaybookStrategy | None = None


class PlaybookRepository:
    def __init__(self, host: str = "localhost", port: int = 6379, db: int = 0):
        """Initialize Redis connection for storing playbooks."""
        self._redis_client = redis.Redis(host=host, port=port, db=db, decode_responses=True)

    def _serialize_playbook(self, playbook: Playbook) -> str:
        """Serialize a Playbook object to JSON string."""
        data = {
            "symbol": playbook.symbol,
            "data": {
                "htx": playbook.data.htx,
                "bybit": playbook.data.bybit,
                "created_at": playbook.data.created_at.isoformat(),
                "updated_at": playbook.data.updated_at.isoformat(),
            },
            "strategy": playbook.strategy,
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


class Scanner:
    def __init__(self, symbols: list[str]):
        self._symbols = symbols
        self._htx_exchange = CustomHTX()
        self._bybit_exchange = CustomBYBIT()

        self._playbook_repo = PlaybookRepository()

        self._prewarm()

    def _prewarm(self) -> None:
        for symbol in self._symbols:
            self._htx_exchange.fetch_order_book(f"{symbol}/USDT", 5)
            self._bybit_exchange.fetch_order_book(f"{symbol}/USDC", 5)

    def fetch_order_books(self) -> OrderBookCollection:
        """
        Fetches order books from self._symbols from htx and bybit exchanges.
        Returns OrderBookCollection.
        """
        htx_order_books = {}
        bybit_order_books = {}

        for symbol in self._symbols:
            htx_order_books[symbol] = self._htx_exchange.fetch_order_book(f"{symbol}/USDT", 5)
            bybit_order_books[symbol] = self._bybit_exchange.fetch_order_book(f"{symbol}/USDC", 5)

        return OrderBookCollection(htx=htx_order_books, bybit=bybit_order_books)

    def run(self) -> None:
        """
        Fetches the order books from exchanges and stores them as playbooks in redis.
        """
        order_books = self.fetch_order_books()

        now = datetime.datetime.now()

        for symbol in self._symbols:
            playbook_data = PlaybookData(
                htx=order_books.htx[symbol],
                bybit=order_books.bybit[symbol],
                created_at=now,
                updated_at=now
            )

            playbook = Playbook(symbol=symbol, data=playbook_data)
            self._playbook_repo.store(playbook)


def main():
    scanner = Scanner(["XION"])

    scanner.run()


if __name__ == "__main__":
    main()
