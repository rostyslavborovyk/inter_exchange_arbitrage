import asyncio
import datetime
import time

from dependency_injector.wiring import Provide

from arbitrage_mk3.di import Container
import pandas

from arbitrage_mk3.timeseries_repository import TimeseriesRepository


def _entries_to_series(entries: list) -> pandas.Series:
    if not entries:
        # Ensure an empty DatetimeIndex to support resample operations
        return pandas.Series([], index=pandas.to_datetime([], unit="s"), dtype=float, name="value")
    index = pandas.to_datetime([e.timestamp for e in entries], unit="s")
    values = [e.value for e in entries]
    series = pandas.Series(values, index=index, name="value").sort_index()
    return series


async def main(
    timeseries_repo: TimeseriesRepository = Provide[Container.timeseries_repo],
):
    symbol = "BTC"
    metric = "highest_bid"  # could also be "lowest_ask"
    exchange_a = "binance"
    exchange_b = "htx"

    start_t = time.time()
    now = datetime.datetime.now().timestamp()
    start = now - 10 * 60  # last 10 minutes

    # Load timeseries for both exchanges
    a_entries = timeseries_repo.get_timeseries_range(
        exchange=exchange_a,
        symbol=symbol,
        metric=metric,
        start_time=start,
        end_time=now,
        count=5000,
    )
    b_entries = timeseries_repo.get_timeseries_range(
        exchange=exchange_b,
        symbol=symbol,
        metric=metric,
        start_time=start,
        end_time=now,
        count=5000,
    )

    def _safe_resample(series: pandas.Series, rule: str = "1S") -> pandas.Series:
        return series.resample(rule).ffill() if not series.empty else series

    a_series = _safe_resample(_entries_to_series(a_entries))
    b_series = _safe_resample(_entries_to_series(b_entries))

    # Align indexes and compute diff (A - B)
    df = pandas.DataFrame({
        f"{exchange_a}_{metric}": a_series,
        f"{exchange_b}_{metric}": b_series,
    })
    if df.empty:
        print("No data available for the selected time window/metric.")
        return
    df["diff"] = df.iloc[:, 0] - df.iloc[:, 1]
    quantiles = df['diff'].quantile([0.1, 0.2, 0.3, 0.4, 0.5,
                                     0.6, 0.7, 0.8, 0.9, 1.0])
    print(quantiles)
    print(df)
    print("Time: ", time.time() - start_t)

if __name__ == "__main__":
    container = Container()
    container.wire(modules=[__name__])

    asyncio.run(main())