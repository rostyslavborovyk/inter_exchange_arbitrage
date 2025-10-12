import pathlib

import pandas as pd
import matplotlib.pyplot as plt


def get_df(path: pathlib.Path) -> pd.DataFrame:
    df = pd.read_csv(path)

    exchange_name = str(path).split("/")[-2]

    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
    df.set_index('timestamp', inplace=True)

    df_renamed = df[['highest_bid', 'lowest_ask']].rename(columns={
        'highest_bid': f'bid_{exchange_name}',
        'lowest_ask': f'ask_{exchange_name}'
    })

    return df_renamed


def combine_dfs(dfs: list[pd.DataFrame]) -> pd.DataFrame:
    df_combined = pd.merge(*dfs, left_index=True, right_index=True, how='outer')

    df_combined['bid_bybit'].fillna(method='ffill', inplace=True)
    df_combined['ask_bybit'].fillna(method='ffill', inplace=True)
    df_combined['bid_htx'].fillna(method='ffill', inplace=True)
    df_combined['ask_htx'].fillna(method='ffill', inplace=True)

    return df_combined


def build_plot(df_combined):
    plt.figure(figsize=(15, 7))

    plt.plot(df_combined.index, df_combined['bid_bybit'], label='Highest Bid (Exchange Bybit)', color='blue',
             linestyle='-')
    plt.plot(df_combined.index, df_combined['ask_bybit'], label='Lowest Ask (Exchange Bybit)', color='blue',
             linestyle='--')

    plt.plot(df_combined.index, df_combined['bid_htx'], label='Highest Bid (Exchange HTX)', color='red', linestyle='-')
    plt.plot(df_combined.index, df_combined['ask_htx'], label='Lowest Ask (Exchange HTX)', color='red', linestyle='--')

    plt.title('XRP/USDT Bid/Ask Price Comparison Across Exchanges')
    plt.xlabel('Timestamp')
    plt.ylabel('Price (USDT)')
    plt.legend()
    plt.grid(True, alpha=0.5)
    plt.tight_layout()
    plt.show()


def main():
    path = pathlib.Path("data")
    slug = "2025-10-12T12:00:37"
    df_paths = path.glob(f"**/{slug}*")

    dfs = [get_df(path) for path in df_paths]
    df = combine_dfs(dfs)
    build_plot(df)


if __name__ == '__main__':
    main()
