"""Custom exchange implementations."""
import abc

import requests
from ccxt.async_support import htx, bybit, binance, Exchange
from ccxt.base.types import Any
from urllib3.exceptions import InsecureRequestWarning

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)


class CustomExchangeAsync(abc.ABC, Exchange):
    def get_pair(self, symbol: str) -> str:
        ...


class CustomHTXAsync(htx, CustomExchangeAsync):
    """Custom HTX exchange with SSL verification disabled."""
    verify = False

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDT"


class CustomBYBITAsync(bybit, CustomExchangeAsync):
    """Custom Bybit exchange configured for EU hostname."""

    def describe(self) -> Any:
        data = super().describe()
        data["hostname"] = "bybit.eu"
        return data

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDC"


class CustomBinanceAsync(binance, CustomExchangeAsync):
    """Custom Bybit exchange configured for EU hostname."""

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDT"
