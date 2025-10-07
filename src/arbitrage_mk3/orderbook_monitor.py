"""
Orderbook monitoring and analysis module.
"""
import logging
from typing import Dict, Optional, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class PriceData:
    """Price data from an orderbook."""
    best_bid: float  # Highest buy price
    best_ask: float  # Lowest sell price
    bid_volume: float  # Volume at best bid
    ask_volume: float  # Volume at best ask
    mid_price: float  # (best_bid + best_ask) / 2
    spread: float  # best_ask - best_bid
    spread_percent: float  # (spread / mid_price) * 100


@dataclass
class ArbitrageOpportunity:
    """Detected arbitrage opportunity."""
    exchange1_name: str
    exchange2_name: str
    exchange1_price: float
    exchange2_price: float
    spread_percent: float
    direction: str  # "buy_ex1_sell_ex2" or "buy_ex2_sell_ex1"
    potential_profit_percent: float
    exchange1_symbol: str
    exchange2_symbol: str


class OrderbookMonitor:
    """Monitor and analyze orderbooks for arbitrage opportunities."""
    
    def __init__(self, min_spread_percent: float):
        """Initialize orderbook monitor.
        
        Args:
            min_spread_percent: Minimum spread percentage to trigger arbitrage
        """
        self.min_spread_percent = min_spread_percent
    
    def extract_price_data(self, orderbook: Dict) -> Optional[PriceData]:
        """Extract key price data from orderbook.
        
        Args:
            orderbook: Orderbook data from exchange
            
        Returns:
            PriceData object or None if invalid orderbook
        """
        try:
            if not orderbook or 'bids' not in orderbook or 'asks' not in orderbook:
                logger.warning("Invalid orderbook structure")
                return None
            
            bids = orderbook['bids']
            asks = orderbook['asks']
            
            if not bids or not asks:
                logger.warning("Empty bids or asks in orderbook")
                return None
            
            # Best bid is the highest buy price (first in bids)
            best_bid = float(bids[0][0])
            bid_volume = float(bids[0][1])
            
            # Best ask is the lowest sell price (first in asks)
            best_ask = float(asks[0][0])
            ask_volume = float(asks[0][1])
            
            # Calculate derived values
            mid_price = (best_bid + best_ask) / 2
            spread = best_ask - best_bid
            spread_percent = (spread / mid_price) * 100 if mid_price > 0 else 0
            
            return PriceData(
                best_bid=best_bid,
                best_ask=best_ask,
                bid_volume=bid_volume,
                ask_volume=ask_volume,
                mid_price=mid_price,
                spread=spread,
                spread_percent=spread_percent
            )
        except (IndexError, KeyError, ValueError) as e:
            logger.error(f"Error extracting price data: {e}")
            return None
    
    def calculate_arbitrage_spread(
        self,
        price1: PriceData,
        price2: PriceData
    ) -> Tuple[float, str]:
        """Calculate the arbitrage spread between two exchanges.
        
        For arbitrage, we compare:
        - Buying on exchange 1 (at ask price) vs selling on exchange 2 (at bid price)
        - Buying on exchange 2 (at ask price) vs selling on exchange 1 (at bid price)
        
        Args:
            price1: Price data from exchange 1
            price2: Price data from exchange 2
            
        Returns:
            Tuple of (spread_percent, direction)
        """
        # Option 1: Buy on exchange 1, sell on exchange 2
        # We buy at exchange1's ask and sell at exchange2's bid
        profit1 = price2.best_bid - price1.best_ask
        spread1_percent = (profit1 / price1.best_ask) * 100 if price1.best_ask > 0 else 0
        
        # Option 2: Buy on exchange 2, sell on exchange 1
        # We buy at exchange2's ask and sell at exchange1's bid
        profit2 = price1.best_bid - price2.best_ask
        spread2_percent = (profit2 / price2.best_ask) * 100 if price2.best_ask > 0 else 0
        
        # Choose the direction with higher profit
        if spread1_percent > spread2_percent:
            return spread1_percent, "buy_ex1_sell_ex2"
        else:
            return spread2_percent, "buy_ex2_sell_ex1"
    
    def detect_opportunity(
        self,
        orderbook1: Dict,
        orderbook2: Dict,
        exchange1_name: str,
        exchange2_name: str,
        exchange1_symbol: str,
        exchange2_symbol: str
    ) -> Optional[ArbitrageOpportunity]:
        """Detect arbitrage opportunity between two orderbooks.
        
        Args:
            orderbook1: Orderbook from exchange 1
            orderbook2: Orderbook from exchange 2
            exchange1_name: Name of exchange 1
            exchange2_name: Name of exchange 2
            exchange1_symbol: Symbol on exchange 1
            exchange2_symbol: Symbol on exchange 2
            
        Returns:
            ArbitrageOpportunity if detected, None otherwise
        """
        # Extract price data
        price1 = self.extract_price_data(orderbook1)
        price2 = self.extract_price_data(orderbook2)
        
        if not price1 or not price2:
            logger.warning("Could not extract price data from orderbooks")
            return None
        
        # Log current prices
        logger.info(f"{exchange1_name} {exchange1_symbol}: "
                   f"Bid={price1.best_bid:.6f}, Ask={price1.best_ask:.6f}, "
                   f"Mid={price1.mid_price:.6f}")
        logger.info(f"{exchange2_name} {exchange2_symbol}: "
                   f"Bid={price2.best_bid:.6f}, Ask={price2.best_ask:.6f}, "
                   f"Mid={price2.mid_price:.6f}")
        
        # Calculate arbitrage spread
        spread_percent, direction = self.calculate_arbitrage_spread(price1, price2)
        
        logger.info(f"Arbitrage spread: {spread_percent:.4f}% ({direction})")
        
        # Check if spread exceeds minimum threshold
        if spread_percent < self.min_spread_percent:
            logger.debug(f"Spread {spread_percent:.4f}% below minimum {self.min_spread_percent}%")
            return None
        
        # Determine prices based on direction
        if direction == "buy_ex1_sell_ex2":
            ex1_price = price1.best_ask
            ex2_price = price2.best_bid
        else:
            ex1_price = price1.best_bid
            ex2_price = price2.best_ask
        
        # Create opportunity object
        opportunity = ArbitrageOpportunity(
            exchange1_name=exchange1_name,
            exchange2_name=exchange2_name,
            exchange1_price=ex1_price,
            exchange2_price=ex2_price,
            spread_percent=spread_percent,
            direction=direction,
            potential_profit_percent=spread_percent,
            exchange1_symbol=exchange1_symbol,
            exchange2_symbol=exchange2_symbol
        )
        
        logger.info(f"🎯 ARBITRAGE OPPORTUNITY DETECTED: {spread_percent:.4f}% spread!")
        logger.info(f"Direction: {direction}")
        logger.info(f"{exchange1_name} price: {ex1_price:.6f}")
        logger.info(f"{exchange2_name} price: {ex2_price:.6f}")
        
        return opportunity

