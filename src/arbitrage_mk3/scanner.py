"""Scanner for monitoring arbitrage opportunities."""
import datetime
import uuid
import concurrent.futures

from arbitrage_mk3.config import settings
from arbitrage_mk3.exchanges import CustomBYBIT, CustomHTX
from arbitrage_mk3.models import OrderBookCollection, Playbook, PlaybookData
from arbitrage_mk3.repository import PlaybookRepository


class Scanner:
    """Scans exchanges for arbitrage opportunities and stores playbooks."""

    def __init__(self, playbook_repo: PlaybookRepository, htx_exchange: CustomHTX, bybit_exchange: CustomBYBIT):
        self._symbols = settings.SCANNER_SYMBOLS
        self._htx_exchange = htx_exchange
        self._bybit_exchange = bybit_exchange

        self._playbook_repo = playbook_repo

    def prewarm(self) -> None:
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

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            for exchange, order_books, den in [(self._htx_exchange, htx_order_books, "USDT"), (self._bybit_exchange, bybit_order_books, "USDC")]:
                futures = {
                    executor.submit(exchange.fetch_order_book, f"{symbol}/{den}", 5): symbol
                    for symbol in self._symbols
                }

                for future in concurrent.futures.as_completed(futures):
                    symbol = futures[future]
                    try:
                        result = future.result()
                        order_books[symbol] = result
                    except Exception as e:
                        raise Exception(f"Exception when fetching {symbol}: {e}")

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
                
                # Keep the existing strategy and execution state if present
                playbook = Playbook(
                    id=existing_playbook.id,
                    symbol=symbol,
                    data=playbook_data,
                    strategy=existing_playbook.strategy,  # Preserve existing strategy
                    execution_status=existing_playbook.execution_status,  # Preserve execution status
                    execution_started_at=existing_playbook.execution_started_at,
                    execution_completed_at=existing_playbook.execution_completed_at,
                    execution_error=existing_playbook.execution_error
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


    def run_continuous(self) -> None:
        """
        Run scanner continuously at specified intervals.

        Args:
            interval_seconds: Time between iterations in seconds
        """
        import time

        print(f"📡 [Scanner] Started (interval: {settings.SCANNER_SCAN_INTERVAL}s)")

        try:
            while True:
                print(f"📡 [Scanner] Fetching order books for {', '.join(self._symbols)}...")
                self.run()
                time.sleep(settings.SCANNER_SCAN_INTERVAL)
        except KeyboardInterrupt:
            print("\n⏹️  [Scanner] Stopped")
