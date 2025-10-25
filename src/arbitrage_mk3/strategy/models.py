from pydantic import BaseModel


class OrderbookSpreadAnalysisData(BaseModel):
    symbol: str
    from_exchange: str
    to_exchange: str

    count: int  # number of datapoints

    mean: float
    std: float
    min: float
    max: float
    last_spread: float
