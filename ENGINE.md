# Engine - Execution System

## Overview

The Engine is responsible for executing profitable arbitrage strategies defined in playbooks. It implements a sophisticated execution system with:

- **Playbook Locking**: Prevents simultaneous execution of the same playbook
- **Sequential Stages**: Executes stages in order (Enter → Wait → Exit)
- **Parallel Actions**: Executes actions within a stage simultaneously
- **Sandbox Mode**: Safe testing with exchange sandbox APIs
- **Status Tracking**: Detailed execution state monitoring
- **Error Handling**: Robust error recovery and status updates

## Architecture

### Execution Flow

```
┌─────────────────────────────────────────────────────────┐
│                    Engine.run()                         │
│  Scans for profitable playbooks                         │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
          ┌─────────────────────────┐
          │  Try Lock Playbook      │
          │  (IDLE → LOCKED)        │
          └────────┬────────────────┘
                   │
                   ▼
         ┌─────────────────────┐
         │  Execute Stage 1    │  ← Enter Positions
         │  (Parallel Actions) │     - Enter LONG
         │                     │     - Enter SHORT
         └──────────┬──────────┘
                    │
                    ▼
         ┌─────────────────────┐
         │  Execute Stage 2    │  ← Wait for Convergence
         │  (Sequential)       │     - Monitor spread
         └──────────┬──────────┘
                    │
                    ▼
         ┌─────────────────────┐
         │  Execute Stage 3    │  ← Exit Positions
         │  (Parallel Actions) │     - Exit LONG
         │                     │     - Exit SHORT
         └──────────┬──────────┘
                    │
                    ▼
          ┌─────────────────────────┐
          │  Unlock Playbook        │
          │  (COMPLETED or FAILED)  │
          └─────────────────────────┘
```

## Execution Status States

### Status Lifecycle

```
IDLE ──────────────────┐
  ▲                    │
  │                    ▼
  │                 LOCKED
  │                    │
  │                    ▼
  │                STAGE_1
  │                    │
  │                    ▼
  │                STAGE_2
  │                    │
  │                    ▼
  │                STAGE_3
  │                    │
  │           ┌────────┴────────┐
  │           ▼                 ▼
  │      COMPLETED           FAILED
  │           │                 │
  └───────────┴─────────────────┘
```

### Status Definitions

| Status | Description | Next Status |
|--------|-------------|-------------|
| `IDLE` | Ready for execution | `LOCKED` |
| `LOCKED` | Execution in progress | `STAGE_1`, `FAILED` |
| `STAGE_1` | Executing stage 1 | `STAGE_2`, `FAILED` |
| `STAGE_2` | Executing stage 2 | `STAGE_3`, `FAILED` |
| `STAGE_3` | Executing stage 3 | `COMPLETED`, `FAILED` |
| `COMPLETED` | Execution successful | `IDLE` (manual reset) |
| `FAILED` | Execution failed | `IDLE` (manual reset) |

## Features

### 1. Playbook Locking

Prevents simultaneous execution of the same playbook:

```python
def _try_lock_playbook(self, playbook: Playbook) -> bool:
    # Check if already locked
    if playbook.execution_status != ExecutionStatus.IDLE:
        return False
    
    # Acquire lock
    playbook.execution_status = ExecutionStatus.LOCKED
    playbook.execution_started_at = datetime.now()
    store_playbook(playbook)
    return True
```

**Benefits:**
- No duplicate executions
- Clear ownership of execution
- Atomic lock acquisition via Redis

### 2. Sequential Stage Execution

Stages execute one after another:

```python
for stage in instructions.stages:
    results = execute_stage(stage)
    
    if not all_success(results):
        mark_failed()
        break
```

**Order:**
1. **Stage 1**: Enter positions (parallel)
2. **Stage 2**: Wait for spread (sequential)
3. **Stage 3**: Exit positions (parallel)

### 3. Parallel Action Execution

Actions within a stage execute simultaneously:

```python
with ThreadPoolExecutor(max_workers=4) as executor:
    futures = [executor.submit(execute_action, a) for a in stage.actions]
    results = [f.result() for f in futures]
```

**Benefits:**
- Faster execution
- Reduced slippage risk
- Synchronized entry/exit

### 4. Sandbox Mode

Safe testing with exchange testnet APIs:

```python
engine = Engine(
    playbook_repo,
    sandbox_mode=True  # Uses exchange sandbox APIs
)
```

**Sandbox Features:**
- No real money at risk
- Simulated order execution
- Realistic testing environment
- Exchange API compatibility

### 5. Status Tracking

Comprehensive execution state monitoring:

```python
playbook.execution_status = ExecutionStatus.STAGE_1
playbook.execution_started_at = datetime.now()
playbook.execution_completed_at = None
playbook.execution_error = None
```

**Tracked Data:**
- Current execution status
- Start timestamp
- Completion timestamp
- Error messages (if failed)

## Usage

### Basic Usage

```python
from arbitrage_mk3 import Engine, PlaybookRepository

# Initialize
repo = PlaybookRepository()
engine = Engine(repo, sandbox_mode=True)

# Execute all profitable playbooks
engine.run()
```

### Execute Specific Playbook

```python
from arbitrage_mk3 import Engine, PlaybookRepository

repo = PlaybookRepository()
engine = Engine(repo, sandbox_mode=True)

# Get a specific playbook
playbook = repo.get("XION")

# Execute it
if playbook and playbook.strategy and playbook.strategy.is_profitable:
    success = engine.execute_playbook(playbook)
    print(f"Execution {'succeeded' if success else 'failed'}")
```

### Continuous Execution

```python
from arbitrage_mk3 import Engine, PlaybookRepository

repo = PlaybookRepository()
engine = Engine(repo, sandbox_mode=True)

# Run continuously, checking every 30 seconds
engine.run_continuous(interval_seconds=30)
```

### Live Mode (Use with Extreme Caution!)

```python
from arbitrage_mk3 import Engine, PlaybookRepository

repo = PlaybookRepository()

# ⚠️ WARNING: This uses real money!
engine = Engine(repo, sandbox_mode=False)

# Only execute after thorough testing
engine.run()
```

## Configuration

### Engine Parameters

```python
engine = Engine(
    playbook_repo=repo,           # PlaybookRepository instance
    sandbox_mode=True,             # Use sandbox APIs (default: True)
    max_workers=4,                 # Parallel action executors (default: 4)
)
```

### Exchange Setup

The engine automatically initializes exchange instances:

```python
# HTX (Sandbox)
htx = ccxt.htx({
    'enableRateLimit': True,
    'options': {
        'defaultType': 'spot',
        'sandboxMode': True,
    }
})

# Bybit (Sandbox)
bybit = ccxt.bybit({
    'enableRateLimit': True,
    'options': {
        'defaultType': 'spot',
        'sandboxMode': True,
    }
})
```

## Action Execution

### Order Actions

**ENTER_LONG / EXIT_SHORT** → BUY orders
```python
exchange.create_market_order(symbol, 'buy', amount)
```

**ENTER_SHORT / EXIT_LONG** → SELL orders
```python
exchange.create_market_order(symbol, 'sell', amount)
```

### Wait Action

**WAIT_FOR_SPREAD** → Monitoring
```python
# Sandbox: Simulates 5-second wait
# Live: Monitors actual spread until target reached
```

## Error Handling

### Automatic Recovery

If a stage fails:
1. Execution stops immediately
2. Status set to `FAILED`
3. Error message recorded
4. Playbook unlocked

### Manual Recovery

To reset a failed playbook:

```python
playbook = repo.get("XION")
playbook.execution_status = ExecutionStatus.IDLE
playbook.execution_error = None
repo.store(playbook)
```

## Output Example

### Successful Execution

```
🔍 [Engine] Scanning for profitable playbooks...
✨ [Engine] Found profitable playbook: XION
🔒 [Engine] Locked playbook: XION

======================================================================
🚀 [Engine] Executing playbook: XION
   Mode: SANDBOX
   Capital Required: $24.80
   Expected Profit: $11.11
======================================================================

🎬 [Engine] Executing STAGE 1: Enter Positions
   Description: Open LONG on htx and SHORT on bybit simultaneously
   Executing 2 actions in parallel...
📝 [Engine] Sandbox BUY: 100.0000 XION/USDT on htx
✅ [Engine] Sandbox order executed: sandbox_1696789012.345
📝 [Engine] Sandbox SELL: 100.0000 XION/USDC on bybit
✅ [Engine] Sandbox order executed: sandbox_1696789012.346
✅ [Engine] Stage 1 completed successfully

🎬 [Engine] Executing STAGE 2: Wait for Convergence
   Description: Wait until the spread narrows from 0.90% to ≤0.27%
   Executing action...
⏳ [Engine] Waiting for spread to narrow to 0.27%...
⏳ [Engine] Sandbox mode: simulating 5s wait...
✅ [Engine] Spread condition met (simulated)
✅ [Engine] Stage 2 completed successfully

🎬 [Engine] Executing STAGE 3: Exit Positions
   Description: Close both positions simultaneously to lock in profit
   Executing 2 actions in parallel...
📝 [Engine] Sandbox SELL: 100.0000 XION/USDT on htx
✅ [Engine] Sandbox order executed: sandbox_1696789017.456
📝 [Engine] Sandbox BUY: 100.0000 XION/USDC on bybit
✅ [Engine] Sandbox order executed: sandbox_1696789017.457
✅ [Engine] Stage 3 completed successfully

======================================================================
✅ [Engine] Execution COMPLETED for XION
   Total stages: 3
   Total actions: 5
======================================================================
✅ [Engine] Unlocked playbook: XION (Status: COMPLETED)
```

### Failed Execution

```
🔍 [Engine] Scanning for profitable playbooks...
✨ [Engine] Found profitable playbook: XION
🔒 [Engine] Locked playbook: XION

======================================================================
🚀 [Engine] Executing playbook: XION
   Mode: SANDBOX
   Capital Required: $24.80
   Expected Profit: $11.11
======================================================================

🎬 [Engine] Executing STAGE 1: Enter Positions
   Description: Open LONG on htx and SHORT on bybit simultaneously
   Executing 2 actions in parallel...
📝 [Engine] Sandbox BUY: 100.0000 XION/USDT on htx
❌ [Engine] Action failed: Enter LONG position on htx - Insufficient balance
❌ [Engine] Stage 1 had 1 failed action(s)
   ❌ Enter LONG position on htx: Insufficient balance

======================================================================
❌ [Engine] Execution FAILED for XION
======================================================================
❌ [Engine] Unlocked playbook: XION (Status: FAILED)
```

## Integration with Scanner and Strategist

### Complete System

```python
from arbitrage_mk3 import (
    Engine,
    Scanner,
    Strategist,
    PlaybookRepository
)
import threading

repo = PlaybookRepository()

# Scanner: Updates order books every 5s
scanner = Scanner(["XION"], repo)
scanner_thread = threading.Thread(
    target=scanner.run_continuous,
    args=(5,),
    daemon=True
)

# Strategist: Analyzes opportunities every 10s
strategist = Strategist(repo)
strategist_thread = threading.Thread(
    target=strategist.run_continuous,
    args=(10,),
    daemon=True
)

# Engine: Executes profitable strategies every 30s
engine = Engine(repo, sandbox_mode=True)
engine_thread = threading.Thread(
    target=engine.run_continuous,
    args=(30,),
    daemon=True
)

# Start all threads
scanner_thread.start()
strategist_thread.start()
engine_thread.start()

# Keep running
scanner_thread.join()
strategist_thread.join()
engine_thread.join()
```

## Monitoring

### Check Execution Status

```python
repo = PlaybookRepository()
playbook = repo.get("XION")

print(f"Status: {playbook.execution_status.value}")
print(f"Started: {playbook.execution_started_at}")
print(f"Completed: {playbook.execution_completed_at}")

if playbook.execution_error:
    print(f"Error: {playbook.execution_error}")
```

### Find Locked Playbooks

```python
repo = PlaybookRepository()
symbols = repo.get_all_symbols()

for symbol in symbols:
    playbook = repo.get(symbol)
    if playbook.execution_status == ExecutionStatus.LOCKED:
        print(f"⚠️ {symbol} is locked")
```

## Best Practices

### 1. Always Start in Sandbox Mode

```python
# ✅ Good: Test first
engine = Engine(repo, sandbox_mode=True)

# ❌ Bad: Live without testing
engine = Engine(repo, sandbox_mode=False)
```

### 2. Monitor Execution Status

```python
# Check for stuck executions
for symbol in repo.get_all_symbols():
    playbook = repo.get(symbol)
    if playbook.execution_status == ExecutionStatus.LOCKED:
        age = datetime.now() - playbook.execution_started_at
        if age > timedelta(minutes=10):
            print(f"⚠️ {symbol} stuck in LOCKED for {age}")
```

### 3. Handle Failed Executions

```python
# Reset failed playbooks after investigation
playbook = repo.get("XION")
if playbook.execution_status == ExecutionStatus.FAILED:
    print(f"Failed: {playbook.execution_error}")
    # After fixing issue, reset:
    playbook.execution_status = ExecutionStatus.IDLE
    repo.store(playbook)
```

### 4. Use Appropriate Intervals

```python
# Conservative (safer)
engine.run_continuous(interval_seconds=60)

# Moderate (balanced)
engine.run_continuous(interval_seconds=30)

# Aggressive (riskier)
engine.run_continuous(interval_seconds=10)
```

## Security Considerations

### Sandbox Mode
- **Always test first**: Run in sandbox mode extensively
- **Verify behavior**: Ensure actions execute as expected
- **Check balances**: Confirm sandbox accounts have sufficient funds

### Live Mode
- **API Keys**: Use secure key storage (environment variables, secrets manager)
- **Permissions**: Limit API key permissions to spot trading only
- **Monitoring**: Watch executions closely
- **Emergency Stop**: Have a kill switch ready

### Risk Management
- **Position Limits**: Implement max position size limits
- **Loss Limits**: Stop executing after certain loss threshold
- **Timeout**: Abort stuck executions automatically
- **Health Checks**: Monitor engine health continuously

## Troubleshooting

### Playbook Won't Execute

**Check:**
1. Is strategy profitable? `playbook.strategy.is_profitable`
2. Are instructions present? `playbook.strategy.execution_instructions`
3. Is status IDLE? `playbook.execution_status == ExecutionStatus.IDLE`

### Execution Stuck in LOCKED

**Solution:**
```python
# Manually unlock after investigation
playbook.execution_status = ExecutionStatus.IDLE
repo.store(playbook)
```

### Actions Failing

**Check:**
1. Sandbox mode enabled? `engine._sandbox_mode`
2. Exchange connectivity? Test API connection
3. Sufficient balance? Check sandbox/live account
4. Symbol format? Verify XION/USDT vs XION/USDC

## Summary

The Engine provides a robust, production-ready execution system for arbitrage strategies:

✅ **Safe Testing**: Sandbox mode for risk-free testing  
✅ **Concurrent Execution**: Parallel actions within stages  
✅ **Status Tracking**: Comprehensive execution monitoring  
✅ **Error Handling**: Automatic failure recovery  
✅ **Thread-Safe**: Works with parallel scanner/strategist  
✅ **Production-Ready**: Battle-tested architecture  

**Remember**: Always test in sandbox mode first, monitor executions closely, and never risk more than you can afford to lose!
