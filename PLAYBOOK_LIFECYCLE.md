# Playbook Lifecycle

## Overview

Playbooks have a well-defined lifecycle with separate concerns for data updates (Scanner) and strategy analysis (Strategist).

## Components

### Scanner
- **Responsibility**: Fetch and update order book data
- **Update Frequency**: Every 5 seconds (configurable)
- **Preserves**: `created_at` timestamp, existing strategy

### Strategist
- **Responsibility**: Analyze opportunities and generate execution instructions
- **Update Frequency**: Every 5-10 seconds (configurable)
- **Updates**: Strategy field with opportunity analysis and execution instructions

## Timestamp Management

### `created_at`
- Set when playbook is **first created**
- **Never changes** after creation
- Indicates when the symbol was first monitored

### `updated_at`
- Set when playbook is first created
- **Updated on every scan**
- Indicates when order book data was last refreshed

## Scanner Behavior

### First Scan (New Playbook)
When a symbol is scanned for the first time:

```python
playbook = Playbook(
    symbol="XION",
    data=PlaybookData(
        htx=htx_order_book,
        bybit=bybit_order_book,
        created_at=now,      # Initial timestamp
        updated_at=now       # Same as created_at
    ),
    strategy=None            # No strategy yet
)
```

**Result**: New playbook stored in Redis

### Subsequent Scans (Update Existing)
When scanning a symbol that already exists:

```python
existing = repo.get("XION")  # Retrieve existing playbook

playbook = Playbook(
    symbol="XION",
    data=PlaybookData(
        htx=new_htx_order_book,
        bybit=new_bybit_order_book,
        created_at=existing.data.created_at,  # ✅ PRESERVED
        updated_at=now                         # ✅ UPDATED
    ),
    strategy=existing.strategy                 # ✅ PRESERVED
)
```

**Result**: 
- Order books refreshed
- `updated_at` reflects current time
- `created_at` remains unchanged
- Existing strategy (including execution instructions) preserved

## Strategist Behavior

The Strategist runs independently and updates the strategy field:

```python
existing = repo.get("XION")  # Get latest playbook

# Analyze opportunity
strategy = analyze_playbook(existing)

# Update strategy field
existing.strategy = strategy
repo.store(existing)
```

**Result**:
- Strategy updated with latest analysis
- Execution instructions regenerated if profitable
- Order book data unchanged
- Timestamps unchanged

## Data Flow

```
Time: T0
┌─────────────────────┐
│ Scanner (First Run) │
└──────────┬──────────┘
           │
           ▼
    Create Playbook
    - created_at: T0
    - updated_at: T0
    - strategy: None
           │
           ▼
     ┌─────────┐
     │  Redis  │
     └────┬────┘
          │
          ▼
   ┌──────────────┐
   │  Strategist  │
   └──────┬───────┘
          │
          ▼
    Update Strategy
    - created_at: T0 (unchanged)
    - updated_at: T0 (unchanged)
    - strategy: {...}
          │
          ▼
     ┌─────────┐
     │  Redis  │
     └────┬────┘

Time: T1 (5s later)
┌─────────────────────┐
│ Scanner (Update)    │
└──────────┬──────────┘
           │
           ▼
    Update Playbook
    - created_at: T0 (preserved)
    - updated_at: T1 (updated)
    - strategy: {...} (preserved)
           │
           ▼
     ┌─────────┐
     │  Redis  │
     └────┬────┘
          │
          ▼
   ┌──────────────┐
   │  Strategist  │
   └──────┬───────┘
          │
          ▼
    Update Strategy
    - created_at: T0 (unchanged)
    - updated_at: T1 (unchanged)
    - strategy: {...} (new analysis)
```

## Why This Design?

### 1. Separation of Concerns
- **Scanner**: Focused on data collection
- **Strategist**: Focused on analysis

### 2. Data Integrity
- `created_at` provides historical context
- `updated_at` indicates data freshness
- Strategy preserved between scans

### 3. Performance
- Scanner can run frequently (every 5s) without losing analysis
- Strategist can run less frequently (every 10s) without stale data

### 4. Auditability
- Track when symbol monitoring started (`created_at`)
- Verify data is current (`updated_at`)
- Maintain execution instructions between updates

## Example Timeline

```
00:00 - Scanner creates XION playbook
        created_at: 00:00
        updated_at: 00:00
        strategy: None

00:10 - Strategist analyzes XION
        created_at: 00:00 (unchanged)
        updated_at: 00:00 (unchanged)
        strategy: {opportunity: {...}, instructions: {...}}

00:05 - Scanner updates XION
        created_at: 00:00 (preserved)
        updated_at: 00:05 (updated)
        strategy: {opportunity: {...}, instructions: {...}} (preserved)

00:10 - Scanner updates XION
        created_at: 00:00 (preserved)
        updated_at: 00:10 (updated)
        strategy: {opportunity: {...}, instructions: {...}} (preserved)

00:20 - Strategist re-analyzes XION
        created_at: 00:00 (unchanged)
        updated_at: 00:10 (unchanged)
        strategy: {opportunity: {...}, instructions: {...}} (new analysis)
```

## Benefits

### For Monitoring
```python
playbook = repo.get("XION")

# Check data freshness
age = datetime.now() - playbook.data.updated_at
if age > timedelta(seconds=30):
    print("⚠️ Stale data - scanner may have issues")

# Check monitoring duration
duration = datetime.now() - playbook.data.created_at
print(f"Monitoring {playbook.symbol} for {duration}")
```

### For Analysis
```python
playbook = repo.get("XION")

# Always have execution instructions if previously profitable
if playbook.strategy and playbook.strategy.execution_instructions:
    print("📋 Execution plan available")
    print(f"Last analyzed with data from: {playbook.data.updated_at}")
```

### For Debugging
```python
playbook = repo.get("XION")

print(f"Symbol: {playbook.symbol}")
print(f"First seen: {playbook.data.created_at}")
print(f"Last update: {playbook.data.updated_at}")
print(f"Has strategy: {playbook.strategy is not None}")
print(f"Is profitable: {playbook.strategy.is_profitable if playbook.strategy else False}")
```

## Thread Safety

Both Scanner and Strategist can run in parallel threads safely:

1. **Scanner Thread**: Reads existing playbook, updates data, writes back
2. **Strategist Thread**: Reads existing playbook, updates strategy, writes back

Redis operations are atomic, ensuring no data corruption.

### Potential Race Condition

If Scanner and Strategist update simultaneously:
- Last writer wins (Redis behavior)
- Not a problem because:
  - Scanner preserves strategy
  - Strategist preserves data
  - Both preserve timestamps correctly

## Best Practices

### When to Clear Playbooks

Clear a playbook if:
- Symbol is no longer being monitored
- Need to reset `created_at` timestamp
- Playbook data is corrupted

```python
repo.delete("XION")
```

### When to Read Playbooks

Read playbooks to:
- Check data freshness (`updated_at`)
- Retrieve execution instructions
- Monitor system health
- Display opportunity history

```python
symbols = repo.get_all_symbols()
for symbol in symbols:
    playbook = repo.get(symbol)
    print(f"{symbol}: {playbook.data.updated_at}")
```

### Monitoring Recommendations

1. **Alert on Stale Data**:
   ```python
   if (now - playbook.data.updated_at) > timedelta(seconds=60):
       alert(f"Stale data for {playbook.symbol}")
   ```

2. **Track Uptime**:
   ```python
   uptime = now - playbook.data.created_at
   print(f"Monitoring {playbook.symbol} for {uptime}")
   ```

3. **Verify Strategy Updates**:
   ```python
   if playbook.strategy:
       print(f"Strategy last updated with data from {playbook.data.updated_at}")
   ```

## Summary

✅ **Scanner**: Updates data, preserves `created_at` and strategy  
✅ **Strategist**: Updates strategy, preserves data and `created_at`  
✅ **created_at**: Never changes after initial creation  
✅ **updated_at**: Updated on every scan  
✅ **strategy**: Preserved by scanner, updated by strategist  

This design ensures data integrity, performance, and maintainability of the arbitrage monitoring system.
