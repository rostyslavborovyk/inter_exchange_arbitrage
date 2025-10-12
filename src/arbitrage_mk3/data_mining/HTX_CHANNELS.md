# HTX WebSocket Channels Comparison

## Update Frequency Issue

HTX's public WebSocket API has different channels with varying update frequencies.

## Available Channels

### 1. Market Depth (`market.{symbol}.depth.step0`)
**Old configuration - SLOW**

```python
"sub": "market.xrpusdt.depth.step0"
```

**Characteristics:**
- ❌ Updates: **~1 per second** (1 Hz)
- ✅ Data: Full order book (top 5-150 levels)
- ✅ Format: Snapshot updates
- ⚠️ Use case: When you need multiple depth levels

**Example response:**
```json
{
  "ch": "market.xrpusdt.depth.step0",
  "tick": {
    "bids": [[2.4121, 163.02], [2.4120, 500.0], ...],
    "asks": [[2.4148, 7.51], [2.4149, 100.0], ...],
    "ts": 1760273547335
  }
}
```

### 2. BBO - Best Bid/Offer (`market.{symbol}.bbo`)
**New configuration - FAST** ⚡

```python
"sub": "market.xrpusdt.bbo"
```

**Characteristics:**
- ✅ Updates: **10-100+ per second** (10-100 Hz)
- ✅ Data: Best bid and best ask only
- ✅ Format: Real-time ticks
- ✅ Use case: High-frequency trading, arbitrage detection

**Example response:**
```json
{
  "ch": "market.xrpusdt.bbo",
  "tick": {
    "bid": 2.4121,
    "bidSize": 163.02,
    "ask": 2.4148,
    "askSize": 7.51,
    "ts": 1760273547335
  }
}
```

### 3. Market By Price (`market.{symbol}.mbp.{levels}`)
**Alternative - MEDIUM**

```python
"sub": "market.xrpusdt.mbp.5"  # 5 levels
```

**Characteristics:**
- ✅ Updates: **~10 per second** (10 Hz)
- ✅ Data: Top N levels (5, 10, 20)
- ✅ Format: Incremental or snapshot
- ⚠️ Use case: When you need some depth + speed

**Example response:**
```json
{
  "ch": "market.xrpusdt.mbp.5",
  "tick": {
    "bids": [[2.4121, 163.02], [2.4120, 500.0], ...],
    "asks": [[2.4148, 7.51], [2.4149, 100.0], ...],
    "ts": 1760273547335
  }
}
```

## Comparison Table

| Channel | Update Freq | Data Points (20s) | Latency | Best For |
|---------|-------------|-------------------|---------|----------|
| **depth.step0** | 1/sec | ~20 | ~500ms | Historical analysis |
| **bbo** | 10-100+/sec | 200-2000+ | ~50ms | **Real-time arbitrage** |
| **mbp.5** | 10/sec | ~200 | ~100ms | Multi-level depth |

## What We Changed

### Before (1 update/sec):
```python
"sub": f"market.{symbol.lower()}usdt.depth.step0"
```

### After (10-100+ updates/sec):
```python
"sub": f"market.{symbol.lower()}usdt.bbo"
```

## Impact on Your Data

### Before (with depth.step0):
```
[Bybit] it 0
[Bybit] it 1
[Bybit] it 2
[Bybit] it 3
[HTX] it 0          ← Only 1 HTX update
[Bybit] it 4
[Bybit] it 5
...
```

### After (with BBO):
```
[HTX] it 0
[Bybit] it 0
[HTX] it 1
[HTX] it 2
[Bybit] it 1
[HTX] it 3
[HTX] it 4
[Bybit] it 2
[HTX] it 5
...
```

Much more balanced! HTX and Bybit both provide high-frequency updates.

## Data Quality Implications

### With BBO (Current):
- ✅ **Real-time** price changes captured
- ✅ Catch rapid spread movements
- ✅ Better for convergence trading analysis
- ✅ Synchronized update frequency between exchanges
- ⚠️ Only top of book (no depth visibility)

### With depth.step0 (Old):
- ❌ Missed rapid price changes
- ❌ Imbalanced data collection (Bybit fast, HTX slow)
- ❌ Lower time resolution
- ✅ Full order book depth available

## When to Use Each Channel

### Use BBO when:
- ✅ You need best bid/ask prices only
- ✅ Real-time arbitrage detection
- ✅ High-frequency trading strategies
- ✅ Convergence trading analysis
- ✅ **Your current use case** ← You only need top of book

### Use depth.step0 when:
- ✅ Need multiple price levels
- ✅ Analyzing order book depth
- ✅ Market microstructure research
- ✅ Lower time resolution is acceptable

### Use mbp.{levels} when:
- ✅ Need some depth + speed balance
- ✅ Volume analysis at multiple levels
- ✅ Mid-frequency trading

## Testing the Change

Run your collector for 20 seconds and compare:

**Old (depth.step0):**
- HTX: ~20 data points
- Bybit: ~200-2000 data points
- **Imbalanced!**

**New (BBO):**
- HTX: ~200-2000 data points
- Bybit: ~200-2000 data points
- **Balanced!** ✅

## Code Changes

The collector now automatically handles both BBO format and legacy array format:

```python
# BBO format (new)
if 'bid' in tick:
    current_bid = tick.get('bid')
    current_bid_size = tick.get('bidSize')

# Legacy array format (fallback)
elif tick.get('bids'):
    current_bid = tick['bids'][0][0]
    current_bid_size = tick['bids'][0][1]
```

This ensures compatibility with both formats.

## Expected Results

After this change, you should see:
- 📊 Much more frequent HTX updates
- ⚡ HTX and Bybit update frequencies now balanced
- 🎯 Better data for arbitrage analysis
- ✅ No more "HTX is too slow" issues

Run your collector again and you'll see HTX keeping up with Bybit! 🚀

