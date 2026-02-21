import datetime
import threading
import time
import json
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
from ccxt.async_support import Exchange
from matplotlib.widgets import Cursor
import redis
from typing import Any

from arbitrage_mk3.models import LatestOrderbookData
from arbitrage_mk3.market_data.orderbook_repository import OrderbookRepository
from arbitrage_mk3.strategy.analysis import get_analysis
from arbitrage_mk3.core.config import settings

class RealTimeDashboard:
    """Real-time dashboard for monitoring arbitrage opportunities."""

    def __init__(self,
                 orderbook_repo: OrderbookRepository,
                 exchanges: list[Exchange],
                 update_interval_ms: int = 100,
                 max_data_points: int = 5000,
                 price_range: tuple[float, float] = (100000, 120000),
                 time_window_minutes: int = 1):
        """
        Initialize the real-time dashboard.

        Args:
            orderbook_repo: Repository for timeseries data
            symbol: Trading symbol to monitor (e.g., "BTC", "XRP")
            exchanges: List of exchange names to monitor
            update_interval_ms: Update interval in milliseconds (default: 100ms)
            max_data_points: Maximum number of data points to keep in memory
            price_range: Tuple of (min_price, max_price) for the main chart (default: 100k-120k)
            time_window_minutes: Time window in minutes to display (default: 1 minute)
        """
        self.orderbook_repo = orderbook_repo
        self.symbol = settings.DASHBOARD_SYMBOL
        self.exchanges = [e.id for e in exchanges]
        self.update_interval_ms = update_interval_ms
        self.max_data_points = max_data_points
        self.price_range = price_range
        self.time_window_minutes = time_window_minutes

        # Data storage
        self.data_buffer: dict[str, list[tuple[datetime.datetime, float, float]]] = {}
        # Format: {exchange: [(timestamp, bid, ask), ...]}
        
        # Signal storage for Redis signals
        self.signal_buffer: list[dict[str, Any]] = []
        # Format: [{"timestamp": datetime, "signal_data": {...}, "spread_value": float}, ...]

        # Matplotlib setup
        self.fig = None
        self.axes = None
        self.lines = {}
        self.annotations = {}
        self.widgets = {}

        # Control flags
        self.running = False
        self.update_thread = None
        
        # Redis setup
        self.redis_client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=settings.REDIS_DB,
            password=settings.REDIS_PASSWORD if settings.REDIS_PASSWORD else None,
            decode_responses=True
        )
        self.redis_thread = None

        # Initialize data buffers
        for exchange in exchanges:
            self.data_buffer[exchange.id] = []
    
    def _redis_listener(self):
        """Background thread for listening to Redis signals."""
        print(f"🔊 Starting Redis listener on channel: {settings.REDIS_SIGNAL_CHANNEL}")
        
        try:
            # Test Redis connection first
            self.redis_client.ping()
            print("✅ Redis connection successful")
        except Exception as e:
            print(f"❌ Redis connection failed: {e}")
            return
            
        pubsub = self.redis_client.pubsub()
        pubsub.subscribe(settings.REDIS_SIGNAL_CHANNEL)
        print(f"📡 Subscribed to Redis channel: {settings.REDIS_SIGNAL_CHANNEL}")
        
        try:
            for message in pubsub.listen():
                print(f"🔍 Redis message received: {message['type']}")
                if message['type'] == 'message' and self.running:
                    try:
                        signal_data = json.loads(message['data'])
                        print(f"📡 Parsed signal data: {signal_data}")
                        
                        # Convert to timezone-naive datetime for consistency
                        timestamp = datetime.datetime.fromisoformat(signal_data['timestamp'].replace('Z', '+00:00'))
                        timestamp = timestamp.replace(tzinfo=datetime.UTC)  # Make timezone-naive
                        
                        # Calculate spread value for visualization
                        spread_value = self._calculate_signal_spread(signal_data)
                        print(f"📊 Calculated spread value: {spread_value}")

                        if signal_data["buy_exchange"] == "binance":
                            spread_value = -spread_value

                        # Store signal with metadata
                        signal_entry = {
                            "timestamp": timestamp,
                            "signal_data": signal_data,
                            "spread_value": spread_value
                        }
                        
                        # Add to buffer and maintain size limit
                        self.signal_buffer.append(signal_entry)
                        if len(self.signal_buffer) > self.max_data_points:
                            self.signal_buffer = self.signal_buffer[-self.max_data_points:]

                        print(self.signal_buffer)
                        print(f"📡 Signal stored in buffer. Total signals: {len(self.signal_buffer)}")
                        print(f"📡 Signal: {signal_data['action']} - {signal_data['buy_exchange']} → {signal_data['sell_exchange']}")
                        
                    except (json.JSONDecodeError, KeyError, ValueError) as e:
                        print(f"❌ Error processing Redis signal: {e}")
                        print(f"❌ Raw message data: {message.get('data', 'No data')}")
                        
        except Exception as e:
            print(f"❌ Redis listener error: {e}")
        finally:
            pubsub.close()
            print("🔌 Redis listener closed")
    
    def _calculate_signal_spread(self, signal_data: dict) -> float:
        """Calculate spread value for signal visualization."""
        try:
            # Get current spread data
            latest_data = self._get_latest_data()
            buy_exchange = signal_data.get('buy_exchange')
            sell_exchange = signal_data.get('sell_exchange')
            
            if (buy_exchange in latest_data and sell_exchange in latest_data and
                latest_data[buy_exchange].highest_bid and latest_data[sell_exchange].lowest_ask):
                
                # Calculate arbitrage spread: sell_exchange_bid - buy_exchange_ask
                spread = latest_data[sell_exchange].highest_bid - latest_data[buy_exchange].lowest_ask
                return spread
                
        except Exception as e:
            print(f"Error calculating signal spread: {e}")
            
        return 0.0

    def _get_latest_data(self) -> dict[str, LatestOrderbookData]:
        """Get latest orderbook data from all exchanges."""
        latest_data = {}
        for exchange in self.exchanges:
            data = self.orderbook_repo.get_latest_orderbook_data(exchange, self.symbol)
            if data and data.highest_bid is not None and data.lowest_ask is not None:
                latest_data[exchange] = data
        return latest_data

    def _update_data_buffer(self):
        """Update the data buffer with latest data from timeseries."""
        try:
            latest_data = self._get_latest_data()
            current_time = datetime.datetime.now(tz=datetime.UTC)
            cutoff_time = current_time - datetime.timedelta(minutes=self.time_window_minutes)

            for exchange, data in latest_data.items():
                if exchange in self.data_buffer and data.highest_bid is not None and data.lowest_ask is not None:
                    # Add new data point
                    self.data_buffer[exchange].append((
                        current_time,
                        data.highest_bid,
                        data.lowest_ask
                    ))

                    # Filter data to only keep data within the time window
                    self.data_buffer[exchange] = [
                        point for point in self.data_buffer[exchange]
                        if point[0] >= cutoff_time
                    ]

                    # Also keep only the last max_data_points as a safety measure
                    if len(self.data_buffer[exchange]) > self.max_data_points:
                        self.data_buffer[exchange] = self.data_buffer[exchange][-self.max_data_points:]
        except Exception as e:
            print(f"Error updating data buffer: {e}")

    def _setup_plots(self):
        """Setup the matplotlib plots and axes."""
        # Create figure with subplots - 75% width for plots, 25% for widgets
        self.fig = plt.figure(figsize=(20, 12))
        
        # Create main plot area (75% width)
        self.axes = []
        ax_main = plt.subplot2grid((2, 4), (0, 0), colspan=3, rowspan=1)
        ax_spread = plt.subplot2grid((2, 4), (1, 0), colspan=3, rowspan=1)
        self.axes = [ax_main, ax_spread]

        # Main price plot
        ax_main.set_title(f'{self.symbol.upper()} Real-time Price Comparison')
        ax_main.set_xlabel('Time')
        ax_main.set_ylabel('Price')
        ax_main.set_ylim(self.price_range[0], self.price_range[1])  # Set fixed price range
        ax_main.grid(True, alpha=0.5)

        # Spread plot
        ax_spread.set_title('Arbitrage Spreads (Real-time)')
        ax_spread.set_xlabel('Time')
        ax_spread.set_ylabel('Spread')
        ax_spread.axhline(y=0, color='black', linestyle='--', alpha=0.5)
        ax_spread.grid(True, alpha=0.5)

        # Initialize lines for each exchange
        colors = ['blue', 'red', 'green', 'orange', 'purple', 'brown']
        for i, exchange in enumerate(self.exchanges):
            color = colors[i % len(colors)]

            # Main plot lines
            self.lines[f'{exchange}_bid'] = ax_main.plot([], [],
                label=f'{exchange.upper()} Bid', color=color, linestyle='-', linewidth=1.5)[0]
            self.lines[f'{exchange}_ask'] = ax_main.plot([], [],
                label=f'{exchange.upper()} Ask', color=color, linestyle='--', linewidth=1.5)[0]

            # Spread plot lines (will be calculated between exchanges)
            if i > 0:
                for j in range(i):
                    other_exchange = self.exchanges[j]
                    self.lines[f'spread_{other_exchange}_{exchange}'] = ax_spread.plot([], [],
                        label=f'{other_exchange.upper()} → {exchange.upper()}',
                        color=color, alpha=0.7, linewidth=1)[0]


        # Add legends
        ax_main.legend(loc='upper right')
        ax_spread.legend(loc='upper right')
        
        # Create right-side widget area
        self._setup_right_widgets()

        # Add annotations for real-time data display
        self.annotations['main'] = ax_main.annotate('', xy=(0, 0), xytext=(10, 10),
            textcoords='offset points',
            bbox=dict(boxstyle='round,pad=0.5', fc='yellow', alpha=0.8),
            fontsize=8)
        self.annotations['main'].set_visible(False)

        self.annotations['spread'] = ax_spread.annotate('', xy=(0, 0), xytext=(10, 10),
            textcoords='offset points',
            bbox=dict(boxstyle='round,pad=0.5', fc='lightblue', alpha=0.8),
            fontsize=8)
        self.annotations['spread'].set_visible(False)
        
        # Initialize signal dots for spread plot - we'll create individual scatter plots for each exchange pair
        self.signal_dots = {}  # Dictionary to store scatter plots for different exchange pairs
        self.signal_dot_data = []  # Store (timestamp, spread_value, signal_data) tuples
        
        # Define colors for different exchange pairs
        self.exchange_pair_colors = {
            ('binance', 'htx'): 'green',
            ('htx', 'binance'): 'orange',
            ('binance', 'bybit'): 'lime',
            ('bybit', 'binance'): 'yellow',
            ('htx', 'bybit'): 'cyan',
            ('bybit', 'htx'): 'magenta'
        }
        
        # Create scatter plots for each exchange pair
        for (buy_exchange, sell_exchange), color in self.exchange_pair_colors.items():
            scatter = ax_spread.scatter([], [], c=color, s=50, alpha=0.8, 
                                      label=f'{buy_exchange.upper()} → {sell_exchange.upper()}', 
                                      zorder=5)
            self.signal_dots[(buy_exchange, sell_exchange)] = scatter

        # Add cursor for interactive data inspection
        cursor = Cursor(ax_main, useblit=True, color='red', linewidth=1)

        plt.tight_layout()

    def _setup_right_widgets(self):
        """Setup the right-side widget area with signal list and analysis."""
        # Create text widgets for the right side
        self.widgets = {}
        
        # Analysis Statistics Widget (top right)
        self.widgets['analysis'] = self.fig.text(
            0.78, 0.75,  # Position: x=78% of figure width, y=75% of figure height
            "Analysis Statistics:\n\nLoading...",
            fontsize=10,
            ha='left', va='top',
            bbox=dict(boxstyle='round,pad=0.5', fc='lightblue', alpha=0.8)
        )
        
        # Signal List Widget (bottom right)
        self.widgets['signals'] = self.fig.text(
            0.78, 0.25,  # Position: x=78% of figure width, y=25% of figure height
            "Recent Signals:\n\nNo signals received",
            fontsize=9,
            ha='left', va='top',
            bbox=dict(boxstyle='round,pad=0.5', fc='lightyellow', alpha=0.8)
        )
        
        # Exchange Prices Widget (middle right)
        self.widgets['prices'] = self.fig.text(
            0.78, 0.50,  # Position: x=78% of figure width, y=50% of figure height
            "Current Prices:\n\nLoading...",
            fontsize=9,
            ha='left', va='top',
            bbox=dict(boxstyle='round,pad=0.5', fc='lightgreen', alpha=0.8)
        )

    def _update_plots(self):
        """Update all plots with latest data."""
        try:
            if not self.data_buffer or not any(self.data_buffer.values()):
                return

            # Update main price plot
            ax_main = self.axes[0]
            all_prices = []

            for exchange in self.exchanges:
                if exchange in self.data_buffer and self.data_buffer[exchange]:
                    data = self.data_buffer[exchange]
                    timestamps = [point[0] for point in data]
                    bids = [point[1] for point in data]
                    asks = [point[2] for point in data]

                    # Collect all prices for dynamic range calculation
                    all_prices.extend(bids)
                    all_prices.extend(asks)

                    # Update bid line
                    if f'{exchange}_bid' in self.lines:
                        self.lines[f'{exchange}_bid'].set_data(timestamps, bids)
                    # Update ask line
                    if f'{exchange}_ask' in self.lines:
                        self.lines[f'{exchange}_ask'].set_data(timestamps, asks)

            # Update spread plot
            ax_spread = self.axes[1]
            if len(self.exchanges) >= 2:
                # Calculate spreads between exchanges
                for i in range(1, len(self.exchanges)):
                    exchange1 = self.exchanges[0]
                    exchange2 = self.exchanges[i]

                    if (exchange1 in self.data_buffer and self.data_buffer[exchange1] and
                        exchange2 in self.data_buffer and self.data_buffer[exchange2]):

                        # Align timestamps and calculate spread
                        data1 = self.data_buffer[exchange1]
                        data2 = self.data_buffer[exchange2]

                        # Simple alignment: use the shorter dataset
                        min_len = min(len(data1), len(data2))
                        if min_len > 0:
                            timestamps = [data1[i][0] for i in range(min_len)]
                            spreads = [data2[i][1] - data1[i][2] for i in range(min_len)]  # bid2 - ask1

                            spread_key = f'spread_{exchange1}_{exchange2}'
                            if spread_key in self.lines:
                                self.lines[spread_key].set_data(timestamps, spreads)

            # Auto-scale axes
            for i, ax in enumerate(self.axes):
                if i == 0:  # Main price plot - use dynamic price range
                    if all_prices:
                        min_price = min(all_prices)
                        max_price = max(all_prices)
                        # Add some padding (1% on each side)
                        price_range = max_price - min_price
                        padding = price_range * 0.01
                        ax.set_ylim(min_price - padding, max_price + padding)
                    else:
                        # Fallback to configured range if no data
                        ax.set_ylim(self.price_range[0], self.price_range[1])

                    # Set time window for x-axis (and align spreads axis to match)
                    if self.data_buffer and any(self.data_buffer.values()):
                        current_time = datetime.datetime.now(tz=datetime.UTC)
                        start_time = current_time - datetime.timedelta(minutes=self.time_window_minutes)
                        ax.set_xlim(start_time, current_time)
                        # Keep arbitrage spreads x-axis aligned with the main plot
                        self.axes[1].set_xlim(start_time, current_time)
                elif i == 1:  # Spreads plot - autoscale only Y, keep X aligned to main
                    ax.relim()
                    ax.autoscale_view(scalex=False, scaley=True)
                else:
                    ax.relim()
                    ax.autoscale_view()

            # Update signal dots
            self._update_signal_dots()
            
            # Update all widgets
            self._update_analysis_display()
            self._update_signal_list()
            self._update_price_display()
            
            # Update the display
            self.fig.canvas.draw_idle()
        except Exception as e:
            print(f"Error updating plots: {e}")

    def _update_signal_dots(self):
        """Update signal dots on the spread plot."""
        try:
            print(f"🔍 Updating signal dots. Buffer size: {len(self.signal_buffer)}")
            
            if not self.signal_buffer:
                print("📊 No signals in buffer, clearing dots")
                # Clear all existing dots first
                for scatter in self.signal_dots.values():
                    scatter.set_offsets(np.array([]).reshape(0, 2))
                self.signal_dot_data = []
                return
                
            # Filter signals within time window
            current_time = datetime.datetime.now(tz=datetime.UTC)
            cutoff_time = current_time - datetime.timedelta(minutes=self.time_window_minutes)
            
            # Get signals within time window
            recent_signals = [
                signal for signal in self.signal_buffer 
                if cutoff_time <= signal["timestamp"] <= current_time
            ]
            
            print(f"📊 Recent signals within {self.time_window_minutes}min: {len(recent_signals)}")
            
            if recent_signals:
                # Group signals by exchange pair
                signals_by_pair = {}
                for signal in recent_signals:
                    signal_data = signal["signal_data"]
                    buy_exchange = signal_data.get('buy_exchange')
                    sell_exchange = signal_data.get('sell_exchange')
                    pair = (buy_exchange, sell_exchange)
                    
                    if pair not in signals_by_pair:
                        signals_by_pair[pair] = []
                    signals_by_pair[pair].append(signal)
                
                # Update each exchange pair's scatter plot
                for (buy_exchange, sell_exchange), signals in signals_by_pair.items():
                    if (buy_exchange, sell_exchange) in self.signal_dots:
                        timestamps = [signal["timestamp"] for signal in signals]
                        spread_values = [signal["spread_value"] for signal in signals]
                        
                        # Convert timestamps to matplotlib date numbers
                        date_numbers = [mdates.date2num(ts) for ts in timestamps]
                        
                        # Create offsets for this exchange pair
                        offsets = np.array([
                            [date_num, spread_val] 
                            for date_num, spread_val in zip(date_numbers, spread_values)
                        ])
                        
                        # Update the scatter plot for this exchange pair
                        self.signal_dots[(buy_exchange, sell_exchange)].set_offsets(offsets)
                        print(f"📊 Updated {buy_exchange}→{sell_exchange}: {len(signals)} signals")
                
                # Store signal data for hover functionality
                self.signal_dot_data = [
                    (signal["timestamp"], signal["spread_value"], signal["signal_data"]) 
                    for signal in recent_signals
                ]
                
                # Force a redraw
                self.fig.canvas.draw_idle()
                print(f"📊 Canvas redraw triggered")
            else:
                # Clear dots if no recent signals
                print("📊 No recent signals, clearing dots")
                for scatter in self.signal_dots.values():
                    scatter.set_offsets(np.array([]).reshape(0, 2))
                self.signal_dot_data = []
                
        except Exception as e:
            print(f"❌ Error updating signal dots: {e}")
            import traceback
            traceback.print_exc()

    def _update_analysis_display(self):
        """Update the analysis data display widget."""
        try:
            # Get analysis data
            analysis_data = get_analysis(self.symbol)
            
            # Format the analysis data for display using Pydantic model attributes
            analysis_text = f"Analysis Statistics ({analysis_data.symbol.upper()} {analysis_data.from_exchange.upper()}→{analysis_data.to_exchange.upper()} Spread):\n\n"
            analysis_text += f"Count: {analysis_data.count}\n"
            analysis_text += f"Mean: {analysis_data.mean:.6f}\n"
            analysis_text += f"Std: {analysis_data.std:.6f}\n"
            analysis_text += f"Min: {analysis_data.min:.6f}\n"
            analysis_text += f"Max: {analysis_data.max:.6f}\n"
            analysis_text += f"Last Spread: {analysis_data.last_spread:.6f}\n"
            
            # Update the analysis widget
            if 'analysis' in self.widgets:
                self.widgets['analysis'].set_text(analysis_text)
        except Exception as e:
            print(f"Error updating analysis display: {e}")

    def _update_signal_list(self):
        """Update the signal list widget."""
        try:
            if not self.signal_buffer:
                signal_text = "Recent Signals:\n\nNo signals received"
            else:
                # Get the most recent signals (last 10)
                recent_signals = self.signal_buffer[-10:]
                signal_text = f"Recent Signals ({len(self.signal_buffer)} total):\n\n"
                
                for i, signal in enumerate(reversed(recent_signals)):
                    timestamp = signal["timestamp"].strftime("%H:%M:%S")
                    signal_data = signal["signal_data"]
                    spread_val = signal["spread_value"]
                    
                    signal_text += f"{i+1}. {timestamp}\n"
                    signal_text += f"   {signal_data['buy_exchange'].upper()} → {signal_data['sell_exchange'].upper()}\n"
                    signal_text += f"   Spread: {spread_val:.6f}\n\n"
            
            # Update the signal widget
            if 'signals' in self.widgets:
                self.widgets['signals'].set_text(signal_text)
        except Exception as e:
            print(f"Error updating signal list: {e}")

    def _update_price_display(self):
        """Update the current prices widget."""
        try:
            latest_data = self._get_latest_data()
            
            if not latest_data:
                price_text = "Current Prices:\n\nNo data available"
            else:
                price_text = "Current Prices:\n\n"
                
                for exchange, data in latest_data.items():
                    if data.highest_bid and data.lowest_ask:
                        price_text += f"{exchange.upper()}:\n"
                        price_text += f"  Bid: {data.highest_bid:.6f}\n"
                        price_text += f"  Ask: {data.lowest_ask:.6f}\n"
                        price_text += f"  Spread: {data.lowest_ask - data.highest_bid:.6f}\n\n"
            
            # Update the price widget
            if 'prices' in self.widgets:
                self.widgets['prices'].set_text(price_text)
        except Exception as e:
            print(f"Error updating price display: {e}")

    def _data_update_loop(self):
        """Background thread for updating data."""
        while self.running:
            try:
                self._update_data_buffer()
                self._update_plots()
                time.sleep(self.update_interval_ms / 1000.0)
            except Exception as e:
                print(f"Error in data update loop: {e}")
                time.sleep(1)  # Wait a bit before retrying

    def _on_hover(self, event):
        """Handle mouse hover events for data inspection."""
        # Hide all annotations first
        self.annotations['main'].set_visible(False)
        self.annotations['spread'].set_visible(False)
        
        if event.xdata is None or event.ydata is None:
            self.fig.canvas.draw_idle()
            return

        try:
            hover_time = pd.to_datetime(event.xdata, unit='D', origin='unix')
            
            # Check if hovering over spread plot (for signal dots)
            if event.inaxes == self.axes[1]:
                # Check for signal dots
                min_distance = float('inf')
                closest_signal = None
                
                for timestamp, spread_val, signal_data in self.signal_dot_data:
                    time_distance = abs((timestamp - hover_time).total_seconds())
                    y_distance = abs(event.ydata - spread_val)
                    
                    # Check if mouse is close to the dot (within reasonable distance)
                    if time_distance < 30 and y_distance < 100:  # Within 30 seconds and 100 units
                        total_distance = (time_distance ** 2 + y_distance ** 2) ** 0.5
                        if total_distance < min_distance:
                            min_distance = total_distance
                            closest_signal = (timestamp, spread_val, signal_data)
                
                if closest_signal:
                    timestamp, spread_val, signal_data = closest_signal
                    text = (
                        f'Signal Time: {timestamp.strftime("%H:%M:%S")}\n'
                        f'Strategy: {signal_data.get("strategy", "N/A")}\n'
                        f'Action: {signal_data.get("action", "N/A")}\n'
                        f'Buy: {signal_data.get("buy_exchange", "N/A").upper()}\n'
                        f'Sell: {signal_data.get("sell_exchange", "N/A").upper()}\n'
                        f'Spread: {spread_val:.6f}'
                    )
                    
                    self.annotations['spread'].xy = (timestamp, spread_val)
                    self.annotations['spread'].set_text(text)
                    self.annotations['spread'].set_visible(True)
                    self.fig.canvas.draw_idle()
                    return
            
            # Check main plot for price data
            elif event.inaxes == self.axes[0]:
                # Find closest data point
                min_distance = float('inf')
                closest_data = None
                closest_exchange = None

                for exchange in self.exchanges:
                    if exchange in self.data_buffer and self.data_buffer[exchange]:
                        for timestamp, bid, ask in self.data_buffer[exchange]:
                            distance = abs((timestamp - hover_time).total_seconds())
                            if distance < min_distance:
                                min_distance = distance
                                closest_data = (timestamp, bid, ask)
                                closest_exchange = exchange

                if closest_data and min_distance < 60:  # Within 1 minute
                    timestamp, bid, ask = closest_data
                    text = (
                        f'Time: {timestamp.strftime("%H:%M:%S")}\n'
                        f'Exchange: {closest_exchange.upper()}\n'
                        f'Bid: {bid:.6f}\n'
                        f'Ask: {ask:.6f}\n'
                        f'Spread: {ask - bid:.6f}'
                    )

                    self.annotations['main'].xy = (timestamp, (bid + ask) / 2)
                    self.annotations['main'].set_text(text)
                    self.annotations['main'].set_visible(True)
                    self.fig.canvas.draw_idle()
                    
        except Exception:
            pass
    
    def start(self):
        """Start the real-time dashboard."""
        if self.running:
            print("Dashboard is already running!")
            return
        
        print(f"\n🚀 Starting Real-time Dashboard for {self.symbol.upper()}")
        print(f"📊 Monitoring exchanges: {', '.join(self.exchanges)}")
        print(f"⏱️  Update interval: {self.update_interval_ms}ms")
        print("=" * 60)
        
        # Setup plots
        self._setup_plots()
        
        # Start data update thread
        self.running = True
        self.update_thread = threading.Thread(target=self._data_update_loop, daemon=True)
        self.update_thread.start()
        
        # Start Redis listener thread
        self.redis_thread = threading.Thread(target=self._redis_listener, daemon=True)
        self.redis_thread.start()
        
        # Connect hover event
        self.fig.canvas.mpl_connect('motion_notify_event', self._on_hover)
        
        # Show the plot
        plt.show()
    
    def stop(self):
        """Stop the real-time dashboard."""
        if not self.running:
            return
        
        print("\n🛑 Stopping dashboard...")
        self.running = False
        
        if self.update_thread:
            self.update_thread.join(timeout=2)
            
        if self.redis_thread:
            self.redis_thread.join(timeout=2)
        
        if self.fig:
            plt.close(self.fig)
        
        print("✅ Dashboard stopped")
    
    def get_current_spreads(self) -> dict[str, float]:
        """Get current arbitrage spreads between exchanges."""
        spreads = {}
        latest_data = self._get_latest_data()
        
        if len(latest_data) >= 2:
            exchanges = list(latest_data.keys())
            for i in range(len(exchanges)):
                for j in range(i + 1, len(exchanges)):
                    ex1, ex2 = exchanges[i], exchanges[j]
                    data1, data2 = latest_data[ex1], latest_data[ex2]
                    
                    if (data1.highest_bid and data1.lowest_ask and 
                        data2.highest_bid and data2.lowest_ask):
                        
                        # Calculate both directions
                        spread_1_to_2 = data2.highest_bid - data1.lowest_ask
                        spread_2_to_1 = data1.highest_bid - data2.lowest_ask
                        
                        spreads[f'{ex1}_to_{ex2}'] = spread_1_to_2
                        spreads[f'{ex2}_to_{ex1}'] = spread_2_to_1
        
        return spreads
