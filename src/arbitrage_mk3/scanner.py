"""Scanner for monitoring arbitrage opportunities."""
import asyncio
import datetime
import gzip
import json
import uuid

import websockets

from arbitrage_mk3.config import settings
from arbitrage_mk3.exchanges import CustomExchangeAsync
from arbitrage_mk3.models import OrderBookCollection, Playbook, PlaybookData, OrderBook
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

    async def _handle_websocket_stream(self, exchange: CustomExchangeAsync, symbol: str) -> None:
        """
        Handle WebSocket stream for a single exchange-symbol pair.
        Continuously receives order book updates and stores them as playbooks.
        """
        adapter = exchange.websocket_adapter(symbol)
        
        while True:
            try:
                print(f"🔌 [{exchange.id}] Connecting to WebSocket for {symbol}...")
                async with websockets.connect(adapter.get_ws_url()) as ws:
                    print(f"✅ [{exchange.id}] Connected to {symbol}")
                    
                    # Subscribe to order book updates
                    sub_msg = adapter.get_subscription_message()
                    if sub_msg:  # Some exchanges (like Binance) don't need subscription
                        await ws.send(json.dumps(sub_msg))
                        print(f"📊 [{exchange.id}] Subscribed to {adapter.get_pair_name()}")
                    
                    # Handle incoming messages
                    async for message in ws:
                        try:
                            result = await adapter.handle_message(message)
                            
                            # Handle pings (None result signals ping)
                            if result is None:
                                # Check if it's a ping by looking at the original message
                                try:
                                    msg_data = json.loads(
                                        gzip.decompress(message).decode('utf-8') 
                                        if isinstance(message, bytes) and message[:2] == b'\x1f\x8b' 
                                        else message
                                    )
                                    if 'ping' in msg_data:
                                        await ws.send(json.dumps({'pong': msg_data['ping']}))
                                    elif msg_data.get('op') == 'ping':
                                        await ws.send(json.dumps({'op': 'pong'}))
                                except:
                                    pass
                                continue
                            
                            # Extract order book data
                            ts, bid, bid_size, ask, ask_size = result
                            
                            # Create order book from WebSocket data
                            # We only have best bid/ask, so create minimal order book
                            order_book = OrderBook(
                                symbol=symbol,
                                bids=[[bid, bid_size]] if bid is not None else [],
                                asks=[[ask, ask_size]] if ask is not None else [],
                                timestamp=int(ts * 1000),
                                datetime=datetime.datetime.fromtimestamp(ts).isoformat(),
                                nonce=None
                            )
                            
                            # Store as playbook
                            now = datetime.datetime.now()
                            existing_playbook = self._playbook_repo.get(symbol)
                            
                            if existing_playbook:
                                # Update existing playbook's order book for this exchange
                                symbol_order_books = existing_playbook.data.exchanges.copy()
                                symbol_order_books[exchange.id] = order_book
                                
                                playbook_data = PlaybookData(
                                    exchanges=symbol_order_books,
                                    created_at=existing_playbook.data.created_at,
                                    updated_at=now
                                )
                                
                                playbook = Playbook(
                                    id=existing_playbook.id,
                                    symbol=symbol,
                                    data=playbook_data,
                                    strategy=existing_playbook.strategy,
                                    execution=existing_playbook.execution
                                )
                            else:
                                # Create new playbook with this exchange's order book
                                playbook_data = PlaybookData(
                                    exchanges={exchange.id: order_book},
                                    created_at=now,
                                    updated_at=now
                                )
                                
                                playbook = Playbook(id=str(uuid.uuid4()), symbol=symbol, data=playbook_data)
                            
                            self._playbook_repo.store(playbook)
                        
                        except Exception as e:
                            print(f"⚠️  [{exchange.id}] Message processing error for {symbol}: {e}")
                            continue
            
            except websockets.exceptions.ConnectionClosed:
                print(f"⚠️  [{exchange.id}] Connection closed for {symbol}, reconnecting in 2s...")
                await asyncio.sleep(2)
            except Exception as e:
                print(f"❌ [{exchange.id}] Error for {symbol}: {e}, reconnecting in 2s...")
                await asyncio.sleep(2)

    async def run_continuous_websockets(self) -> None:
        """
        Run scanner continuously using WebSocket connections for real-time updates.
        Each exchange-symbol pair maintains its own WebSocket connection.
        """
        exchange_names = ', '.join(exchange.id for exchange in self._exchanges)
        print(f"🚀 [Scanner WebSocket] Started")
        print(f"   Exchanges: {exchange_names}")
        print(f"   Symbols: {', '.join(self._symbols)}")
        
        # Create tasks for each exchange-symbol pair
        tasks = []
        for exchange in self._exchanges:
            for symbol in self._symbols:
                task = asyncio.create_task(
                    self._handle_websocket_stream(exchange, symbol),
                    name=f"{exchange.id}-{symbol}"
                )
                tasks.append(task)
        
        try:
            # Run all WebSocket streams concurrently
            await asyncio.gather(*tasks)
        except KeyboardInterrupt:
            print("\n⏹️  [Scanner WebSocket] Stopped")
        finally:
            # Cancel all tasks
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            
            # Close all exchange connections
            await self.close()
    
    async def close(self) -> None:
        """Close all exchange connections."""
        tasks = [exchange.close() for exchange in self._exchanges]
        await asyncio.gather(*tasks, return_exceptions=True)
