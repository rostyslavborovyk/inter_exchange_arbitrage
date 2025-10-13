"""Custom exchange implementations."""
import ccxt
import requests
from ccxt.async_support import htx as htx_async
from ccxt.async_support import bybit as bybit_async
from ccxt.async_support import binance as binance_async
from ccxt.base.types import Any
from urllib3.exceptions import InsecureRequestWarning

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)


class CustomHTX(ccxt.htx):
    """Custom HTX exchange with SSL verification disabled."""
    verify = False

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDT"


class CustomHTXAsync(htx_async):
    """Custom HTX exchange with SSL verification disabled."""
    verify = False

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDT"


class CustomBYBIT(ccxt.bybit):
    """Custom Bybit exchange configured for EU hostname."""

    def describe(self) -> Any:
        data = super().describe()
        data["hostname"] = "bybit.eu"
        return data

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDC"


class CustomBYBITAsync(bybit_async):
    """Custom Bybit exchange configured for EU hostname."""

    def describe(self) -> Any:
        data = super().describe()
        data["hostname"] = "bybit.eu"
        return data

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDC"


class CustomBinanceAsync(binance_async):
    """Custom Bybit exchange configured for EU hostname."""

    def get_pair(self, symbol: str) -> str:
        return f"{symbol}/USDT"
