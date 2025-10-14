from dependency_injector import containers, providers

from arbitrage_mk3.engine import Engine
from arbitrage_mk3.exchanges import CustomHTXAsync, CustomBYBITAsync, CustomBinanceAsync
from arbitrage_mk3.models import ExchangeConfig
from arbitrage_mk3.repository import PlaybookRepository
from arbitrage_mk3.scanner import Scanner
from arbitrage_mk3.strategist import Strategist


class Container(containers.DeclarativeContainer):
    playbook_repo = providers.Singleton(PlaybookRepository)

    # Async exchange instances
    htx_exchange_async = providers.Singleton(CustomHTXAsync, config={"enableRateLimit": True})
    bybit_exchange_async = providers.Singleton(CustomBYBITAsync, config={"enableRateLimit": True})
    binance_exchange_async = providers.Singleton(CustomBinanceAsync, config={"enableRateLimit": True})

    # Exchange configurations list - easily add/remove exchanges here
    exchanges = providers.List(
        providers.Factory(
            ExchangeConfig,
            name="htx",
            exchange_instance=htx_exchange_async,
            quote_currency="USDT",
        ),
        providers.Factory(
            ExchangeConfig,
            name="bybit",
            exchange_instance=bybit_exchange_async,
            quote_currency="USDC",
        ),
        # Uncomment to add more exchanges:
        # providers.Factory(
        #     ExchangeConfig,
        #     name="binance",
        #     exchange_instance=binance_exchange_async,
        #     quote_currency="USDT",
        # ),
    )

    scanner = providers.Singleton(Scanner, playbook_repo=playbook_repo, exchanges=exchanges)
    strategist = providers.Singleton(Strategist, playbook_repo=playbook_repo)

    engine = providers.Singleton(Engine, playbook_repo=playbook_repo, exchanges=exchanges)
