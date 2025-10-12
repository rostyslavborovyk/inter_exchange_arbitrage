# Order Book Data Collection

This directory contains tools for collecting real-time order book data from cryptocurrency exchanges for analysis.

## Available Collectors

### 1. HTTP Collector (`orderbook_collector_http.py`)
Traditional REST API polling approach.

**How it works:**
- Polls exchange APIs every ~1 second
- Uses `fetch_order_book()` from CCXT library
- Controlled polling rate
- More predictable behavior

**Pros:**
- ✅ Simple and reliable
- ✅ Rate limit control
- ✅ Easy to debug
- ✅ Consistent timing

**Cons:**
- ❌ Higher latency (~1s between updates)
- ❌ Higher API rate limit usage
- ❌ May miss rapid price changes
- ❌ More network overhead

### 2. WebSocket Collector (`orderbook_collector_websocket.py`)
Real-time WebSocket streaming approach.

**How it works:**
- Maintains persistent WebSocket connections
- Receives updates as they happen on the exchange
- Event-driven data collection
- Automatic reconnection on disconnect

**Pros:**
- ✅ Real-time updates (10-100+ per second)
- ✅ Lower latency (<100ms)
- ✅ Lower rate limit usage
- ✅ Captures all price changes
- ✅ More efficient bandwidth usage

**Cons:**
- ⚠️ Requires stable network connection
- ⚠️ More complex error handling
- ⚠️ Variable update frequency
- ⚠️ Exchange-specific implementations

## Data Format

Both collectors save data in the same CSV format:

```csv
timestamp,highest_bid,bid_size,lowest_ask,ask_size
1697123456.789,2.5123,1000.5,2.5125,950.3
```

**Fields:**
- `timestamp`: Unix timestamp (seconds with milliseconds)
- `highest_bid`: Best bid price (highest price buyers are willing to pay)
- `bid_size`: Volume at best bid
- `lowest_ask`: Best ask price (lowest price sellers are willing to accept)
- `ask_size`: Volume at best ask

## Usage

### HTTP Collector

```python
# Edit orderbook_collector_http.py to set symbols and duration
symbols = ["XRP", "BTC", "ETH"]  # Line 96

# Run
python src/arbitrage_mk3/data_mining/orderbook_collector_http.py
```

**Configuration:**
- `duration`: Collection time in seconds (default: 1200 = 20 min)
- Line 105: `OrderbookCollector(120)` - set duration here

### WebSocket Collector

```python
# Edit orderbook_collector_websocket.py to set symbols and duration
symbols = ["XRP"]  # Line 267

# Run
python src/arbitrage_mk3/data_mining/orderbook_collector_websocket.py
```

**Configuration:**
- `duration`: Collection time in seconds (default: 120 = 2 min)
- Line 273: `OrderbookCollectorWebSocket(duration=120)` - set duration here

## Output Structure

```
data/
├── slugs.txt                    # List of all collection sessions
├── htx/
│   ├── 2025-10-12T14:30:45_xrp_usdt.csv
│   └── ...
└── bybit/
    ├── 2025-10-12T14:30:45_xrp_usdc.csv
    └── ...
```

## Performance Comparison

Based on testing with XRP:

| Metric | HTTP Collector | WebSocket Collector |
|--------|---------------|---------------------|
| Update Frequency | ~1 per second | 10-100+ per second |
| Latency | ~500-1000ms | ~50-100ms |
| Data Points (2 min) | ~120 | 1000-12000 |
| API Calls | 240 (120 per exchange) | 2 (initial connection) |
| Missed Updates | Possible | Rare |
| CPU Usage | ~2-3% | ~1-2% |

## Analyzing Collected Data

Use the analysis script to visualize the collected data:

```python
# Edit analyse.py to set the slug
slug = "2025-10-12T14:30:45"  # Line 56

# Run
python src/arbitrage_mk3/data_mining/analyse.py
```

This will generate an interactive plot showing:
- Price comparison between exchanges
- Spread divergence over time
- Convergence trade P&L calculator

## When to Use Which Collector

### Use HTTP Collector when:
- Testing or development
- Need consistent, predictable update intervals
- Network stability is a concern
- Collecting data for longer periods (hours)
- Rate limits are not a concern

### Use WebSocket Collector when:
- Need real-time, high-frequency data
- Analyzing rapid price movements
- Looking for micro-arbitrage opportunities
- Studying order book dynamics
- Collecting for convergence trading analysis

## Tips & Best Practices

### General
1. **Start with short durations** (60-120 seconds) to test
2. **Monitor disk space** - high-frequency data can accumulate quickly
3. **Check exchange status** before long collections
4. **Keep slugs.txt** for tracking collection sessions

### HTTP Collector
- Adjust sleep time if you need slower collection
- Use for overnight/multi-hour collections
- More forgiving of network issues

### WebSocket Collector
- Better for short, high-quality collections
- Watch for disconnections in logs
- Ideal for analyzing specific time windows
- May generate very large CSV files

## Troubleshooting

### HTTP Collector Issues

**"Rate limit exceeded":**
- Increase sleep time in line 69
- Reduce number of symbols collected

**"Connection timeout":**
- Check internet connection
- Verify exchange status
- Increase timeout in CCXT config

### WebSocket Collector Issues

**"Connection closed" frequently:**
- Check network stability
- Verify firewall allows WebSocket connections
- Check exchange WebSocket status

**"No data being collected":**
- Verify symbol format (HTX uses lowercase)
- Check subscription messages in logs
- Ensure exchange supports the symbol

**"Large gaps in timestamps":**
- Indicates connection issues
- Check logs for reconnection messages
- Consider using HTTP collector instead

## Dependencies

Both collectors require:
- `websockets>=12.0` (WebSocket collector only)
- `ccxt>=4.0.0`
- `asyncio` (built-in)

Install with:
```bash
uv pip install -e .
```

## Examples

### Collect 2 minutes of XRP data via WebSocket
```bash
python src/arbitrage_mk3/data_mining/orderbook_collector_websocket.py
```

### Collect 20 minutes of multiple symbols via HTTP
Edit line 96 to add symbols, then:
```bash
python src/arbitrage_mk3/data_mining/orderbook_collector_http.py
```

### Analyze collected data
Edit line 56 with your slug, then:
```bash
python src/arbitrage_mk3/data_mining/analyse.py
```

## Future Improvements

- [ ] Unified interface for both collectors
- [ ] Automatic collector selection based on duration
- [ ] Real-time preview during collection
- [ ] Data quality metrics (gaps, latency)
- [ ] Compression for large datasets
- [ ] Database storage option
- [ ] Multi-symbol concurrent collection for WebSocket

