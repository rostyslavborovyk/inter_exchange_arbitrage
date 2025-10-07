# Project Architecture

## Overview

The Arbitrage MK3 bot is built with a modular, clean architecture following separation of concerns principles. Each module has a specific responsibility and can be tested/modified independently.

## Module Breakdown

### 1. `config.py` - Configuration Management

**Purpose**: Centralized configuration loading and validation

**Key Components**:
- `ExchangeConfig`: Configuration for individual exchanges (API keys, symbols)
- `ArbitrageConfig`: Strategy parameters (spreads, position sizes, intervals)
- `BotConfig`: Main configuration that combines all settings

**Responsibilities**:
- Load environment variables from `.env` file
- Provide default values for all settings
- Validate configuration before bot starts
- Separate testnet vs. live trading settings

**Usage**:
```python
from arbitrage_mk3.config import BotConfig

config = BotConfig()
config.validate()  # Raises exception if invalid
```

---

### 2. `exchange.py` - Exchange Connectors

**Purpose**: Abstract exchange interactions using CCXT library

**Key Components**:
- `ExchangeConnector`: Wrapper for CCXT exchange operations
- `ExchangePair`: Manages two exchanges together

**Responsibilities**:
- Initialize CCXT exchange instances
- Fetch orderbook data
- Fetch ticker information
- Execute market buy/sell orders
- Manage exchange connections lifecycle
- Handle API errors gracefully

**Key Methods**:
- `fetch_orderbook(limit)`: Get orderbook with N levels
- `create_market_buy_order(amount, dry_run)`: Long position
- `create_market_sell_order(amount, dry_run)`: Short position
- `close()`: Clean up connections

**Usage**:
```python
connector = ExchangeConnector(config.htx)
orderbook = await connector.fetch_orderbook(limit=10)
```

---

### 3. `orderbook_monitor.py` - Market Analysis

**Purpose**: Analyze orderbooks and detect arbitrage opportunities

**Key Components**:
- `PriceData`: Dataclass holding extracted price information
- `ArbitrageOpportunity`: Dataclass describing a detected opportunity
- `OrderbookMonitor`: Main analysis engine

**Responsibilities**:
- Extract bid/ask prices from orderbooks
- Calculate spreads and mid-prices
- Detect arbitrage opportunities between exchanges
- Determine optimal trade direction
- Calculate potential profit percentages

**Algorithm**:
```
For each pair of orderbooks:
  1. Extract best bid/ask from each exchange
  2. Calculate two scenarios:
     a) Buy Ex1, Sell Ex2: profit = Ex2_bid - Ex1_ask
     b) Buy Ex2, Sell Ex1: profit = Ex1_bid - Ex2_ask
  3. Choose direction with higher profit
  4. If profit % > threshold: create ArbitrageOpportunity
```

**Usage**:
```python
monitor = OrderbookMonitor(min_spread_percent=0.5)
opportunity = monitor.detect_opportunity(
    orderbook1, orderbook2,
    "htx", "bybit",
    "XION/USDT", "XION/USDC"
)
```

---

### 4. `strategy.py` - Trading Strategy Execution

**Purpose**: Execute arbitrage trades based on detected opportunities

**Key Components**:
- `ArbitrageStrategy`: Main strategy executor

**Responsibilities**:
- Calculate position sizes based on USD limits
- Execute simultaneous long/short positions
- Track active positions
- Manage position lifecycle (entry, monitoring, exit)
- Handle execution errors

**Trading Logic**:
```
If opportunity.direction == "buy_ex1_sell_ex2":
  1. Execute market BUY on Exchange 1 (LONG)
  2. Execute market SELL on Exchange 2 (SHORT)
else:
  1. Execute market BUY on Exchange 2 (LONG)
  2. Execute market SELL on Exchange 1 (SHORT)

Store position details for later exit.
```

**Key Methods**:
- `execute_arbitrage(opportunity)`: Open arbitrage position
- `check_exit_conditions()`: Monitor for exit signals
- `close_position()`: Close both legs of the trade

**Usage**:
```python
strategy = ArbitrageStrategy(ex1, ex2, config)
success = await strategy.execute_arbitrage(opportunity)
```

---

### 5. `bot.py` - Main Orchestration

**Purpose**: Coordinate all components and run the main loop

**Key Components**:
- `ArbitrageBot`: Main bot controller
- `setup_logging()`: Configure logging system

**Responsibilities**:
- Initialize all components
- Run the monitoring loop
- Handle graceful shutdown (SIGINT/SIGTERM)
- Close positions on exit
- Error handling and recovery

**Main Loop**:
```
While running:
  1. Fetch orderbooks from both exchanges
  2. Analyze for arbitrage opportunities
  3. If opportunity found and no active position:
     - Execute arbitrage trade
  4. If active position exists:
     - Check exit conditions
     - Close position if needed
  5. Sleep for configured interval
  6. Repeat
```

**Shutdown Process**:
```
On SIGINT/SIGTERM:
  1. Set shutdown flag
  2. Stop monitoring loop
  3. Close any active positions
  4. Close exchange connections
  5. Exit cleanly
```

---

### 6. `main.py` - Entry Point

**Purpose**: Application entry point

**Responsibilities**:
- Load configuration
- Setup logging
- Create and start bot
- Handle async execution

**Usage**:
```python
# Direct execution
python -m arbitrage_mk3.main

# Console script
arbitrage-mk3
```

---

## Data Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                         ArbitrageBot                            │
│                     (Main Orchestrator)                         │
└─────────────────────────────────────────────────────────────────┘
                              │
                              │ initializes
                              ▼
        ┌─────────────────────────────────────────────┐
        │                                             │
        ▼                                             ▼
┌──────────────────┐                         ┌──────────────────┐
│ ExchangeConnector│                         │ExchangeConnector │
│      (HTX)       │                         │    (Bybit)       │
└──────────────────┘                         └──────────────────┘
        │                                             │
        │ fetch orderbooks                            │
        ▼                                             ▼
┌──────────────────────────────────────────────────────────────────┐
│                     OrderbookMonitor                             │
│              (Analyzes spreads & opportunities)                  │
└──────────────────────────────────────────────────────────────────┘
                              │
                              │ if opportunity detected
                              ▼
┌──────────────────────────────────────────────────────────────────┐
│                     ArbitrageStrategy                            │
│                  (Executes trades)                               │
└──────────────────────────────────────────────────────────────────┘
                              │
                              │ executes orders
                              ▼
        ┌─────────────────────────────────────────────┐
        │                                             │
        ▼                                             ▼
┌──────────────────┐                         ┌──────────────────┐
│  HTX Exchange    │                         │ Bybit Exchange   │
│  (Market Order)  │                         │ (Market Order)   │
└──────────────────┘                         └──────────────────┘
```

## Configuration Flow

```
.env file
   │
   ▼
python-dotenv (loads environment variables)
   │
   ▼
BotConfig (reads and validates)
   │
   ├─► ExchangeConfig (HTX)
   ├─► ExchangeConfig (Bybit)
   └─► ArbitrageConfig (Strategy params)
```

## Error Handling Strategy

### Exchange Errors
- API connection failures: Log and retry
- Orderbook fetch failures: Skip iteration and retry
- Order execution failures: Log, alert, and skip

### Position Management Errors
- Partial fills: Log and track (TODO: implement recovery)
- One-sided execution: Alert and manual intervention needed

### Shutdown Errors
- Active position exists: Attempt to close before exit
- Connection errors during shutdown: Log and force exit

## Async/Await Architecture

The bot uses Python's `asyncio` for efficient I/O operations:

1. **Non-blocking I/O**: Exchange API calls don't block the main thread
2. **Concurrent fetching**: Can fetch from multiple exchanges simultaneously
3. **Efficient waiting**: `asyncio.sleep()` doesn't consume CPU

**Async Components**:
- All exchange operations (fetch, create orders)
- Main monitoring loop
- Position management

## Security Considerations

### API Key Safety
- Never commit `.env` file (gitignored)
- Use `.env.template` for documentation
- API keys loaded at runtime only

### Trading Safety
- Dry-run mode by default
- Position size limits enforced
- Validation before live trading
- Graceful shutdown to prevent stuck positions

## Extensibility Points

### Adding New Exchanges
1. Add configuration in `BotConfig`
2. Create new `ExchangeConnector` instance
3. Update monitoring logic to include new pair

### Adding New Strategies
1. Extend `ArbitrageStrategy` class
2. Implement custom execution logic
3. Add strategy-specific configuration

### Adding Exit Conditions
1. Extend `check_exit_conditions()` method
2. Add time-based, spread-based, or P&L-based exits
3. Configure thresholds in `ArbitrageConfig`

### Adding Persistence
1. Create database module
2. Log all trades and opportunities
3. Track P&L and performance metrics

## Testing Strategy

### Unit Tests (Recommended)
- `config.py`: Test validation logic
- `orderbook_monitor.py`: Test spread calculations
- `strategy.py`: Test position size calculations

### Integration Tests
- Test with CCXT mock exchanges
- Simulate orderbook scenarios
- Test dry-run execution

### Live Testing
1. Start with dry-run mode
2. Monitor for 24-48 hours
3. Verify spread calculations
4. Test with small position sizes
5. Gradually increase limits

## Performance Considerations

### Latency
- Orderbook fetching: ~100-500ms per exchange
- Order execution: ~100-1000ms depending on exchange
- Total round-trip: ~500-2000ms

### Rate Limits
- CCXT handles rate limiting automatically
- `enableRateLimit: true` in exchange config
- Adjust `UPDATE_INTERVAL` to avoid hitting limits

### Memory
- Minimal memory footprint
- No historical data stored (stateless monitoring)
- Active position stored in memory only

## Monitoring and Observability

### Logging Levels
- **INFO**: Normal operations, prices, opportunities
- **WARNING**: Failures, retries, dry-run notices
- **ERROR**: Execution failures, API errors

### Key Metrics to Monitor
- Spread frequency and size
- Execution success rate
- API errors and failures
- Active position duration
- Actual P&L vs. expected

## Future Architecture Improvements

1. **Database Layer**: Persist trades and opportunities
2. **Web Dashboard**: Real-time monitoring UI
3. **Notifications**: Alerts for opportunities/errors
4. **Backtesting Engine**: Test strategies on historical data
5. **Risk Management**: Advanced position sizing, correlation analysis
6. **Multi-pair Support**: Monitor multiple trading pairs
7. **Advanced Exit Logic**: ML-based or time-series analysis

