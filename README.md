# Arbitrage MK3

A cryptocurrency arbitrage trading bot that monitors XION token prices across HTX (Huobi) and Bybit exchanges to execute profitable arbitrage trades.

## Strategy Overview

The bot implements a cross-exchange arbitrage strategy:

1. **Monitoring**: Continuously fetches orderbook data from HTX (XION/USDT) and Bybit (XION/USDC)
2. **Opportunity Detection**: Identifies price spreads exceeding a configurable threshold
3. **Execution**: When a profitable spread is detected:
   - Opens a LONG position on the exchange with lower price (buy)
   - Opens a SHORT position on the exchange with higher price (sell)
4. **Profit**: The spread between the two positions represents the arbitrage profit

## Project Structure

```
arbitrage_mk3/
├── src/
│   └── arbitrage_mk3/
│       ├── __init__.py          # Package initialization
│       ├── main.py              # Entry point
│       ├── bot.py               # Main bot orchestration
│       ├── config.py            # Configuration management
│       ├── exchange.py          # Exchange connectors (CCXT)
│       ├── orderbook_monitor.py # Orderbook analysis
│       └── strategy.py          # Arbitrage strategy execution
├── .env.template                # Environment variables template
├── pyproject.toml              # Project dependencies
└── README.md                   # This file
```

## Installation

### Prerequisites

- Python 3.13 or higher
- pip or uv package manager

### Setup

1. Clone the repository:
```bash
git clone <repository-url>
cd arbitrage_mk3
```

2. Install dependencies using uv (recommended):
```bash
uv sync
```

Or using pip:
```bash
pip install -e .
```

3. Configure environment variables:
```bash
cp .env.template .env
# Edit .env with your API keys and configuration
```

## Configuration

The bot is configured through environment variables. Copy `.env.template` to `.env` and update the following:

### Exchange API Keys

```bash
# HTX (Huobi) Configuration
HTX_API_KEY=your_htx_api_key_here
HTX_API_SECRET=your_htx_api_secret_here
HTX_TESTNET=true

# Bybit Configuration
BYBIT_API_KEY=your_bybit_api_key_here
BYBIT_API_SECRET=your_bybit_api_secret_here
BYBIT_TESTNET=true
```

### Strategy Parameters

```bash
# Minimum spread percentage to trigger arbitrage
MIN_SPREAD_PERCENT=0.5

# Maximum position size in USD
MAX_POSITION_SIZE_USD=100.0

# Orderbook depth to analyze
ORDERBOOK_DEPTH=10

# Update interval in seconds
UPDATE_INTERVAL=5.0

# Stop loss percentage
STOP_LOSS_PERCENT=2.0

# Take profit percentage  
TAKE_PROFIT_PERCENT=1.0

# Dry run mode (true = no real trades, false = live trading)
DRY_RUN=true
```

## Usage

### Running the Bot

After installation and configuration:

```bash
# Using the installed command
arbitrage-mk3

# Or directly with Python
python -m arbitrage_mk3.main

# Or using uv
uv run arbitrage-mk3
```

### Dry Run Mode (Recommended for Testing)

By default, the bot runs in dry-run mode where it detects opportunities but doesn't execute real trades:

```bash
DRY_RUN=true
```

This is **highly recommended** for testing and validation before live trading.

### Live Trading Mode

⚠️ **WARNING**: Live trading involves real money and risk. Only enable after thorough testing.

To enable live trading:
```bash
DRY_RUN=false
```

Ensure you have:
- Valid API keys with trading permissions
- Sufficient balance on both exchanges
- Tested the bot extensively in dry-run mode
- Understood the risks involved

## How It Works

### 1. Orderbook Monitoring

The bot fetches orderbooks from both exchanges and extracts:
- Best bid price (highest buy price)
- Best ask price (lowest sell price)
- Available volumes
- Mid price and spreads

### 2. Arbitrage Detection

The bot calculates two potential arbitrage scenarios:

**Scenario A**: Buy on HTX, Sell on Bybit
- Profit = Bybit bid - HTX ask
- Profit % = (Profit / HTX ask) × 100

**Scenario B**: Buy on Bybit, Sell on HTX
- Profit = HTX bid - Bybit ask
- Profit % = (Profit / Bybit ask) × 100

The bot selects the scenario with higher profit potential.

### 3. Strategy Execution

When spread exceeds `MIN_SPREAD_PERCENT`:

1. **Calculate Position Size**: Based on `MAX_POSITION_SIZE_USD` and current price
2. **Execute Trades**:
   - LONG position (buy) on lower-priced exchange
   - SHORT position (sell) on higher-priced exchange
3. **Monitor Position**: Track active positions for exit conditions
4. **Close Position**: Exit when spread converges or thresholds hit

## Key Features

- ✅ **Modular Architecture**: Clean separation of concerns
- ✅ **Async/Await**: Efficient asynchronous operations
- ✅ **CCXT Integration**: Support for multiple exchanges
- ✅ **Configurable Parameters**: Flexible strategy tuning
- ✅ **Dry Run Mode**: Safe testing without real trades
- ✅ **Comprehensive Logging**: Detailed operation tracking
- ✅ **Graceful Shutdown**: Proper cleanup on exit

## Risk Warnings

⚠️ **IMPORTANT DISCLAIMERS**:

1. **Financial Risk**: Cryptocurrency trading involves substantial risk of loss
2. **Market Risk**: Prices can move against your position
3. **Execution Risk**: Slippage and partial fills can affect profitability
4. **Exchange Risk**: API failures, downtime, or liquidity issues
5. **Regulatory Risk**: Ensure compliance with local regulations
6. **Technical Risk**: Bugs, network issues, or configuration errors

**Use this bot at your own risk. The authors are not responsible for any financial losses.**

## Development

### Project Dependencies

- `ccxt>=4.0.0`: Cryptocurrency exchange integration
- `python-dotenv>=1.0.0`: Environment variable management
- `asyncio>=3.4.3`: Asynchronous I/O support

### Code Style

The project follows Python best practices:
- Type hints for better code clarity
- Dataclasses for configuration
- Comprehensive logging
- Error handling and validation

### Testing

Before deploying to production:

1. ✅ Test in dry-run mode extensively
2. ✅ Verify API credentials and permissions
3. ✅ Test with small position sizes
4. ✅ Monitor initial trades closely
5. ✅ Have a plan for emergency shutdown

## Monitoring

The bot provides detailed logging for all operations:

- Orderbook prices and spreads
- Detected arbitrage opportunities
- Trade executions and confirmations
- Active position tracking
- Errors and warnings

Monitor the logs to:
- Verify bot is working correctly
- Track profitability
- Identify issues early
- Optimize parameters

## Stopping the Bot

To gracefully stop the bot:

1. Press `Ctrl+C` (sends SIGINT signal)
2. The bot will:
   - Stop the monitoring loop
   - Close any active positions
   - Close exchange connections
   - Exit cleanly

## Troubleshooting

### Common Issues

**API Connection Errors**:
- Verify API keys are correct
- Check API permissions (trading enabled)
- Ensure network connectivity

**Orderbook Fetch Failures**:
- Check exchange status
- Verify symbol names are correct
- Review rate limits

**No Opportunities Detected**:
- Current spread may be below threshold
- Try adjusting `MIN_SPREAD_PERCENT`
- Check if markets are active

**Position Execution Failures**:
- Verify sufficient balance
- Check order minimums
- Review exchange-specific requirements

## Future Enhancements

Potential improvements for future versions:

- [ ] Advanced exit strategies (trailing stops, time-based)
- [ ] Multiple trading pairs support
- [ ] Position sizing optimization
- [ ] Performance metrics and reporting
- [ ] Database integration for trade history
- [ ] Web dashboard for monitoring
- [ ] Backtesting framework
- [ ] Risk management enhancements

## Support

For issues, questions, or contributions:
- Open an issue on GitHub
- Review the code documentation
- Check the logs for detailed error messages

## License

This project is provided as-is for educational and research purposes.

---

**Remember**: Always start with dry-run mode, test thoroughly, and never risk more than you can afford to lose.

