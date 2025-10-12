import pytest

from arbitrage_mk3.config import settings
from arbitrage_mk3.exchanges import CustomHTX, CustomBYBIT


@pytest.skip
def test_htx_exchange() -> None:
    htx_exchange = CustomHTX()
    htx_exchange.apiKey = settings.HTX_ACCESS_KEY
    htx_exchange.secret = settings.HTX_SECRET_KEY

    balance = htx_exchange.fetch_balance()
    market_buy_order = htx_exchange.create_order("XION/USDT", "market", "buy", 11.5, params={"createMarketBuyOrderRequiresPrice": False})
    print(market_buy_order)
    print(balance)


@pytest.skip
def test_bybit_exchange() -> None:
    bybit_exchange = CustomBYBIT()
    bybit_exchange.apiKey = settings.HTX_ACCESS_KEY
    bybit_exchange.secret = settings.HTX_SECRET_KEY

    balance = bybit_exchange.fetch_balance()
    market_buy_order = bybit_exchange.create_order("XION/USDT", "market", "buy", 11.5, params={"createMarketBuyOrderRequiresPrice": False})
    print(market_buy_order)
    print(balance)
