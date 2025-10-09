from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()


class Settings(BaseSettings):
    HTX_ACCESS_KEY: str
    HTX_SECRET_KEY: str

    SCANNER_SYMBOLS: list[str] = [
        "TON",
        "TRUMP",
        "UNI",
        "VIRTUAL",
        "WIF",
        "WLD",
        "XION",
        "XLM",
        "XPL",
        "XRP",
        "ZIG",
        # "ETH"
    ]
    SCANNER_SCAN_INTERVAL: int = 5
    STRATEGIST_SCAN_INTERVAL: int = 5



settings = Settings()
