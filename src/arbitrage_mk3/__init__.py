"""
Arbitrage MK3 - Cryptocurrency arbitrage trading bot.
"""
from arbitrage_mk3.engine import Engine
from arbitrage_mk3.main import main
from arbitrage_mk3.models import (
    Action,
    ActionType,
    ArbitrageOpportunity,
    ArbitrageOpportunityDirection,
    ExecutionInstructions,
    ExecutionStatus,
    OrderBookCollection,
    OrderSide,
    Playbook,
    PlaybookData,
    PlaybookStrategy,
    Stage,
)
from arbitrage_mk3.repository import PlaybookRepository
from arbitrage_mk3.scanner import Scanner
from arbitrage_mk3.strategist import Strategist

__version__ = "0.1.0"
__all__ = [
    "main",
    "Scanner",
    "Strategist",
    "Engine",
    "PlaybookRepository",
    "Playbook",
    "PlaybookData",
    "PlaybookStrategy",
    "ArbitrageOpportunity",
    "ArbitrageOpportunityDirection",
    "OrderBookCollection",
    "Action",
    "ActionType",
    "Stage",
    "ExecutionInstructions",
    "ExecutionStatus",
    "OrderSide",
]