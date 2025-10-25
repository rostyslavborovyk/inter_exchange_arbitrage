import asyncio
import datetime
from datetime import timedelta

import pandas as pd
import plotly.express as px

from arbitrage_mk3.di import Container

import redis

r = redis.Redis(decode_responses=True)


async def main():
    # Define the time series keys to fetch
    time_series_keys = [
        'timeseries:binance:BTC:lowest_ask',
        'timeseries:binance:BTC:highest_bid',
        'timeseries:htx:BTC:lowest_ask',
        'timeseries:htx:BTC:highest_bid'
    ]

    # Fetch data for all time series
    from_time = datetime.datetime.now(tz=datetime.UTC) - timedelta(minutes=1)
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

    # Create a more readable column name mapping
    column_mapping = {
        'timeseries:binance:BTC:lowest_ask': 'Binance BTC Lowest Ask',
        'timeseries:binance:BTC:highest_bid': 'Binance BTC Highest Bid',
        'timeseries:htx:BTC:lowest_ask': 'HTX BTC Lowest Ask',
        'timeseries:htx:BTC:highest_bid': 'HTX BTC Highest Bid'
    }

    df = df.rename(columns=column_mapping)

    # Plotly automatically recognizes the DatetimeIndex
    fig = px.line(df, x=df.index, y=df.columns,
                  title="Interactive Time Series Visualization - BTC Order Book Data")

    # Enable interactive controls
    fig.update_xaxes(rangeslider_visible=True)  # Adds a handy time range slider
    fig.update_layout(
        # Enable zoom and pan
        xaxis=dict(
            rangeslider=dict(visible=True),
            type="date"
        ),
        yaxis=dict(
            # Allow vertical scaling
            fixedrange=False,
            autorange=True
        ),
        # Add zoom and pan controls
        dragmode='zoom',
        # Enable selection and zoom tools
        modebar_add=['zoom2d', 'pan2d', 'select2d', 'lasso2d', 'zoomIn2d', 'zoomOut2d', 'autoScale2d', 'resetScale2d']
    )

    fig.show()


if __name__ == "__main__":
    container = Container()
    container.wire(modules=[__name__])

    asyncio.run(main())
