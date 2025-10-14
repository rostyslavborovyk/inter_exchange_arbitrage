"""Scanner for monitoring arbitrage opportunities."""
import asyncio
import datetime
import uuid

from arbitrage_mk3.config import settings
from arbitrage_mk3.exchanges import CustomExchangeAsync
from arbitrage_mk3.models import OrderBookCollection, Playbook, PlaybookData
from arbitrage_mk3.repository import PlaybookRepository


class Scanner:
    """Scans exchanges for arbitrage opportunities and stores playbooks."""

    def __init__(self, playbook_repo: PlaybookRepository, exchanges: list[CustomExchangeAsync]):
        """Initialize the scanner with a list of async exchanges."""
        self._symbols = settings.SCANNER_SYMBOLS
        self._exchanges = exchanges
        self._playbook_repo = playbook_repo

    async def prewarm(self) -> None:
        """Prewarm the exchanges by fetching initial order books."""
        tasks = []
        for exchange in self._exchanges:
            for symbol in self._symbols:
                pair = exchange.get_pair(symbol)
                tasks.append(exchange.fetch_order_book(pair, 5))
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _fetch_exchange_order_books(self, exchange: CustomExchangeAsync) -> dict[str, dict]:
        """Fetch all order books for a single exchange in parallel."""
        tasks = []
        symbols_list = []
        
        for symbol in self._symbols:
            pair = exchange.get_pair(symbol)
            tasks.append(exchange.fetch_order_book(pair, 5))
            symbols_list.append(symbol)
        
        # Execute all symbol fetches for this exchange concurrently
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Process results for this exchange
        exchange_order_books = {}
        for symbol, result in zip(symbols_list, results):
            if isinstance(result, Exception):
                raise Exception(f"Exception when fetching {symbol} from {exchange.id}: {result}")
            exchange_order_books[symbol] = result
        
        return {exchange.id: exchange_order_books}

    async def fetch_order_books(self) -> OrderBookCollection:
        """
        Fetches order books from all symbols from all configured exchanges in parallel.
        Each exchange fetches all its symbols concurrently, and all exchanges run in parallel.
        Returns OrderBookCollection.
        """
        # Create tasks for each exchange (each will fetch all its symbols in parallel)
        exchange_tasks = [
            self._fetch_exchange_order_books(exchange) 
            for exchange in self._exchanges
        ]
        
        # Execute all exchange tasks concurrently
        exchange_results = await asyncio.gather(*exchange_tasks, return_exceptions=True)
        
        # Combine results from all exchanges
        all_order_books = {}
        for result in exchange_results:
            if isinstance(result, Exception):
                raise Exception(f"Exception when fetching exchange order books: {result}")
            all_order_books.update(result)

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
                exchange.id: order_books.exchanges[exchange.id][symbol]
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
        exchange_names = ', '.join(exchange.id for exchange in self._exchanges)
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
        tasks = [exchange.close() for exchange in self._exchanges]
        await asyncio.gather(*tasks, return_exceptions=True)
