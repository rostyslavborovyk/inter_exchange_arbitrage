from dependency_injector import containers, providers

from arbitrage_mk3.engine import Engine
from arbitrage_mk3.exchanges import CustomHTX, CustomBYBIT, CustomHTXAsync, CustomBYBITAsync, CustomBinanceAsync
from arbitrage_mk3.repository import PlaybookRepository
from arbitrage_mk3.scanner import Scanner
from arbitrage_mk3.strategist import Strategist


class Container(containers.DeclarativeContainer):
    playbook_repo = providers.Singleton(PlaybookRepository)

    htx_exchange = providers.Singleton(CustomHTX, config={"enableRateLimit": True})
    bybit_exchange = providers.Singleton(CustomBYBIT, config={"enableRateLimit": True})

    htx_exchange_async = providers.Singleton(CustomHTXAsync, config={"enableRateLimit": True})
    bybit_exchange_async = providers.Singleton(CustomBYBITAsync, config={"enableRateLimit": True})
    binance_exchange_async = providers.Singleton(CustomBinanceAsync, config={"enableRateLimit": True})

    scanner = providers.Singleton(Scanner, playbook_repo=playbook_repo, htx_exchange=htx_exchange, bybit_exchange=bybit_exchange)
    strategist = providers.Singleton(Strategist, playbook_repo=playbook_repo)

    engine = providers.Singleton(Engine, playbook_repo=playbook_repo, htx_exchange=htx_exchange, bybit_exchange=bybit_exchange)
