"""
Arbitrage MK3 - Cryptocurrency arbitrage trading bot.
"""
from arbitrage_mk3.main import main
from arbitrage_mk3.models import (
    OrderBookCollection,
    Playbook,
    PlaybookData,
    PlaybookStrategy,
)
from arbitrage_mk3.repository import PlaybookRepository
from arbitrage_mk3.scanner import Scanner
from arbitrage_mk3.strategist import (
    AnalyzedPlaybookStrategy,
    ArbitrageOpportunity,
    Strategist,
)

__version__ = "0.1.0"
__all__ = [
    "main",
    "Scanner",
    "Strategist",
    "PlaybookRepository",
    "Playbook",
    "PlaybookData",
    "PlaybookStrategy",
    "AnalyzedPlaybookStrategy",
    "ArbitrageOpportunity",
    "OrderBookCollection",
]

