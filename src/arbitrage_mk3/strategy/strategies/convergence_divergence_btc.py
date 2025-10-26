import time
import json
from datetime import datetime, UTC
import redis

from arbitrage_mk3.core.config import settings
from arbitrage_mk3.strategy.analysis import get_analysis
from arbitrage_mk3.strategy.models import OrderbookSpreadAnalysisData


TIMEOUT_S = 5

# Initialize Redis client
redis_client = redis.Redis(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    db=settings.REDIS_DB,
    password=settings.REDIS_PASSWORD if settings.REDIS_PASSWORD else None,
    decode_responses=True
)


def send_signal(buy_exchange: str, sell_exchange: str) -> None:
    print(f"Sending signal: buy on {buy_exchange}, sell on {sell_exchange}")
    print(f"Timeout for {TIMEOUT_S}")
    
    # Create signal message
    signal_data = {
        "timestamp": datetime.now(UTC).isoformat(),
        "strategy": "convergence_divergence_btc",
        "action": "trade_signal",
        "buy_exchange": buy_exchange,
        "sell_exchange": sell_exchange,
    }
    
    # Publish to Redis channel
    try:
        redis_client.publish(settings.REDIS_SIGNAL_CHANNEL, json.dumps(signal_data))
        print(f"Signal published to Redis channel: {settings.REDIS_SIGNAL_CHANNEL}")
    except redis.RedisError as e:
        print(f"Failed to publish signal to Redis: {e}")
    
    time.sleep(TIMEOUT_S)


def process_neutral_state(data: OrderbookSpreadAnalysisData, threshold: float, state: str) -> str:
    spread_deviation = data.last_spread - data.mean

    if spread_deviation > threshold:
        send_signal("binance", "htx")
        return "bought_on_binance_sold_on_htx"

    elif spread_deviation < -threshold:
        send_signal("htx", "binance")
        return "bought_on_htx_sold_on_binance"

    return state


def process_bought_on_htx_sold_on_binance_state(data: OrderbookSpreadAnalysisData, threshold: float, state: str) -> str:
    spread_deviation = data.last_spread - data.mean

    if spread_deviation > threshold:
        send_signal("binance", "htx")
        return "neutral"

    return state


def process_bought_on_binance_sold_on_htx_state(data: OrderbookSpreadAnalysisData, threshold: float, state: str) -> str:
    spread_deviation = data.last_spread - data.mean

    if spread_deviation > threshold:
        send_signal("htx", "binance")
        return "neutral"

    return state


def run_strategy() -> None:
    i = 0

    # neutral, bought_on_htx_sold_on_binance, bought_on_binance_sold_on_htx
    state = "neutral"

    while True:
        i += 1
        data = get_analysis()
        threshold = data.std * 1

        print(
            f"{i:<4} "
            f"State: {state} "
            f"Last deviation: {data.last_spread - data.mean:.3f} "
            f"Threshold: {threshold:.3f} "
        )

        if state == "neutral":
            state = process_neutral_state(data, threshold, state)
        elif state == "bought_on_htx_sold_on_binance":
            state = process_bought_on_htx_sold_on_binance_state(data, threshold, state)
        elif state == "bought_on_binance_sold_on_htx":
            state = process_bought_on_binance_sold_on_htx_state(data, threshold, state)
        else:
            raise RuntimeError(f"Unexpected state: {state}")


if __name__ == '__main__':
    run_strategy()
