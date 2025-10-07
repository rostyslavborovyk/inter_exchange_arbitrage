import dataclasses
import json
import time

import ccxt
import requests
from ccxt.base.types import Any, OrderBook
from urllib3.exceptions import InsecureRequestWarning

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)


class CustomHTX(ccxt.htx):
    verify = False


class CustomBYBIT(ccxt.bybit):
    def describe(self) -> Any:
        data = super().describe()
        data["hostname"] = "bybit.eu"
        return data


class Strategy:
    pass


@dataclasses.dataclass
class OrderBookCollection:
    # dict[symbol, OrderBook]
    htx: dict[str, OrderBook]
    bybit: dict[str, OrderBook]

class Scanner:
    def __init__(self, symbols: list[str]):
        self._symbols = symbols
        self._htx_exchange = CustomHTX()
        self._bybit_exchange = CustomBYBIT()

    def _prewarm(self) -> None:
        self._htx_exchange.fetch_order_book("XION/USDT", 5)
        self._bybit_exchange.fetch_order_book("XION/USDC", 5)

    def fetch_order_books(self) -> OrderBookCollection:
        pass


def main():
    htx_exchange = CustomHTX()
    bybit_exchange = CustomBYBIT()

    limit = 5

    print("==== Prewarm")
    start = time.time()
    htx_exchange.fetch_order_book("XION/USDT", limit)
    bybit_exchange.fetch_order_book("XION/USDC", limit)
    end = time.time() - start

    print(f"==== Prewarm complete in {end:.3f}")
    start = time.time()

    htx_order_book = htx_exchange.fetch_order_book("XION/USDT", limit)
    bybit_order_book = bybit_exchange.fetch_order_book("XION/USDC", limit)
    end = time.time() - start
    print(f"==== Requests complete in {end:.3f}")

    print(json.dumps(htx_order_book, indent=4))
    print(json.dumps(bybit_order_book, indent=4))


if __name__ == "__main__":
    main()
