"""
Exchange connector module for interacting with cryptocurrency exchanges.
"""
import ccxt
import logging
from typing import Dict, Optional, Tuple
from .config import ExchangeConfig

logger = logging.getLogger(__name__)


class ExchangeConnector:
    """Wrapper for CCXT exchange connection."""
    
    def __init__(self, config: ExchangeConfig):
        """Initialize exchange connector.
        
        Args:
            config: Exchange configuration
        """
        self.config = config
        self.exchange = None
        self._initialize_exchange()
    
    def _initialize_exchange(self):
        """Initialize the CCXT exchange instance."""
        try:
            # Create exchange instance based on name
            exchange_class = getattr(ccxt, self.config.name)
            
            exchange_config = {
                'enableRateLimit': True,
            }
            
            # Add API credentials if provided
            if self.config.api_key and self.config.api_secret:
                exchange_config['apiKey'] = self.config.api_key
                exchange_config['secret'] = self.config.api_secret
            
            # Set testnet if applicable
            if self.config.testnet:
                exchange_config['options'] = {'defaultType': 'future'}
            
            self.exchange = exchange_class(exchange_config)
            
            logger.info(f"Initialized {self.config.name} exchange connector")
            
        except Exception as e:
            logger.error(f"Failed to initialize {self.config.name} exchange: {e}")
            raise
    
    async def fetch_orderbook(self, limit: int = 10) -> Optional[Dict]:
        """Fetch orderbook for the configured symbol.
        
        Args:
            limit: Number of orderbook levels to fetch
            
        Returns:
            Orderbook data or None if failed
        """
        try:
            orderbook = await self.exchange.fetch_order_book(
                self.config.symbol,
                limit=limit
            )
            return orderbook
        except Exception as e:
            logger.error(f"Failed to fetch orderbook from {self.config.name}: {e}")
            return None
    
    async def fetch_ticker(self) -> Optional[Dict]:
        """Fetch ticker data for the configured symbol.
        
        Returns:
            Ticker data or None if failed
        """
        try:
            ticker = await self.exchange.fetch_ticker(self.config.symbol)
            return ticker
        except Exception as e:
            logger.error(f"Failed to fetch ticker from {self.config.name}: {e}")
            return None
    
    async def fetch_balance(self) -> Optional[Dict]:
        """Fetch account balance.
        
        Returns:
            Balance data or None if failed
        """
        try:
            balance = await self.exchange.fetch_balance()
            return balance
        except Exception as e:
            logger.error(f"Failed to fetch balance from {self.config.name}: {e}")
            return None
    
    async def create_market_buy_order(self, amount: float, dry_run: bool = True) -> Optional[Dict]:
        """Create a market buy order (long position).
        
        Args:
            amount: Amount to buy
            dry_run: If True, don't execute the order
            
        Returns:
            Order data or None if failed
        """
        if dry_run:
            logger.info(f"[DRY RUN] Would create market buy order on {self.config.name}: "
                       f"{amount} {self.config.symbol}")
            return {"status": "dry_run", "side": "buy", "amount": amount}
        
        try:
            order = await self.exchange.create_market_buy_order(
                self.config.symbol,
                amount
            )
            logger.info(f"Created market buy order on {self.config.name}: {order}")
            return order
        except Exception as e:
            logger.error(f"Failed to create buy order on {self.config.name}: {e}")
            return None
    
    async def create_market_sell_order(self, amount: float, dry_run: bool = True) -> Optional[Dict]:
        """Create a market sell order (short position).
        
        Args:
            amount: Amount to sell
            dry_run: If True, don't execute the order
            
        Returns:
            Order data or None if failed
        """
        if dry_run:
            logger.info(f"[DRY RUN] Would create market sell order on {self.config.name}: "
                       f"{amount} {self.config.symbol}")
            return {"status": "dry_run", "side": "sell", "amount": amount}
        
        try:
            order = await self.exchange.create_market_sell_order(
                self.config.symbol,
                amount
            )
            logger.info(f"Created market sell order on {self.config.name}: {order}")
            return order
        except Exception as e:
            logger.error(f"Failed to create sell order on {self.config.name}: {e}")
            return None
    
    async def close(self):
        """Close the exchange connection."""
        if self.exchange:
            await self.exchange.close()
            logger.info(f"Closed {self.config.name} exchange connection")


class ExchangePair:
    """Manages a pair of exchanges for arbitrage trading."""
    
    def __init__(self, exchange1: ExchangeConnector, exchange2: ExchangeConnector):
        """Initialize exchange pair.
        
        Args:
            exchange1: First exchange connector
            exchange2: Second exchange connector
        """
        self.exchange1 = exchange1
        self.exchange2 = exchange2
    
    async def fetch_both_orderbooks(self, limit: int = 10) -> Tuple[Optional[Dict], Optional[Dict]]:
        """Fetch orderbooks from both exchanges.
        
        Args:
            limit: Number of orderbook levels to fetch
            
        Returns:
            Tuple of (orderbook1, orderbook2)
        """
        orderbook1 = await self.exchange1.fetch_orderbook(limit)
        orderbook2 = await self.exchange2.fetch_orderbook(limit)
        return orderbook1, orderbook2
    
    async def close_both(self):
        """Close both exchange connections."""
        await self.exchange1.close()
        await self.exchange2.close()

