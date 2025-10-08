"""Data models and types for the arbitrage system."""
import dataclasses
import datetime
import enum
from typing import Literal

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
class ArbitrageOpportunityDirection:
    from_exchange: str
    to_exchange: str


@dataclasses.dataclass
class ArbitrageOpportunity:
    """Represents an arbitrage opportunity between exchanges."""
    symbol: str
    direction: ArbitrageOpportunityDirection
    buy_price: float
    sell_price: float
    spread_percent: float
    buy_volume: float
    sell_volume: float
    max_profit_usdt: float


@dataclasses.dataclass
class PlaybookStrategy:
    """Strategy configuration for a playbook."""
    is_profitable: bool
    min_spread_threshold: float
    opportunity: ArbitrageOpportunity | None = None


@dataclasses.dataclass
class Playbook:
    """A playbook combining symbol, data, and optional strategy."""
    symbol: str
    data: PlaybookData
    strategy: PlaybookStrategy | None = None
