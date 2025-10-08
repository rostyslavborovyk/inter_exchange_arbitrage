"""Main entry point for the arbitrage scanner."""
import signal
import sys
import threading

from arbitrage_mk3.repository import PlaybookRepository
from arbitrage_mk3.scanner import Scanner
from arbitrage_mk3.strategist import Strategist


def main(
    symbols: list[str] | None = None,
    scan_interval: int = 5,
    strategy_interval: int = 5,
    min_spread_threshold: float = 0,
    min_volume_usdt: float = 0.1,
):
    """
    Run the arbitrage scanner and strategist in parallel threads.

    Args:
        symbols: List of symbols to monitor (default: ["XION"])
        scan_interval: Scanner update interval in seconds (default: 5)
        strategy_interval: Strategist analysis interval in seconds (default: 10)
        min_spread_threshold: Minimum spread % for profitable opportunities (default: 0.5%)
        min_volume_usdt: Minimum volume in USDT (default: $100)
    """
    if symbols is None:
        symbols = [
            "TON",
            "TRUMP",
            "UNI",
            "VIRTUAL",
            "WIF",
            "WLD",
            "XION",
            "XLM",
            "XPL",
            "XRP",
            "ZIG",
            # "ETH"
        ]

    print("=" * 70)
    print("🚀 ARBITRAGE MK3 - Parallel Scanner & Strategist")
    print("=" * 70)
    print(f"📊 Monitoring symbols: {', '.join(symbols)}")
    print(f"⏱️  Scanner interval: {scan_interval}s")
    print(f"⏱️  Strategist interval: {strategy_interval}s")
    print(f"📈 Min spread threshold: {min_spread_threshold}%")
    print(f"💰 Min volume: ${min_volume_usdt} USDT")
    print("=" * 70)
    print()

    # Initialize shared repository
    playbook_repo = PlaybookRepository()

    # Create scanner and strategist
    scanner = Scanner(symbols, playbook_repo)
    strategist = Strategist(
        playbook_repo,
        min_spread_threshold=min_spread_threshold,
        min_volume_usdt=min_volume_usdt,
    )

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
        args=(scan_interval,),
        name="Scanner",
        daemon=True,
    )

    strategist_thread = threading.Thread(
        target=strategist.run_continuous,
        args=(strategy_interval,),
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
    main()
