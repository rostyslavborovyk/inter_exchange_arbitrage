#!/usr/bin/env python3
"""
Arbitrage Executor - Executes trading orders based on Redis signals.
Listens to arbitrage signals and executes buy/sell orders on HTX and Binance exchanges.
"""

import asyncio
import json
import logging
from datetime import datetime, UTC
from typing import Dict, Any

import redis
from ccxt.async_support import htx, binance

from arbitrage_mk3.core.config import settings
from arbitrage_mk3.market_data.exchanges import CustomHTXAsync, CustomBinanceAsync, CustomExchangeAsync

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class ArbitrageExecutor:
    """Executes arbitrage trades based on Redis signals."""
    
    def __init__(self):
        """Initialize the executor with Redis and exchange connections."""
        # Redis client
        self.redis_client = redis.asyncio.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=settings.REDIS_DB,
            password=settings.REDIS_PASSWORD if settings.REDIS_PASSWORD else None,
            decode_responses=True
        )
        
        # Exchange instances
        self.exchanges: Dict[str, CustomExchangeAsync] = {}
        self.symbol = "BTC"  # Default symbol
        self.order_amount = 0.001  # Small amount for testing (0.001 BTC)
        
    async def initialize_exchanges(self):
        """Initialize exchange connections with API credentials."""
        try:
            # Initialize HTX exchange
            if settings.HTX_ACCESS_KEY and settings.HTX_SECRET_KEY:
                self.exchanges['htx'] = CustomHTXAsync({
                    'apiKey': settings.HTX_ACCESS_KEY,
                    'secret': settings.HTX_SECRET_KEY,
                    'sandbox': False,  # Set to True for testing
                    'enableRateLimit': True,
                    'options': {
                        'defaultType': 'spot',  # Use spot trading
                    }
                })
                logger.info("✅ HTX exchange initialized")
            else:
                logger.warning("⚠️ HTX credentials not provided")
            
            # Initialize Binance exchange
            if settings.BINANCE_API_KEY and settings.BINANCE_SECRET_KEY:
                self.exchanges['binance'] = CustomBinanceAsync({
                    'apiKey': settings.BINANCE_API_KEY,
                    'secret': settings.BINANCE_SECRET_KEY,
                    'sandbox': False,  # Set to True for testing
                    'enableRateLimit': True,
                    'options': {
                        'defaultType': 'spot',  # Use spot trading
                    }
                })
                logger.info("✅ Binance exchange initialized")
            else:
                logger.warning("⚠️ Binance credentials not provided")
                
        except Exception as e:
            logger.error(f"❌ Failed to initialize exchanges: {e}")
            raise
    
    async def get_account_balance(self, exchange_name: str, currency: str = "USDT") -> float:
        """Get account balance for a specific currency."""
        try:
            exchange = self.exchanges.get(exchange_name)
            if not exchange:
                logger.error(f"Exchange {exchange_name} not available")
                return 0.0
            
            balance = await exchange.fetch_balance()
            return balance.get(currency, {}).get('free', 0.0)
        except Exception as e:
            logger.error(f"Failed to get {currency} balance from {exchange_name}: {e}")
            return 0.0
    
    async def get_current_price(self, exchange_name: str, symbol: str) -> float:
        """Get current price for a symbol on an exchange."""
        try:
            exchange = self.exchanges.get(exchange_name)
            if not exchange:
                logger.error(f"Exchange {exchange_name} not available")
                return 0.0
            
            ticker = await exchange.fetch_ticker(f"{symbol}/USDT")
            return ticker['last'] or ticker['bid'] or ticker['ask'] or 0.0
        except Exception as e:
            logger.error(f"Failed to get price for {symbol} from {exchange_name}: {e}")
            return 0.0
    
    async def place_order(self, exchange_name: str, side: str, symbol: str, amount: float, price: float = None) -> Dict[str, Any]:
        """Place an order on the specified exchange."""
        return {"type": "test", "id": 42, "status": "success"}
        try:
            exchange = self.exchanges.get(exchange_name)
            if not exchange:
                raise ValueError(f"Exchange {exchange_name} not available")
            
            pair = f"{symbol}/USDT"
            
            # Check balance before placing order
            if side == 'buy':
                usdt_balance = await self.get_account_balance(exchange_name, 'USDT')
                required_usdt = amount * (price or await self.get_current_price(exchange_name, symbol))
                if usdt_balance < required_usdt:
                    raise ValueError(f"Insufficient USDT balance: {usdt_balance:.2f} < {required_usdt:.2f}")
            else:  # sell
                btc_balance = await self.get_account_balance(exchange_name, symbol)
                if btc_balance < amount:
                    raise ValueError(f"Insufficient {symbol} balance: {btc_balance:.6f} < {amount:.6f}")
            
            # Place market order for immediate execution
            order_params = {
                'symbol': pair,
                'type': 'market',
                'side': side,
                'amount': amount,
            }
            
            logger.info(f"📤 Placing {side} order on {exchange_name}: {amount} {symbol} @ {pair}")
            order = await exchange.create_order(**order_params)
            
            logger.info(f"✅ Order placed successfully: {order['id']}")
            return order
            
        except Exception as e:
            logger.error(f"❌ Failed to place {side} order on {exchange_name}: {e}")
            raise
    
    async def execute_arbitrage_signal(self, signal_data: Dict[str, Any]):
        """Execute an arbitrage trade based on the signal."""
        try:
            buy_exchange = signal_data['buy_exchange']
            sell_exchange = signal_data['sell_exchange']
            
            logger.info(f"🎯 Executing arbitrage signal:")
            logger.info(f"   Buy on: {buy_exchange}")
            logger.info(f"   Sell on: {sell_exchange}")
            logger.info(f"   Amount: {self.order_amount} {self.symbol}")
            
            # Get current prices
            # buy_price = await self.get_current_price(buy_exchange, self.symbol)
            # sell_price = await self.get_current_price(sell_exchange, self.symbol)
            
            # logger.info(f"   Buy price ({buy_exchange}): ${buy_price:.2f}")
            # logger.info(f"   Sell price ({sell_exchange}): ${sell_price:.2f}")
            # logger.info(f"   Potential profit: ${(sell_price - buy_price) * self.order_amount:.2f}")
            
            # Execute buy order
            logger.info(f"🛒 Executing buy order on {buy_exchange}...")
            buy_order = await self.place_order(buy_exchange, 'buy', self.symbol, self.order_amount)
            
            # Small delay to ensure order execution
            await asyncio.sleep(1)
            
            # Execute sell order
            logger.info(f"💰 Executing sell order on {sell_exchange}...")
            sell_order = await self.place_order(sell_exchange, 'sell', self.symbol, self.order_amount)
            
            # Log execution results
            logger.info(f"🎉 Arbitrage execution completed!")
            logger.info(f"   Buy order: {buy_order['id']} - Status: {buy_order['status']}")
            logger.info(f"   Sell order: {sell_order['id']} - Status: {sell_order['status']}")
            
            return {
                'success': True,
                'buy_order': buy_order,
                'sell_order': sell_order,
                # 'buy_price': buy_price,
                # 'sell_price': sell_price,
                # 'profit': (sell_price - buy_price) * self.order_amount
            }
            
        except Exception as e:
            logger.error(f"❌ Arbitrage execution failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def listen_for_signals(self):
        """Listen for arbitrage signals from Redis."""
        logger.info(f"🔊 Listening for signals on Redis channel: {settings.REDIS_SIGNAL_CHANNEL}")
        
        # Create pubsub object
        pubsub = self.redis_client.pubsub()
        await pubsub.subscribe(settings.REDIS_SIGNAL_CHANNEL)
        
        try:
            async for message in pubsub.listen():
                if message['type'] == 'message':
                    try:
                        signal_data = json.loads(message['data'])
                        logger.info(f"📡 Received signal: {signal_data}")
                        
                        # Execute the arbitrage trade
                        result = await self.execute_arbitrage_signal(signal_data)
                        
                        # Log result
                        if result['success']:
                            logger.info(f"✅ Trade executed successfully.")
                        else:
                            logger.error(f"❌ Trade failed: {result['error']}")
                            
                    except json.JSONDecodeError as e:
                        logger.error(f"Error parsing signal data: {e}")
                    except Exception as e:
                        logger.error(f"Error processing signal: {e}")
                        
        except KeyboardInterrupt:
            logger.info("👋 Stopping executor...")
        finally:
            pubsub.close()
    
    async def run(self):
        """Main execution loop."""
        logger.info("🚀 Starting Arbitrage Executor...")
        
        try:
            # Initialize exchanges
            await self.initialize_exchanges()
            
            # # Check balances
            # for exchange_name in self.exchanges.keys():
            #     usdt_balance = await self.get_account_balance(exchange_name, 'USDT')
            #     btc_balance = await self.get_account_balance(exchange_name, self.symbol)
            #     logger.info(f"💰 {exchange_name} balances: {usdt_balance:.2f} USDT, {btc_balance:.6f} {self.symbol}")
            #
            # Start listening for signals
            await self.listen_for_signals()
            
        except Exception as e:
            logger.error(f"❌ Executor failed: {e}")
        finally:
            # Close exchange connections
            for exchange in self.exchanges.values():
                await exchange.close()
            await self.redis_client.close()
            logger.info("👋 Executor stopped")


async def main():
    """Main entry point."""
    executor = ArbitrageExecutor()
    await executor.run()


if __name__ == '__main__':
    asyncio.run(main())
