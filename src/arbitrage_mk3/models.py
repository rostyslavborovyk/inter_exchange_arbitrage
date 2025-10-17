"""Data models and types for the arbitrage system."""
import datetime
import enum
from typing import Any

from pydantic import BaseModel


class ActionType(str, enum.Enum):
    """Type of action to execute."""
    ENTER_LONG = "ENTER_LONG"
    ENTER_SHORT = "ENTER_SHORT"
    EXIT_LONG = "EXIT_LONG"
    EXIT_SHORT = "EXIT_SHORT"
    WAIT_FOR_SPREAD = "WAIT_FOR_SPREAD"


class OrderSide(str, enum.Enum):
    """Order side."""
    BUY = "BUY"
    SELL = "SELL"


class ExecutionStatus(str, enum.Enum):
    """Execution status of a playbook."""
    IDLE = "IDLE"  # Not being executed
    LOCKED = "LOCKED"  # Being executed
    COMPLETED = "COMPLETED"  # Execution finished
    FAILED = "FAILED"  # Execution failed
    STAGE_1 = "STAGE_1"  # Executing stage 1
    STAGE_2 = "STAGE_2"  # Executing stage 2
    STAGE_3 = "STAGE_3"  # Executing stage 3


class ExchangeConfig(BaseModel):
    """Configuration for an async exchange."""
    name: str
    exchange_instance: Any  # The async exchange instance (ccxt.async_support)
    quote_currency: str  # e.g., "USDT", "USDC"

    class Config:
        arbitrary_types_allowed = True
    
    def get_pair(self, symbol: str) -> str:
        """Get trading pair for this exchange."""
        return f"{symbol}/{self.quote_currency}"


class OrderBook(BaseModel):
    asks: list[list[float]]
    bids: list[list[float]]
    datetime: str | None
    timestamp: int | None
    nonce: int | None
    symbol: str


class OrderBookCollection(BaseModel):
    """Collection of order books from different exchanges."""
    exchanges: dict[str, dict[str, OrderBook]]  # exchange_name -> {symbol -> OrderBook}

    class Config:
        arbitrary_types_allowed = True


class PlaybookData(BaseModel):
    """Playbook data containing timestamps only (orderbook data moved to timeseries)."""
    created_at: datetime.datetime
    updated_at: datetime.datetime

    class Config:
        arbitrary_types_allowed = True


class ArbitrageOpportunityDirection(BaseModel):
    """Direction of arbitrage opportunity."""
    from_exchange: str
    to_exchange: str


class ArbitrageOpportunity(BaseModel):
    """Represents an arbitrage opportunity between exchanges."""
    symbol: str
    direction: ArbitrageOpportunityDirection
    buy_price: float
    sell_price: float
    spread_percent: float
    buy_volume: float
    sell_volume: float
    max_profit_usdt: float


class Action(BaseModel):
    """Single action to execute."""
    action_type: ActionType
    exchange: str
    symbol: str
    side: OrderSide | None = None
    amount: float | None = None
    price: float | None = None
    target_spread_percent: float | None = None  # For WAIT_FOR_SPREAD actions
    description: str = ""


class Stage(BaseModel):
    """Execution stage containing parallel actions."""
    stage_number: int
    name: str
    actions: list[Action]
    description: str = ""


class ExecutionInstructions(BaseModel):
    """Complete execution instructions for a strategy."""
    stages: list[Stage]
    total_capital_required: float
    expected_profit: float
    risk_level: str = "medium"
    notes: str = ""


class PlaybookStrategy(BaseModel):
    """Strategy configuration for a playbook."""
    is_profitable: bool
    min_spread_threshold: float
    opportunity: ArbitrageOpportunity | None = None
    execution_instructions: ExecutionInstructions | None = None


class PlaybookExecution(BaseModel):
    """Execution state of a playbook."""
    status: ExecutionStatus = ExecutionStatus.IDLE
    started_at: datetime.datetime | None = None
    completed_at: datetime.datetime | None = None
    error: str | None = None


class TimeseriesEntry(BaseModel):
    """Single entry in a timeseries."""
    timestamp: float
    value: float


class OrderbookTimeseries(BaseModel):
    """Timeseries data for orderbook metrics."""
    exchange: str
    symbol: str
    metric: str  # "highest_bid", "bid_size", "lowest_ask", "ask_size"
    entries: list[TimeseriesEntry] = []


class LatestOrderbookData(BaseModel):
    """Latest orderbook data from timeseries for enriching playbooks."""
    highest_bid: float | None = None
    bid_size: float | None = None
    lowest_ask: float | None = None
    ask_size: float | None = None


class Playbook(BaseModel):
    """A playbook combining symbol, data, and optional strategy."""
    id: str
    symbol: str
    strategy: PlaybookStrategy | None = None
    execution: PlaybookExecution = PlaybookExecution()
    latest_data: LatestOrderbookData | None = None  # Enriched from timeseries