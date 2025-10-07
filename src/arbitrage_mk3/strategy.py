"""
Arbitrage strategy execution module.
"""
import logging
from typing import Optional
from .orderbook_monitor import ArbitrageOpportunity
from .exchange import ExchangeConnector
from .config import ArbitrageConfig

logger = logging.getLogger(__name__)


class ArbitrageStrategy:
    """Execute arbitrage trading strategy."""
    
    def __init__(
        self,
        exchange1: ExchangeConnector,
        exchange2: ExchangeConnector,
        config: ArbitrageConfig
    ):
        """Initialize arbitrage strategy.
        
        Args:
            exchange1: First exchange connector
            exchange2: Second exchange connector
            config: Arbitrage configuration
        """
        self.exchange1 = exchange1
        self.exchange2 = exchange2
        self.config = config
        self.active_position = None
    
    async def execute_arbitrage(self, opportunity: ArbitrageOpportunity) -> bool:
        """Execute arbitrage trade based on detected opportunity.
        
        Strategy:
        - If price is higher on exchange 1: SHORT exchange 1 (sell), LONG exchange 2 (buy)
        - If price is higher on exchange 2: LONG exchange 1 (buy), SHORT exchange 2 (sell)
        
        Args:
            opportunity: Detected arbitrage opportunity
            
        Returns:
            True if trades executed successfully, False otherwise
        """
        logger.info("=" * 80)
        logger.info("EXECUTING ARBITRAGE STRATEGY")
        logger.info("=" * 80)
        
        # Calculate position size based on max position size in USD
        # For simplicity, we'll use the average price
        avg_price = (opportunity.exchange1_price + opportunity.exchange2_price) / 2
        position_size = self.config.max_position_size_usd / avg_price
        
        logger.info(f"Position size: {position_size:.6f} XION (${self.config.max_position_size_usd})")
        logger.info(f"Average price: ${avg_price:.6f}")
        logger.info(f"Expected profit: {opportunity.potential_profit_percent:.4f}%")
        
        # Determine which exchange to buy and which to sell
        if opportunity.direction == "buy_ex1_sell_ex2":
            # Buy on exchange 1 (LONG), Sell on exchange 2 (SHORT)
            buy_exchange = self.exchange1
            sell_exchange = self.exchange2
            buy_exchange_name = opportunity.exchange1_name
            sell_exchange_name = opportunity.exchange2_name
            logger.info(f"Strategy: LONG {buy_exchange_name}, SHORT {sell_exchange_name}")
        else:
            # Buy on exchange 2 (LONG), Sell on exchange 1 (SHORT)
            buy_exchange = self.exchange2
            sell_exchange = self.exchange1
            buy_exchange_name = opportunity.exchange2_name
            sell_exchange_name = opportunity.exchange1_name
            logger.info(f"Strategy: LONG {buy_exchange_name}, SHORT {sell_exchange_name}")
        
        try:
            # Execute buy order (LONG position)
            logger.info(f"Executing BUY order on {buy_exchange_name}...")
            buy_order = await buy_exchange.create_market_buy_order(
                position_size,
                dry_run=self.config.dry_run
            )
            
            if not buy_order:
                logger.error(f"Failed to create buy order on {buy_exchange_name}")
                return False
            
            logger.info(f"✅ Buy order executed on {buy_exchange_name}")
            
            # Execute sell order (SHORT position)
            logger.info(f"Executing SELL order on {sell_exchange_name}...")
            sell_order = await sell_exchange.create_market_sell_order(
                position_size,
                dry_run=self.config.dry_run
            )
            
            if not sell_order:
                logger.error(f"Failed to create sell order on {sell_exchange_name}")
                # TODO: In production, we should handle partial execution
                # and potentially reverse the buy order
                return False
            
            logger.info(f"✅ Sell order executed on {sell_exchange_name}")
            
            # Store active position for tracking
            self.active_position = {
                'buy_exchange': buy_exchange_name,
                'sell_exchange': sell_exchange_name,
                'position_size': position_size,
                'entry_spread': opportunity.spread_percent,
                'buy_price': opportunity.exchange1_price if buy_exchange == self.exchange1 else opportunity.exchange2_price,
                'sell_price': opportunity.exchange2_price if sell_exchange == self.exchange2 else opportunity.exchange1_price,
            }
            
            logger.info("=" * 80)
            logger.info("✅ ARBITRAGE TRADE EXECUTED SUCCESSFULLY")
            logger.info("=" * 80)
            
            return True
            
        except Exception as e:
            logger.error(f"Error executing arbitrage trade: {e}")
            return False
    
    async def check_exit_conditions(self) -> bool:
        """Check if we should exit the current position.
        
        Returns:
            True if position should be closed, False otherwise
        """
        if not self.active_position:
            return False
        
        # TODO: Implement exit logic based on:
        # - Spread convergence (spread becomes minimal or negative)
        # - Stop loss threshold
        # - Take profit threshold
        # - Time-based exit
        
        logger.info("Checking exit conditions...")
        # For now, we'll just log that we have an active position
        logger.info(f"Active position: {self.active_position}")
        
        return False
    
    async def close_position(self) -> bool:
        """Close the active arbitrage position.
        
        This involves:
        - Closing the LONG position (selling on the exchange we bought)
        - Closing the SHORT position (buying on the exchange we sold)
        
        Returns:
            True if position closed successfully, False otherwise
        """
        if not self.active_position:
            logger.warning("No active position to close")
            return False
        
        logger.info("=" * 80)
        logger.info("CLOSING ARBITRAGE POSITION")
        logger.info("=" * 80)
        
        try:
            # Close LONG position (sell where we bought)
            buy_exchange_name = self.active_position['buy_exchange']
            sell_exchange_name = self.active_position['sell_exchange']
            position_size = self.active_position['position_size']
            
            # Get exchange references
            close_long_exchange = self.exchange1 if buy_exchange_name == self.exchange1.config.name else self.exchange2
            close_short_exchange = self.exchange2 if sell_exchange_name == self.exchange2.config.name else self.exchange1
            
            logger.info(f"Closing LONG position on {buy_exchange_name}...")
            close_long_order = await close_long_exchange.create_market_sell_order(
                position_size,
                dry_run=self.config.dry_run
            )
            
            if not close_long_order:
                logger.error(f"Failed to close LONG position on {buy_exchange_name}")
                return False
            
            logger.info(f"Closing SHORT position on {sell_exchange_name}...")
            close_short_order = await close_short_exchange.create_market_buy_order(
                position_size,
                dry_run=self.config.dry_run
            )
            
            if not close_short_order:
                logger.error(f"Failed to close SHORT position on {sell_exchange_name}")
                return False
            
            logger.info("=" * 80)
            logger.info("✅ POSITION CLOSED SUCCESSFULLY")
            logger.info("=" * 80)
            
            # Clear active position
            self.active_position = None
            
            return True
            
        except Exception as e:
            logger.error(f"Error closing position: {e}")
            return False

