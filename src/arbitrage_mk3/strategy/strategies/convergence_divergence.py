import enum
import time
import json
from datetime import datetime, UTC
import redis

from arbitrage_mk3.core.config import settings
from arbitrage_mk3.strategy.analysis import get_analysis
from arbitrage_mk3.strategy.models import OrderbookSpreadAnalysisData


TIMEOUT_S = 5
N_OBSERVATIONS_TO_SIGNAL = 10
STD_THRESHOLD = 2

# Initialize Redis client
redis_client = redis.Redis(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    db=settings.REDIS_DB,
    password=settings.REDIS_PASSWORD if settings.REDIS_PASSWORD else None,
    decode_responses=True
)


class CDStrategyState(str, enum.Enum):
    NEUTRAL = "NEUTRAL"
    OBSERVED_LOW_HTX_HIGH_BINANCE = "OBSERVED_LOW_HTX_HIGH_BINANCE"
    OBSERVED_LOW_BINANCE_HIGH_HTX = "OBSERVED_LOW_BINANCE_HIGH_HTX"
    BOUGHT_ON_HTX_SOLD_ON_BINANCE = "BOUGHT_ON_HTX_SOLD_ON_BINANCE"
    BOUGHT_ON_BINANCE_SOLD_ON_HTX = "BOUGHT_ON_BINANCE_SOLD_ON_HTX"


class CDStrategy:
    def __init__(self):
        self._i = 0
        self._state = {
            "state": CDStrategyState.NEUTRAL,
            "last_state": CDStrategyState.NEUTRAL,
            "meta": {
                "observed_events_count": 0,
            }
        }

        self._threshold = 0

    def _send_signal(self, buy_exchange: str, sell_exchange: str) -> None:
        print(f"Sending signal: buy on {buy_exchange}, sell on {sell_exchange}")
        print(f"Timeout for {TIMEOUT_S}")

        # Create signal message
        signal_data = {
            "timestamp": datetime.now(UTC).isoformat(),
            "strategy": "convergence_divergence",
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

    def _set_state(self, new_state: CDStrategyState) -> None:
        self._state["last_state"] = self._state["state"]
        self._state["state"] = new_state

    def _process_neutral_state(self, data: OrderbookSpreadAnalysisData) -> None:
        spread_deviation = data.last_spread - data.mean

        if spread_deviation > self._threshold:
            self._state["meta"]["observed_events_count"] = 0
            self._set_state(CDStrategyState.OBSERVED_LOW_BINANCE_HIGH_HTX)

        elif spread_deviation < -self._threshold:
            self._state["meta"]["observed_events_count"] = 0
            self._set_state(CDStrategyState.OBSERVED_LOW_HTX_HIGH_BINANCE)

    def _process_bought_on_htx_sold_on_binance_state(self, data: OrderbookSpreadAnalysisData) -> None:
        spread_deviation = data.last_spread - data.mean

        if spread_deviation > self._threshold:
            self._state["meta"]["observed_events_count"] = 0
            self._set_state(CDStrategyState.OBSERVED_LOW_BINANCE_HIGH_HTX)

    def _process_bought_on_binance_sold_on_htx_state(self, data: OrderbookSpreadAnalysisData) -> None:
        spread_deviation = data.last_spread - data.mean

        if spread_deviation < -self._threshold:
            self._state["meta"]["observed_events_count"] = 0
            self._set_state(CDStrategyState.OBSERVED_LOW_HTX_HIGH_BINANCE)

    def _process_observed_low_htx_high_binance(self, data: OrderbookSpreadAnalysisData) -> None:
        spread_deviation = data.last_spread - data.mean

        if spread_deviation < -self._threshold:
            self._state["meta"]["observed_events_count"] += 1
        else:
            self._state["meta"]["observed_events_count"] = 0
            self._set_state(self._state["last_state"])

        if self._state["meta"]["observed_events_count"] >= N_OBSERVATIONS_TO_SIGNAL:
            self._send_signal("htx", "binance")
            self._state["meta"]["observed_events_count"] = 0

            if self._state["last_state"] == CDStrategyState.NEUTRAL:
                self._set_state(CDStrategyState.BOUGHT_ON_HTX_SOLD_ON_BINANCE)
            else:
                self._set_state(CDStrategyState.NEUTRAL)

    def _process_observed_low_binance_high_htx(self, data: OrderbookSpreadAnalysisData) -> None:
        spread_deviation = data.last_spread - data.mean

        if spread_deviation > self._threshold:
            self._state["meta"]["observed_events_count"] += 1
        else:
            self._state["meta"]["observed_events_count"] = 0
            self._set_state(self._state["last_state"])

        if self._state["meta"]["observed_events_count"] >= N_OBSERVATIONS_TO_SIGNAL:
            self._send_signal("binance", "htx")
            self._state["meta"]["observed_events_count"] = 0

            if self._state["last_state"] == CDStrategyState.NEUTRAL:
                self._set_state(CDStrategyState.BOUGHT_ON_BINANCE_SOLD_ON_HTX)
            else:
                self._set_state(CDStrategyState.NEUTRAL)

    def run(self, symbol: str):
        while True:
            time.sleep(0.05)
            self._i += 1
            data = get_analysis(symbol)
            self._threshold = data.std * STD_THRESHOLD

            print(
                f"{self._i:<4} "
                f"State: {self._state} "
                f"Last deviation: {data.last_spread - data.mean:.3f} "
                f"Threshold: {self._threshold:.3f} "
            )

            if self._state["state"] == CDStrategyState.NEUTRAL:
                self._process_neutral_state(data)
            elif self._state["state"] == CDStrategyState.OBSERVED_LOW_BINANCE_HIGH_HTX:
                self._process_observed_low_binance_high_htx(data)
            elif self._state["state"] == CDStrategyState.OBSERVED_LOW_HTX_HIGH_BINANCE:
                self._process_observed_low_htx_high_binance(data)
            elif self._state["state"] == CDStrategyState.BOUGHT_ON_HTX_SOLD_ON_BINANCE:
                self._process_bought_on_htx_sold_on_binance_state(data)
            elif self._state["state"] == CDStrategyState.BOUGHT_ON_BINANCE_SOLD_ON_HTX:
                self._process_bought_on_binance_sold_on_htx_state(data)
            else:
                raise RuntimeError(f"Unexpected state: {self._state["state"]}")


if __name__ == '__main__':
    CDStrategy().run(settings.DASHBOARD_SYMBOL)
