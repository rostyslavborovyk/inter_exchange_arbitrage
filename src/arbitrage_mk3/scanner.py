"""Scanner for monitoring arbitrage opportunities."""
import asyncio
import datetime
import uuid
import time

from arbitrage_mk3.config import settings
from arbitrage_mk3.models import ExchangeConfig, OrderBookCollection, Playbook, PlaybookData
from arbitrage_mk3.repository import PlaybookRepository


class Scanner:
    """Scans exchanges for arbitrage opportunities and stores playbooks."""

    def __init__(self, playbook_repo: PlaybookRepository, exchanges: list[ExchangeConfig]):
        """
        Initialize the scanner with a list of async exchanges.
        
        Args:
            playbook_repo: Repository for storing playbooks
            exchanges: List of ExchangeConfig instances
        """
        self._symbols = settings.SCANNER_SYMBOLS
        self._exchanges = exchanges
        self._playbook_repo = playbook_repo

    async def prewarm(self) -> None:
        """Prewarm the exchanges by fetching initial order books."""
        tasks = []
        for exchange_config in self._exchanges:
            for symbol in self._symbols:
                pair = exchange_config.get_pair(symbol)
                tasks.append(exchange_config.exchange_instance.fetch_order_book(pair, 5))
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def fetch_order_books(self) -> OrderBookCollection:
        """
        Fetches order books from all symbols from all configured exchanges using async.
        Returns OrderBookCollection.
        """
        all_order_books = {exchange.name: {} for exchange in self._exchanges}

        # Create all fetch tasks
        tasks = []
        task_metadata = []
        
        for exchange_config in self._exchanges:
            for symbol in self._symbols:
                pair = exchange_config.get_pair(symbol)
                task = exchange_config.exchange_instance.fetch_order_book(pair, 5)
                tasks.append(task)
                task_metadata.append((exchange_config.name, symbol))

        # Execute all tasks concurrently
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results
        for (exchange_name, symbol), result in zip(task_metadata, results):
            if isinstance(result, Exception):
                raise Exception(f"Exception when fetching {symbol} from {exchange_name}: {result}")
            all_order_books[exchange_name][symbol] = result

        return OrderBookCollection(exchanges=all_order_books)

    async def run(self) -> None:
        """
        Fetches the order books from exchanges and stores them as playbooks in redis.
        If a playbook already exists, preserves created_at and strategy, only updates order books and updated_at.
        """
        order_books = await self.fetch_order_books()

        now = datetime.datetime.now()

        for symbol in self._symbols:
            # Check if playbook already exists
            existing_playbook = self._playbook_repo.get(symbol)
            
            # Build exchange order books dict for this symbol
            symbol_order_books = {
                exchange.name: order_books.exchanges[exchange.name][symbol]
                for exchange in self._exchanges
            }
            
            if existing_playbook:
                # Preserve created_at and strategy from existing playbook
                playbook_data = PlaybookData(
                    exchanges=symbol_order_books,
                    created_at=existing_playbook.data.created_at,  # Preserve original
                    updated_at=now  # Update to current time
                )
                
                # Keep the existing strategy and execution state if present
                playbook = Playbook(
                    id=existing_playbook.id,
                    symbol=symbol,
                    data=playbook_data,
                    strategy=existing_playbook.strategy,  # Preserve existing strategy
                    execution=existing_playbook.execution  # Preserve execution state
                )
            else:
                # New playbook - set both timestamps to now
                playbook_data = PlaybookData(
                    exchanges=symbol_order_books,
                    created_at=now,
                    updated_at=now
                )
                
                playbook = Playbook(id=str(uuid.uuid4()), symbol=symbol, data=playbook_data)
            
            self._playbook_repo.store(playbook)


    async def run_continuous(self) -> None:
        """Run scanner continuously at specified intervals."""
        exchange_names = ', '.join(exchange.name for exchange in self._exchanges)
        print(f"📡 [Scanner] Started (interval: {settings.SCANNER_SCAN_INTERVAL}s)")
        print(f"   Exchanges: {exchange_names}")
        print(f"   Symbols: {', '.join(self._symbols)}")

        try:
            while True:
                print(f"📡 [Scanner] Fetching order books...")
                await self.run()
                await asyncio.sleep(settings.SCANNER_SCAN_INTERVAL)
        except KeyboardInterrupt:
            print("\n⏹️  [Scanner] Stopped")
        finally:
            # Close all exchange connections
            await self.close()
    
    async def close(self) -> None:
        """Close all exchange connections."""
        tasks = [exchange.exchange_instance.close() for exchange in self._exchanges]
        await asyncio.gather(*tasks, return_exceptions=True)
