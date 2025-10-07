import ccxt
import time

# --- 1. Configuration ---
# Replace with your actual HTX API keys and secret
API_KEY = 'YOUR_HTX_API_KEY'
SECRET = 'YOUR_HTX_SECRET'

# Initialize the HTX/Huobi exchange client
exchange = ccxt.huobi({
    'apiKey': API_KEY,
    'secret': SECRET,
    'options': {
        'defaultType': 'future',  # Set default trading type to 'future' or 'swap' for HTX
        'adjustForTimeDifference': True,
    },
})

# Define trading parameters
symbol = 'BTC/USDT:USDT'  # Standard CCXT format for BTC/USDT Perpetual Swap on Huobi/HTX
leverage = 5  # 5x leverage
short_quantity = 0.001  # Quantity in BTC (e.g., 0.001 BTC)

# --- 2. Set Margin Mode (e.g., Isolated) ---
# This is an essential preliminary step for futures trading.
try:
    print(f"Setting margin mode to 'isolated' for {symbol}...")
    exchange.set_margin_mode('isolated', symbol)
    time.sleep(1)
except Exception as e:
    # This might fail if it's already set or not supported for the specific market type
    print(f"Could not set margin mode: {e}")

# --- 3. Set Leverage ---
try:
    print(f"Setting leverage to {leverage}x for {symbol}...")
    exchange.set_leverage(leverage, symbol)
    time.sleep(1)
except Exception as e:
    print(f"Could not set leverage: {e}")

# --- 4. Create the Short Position Order (Market Order) ---
# A short is a 'sell' order to 'open' a position.
# The 'params' dictionary is often used to pass exchange-specific parameters.
params = {
    # HTX often uses 'contract_type' for futures/swap.
    # The actual key might be different, check HTX's specific API docs if CCXT defaults fail.
    # For HTX Perpetual Swaps, the 'type' is often a combination of side and open/close,
    # but CCXT handles this abstraction: 'side'='sell' to 'open' a short.
}

try:
    print(f"Placing market SELL order to OPEN a short position of {short_quantity} {symbol}...")

    order = exchange.create_order(
        symbol=symbol,
        type='market',
        side='sell',  # 'sell' to open a short position
        amount=short_quantity,
        params=params
    )

    print("Order placed successfully:")
    print(order)

except ccxt.NetworkError as e:
    print(f"HTX API call failed due to network error: {e}")
except ccxt.ExchangeError as e:
    print(f"HTX API call failed due to exchange error (e.g., insufficient margin, invalid parameter): {e}")
except Exception as e:
    print(f"An unexpected error occurred: {e}")