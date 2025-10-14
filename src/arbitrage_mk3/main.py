"""Main entry point for the arbitrage scanner."""
import asyncio
import signal
import sys

from dependency_injector.wiring import Provide

from arbitrage_mk3.di import Container
from arbitrage_mk3.engine import Engine
from arbitrage_mk3.scanner import Scanner
from arbitrage_mk3.strategist import Strategist


async def main(
    scanner: Scanner = Provide[Container.scanner],
    strategist: Strategist = Provide[Container.strategist],
    engine: Engine = Provide[Container.engine],
) -> None:
    """
    Run the arbitrage flow asynchronously.
    """
    # Do initial scan before starting continuous mode
    print("📡 Performing initial scan...")
    try:
        await scanner.run()
        print("✅ Initial scan complete\n")
    except Exception as e:
        print(f"❌ Initial scan failed: {e}")
        print("Continuing with continuous mode...\n")

    # Setup signal handler for graceful shutdown
    def signal_handler(sig, frame):
        print("\n\n" + "=" * 70)
        print("⏹️  Shutdown signal received. Stopping...")
        print("=" * 70)
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Create tasks for continuous operation
    print("🔄 Starting parallel async tasks...\n")
    scanner_task = asyncio.create_task(scanner.run_continuous_websockets(), name="Scanner")
    # strategist_task = asyncio.create_task(strategist.run_continuous(), name="Strategist")
    #
    # # Keep main coroutine alive
    # print("✅ System running. Press Ctrl+C to stop.\n")
    #
    # Wait for both tasks to complete (they run indefinitely until interrupted)
    try:
        await asyncio.gather(
            *[
                scanner_task,
                # strategist_task,
            ])
    except KeyboardInterrupt:
        print("\n⏹️  Shutting down...")
        scanner_task.cancel()
        # strategist_task.cancel()

        # Wait for tasks to finish cleanup
        await asyncio.gather(
            *[
                scanner_task,
                # strategist_task,
            ], return_exceptions=True)


if __name__ == "__main__":
    container = Container()
    container.wire(modules=[__name__])

    asyncio.run(main())
