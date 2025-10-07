"""
Main arbitrage bot orchestration.
"""
import asyncio
import logging
import signal
from typing import Optional
from .config import BotConfig
from .exchange import ExchangeConnector, ExchangePair
from .orderbook_monitor import OrderbookMonitor
from .strategy import ArbitrageStrategy

logger = logging.getLogger(__name__)


class ArbitrageBot:
    """Main arbitrage bot that orchestrates all components."""
    
    def __init__(self, config: BotConfig):
        """Initialize the arbitrage bot.
        
        Args:
            config: Bot configuration
        """
        self.config = config
        self.running = False
        self.shutdown_requested = False
        
        # Initialize components
        self.htx_connector: Optional[ExchangeConnector] = None
        self.bybit_connector: Optional[ExchangeConnector] = None
        self.exchange_pair: Optional[ExchangePair] = None
        self.monitor: Optional[OrderbookMonitor] = None
        self.strategy: Optional[ArbitrageStrategy] = None
        
        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals."""
        logger.info(f"Received signal {signum}, initiating shutdown...")
        self.shutdown_requested = True
    
    async def initialize(self):
        """Initialize all bot components."""
        logger.info("Initializing arbitrage bot...")
        
        try:
            # Validate configuration
            self.config.validate()
            
            # Log configuration
            logger.info(f"HTX Exchange: {self.config.htx.symbol}")
            logger.info(f"Bybit Exchange: {self.config.bybit.symbol}")
            logger.info(f"Minimum spread: {self.config.arbitrage.min_spread_percent}%")
            logger.info(f"Max position size: ${self.config.arbitrage.max_position_size_usd}")
            logger.info(f"Update interval: {self.config.arbitrage.update_interval}s")
            logger.info(f"Dry run mode: {self.config.arbitrage.dry_run}")
            
            if self.config.arbitrage.dry_run:
                logger.warning("⚠️  RUNNING IN DRY RUN MODE - NO ACTUAL TRADES WILL BE EXECUTED")
            else:
                logger.warning("🚨 LIVE TRADING MODE - REAL TRADES WILL BE EXECUTED")
            
            # Initialize exchange connectors
            logger.info("Connecting to HTX exchange...")
            self.htx_connector = ExchangeConnector(self.config.htx)
            
            logger.info("Connecting to Bybit exchange...")
            self.bybit_connector = ExchangeConnector(self.config.bybit)
            
            # Create exchange pair
            self.exchange_pair = ExchangePair(self.htx_connector, self.bybit_connector)
            
            # Initialize orderbook monitor
            self.monitor = OrderbookMonitor(
                min_spread_percent=self.config.arbitrage.min_spread_percent
            )
            
            # Initialize strategy
            self.strategy = ArbitrageStrategy(
                exchange1=self.htx_connector,
                exchange2=self.bybit_connector,
                config=self.config.arbitrage
            )
            
            logger.info("✅ Bot initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize bot: {e}")
            raise
    
    async def run_monitoring_loop(self):
        """Main monitoring loop that checks for arbitrage opportunities."""
        logger.info("Starting monitoring loop...")
        
        iteration = 0
        
        while self.running and not self.shutdown_requested:
            try:
                iteration += 1
                logger.info(f"\n{'='*80}")
                logger.info(f"Iteration #{iteration}")
                logger.info(f"{'='*80}")
                
                # Fetch orderbooks from both exchanges
                htx_orderbook, bybit_orderbook = await self.exchange_pair.fetch_both_orderbooks(
                    limit=self.config.arbitrage.orderbook_depth
                )
                
                if not htx_orderbook or not bybit_orderbook:
                    logger.warning("Failed to fetch orderbooks, retrying...")
                    await asyncio.sleep(self.config.arbitrage.update_interval)
                    continue
                
                # Check for arbitrage opportunity
                opportunity = self.monitor.detect_opportunity(
                    orderbook1=htx_orderbook,
                    orderbook2=bybit_orderbook,
                    exchange1_name=self.config.htx.name,
                    exchange2_name=self.config.bybit.name,
                    exchange1_symbol=self.config.htx.symbol,
                    exchange2_symbol=self.config.bybit.symbol
                )
                
                # Execute arbitrage if opportunity detected and no active position
                if opportunity and not self.strategy.active_position:
                    logger.info(f"🎯 Arbitrage opportunity detected! Spread: {opportunity.spread_percent:.4f}%")
                    success = await self.strategy.execute_arbitrage(opportunity)
                    
                    if success:
                        logger.info("✅ Arbitrage executed successfully")
                    else:
                        logger.warning("⚠️  Failed to execute arbitrage")
                
                # Check if we need to exit an active position
                if self.strategy.active_position:
                    should_exit = await self.strategy.check_exit_conditions()
                    if should_exit:
                        logger.info("Exit conditions met, closing position...")
                        await self.strategy.close_position()
                
                # Wait before next iteration
                logger.info(f"Waiting {self.config.arbitrage.update_interval}s until next check...")
                await asyncio.sleep(self.config.arbitrage.update_interval)
                
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}", exc_info=True)
                await asyncio.sleep(self.config.arbitrage.update_interval)
        
        logger.info("Monitoring loop stopped")
    
    async def start(self):
        """Start the arbitrage bot."""
        logger.info("Starting arbitrage bot...")
        
        try:
            await self.initialize()
            self.running = True
            await self.run_monitoring_loop()
        except Exception as e:
            logger.error(f"Bot error: {e}", exc_info=True)
        finally:
            await self.shutdown()
    
    async def shutdown(self):
        """Shutdown the bot gracefully."""
        logger.info("Shutting down bot...")
        
        self.running = False
        
        # Close any active positions
        if self.strategy and self.strategy.active_position:
            logger.info("Closing active position before shutdown...")
            await self.strategy.close_position()
        
        # Close exchange connections
        if self.exchange_pair:
            await self.exchange_pair.close_both()
        
        logger.info("✅ Bot shutdown complete")


def setup_logging(level=logging.INFO):
    """Setup logging configuration."""
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Reduce ccxt logging verbosity
    logging.getLogger('ccxt').setLevel(logging.WARNING)

