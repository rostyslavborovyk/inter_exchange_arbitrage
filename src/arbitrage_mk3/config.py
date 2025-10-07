"""
Configuration module for the arbitrage trading bot.
"""
import os
from dataclasses import dataclass
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


@dataclass
class ExchangeConfig:
    """Configuration for a single exchange."""
    name: str
    symbol: str
    api_key: str = ""
    api_secret: str = ""
    testnet: bool = True


@dataclass
class ArbitrageConfig:
    """Configuration for arbitrage strategy."""
    # Minimum spread percentage to trigger arbitrage (e.g., 0.5 for 0.5%)
    min_spread_percent: float = 0.5
    
    # Maximum position size in USD
    max_position_size_usd: float = 100.0
    
    # Order book depth to analyze (number of levels)
    orderbook_depth: int = 10
    
    # Update interval in seconds
    update_interval: float = 5.0
    
    # Stop loss percentage
    stop_loss_percent: float = 2.0
    
    # Take profit percentage
    take_profit_percent: float = 1.0
    
    # Enable dry run mode (no actual trading)
    dry_run: bool = True


class BotConfig:
    """Main configuration for the arbitrage bot."""
    
    def __init__(self):
        # HTX (Huobi) configuration
        self.htx = ExchangeConfig(
            name="htx",
            symbol="XION/USDT",
            api_key=os.getenv("HTX_API_KEY", ""),
            api_secret=os.getenv("HTX_API_SECRET", ""),
            testnet=os.getenv("HTX_TESTNET", "true").lower() == "true"
        )
        
        # Bybit configuration
        self.bybit = ExchangeConfig(
            name="bybit",
            symbol="XION/USDC",
            api_key=os.getenv("BYBIT_API_KEY", ""),
            api_secret=os.getenv("BYBIT_API_SECRET", ""),
            testnet=os.getenv("BYBIT_TESTNET", "true").lower() == "true"
        )
        
        # Arbitrage strategy configuration
        self.arbitrage = ArbitrageConfig(
            min_spread_percent=float(os.getenv("MIN_SPREAD_PERCENT", "0.5")),
            max_position_size_usd=float(os.getenv("MAX_POSITION_SIZE_USD", "100.0")),
            orderbook_depth=int(os.getenv("ORDERBOOK_DEPTH", "10")),
            update_interval=float(os.getenv("UPDATE_INTERVAL", "5.0")),
            stop_loss_percent=float(os.getenv("STOP_LOSS_PERCENT", "2.0")),
            take_profit_percent=float(os.getenv("TAKE_PROFIT_PERCENT", "1.0")),
            dry_run=os.getenv("DRY_RUN", "true").lower() == "true"
        )
    
    def validate(self) -> bool:
        """Validate the configuration."""
        if not self.arbitrage.dry_run:
            if not self.htx.api_key or not self.htx.api_secret:
                raise ValueError("HTX API credentials are required for live trading")
            if not self.bybit.api_key or not self.bybit.api_secret:
                raise ValueError("Bybit API credentials are required for live trading")
        
        if self.arbitrage.min_spread_percent <= 0:
            raise ValueError("Minimum spread percent must be positive")
        
        if self.arbitrage.max_position_size_usd <= 0:
            raise ValueError("Maximum position size must be positive")
        
        return True

