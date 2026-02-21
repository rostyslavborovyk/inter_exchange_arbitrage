from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()


class Settings(BaseSettings):
    HTX_ACCESS_KEY: str
    HTX_SECRET_KEY: str
    
    BINANCE_API_KEY: str
    BINANCE_SECRET_KEY: str

    SCANNER_SYMBOLS: list[str] = [
        # "TON",
        # "TRUMP",
        # "UNI",
        # "VIRTUAL",
        # "WIF",
        # "WLD",
        # "XION",
        # "XLM",
        # "XPL",
        # "XRP",
        # "ZIG",
        # "PEPE",
        "ETH",
        # "BTC",
    ]
    SCANNER_SCAN_INTERVAL: int = 1

    DASHBOARD_SYMBOL: str = "ETH"

    STRATEGIST_SCAN_INTERVAL: float = 0.5
    STRATEGIST_MIN_SPREAD_THRESHOLD: float = 0.1
    STRATEGIST_MIN_VOLUME_USDT: float = 0.1

    # Wait until spread narrows to this % of initial spread
    STRATEGIST_TARGET_SPREAD_INITIAL_PERCENTAGE: float = 0.3

    # Redis configuration
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: str = ""
    REDIS_SIGNAL_CHANNEL: str = "arbitrage_signals"

    ARBITRAGE_WINDOW_M: int = 5

settings = Settings()
