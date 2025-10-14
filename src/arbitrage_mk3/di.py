from dependency_injector import containers, providers

from arbitrage_mk3.engine import Engine
from arbitrage_mk3.exchanges import CustomHTXAsync, CustomBYBITAsync, CustomBinanceAsync
from arbitrage_mk3.repository import PlaybookRepository
from arbitrage_mk3.scanner import Scanner
from arbitrage_mk3.strategist import Strategist


class Container(containers.DeclarativeContainer):
    playbook_repo = providers.Singleton(PlaybookRepository)

    exchanges = providers.List(
        *[
            # providers.Singleton(CustomHTXAsync, config={"enableRateLimit": True}),
            providers.Singleton(CustomBYBITAsync, config={"enableRateLimit": True}),
            providers.Singleton(CustomBinanceAsync, config={"enableRateLimit": True}),
        ],
    )

    scanner = providers.Singleton(Scanner, playbook_repo=playbook_repo, exchanges=exchanges)
    strategist = providers.Singleton(Strategist, playbook_repo=playbook_repo)

    engine = providers.Singleton(Engine, playbook_repo=playbook_repo, exchanges=exchanges)
