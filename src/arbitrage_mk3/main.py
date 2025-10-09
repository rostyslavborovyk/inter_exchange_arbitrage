"""Main entry point for the arbitrage scanner."""
import signal
import sys
import threading

from dependency_injector.wiring import Provide

from arbitrage_mk3.di import Container
from arbitrage_mk3.engine import Engine
from arbitrage_mk3.scanner import Scanner
from arbitrage_mk3.strategist import Strategist


def main(
    scanner: Scanner = Provide[Container.scanner],
    strategist: Strategist = Provide[Container.strategist],
    engine: Engine = Provide[Container.engine],
) -> None:
    """
    Run the arbitrage scanner and strategist in parallel threads.

    Args:
        symbols: List of symbols to monitor (default: ["XION"])
        scan_interval: Scanner update interval in seconds (default: 5)
        strategy_interval: Strategist analysis interval in seconds (default: 10)
        min_spread_threshold: Minimum spread % for profitable opportunities (default: 0.5%)
        min_volume_usdt: Minimum volume in USDT (default: $100)
    """
    scanner.fetch_order_books()
    # Do initial scan before starting threads
    print("📡 Performing initial scan...")
    try:
        scanner.run()
        print("✅ Initial scan complete\n")
    except Exception as e:
        print(f"❌ Initial scan failed: {e}")
        print("Continuing with continuous mode...\n")

    # Create daemon threads for continuous operation
    scanner_thread = threading.Thread(
        target=scanner.run_continuous,
        name="Scanner",
        daemon=True,
    )

    strategist_thread = threading.Thread(
        target=strategist.run_continuous,
        name="Strategist",
        daemon=True,
    )

    # Start both threads
    print("🔄 Starting parallel threads...\n")
    scanner_thread.start()
    strategist_thread.start()

    scanner_thread.join()
    strategist_thread.join()

    # Setup signal handler for graceful shutdown
    def signal_handler(sig, frame):
        print("\n\n" + "=" * 70)
        print("⏹️  Shutdown signal received. Stopping threads...")
        print("=" * 70)
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Keep main thread alive and monitor thread health
    print("✅ System running. Press Ctrl+C to stop.\n")


if __name__ == "__main__":
    container = Container()
    container.wire(modules=[__name__])

    main()
