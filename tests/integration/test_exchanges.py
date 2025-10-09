from arbitrage_mk3.config import settings
from arbitrage_mk3.exchanges import CustomHTX, CustomBYBIT


def test_htx_exchange() -> None:
    htx_exchange = CustomHTX()
    htx_exchange.apiKey = settings.HTX_ACCESS_KEY
    htx_exchange.secret = settings.HTX_SECRET_KEY

    balance = htx_exchange.fetch_balance()
    market_buy_order = htx_exchange.create_order("XION/USDT", "market", "buy", 11.5, params={"createMarketBuyOrderRequiresPrice": False})
    print(market_buy_order)
    print(balance)


def test_bybit_exchange() -> None:
    htx_exchange = CustomBYBIT()
    htx_exchange.apiKey = settings.HTX_ACCESS_KEY
    htx_exchange.secret = settings.HTX_SECRET_KEY

    balance = htx_exchange.fetch_balance()
    market_buy_order = htx_exchange.create_order("XION/USDT", "market", "buy", 11.5, params={"createMarketBuyOrderRequiresPrice": False})
    print(market_buy_order)
    print(balance)
