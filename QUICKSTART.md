# Quick Start Guide

## Installation

1. **Install dependencies**:
```bash
uv sync
```

2. **Configure the bot**:
```bash
cp .env.template .env
```

Edit `.env` with your configuration. For initial testing, you can leave it as-is (dry-run mode).

3. **Run the bot**:
```bash
uv run arbitrage-mk3
```

## First Run (Dry Run Mode)

The bot is configured to run in dry-run mode by default. This means:
- ✅ It will connect to exchanges
- ✅ It will fetch real orderbook data
- ✅ It will detect arbitrage opportunities
- ❌ It will NOT execute any real trades

This is the **recommended way** to start and test the bot.

## Configuration Steps

### 1. Basic Setup (No API Keys Required)

For monitoring and testing without trading:

```bash
# .env file
DRY_RUN=true
MIN_SPREAD_PERCENT=0.5
UPDATE_INTERVAL=5.0
```

Run the bot:
```bash
uv run arbitrage-mk3
```

The bot will:
- Fetch orderbooks every 5 seconds
- Display current prices on both exchanges
- Alert you when spreads exceed 0.5%
- Show what trades it would execute (but won't actually execute them)

### 2. With API Keys (Still Dry Run)

If you want to test with API connections but no trading:

```bash
# .env file
HTX_API_KEY=your_key_here
HTX_API_SECRET=your_secret_here
BYBIT_API_KEY=your_key_here
BYBIT_API_SECRET=your_secret_here
DRY_RUN=true  # Keep this true!
```

### 3. Live Trading (Advanced)

⚠️ **WARNING**: Only proceed after extensive testing!

```bash
# .env file
DRY_RUN=false  # Enable live trading
MAX_POSITION_SIZE_USD=100.0  # Start small!
MIN_SPREAD_PERCENT=0.5
```

## Monitoring the Bot

When running, you'll see output like:

```
2025-10-07 10:15:32 - arbitrage_mk3.bot - INFO - Initializing arbitrage bot...
2025-10-07 10:15:32 - arbitrage_mk3.bot - INFO - HTX Exchange: XION/USDT
2025-10-07 10:15:32 - arbitrage_mk3.bot - INFO - Bybit Exchange: XION/USDC
2025-10-07 10:15:32 - arbitrage_mk3.bot - INFO - Minimum spread: 0.5%
2025-10-07 10:15:32 - arbitrage_mk3.bot - WARNING - ⚠️  RUNNING IN DRY RUN MODE

================================================================================
Iteration #1
================================================================================
2025-10-07 10:15:33 - arbitrage_mk3.orderbook_monitor - INFO - htx XION/USDT: Bid=0.850000, Ask=0.851000, Mid=0.850500
2025-10-07 10:15:33 - arbitrage_mk3.orderbook_monitor - INFO - bybit XION/USDC: Bid=0.855000, Ask=0.856000, Mid=0.855500
2025-10-07 10:15:33 - arbitrage_mk3.orderbook_monitor - INFO - Arbitrage spread: 0.47% (buy_ex1_sell_ex2)
```

## Understanding the Output

- **Bid**: The highest price someone is willing to BUY at
- **Ask**: The lowest price someone is willing to SELL at
- **Mid**: The midpoint between bid and ask
- **Spread**: The percentage difference representing potential profit

When an opportunity is detected:

```
🎯 ARBITRAGE OPPORTUNITY DETECTED: 0.75% spread!
Direction: buy_ex1_sell_ex2
htx price: 0.851000
bybit price: 0.855500
```

This means:
- Buy XION on HTX at 0.851000
- Sell XION on Bybit at 0.855500
- Potential profit: 0.75% (minus fees)

## Stopping the Bot

Press `Ctrl+C` to stop. The bot will:
1. Stop monitoring
2. Close any active positions (if in live mode)
3. Close exchange connections
4. Exit cleanly

## Troubleshooting

### "Failed to fetch orderbook"

Check:
- Internet connection
- Exchange status (not down for maintenance)
- Symbol availability (XION/USDT on HTX, XION/USDC on Bybit)

### "Invalid API credentials"

Check:
- API keys are correct
- API keys have trading permissions (for live mode)
- Keys are not expired

### "No opportunities detected"

This is normal! It means:
- Current spread is below your `MIN_SPREAD_PERCENT` threshold
- Try lowering the threshold to see more opportunities
- Market conditions may not favor arbitrage at the moment

## Next Steps

1. **Monitor for a while**: Let it run and observe the spreads
2. **Adjust parameters**: Tune `MIN_SPREAD_PERCENT` based on observations
3. **Calculate profitability**: Account for exchange fees in your calculations
4. **Test thoroughly**: Run in dry-run mode for days before going live
5. **Start small**: If going live, start with minimal position sizes

## Safety Checklist

Before enabling live trading:

- [ ] Tested extensively in dry-run mode
- [ ] Understand how the strategy works
- [ ] Calculated fees and actual profitability
- [ ] Set appropriate position sizes
- [ ] Have sufficient balance on both exchanges
- [ ] Understand the risks
- [ ] Have a plan to monitor and stop if needed
- [ ] Started with small positions

## Support

- Check the main README.md for detailed documentation
- Review the code in `src/arbitrage_mk3/` to understand implementation
- Monitor logs for detailed operation information

