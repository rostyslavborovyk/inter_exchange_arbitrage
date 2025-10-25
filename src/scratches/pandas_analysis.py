import asyncio
import datetime
from datetime import timedelta

import pandas as pd

from arbitrage_mk3.core.di import Container

import redis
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
    # btc_htx_spread: HTX ask - Binance bid (arbitrage opportunity from Binance to HTX)
    df['btc_htx_spread'] = df['timeseries:htx:BTC:lowest_ask'] - df['timeseries:binance:BTC:highest_bid']
    
    # htx_btc_spread: Binance ask - HTX bid (arbitrage opportunity from HTX to Binance)
    df['htx_btc_spread'] = df['timeseries:binance:BTC:lowest_ask'] - df['timeseries:htx:BTC:highest_bid']

    return df

async def main():
    # Define the time series keys to fetch
    df = load_df()
    print(df.describe())


if __name__ == "__main__":
    container = Container()
    container.wire(modules=[__name__])

    asyncio.run(main())
