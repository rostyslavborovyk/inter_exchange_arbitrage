"""Example script demonstrating how to use the real-time dashboard."""
import sys
from pathlib import Path

from dependency_injector.wiring import Provide

from arbitrage_mk3.core.di import Container

# Add the src directory to the path so we can import our modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from arbitrage_mk3.ui.dashboard import RealTimeDashboard

def main(
    dashboard: RealTimeDashboard = Provide[Container.dashboard],
):
    """Example usage of the real-time dashboard."""
    dashboard.start()


if __name__ == '__main__':
    container = Container()
    container.wire(modules=[__name__])

    main()
