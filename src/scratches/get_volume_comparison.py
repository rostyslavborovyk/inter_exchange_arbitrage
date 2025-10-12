from arbitrage_mk3.exchanges import CustomBYBIT, CustomHTX


def main():
    with open("../../pairs.txt") as f:
        data = f.readlines()[1:]

    htx_exchange = CustomHTX()
    htx_exchange.load_markets()

    bybit_exchange = CustomBYBIT()
    bybit_exchange.load_markets()

    print("symbol,bybit,htx")

    for s in data:
        s = s.strip()
        htx_volume = htx_exchange.fetch_ticker(f"{s}/USDT")["quoteVolume"]
        bybit_volume = bybit_exchange.fetch_ticker(f"{s}/USDC")["quoteVolume"]

        print(f"{s},{bybit_volume},{htx_volume}")


if __name__ == '__main__':
    main()
