"""Custom exchange implementations."""
import ccxt
import requests
from ccxt.base.types import Any
from urllib3.exceptions import InsecureRequestWarning

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)


class CustomHTX(ccxt.htx):
    """Custom HTX exchange with SSL verification disabled."""
    verify = False


class CustomBYBIT(ccxt.bybit):
    """Custom Bybit exchange configured for EU hostname."""

    def describe(self) -> Any:
        data = super().describe()
        data["hostname"] = "bybit.eu"
        return data

