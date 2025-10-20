from dependency_injector import containers, providers

from arbitrage_mk3.dashboard import RealTimeDashboard
from arbitrage_mk3.engine import Engine
from arbitrage_mk3.exchanges import CustomBYBITAsync, CustomBinanceAsync, CustomHTXAsync
from arbitrage_mk3.playbook import PlaybookRepository
from arbitrage_mk3.scanner import Scanner
from arbitrage_mk3.strategist import Strategist
from arbitrage_mk3.timeseries_repository import TimeseriesRepository


class Container(containers.DeclarativeContainer):
    timeseries_repo = providers.Singleton(TimeseriesRepository)
    playbook_repo = providers.Singleton(PlaybookRepository, timeseries_repo=timeseries_repo)

    exchanges = providers.List(
        *[
            providers.Singleton(CustomHTXAsync, config={"enableRateLimit": True}),
            # providers.Singleton(CustomBYBITAsync, config={"enableRateLimit": True}),
            providers.Singleton(CustomBinanceAsync, config={"enableRateLimit": True}),
        ],
    )

    scanner = providers.Singleton(Scanner, playbook_repo=playbook_repo, timeseries_repo=timeseries_repo, exchanges=exchanges)
    strategist = providers.Singleton(Strategist, playbook_repo=playbook_repo, timeseries_repo=timeseries_repo, exchanges=exchanges)
    dashboard = providers.Singleton(RealTimeDashboard,
        playbook_repo=playbook_repo,
        timeseries_repo=timeseries_repo,
        symbol="BTC",
        exchanges=exchanges,
        update_interval_ms=100,
        price_range=(109000, 111000),  # Updated to be closer to current BTC prices
        time_window_minutes=10,
    )

    engine = providers.Singleton(Engine, playbook_repo=playbook_repo, exchanges=exchanges)
