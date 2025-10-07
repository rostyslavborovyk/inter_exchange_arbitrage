"""
Main entry point for the arbitrage bot.
"""
import asyncio
from .bot import ArbitrageBot, setup_logging
from .config import BotConfig


async def main():
    """Main function to run the arbitrage bot."""
    # Setup logging
    setup_logging()
    
    # Load configuration
    config = BotConfig()
    
    # Create and start bot
    bot = ArbitrageBot(config)
    await bot.start()


def run():
    """Entry point for console script."""
    asyncio.run(main())


if __name__ == "__main__":
    run()

