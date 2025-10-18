"""Example script demonstrating how to use the real-time dashboard."""
import asyncio
import sys
from pathlib import Path


# Add the src directory to the path so we can import our modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from arbitrage_mk3.dashboard import create_dashboard
from arbitrage_mk3.playbook import PlaybookRepository
from arbitrage_mk3.timeseries_repository import TimeseriesRepository


async def main():
    """Example usage of the real-time dashboard."""
    print("🚀 Real-time Arbitrage Dashboard Example")
    print("=" * 50)

    # Initialize repositories (adjust connection details as needed)
    playbook_repo = PlaybookRepository(host="localhost", port=6379, db=0)
    timeseries_repo = TimeseriesRepository(host="localhost", port=6379, db=0)

    # Create dashboard for BTC monitoring
    symbol = "BTC"
    exchanges = ["binance", "htx"]  # Adjust based on your available exchanges

    dashboard = create_dashboard(
    # dashboard = create_advanced_dashboard(
        symbol=symbol,
        exchanges=exchanges,
        playbook_repo=playbook_repo,
        timeseries_repo=timeseries_repo,
        update_interval_ms=100,  # Update every
        price_range=(106700, 107000),  # Show prices between
        time_window_minutes=1  # Show only last n minute of data
    )

    try:
        # Start the dashboard
        dashboard.start()

        # The dashboard will run until the user closes the window
        # or presses Ctrl+C
        print(f"\n📊 Dashboard is running for {symbol.upper()}")
        print("🖱️  Hover over the plots to see detailed data")
        print("❌ Close the window or press Ctrl+C to stop")

        # Keep the script running
        while True:
            await asyncio.sleep(1)

    except KeyboardInterrupt:
        print("\n🛑 Stopping dashboard...")
        dashboard.stop()
    except Exception as e:
        print(f"❌ Error: {e}")
        dashboard.stop()
        raise


if __name__ == '__main__':
    asyncio.run(main())
