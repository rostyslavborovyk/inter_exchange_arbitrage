"""Scanner for monitoring arbitrage opportunities."""
import asyncio
import datetime
import gzip
import json
import uuid
from dataclasses import dataclass

import websockets

from arbitrage_mk3.config import settings
from arbitrage_mk3.exchanges import CustomExchangeAsync
from arbitrage_mk3.models import OrderBookCollection, Playbook, OrderBook
from arbitrage_mk3.playbook import PlaybookRepository
from arbitrage_mk3.timeseries_repository import TimeseriesRepository


@dataclass
class OrderBookUpdate:
    """Message structure for order book updates in the queue."""
    exchange_id: str
    symbol: str
    order_book: OrderBook
    timestamp: datetime.datetime


class Scanner:
    """Scans exchanges for arbitrage opportunities and stores playbooks."""

    def __init__(self, playbook_repo: PlaybookRepository, timeseries_repo: TimeseriesRepository, 
                 exchanges: list[CustomExchangeAsync]):
        """Initialize the scanner with a list of async exchanges."""
        self._symbols = settings.SCANNER_SYMBOLS
        self._exchanges = exchanges
        self._playbook_repo = playbook_repo
        self._timeseries_repo = timeseries_repo
        self._order_book_queue: asyncio.Queue[OrderBookUpdate] = asyncio.Queue()
        self._shutdown_event = asyncio.Event()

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

    async def _queue_consumer(self) -> None:
        """
        Consumer coroutine that reads order book updates from the queue and stores them to Redis.
        This runs continuously until shutdown is requested.
        """
        print("🔄 [Queue Consumer] Started")
        total_updates = 0

        while not self._shutdown_event.is_set():
            try:
                # Wait for an order book update with a timeout to allow checking shutdown
                try:
                    update = await asyncio.wait_for(
                        self._order_book_queue.get(), 
                        timeout=1.0
                    )
                except asyncio.TimeoutError:
                    continue
                
                # Process the order book update
                await self._process_order_book_update(update)
                total_updates += 1
                if total_updates % 50 == 0:
                    print(
                        f"Queue stats: size - {self._order_book_queue.qsize()}, "
                        f"total updates - {total_updates}"
                    )

                # Mark task as done
                self._order_book_queue.task_done()
                
            except Exception as e:
                print(f"❌ [Queue Consumer] Error processing update: {e}")
                continue
        
        print("⏹️  [Queue Consumer] Stopped")

    async def _process_order_book_update(self, update: OrderBookUpdate) -> None:
        """
        Process a single order book update and store it as timeseries data.
        Also ensures a basic playbook exists for the symbol.
        """
        symbol = update.symbol
        exchange_id = update.exchange_id
        order_book = update.order_book
        
        # Extract orderbook metrics
        highest_bid = order_book.bids[0][0] if order_book.bids else 0.0
        bid_size = order_book.bids[0][1] if order_book.bids else 0.0
        lowest_ask = order_book.asks[0][0] if order_book.asks else 0.0
        ask_size = order_book.asks[0][1] if order_book.asks else 0.0
        
        # Convert timestamp to float
        timestamp = float(order_book.timestamp) / 1000.0 if order_book.timestamp else datetime.datetime.now().timestamp()
        
        # Store orderbook data as timeseries
        self._timeseries_repo.store_orderbook_data(
            exchange=exchange_id,
            symbol=symbol,
            timestamp=timestamp,
            highest_bid=highest_bid,
            bid_size=bid_size,
            lowest_ask=lowest_ask,
            ask_size=ask_size
        )
        
        # Ensure a basic playbook exists for the symbol (without orderbook data)
        existing_playbook = self._playbook_repo.get(symbol, enrich_with_timeseries=False)
        
        if not existing_playbook:
            # Create a new basic playbook
            playbook = Playbook(id=str(uuid.uuid4()), symbol=symbol)
            self._playbook_repo.store(playbook)

    async def run(self) -> None:
        """
        Fetches the order books from exchanges and stores them as timeseries data.
        Also ensures basic playbooks exist for all symbols.
        """
        order_books = await self.fetch_order_books()

        for symbol in self._symbols:
            # Store orderbook data as timeseries for each exchange
            for exchange in self._exchanges:
                if exchange.id in order_books.exchanges and symbol in order_books.exchanges[exchange.id]:
                    order_book = order_books.exchanges[exchange.id][symbol]
                    
                    # Extract orderbook metrics
                    highest_bid = order_book.bids[0][0] if order_book.bids else 0.0
                    bid_size = order_book.bids[0][1] if order_book.bids else 0.0
                    lowest_ask = order_book.asks[0][0] if order_book.asks else 0.0
                    ask_size = order_book.asks[0][1] if order_book.asks else 0.0
                    
                    # Convert timestamp to float
                    timestamp = float(order_book.timestamp) / 1000.0 if order_book.timestamp else datetime.datetime.now().timestamp()
                    
                    # Store orderbook data as timeseries
                    self._timeseries_repo.store_orderbook_data(
                        exchange=exchange.id,
                        symbol=symbol,
                        timestamp=timestamp,
                        highest_bid=highest_bid,
                        bid_size=bid_size,
                        lowest_ask=lowest_ask,
                        ask_size=ask_size
                    )
            
            # Ensure a basic playbook exists for the symbol
            existing_playbook = self._playbook_repo.get(symbol, enrich_with_timeseries=False)
            
            if not existing_playbook:
                # Create a new basic playbook
                playbook = Playbook(id=str(uuid.uuid4()), symbol=symbol)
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
                            
                            # Send order book update to queue instead of direct storage
                            update = OrderBookUpdate(
                                exchange_id=exchange.id,
                                symbol=symbol,
                                order_book=order_book,
                                timestamp=datetime.datetime.now()
                            )
                            
                            await self._order_book_queue.put(update)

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
        Uses a queue-based architecture where WebSocket handlers send data to a queue,
        and a separate consumer coroutine processes the queue and stores data to Redis.
        """
        exchange_names = ', '.join(exchange.id for exchange in self._exchanges)
        print(f"🚀 [Scanner WebSocket] Started")
        print(f"   Exchanges: {exchange_names}")
        print(f"   Symbols: {', '.join(self._symbols)}")
        
        # Create tasks for each exchange-symbol pair (producers)
        producer_tasks = []
        for exchange in self._exchanges:
            for symbol in self._symbols:
                task = asyncio.create_task(
                    self._handle_websocket_stream(exchange, symbol),
                    name=f"producer-{exchange.id}-{symbol}"
                )
                producer_tasks.append(task)
        
        # Create queue consumer task
        consumer_task = asyncio.create_task(
            self._queue_consumer(),
            name="queue-consumer"
        )
        
        # Combine all tasks
        all_tasks = producer_tasks + [consumer_task]
        
        try:
            # Run all tasks concurrently
            await asyncio.gather(*all_tasks)
        except KeyboardInterrupt:
            print("\n⏹️  [Scanner WebSocket] Stopped")
        finally:
            # Signal shutdown to consumer
            self._shutdown_event.set()
            
            # Cancel all tasks
            for task in all_tasks:
                task.cancel()
            await asyncio.gather(*all_tasks, return_exceptions=True)
            
            # Close all exchange connections
            await self.close()

    async def close(self) -> None:
        """Close all exchange connections."""
        tasks = [exchange.close() for exchange in self._exchanges]
        await asyncio.gather(*tasks, return_exceptions=True)
