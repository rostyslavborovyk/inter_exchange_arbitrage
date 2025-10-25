import asyncio

from dependency_injector.wiring import Provide

from arbitrage_mk3.core.di import Container
from arbitrage_mk3.market_data.exchanges import CustomBYBITAsync, CustomHTXAsync, CustomExchangeAsync


async def main(
    exchanges: list[CustomExchangeAsync] = Provide[Container.exchanges],
):
    # to finish this part with exchanges ^
    with open("../../pairs.txt") as f:
        data = f.readlines()[1:]

    htx_exchange = CustomHTXAsync()
    await htx_exchange.load_markets()

    bybit_exchange = CustomBYBITAsync()
    await bybit_exchange.load_markets()

    print("symbol,bybit,htx")

    for s in data:
        s = s.strip()
        htx_ticker = await htx_exchange.fetch_ticker(f"{s}/USDT")
        htx_volume = htx_ticker["quoteVolume"]
        bybit_ticker = await bybit_exchange.fetch_ticker(f"{s}/USDC")
        bybit_volume = bybit_ticker["quoteVolume"]

        print(f"{s},{bybit_volume},{htx_volume}")


if __name__ == '__main__':
    container = Container()
    container.wire(modules=[__name__])

    asyncio.run(main())
