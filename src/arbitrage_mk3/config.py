from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()


class Settings(BaseSettings):
    HTX_ACCESS_KEY: str
    HTX_SECRET_KEY: str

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
        # "ETH",
        "BTC",
    ]
    SCANNER_SCAN_INTERVAL: int = 1

    STRATEGIST_SCAN_INTERVAL: float = 0.5
    STRATEGIST_MIN_SPREAD_THRESHOLD: float = 0.1
    STRATEGIST_MIN_VOLUME_USDT: float = 0.1

    # Wait until spread narrows to this % of initial spread
    STRATEGIST_TARGET_SPREAD_INITIAL_PERCENTAGE: float = 0.3


settings = Settings()
