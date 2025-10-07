"""
Arbitrage MK3 - Cryptocurrency arbitrage trading bot.
"""
from .main import main
from .scanner import Scanner
from .repository import PlaybookRepository
from .models import Playbook, PlaybookData, OrderBookCollection, PlaybookStrategy

__version__ = "0.1.0"
__all__ = [
    "main",
    "Scanner",
    "PlaybookRepository",
    "Playbook",
    "PlaybookData",
    "OrderBookCollection",
    "PlaybookStrategy",
]

