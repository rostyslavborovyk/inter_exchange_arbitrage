import datetime
import time
from datetime import timedelta

import pandas as pd

import redis

from arbitrage_mk3.strategy.models import OrderbookSpreadAnalysisData

pd.set_option('display.max_columns', 100)

r = redis.Redis(decode_responses=True)


def load_df() -> pd.DataFrame:
    time_series_keys = [
        'timeseries:binance:BTC:lowest_ask',
        'timeseries:binance:BTC:highest_bid',
        'timeseries:htx:BTC:lowest_ask',
        'timeseries:htx:BTC:highest_bid'
    ]

    # Fetch data for all time series
    from_time = datetime.datetime.now(tz=datetime.UTC) - timedelta(minutes=10)
    # Convert to milliseconds for Redis TimeSeries
    from_timestamp_ms = int(from_time.timestamp() * 1000)
    all_data = {}
    for key in time_series_keys:
        data_points = r.ts().range(key, from_timestamp_ms, '+')
        if data_points:  # Only process if data exists
            df_temp = pd.DataFrame(data_points, columns=['timestamp_ms', 'value'])
            df_temp['timestamp'] = pd.to_datetime(df_temp['timestamp_ms'], unit='ms')
            df_temp = df_temp.set_index('timestamp')['value']
            all_data[key] = df_temp

    # Combine all series into a single DataFrame
    df = pd.DataFrame(all_data)

    # Fill empty spaces in time series data using interpolation
    # Forward fill first, then backward fill, then linear interpolation
    df = df.ffill()

    # Calculate spreads
    df['htx_binance_spread'] = df['timeseries:htx:BTC:lowest_ask'] - df['timeseries:binance:BTC:highest_bid']

    df['binance_htx_spread'] = df['timeseries:binance:BTC:lowest_ask'] - df['timeseries:htx:BTC:highest_bid']

    return df


def get_analysis() -> OrderbookSpreadAnalysisData:
    # Define the time series keys to fetch
    df = load_df()
    data = {k: float(v) for k, v in dict(df.describe()["binance_htx_spread"]).items()}
    data["last_spread"] = df["binance_htx_spread"].iloc[-1]

    data["symbol"] = "btc"
    data["from_exchange"] = "binance"
    data["to_exchange"] = "htx"
    return OrderbookSpreadAnalysisData.model_validate(data)

def run_continuous_analysis() -> None:
    i = 0
    while True:
        i += 1
        data = get_analysis()
        threshold = data.std * 3
        if abs(data.last_spread - data.mean) > threshold:
            print("============= Found entrypoint =============")
            print(data.last_spread - data.mean)
            print(threshold)
            break
        print(
            f"{i:<4} "
            f"Last spread - mean: {data.last_spread - data.mean:.3f} "
            f"Threshold: {threshold:.3f} "
        )
        time.sleep(0.1)


if __name__ == '__main__':
    get_analysis()
