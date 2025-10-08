"""Scanner for monitoring arbitrage opportunities."""
import datetime
import uuid

from arbitrage_mk3.exchanges import CustomBYBIT, CustomHTX
from arbitrage_mk3.models import OrderBookCollection, Playbook, PlaybookData
from arbitrage_mk3.repository import PlaybookRepository


class Scanner:
    """Scans exchanges for arbitrage opportunities and stores playbooks."""

    def __init__(self, symbols: list[str], playbook_repo: PlaybookRepository):
        self._symbols = symbols
        self._htx_exchange = CustomHTX()
        self._bybit_exchange = CustomBYBIT()

        self._playbook_repo = playbook_repo

        self._prewarm()

    def _prewarm(self) -> None:
        """Prewarm the exchanges by fetching initial order books."""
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
        If a playbook already exists, preserves created_at and strategy, only updates order books and updated_at.
        """
        order_books = self.fetch_order_books()

        now = datetime.datetime.now()

        for symbol in self._symbols:
            # Check if playbook already exists
            existing_playbook = self._playbook_repo.get(symbol)
            
            if existing_playbook:
                # Preserve created_at and strategy from existing playbook
                playbook_data = PlaybookData(
                    htx=order_books.htx[symbol],
                    bybit=order_books.bybit[symbol],
                    created_at=existing_playbook.data.created_at,  # Preserve original
                    updated_at=now  # Update to current time
                )
                
                # Keep the existing strategy if present
                playbook = Playbook(
                    id=existing_playbook.id,
                    symbol=symbol,
                    data=playbook_data,
                    strategy=existing_playbook.strategy  # Preserve existing strategy
                )
            else:
                # New playbook - set both timestamps to now
                playbook_data = PlaybookData(
                    htx=order_books.htx[symbol],
                    bybit=order_books.bybit[symbol],
                    created_at=now,
                    updated_at=now
                )
                
                playbook = Playbook(id=str(uuid.uuid4()), symbol=symbol, data=playbook_data)
            
            self._playbook_repo.store(playbook)


    def run_continuous(self, interval_seconds: int = 5) -> None:
        """
        Run scanner continuously at specified intervals.

        Args:
            interval_seconds: Time between iterations in seconds
        """
        import time

        print(f"📡 [Scanner] Started (interval: {interval_seconds}s)")

        try:
            while True:
                print(f"📡 [Scanner] Fetching order books for {', '.join(self._symbols)}...")
                self.run()
                time.sleep(interval_seconds)
        except KeyboardInterrupt:
            print("\n⏹️  [Scanner] Stopped")
