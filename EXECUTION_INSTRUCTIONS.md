# Execution Instructions Feature

## Overview

When the strategist detects a profitable arbitrage opportunity, it automatically generates detailed execution instructions structured in **3 sequential stages**:

1. **Stage 1: Enter Positions** - Open long and short positions simultaneously
2. **Stage 2: Wait for Convergence** - Monitor until spread narrows
3. **Stage 3: Exit Positions** - Close both positions simultaneously

## Architecture

### Data Models

#### ActionType (Enum)
Defines the type of action to execute:
- `ENTER_LONG` - Open a long position (buy)
- `ENTER_SHORT` - Open a short position (sell)
- `EXIT_LONG` - Close a long position (sell)
- `EXIT_SHORT` - Close a short position (buy)
- `WAIT_FOR_SPREAD` - Monitor and wait for spread convergence

#### OrderSide (Enum)
- `BUY` - Buy order
- `SELL` - Sell order

#### Action (Dataclass)
Represents a single action to execute:
```python
@dataclass
class Action:
    action_type: ActionType
    exchange: str
    symbol: str
    side: OrderSide | None
    amount: float | None
    price: float | None
    target_spread_percent: float | None  # For WAIT_FOR_SPREAD
    description: str
```

#### Stage (Dataclass)
Groups actions that execute in parallel:
```python
@dataclass
class Stage:
    stage_number: int
    name: str
    actions: list[Action]  # Execute in parallel
    description: str
```

#### ExecutionInstructions (Dataclass)
Complete execution plan:
```python
@dataclass
class ExecutionInstructions:
    stages: list[Stage]  # Execute sequentially
    total_capital_required: float
    expected_profit: float
    risk_level: str  # "low", "medium", "high"
    notes: str
```

## Execution Flow

### Stage 1: Enter Positions (Parallel)
Two actions execute simultaneously:
- **Action 1**: Enter LONG on the "buy" exchange
  - Buy the asset at the lower price
  - Opens a long position
- **Action 2**: Enter SHORT on the "sell" exchange
  - Sell the asset at the higher price
  - Opens a short position

### Stage 2: Wait for Convergence (Sequential)
One monitoring action:
- **Action**: Wait for spread to narrow
  - Target: 30% of initial spread
  - Example: If initial spread is 1%, wait until ≤0.3%
  - Continuously monitor both exchanges

### Stage 3: Exit Positions (Parallel)
Two actions execute simultaneously:
- **Action 1**: Exit LONG on the "buy" exchange
  - Sell the asset
  - Closes the long position
- **Action 2**: Exit SHORT on the "sell" exchange
  - Buy back the asset
  - Closes the short position

## Example Output

When a profitable opportunity is found, the system outputs:

```
======================================================================
🎯 [Strategist] PROFITABLE OPPORTUNITY FOUND!
======================================================================
Symbol: XION
Direction: htx → bybit
Buy Price: $0.123456 on htx
Sell Price: $0.124567 on bybit
Spread: 0.90%
Max Profit: $11.11 USDT
Volume: 100.0000 XION

📋 EXECUTION INSTRUCTIONS:
----------------------------------------------------------------------
💰 Capital Required: $24.80 USDT
💵 Expected Profit: $11.11 USDT
📊 ROI: 44.80%
⚠️  Risk Level: MEDIUM

STAGE 1: Enter Positions
  Description: Open LONG on htx and SHORT on bybit simultaneously
  ⚡ Actions (execute in parallel):
    • Enter LONG position on htx: BUY 100.0000 XION @ $0.123456
    • Enter SHORT position on bybit: SELL 100.0000 XION @ $0.124567

STAGE 2: Wait for Convergence
  Description: Wait until the spread narrows from 0.90% to ≤0.27%
  📌 Action:
    • Monitor spread until it narrows to ≤0.27% (currently 0.90%)

STAGE 3: Exit Positions
  Description: Close both positions simultaneously to lock in profit
  ⚡ Actions (execute in parallel):
    • Exit LONG position on htx: SELL 100.0000 XION
    • Exit SHORT position on bybit: BUY 100.0000 XION

📝 Notes:
  Arbitrage opportunity: XION
  Direction: htx → bybit
  Entry spread: 0.90%
  Expected profit: $11.11 USDT
  Capital required: $24.80 USDT
  ROI: 44.80%

======================================================================
```

## Risk Assessment

The system automatically assesses risk level based on spread:

- **High Risk**: Spread < 0.5%
  - Tight spread, may disappear quickly
  - Higher execution risk
  
- **Medium Risk**: 0.5% ≤ Spread < 1.0%
  - Moderate spread
  - Balanced risk/reward

- **Low Risk**: Spread ≥ 1.0%
  - Wide spread, more stable
  - Lower execution risk

## Capital Requirements

Total capital required is calculated as:
```python
capital_required = (buy_price * amount) + (sell_price * amount)
```

This represents the total capital needed to open both positions.

## Expected Profit

Expected profit is the gross profit from the spread:
```python
expected_profit = (sell_price - buy_price) * min(buy_volume, sell_volume)
```

**Note**: This does not account for:
- Trading fees
- Slippage
- Funding rates
- Withdrawal fees

## Usage in Code

The execution instructions are automatically generated and stored in the playbook:

```python
from arbitrage_mk3 import PlaybookRepository

# Retrieve a playbook with strategy
repo = PlaybookRepository()
playbook = repo.get("XION")

if playbook and playbook.strategy and playbook.strategy.is_profitable:
    instructions = playbook.strategy.execution_instructions
    
    # Access stages
    for stage in instructions.stages:
        print(f"Stage {stage.stage_number}: {stage.name}")
        
        # Access actions
        for action in stage.actions:
            print(f"  - {action.description}")
```

## Integration Points

The execution instructions can be used to:

1. **Manual Execution**: Follow the instructions step-by-step manually
2. **Semi-Automated**: Use the instructions to configure trading bots
3. **Fully Automated**: Implement an executor that reads and executes stages
4. **Backtesting**: Simulate execution to test strategy effectiveness
5. **Alerting**: Send instructions via Telegram/email when opportunities arise

## Storage

Execution instructions are:
- Generated by the Strategist when a profitable opportunity is found
- Stored in the PlaybookStrategy
- Persisted to Redis via PlaybookRepository
- Serialized/deserialized automatically via dataclasses.asdict()

## Example JSON Structure

When stored in Redis, the execution instructions look like:

```json
{
  "execution_instructions": {
    "stages": [
      {
        "stage_number": 1,
        "name": "Enter Positions",
        "actions": [
          {
            "action_type": "ENTER_LONG",
            "exchange": "htx",
            "symbol": "XION",
            "side": "BUY",
            "amount": 100.0,
            "price": 0.123456,
            "description": "Enter LONG position..."
          },
          {
            "action_type": "ENTER_SHORT",
            "exchange": "bybit",
            "symbol": "XION",
            "side": "SELL",
            "amount": 100.0,
            "price": 0.124567,
            "description": "Enter SHORT position..."
          }
        ]
      }
    ],
    "total_capital_required": 24.80,
    "expected_profit": 11.11,
    "risk_level": "medium",
    "notes": "..."
  }
}
```

## Future Enhancements

Potential improvements to execution instructions:

- [ ] Stop-loss levels for each position
- [ ] Take-profit targets with multiple exits
- [ ] Time-based exit conditions
- [ ] Maximum hold time
- [ ] Fee calculations integrated
- [ ] Slippage tolerance settings
- [ ] Order type specifications (market, limit, etc.)
- [ ] Position sizing based on risk parameters
- [ ] Multi-leg strategies (more than 2 positions)
- [ ] Hedging instructions for partial fills

## Best Practices

When using execution instructions:

1. **Verify Prices**: Always check current prices before executing
2. **Check Liquidity**: Ensure sufficient volume still exists
3. **Account for Fees**: Calculate net profit after all fees
4. **Monitor Spread**: Confirm spread hasn't disappeared
5. **Test Small**: Start with small positions to test execution
6. **Set Limits**: Use limit orders to control execution prices
7. **Monitor Positions**: Watch both positions after entry
8. **Have Exit Plan**: Be ready to exit if conditions change

## Risk Disclaimer

⚠️ **Important**: These are instructions for information purposes only. Actual execution involves:
- Market risk (prices can change)
- Execution risk (slippage, partial fills)
- Platform risk (API failures, downtime)
- Operational risk (bugs, errors)

Always do your own research and never risk more than you can afford to lose.
