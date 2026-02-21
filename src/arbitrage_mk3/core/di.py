from dependency_injector import containers, providers

from arbitrage_mk3.core.config import settings
from arbitrage_mk3.ui.dashboard import RealTimeDashboard
from arbitrage_mk3.market_data.exchanges import CustomBinanceAsync, CustomHTXAsync
from arbitrage_mk3.market_data.scanner import Scanner
from arbitrage_mk3.strategy.strategist import Strategist
from arbitrage_mk3.market_data.orderbook_repository import OrderbookRepository


class Container(containers.DeclarativeContainer):
    orderbook_repo = providers.Singleton(OrderbookRepository)

    exchanges = providers.List(
        *[
            providers.Singleton(CustomHTXAsync, config={"enableRateLimit": True}),
            # providers.Singleton(CustomBYBITAsync, config={"enableRateLimit": True}),
            providers.Singleton(CustomBinanceAsync, config={"enableRateLimit": True}),
        ],
    )

    scanner = providers.Singleton(Scanner, orderbook_repo=orderbook_repo, exchanges=exchanges)
    strategist = providers.Singleton(Strategist, orderbook_repo=orderbook_repo, exchanges=exchanges)
    dashboard = providers.Singleton(RealTimeDashboard,
        orderbook_repo=orderbook_repo,
        exchanges=exchanges,
        update_interval_ms=100,
        price_range=(109000, 111000),  # Updated to be closer to current BTC prices
        time_window_minutes=settings.ARBITRAGE_WINDOW_M,
    )

