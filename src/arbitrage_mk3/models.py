"""Data models and types for the arbitrage system."""
import dataclasses
import datetime

from ccxt.base.types import OrderBook


@dataclasses.dataclass
class OrderBookCollection:
    """Collection of order books from different exchanges."""
    # dict[symbol, OrderBook]
    htx: dict[str, OrderBook]
    bybit: dict[str, OrderBook]


@dataclasses.dataclass
class PlaybookData:
    """Playbook data containing order books and timestamps."""
    htx: OrderBook
    bybit: OrderBook

    created_at: datetime.datetime
    updated_at: datetime.datetime


@dataclasses.dataclass
class PlaybookStrategy:
    """Strategy configuration for a playbook."""
    pass


@dataclasses.dataclass
class Playbook:
    """A playbook combining symbol, data, and optional strategy."""
    symbol: str
    data: PlaybookData
    strategy: PlaybookStrategy | None = None

