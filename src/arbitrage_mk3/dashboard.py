"""Real-time dashboard for monitoring arbitrage opportunities and playbook data."""
import asyncio
import datetime
import threading
import time
from typing import Optional, Dict, List, Tuple
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.widgets import Cursor
import numpy as np

from arbitrage_mk3.models import Playbook, LatestOrderbookData
from arbitrage_mk3.playbook import PlaybookRepository
from arbitrage_mk3.timeseries_repository import TimeseriesRepository


class RealTimeDashboard:
    """Real-time dashboard for monitoring arbitrage opportunities."""
    
    def __init__(self, 
                 playbook_repo: PlaybookRepository,
                 timeseries_repo: TimeseriesRepository,
                 symbol: str,
                 exchanges: List[str],
                 update_interval_ms: int = 100,
                 max_data_points: int = 1000,
                 price_range: Tuple[float, float] = (100000, 120000),
                 time_window_minutes: int = 1):
        """
        Initialize the real-time dashboard.
        
        Args:
            playbook_repo: Repository for playbook data
            timeseries_repo: Repository for timeseries data
            symbol: Trading symbol to monitor (e.g., "BTC", "XRP")
            exchanges: List of exchange names to monitor
            update_interval_ms: Update interval in milliseconds (default: 100ms)
            max_data_points: Maximum number of data points to keep in memory
            price_range: Tuple of (min_price, max_price) for the main chart (default: 100k-120k)
            time_window_minutes: Time window in minutes to display (default: 1 minute)
        """
        self.playbook_repo = playbook_repo
        self.timeseries_repo = timeseries_repo
        self.symbol = symbol
        self.exchanges = exchanges
        self.update_interval_ms = update_interval_ms
        self.max_data_points = max_data_points
        self.price_range = price_range
        self.time_window_minutes = time_window_minutes
        
        # Data storage
        self.data_buffer: Dict[str, List[Tuple[datetime.datetime, float, float]]] = {}
        # Format: {exchange: [(timestamp, bid, ask), ...]}
        
        # Matplotlib setup
        self.fig = None
        self.axes = None
        self.lines = {}
        self.annotations = {}
        
        # Control flags
        self.running = False
        self.update_thread = None
        
        # Initialize data buffers
        for exchange in exchanges:
            self.data_buffer[exchange] = []
    
    def _get_latest_data(self) -> Dict[str, LatestOrderbookData]:
        """Get latest orderbook data from all exchanges."""
        latest_data = {}
        for exchange in self.exchanges:
            data = self.timeseries_repo.get_latest_orderbook_data(exchange, self.symbol)
            if data and data.highest_bid is not None and data.lowest_ask is not None:
                latest_data[exchange] = data
        return latest_data
    
    def _update_data_buffer(self):
        """Update the data buffer with latest data from timeseries."""
        latest_data = self._get_latest_data()
        current_time = datetime.datetime.now()
        cutoff_time = current_time - datetime.timedelta(minutes=self.time_window_minutes)
        
        for exchange, data in latest_data.items():
            if exchange in self.data_buffer:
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
    
    def _setup_plots(self):
        """Setup the matplotlib plots and axes."""
        # Create figure with subplots
        self.fig, self.axes = plt.subplots(3, 1, figsize=(15, 12), height_ratios=[2, 1, 1])
        ax_main, ax_spread, ax_pnl = self.axes
        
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
        
        # P&L plot
        ax_pnl.set_title('Live P&L Tracking')
        ax_pnl.set_xlabel('Time')
        ax_pnl.set_ylabel('P&L')
        ax_pnl.grid(True, alpha=0.5)
        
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
        ax_main.legend(bbox_to_anchor=(1.05, 1), loc='upper left')
        ax_spread.legend(bbox_to_anchor=(1.05, 1), loc='upper left')
        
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
        
        # Add cursor for interactive data inspection
        cursor = Cursor(ax_main, useblit=True, color='red', linewidth=1)
        
        plt.tight_layout()
    
    def _update_plots(self):
        """Update all plots with latest data."""
        if not self.data_buffer or not any(self.data_buffer.values()):
            return
        
        # Update main price plot
        ax_main = self.axes[0]
        for exchange in self.exchanges:
            if exchange in self.data_buffer and self.data_buffer[exchange]:
                data = self.data_buffer[exchange]
                timestamps = [point[0] for point in data]
                bids = [point[1] for point in data]
                asks = [point[2] for point in data]
                
                # Update bid line
                self.lines[f'{exchange}_bid'].set_data(timestamps, bids)
                # Update ask line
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
                        
                        self.lines[f'spread_{exchange1}_{exchange2}'].set_data(timestamps, spreads)
        
        # Auto-scale axes (except main plot which has fixed price range)
        for i, ax in enumerate(self.axes):
            if i == 0:  # Main price plot - keep fixed price range
                ax.set_ylim(self.price_range[0], self.price_range[1])
                # Set time window for x-axis
                if self.data_buffer and any(self.data_buffer.values()):
                    current_time = datetime.datetime.now()
                    start_time = current_time - datetime.timedelta(minutes=self.time_window_minutes)
                    ax.set_xlim(start_time, current_time)
            else:
                ax.relim()
                ax.autoscale_view()
        
        # Update the display
        self.fig.canvas.draw_idle()
    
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
        if event.inaxes != self.axes[0] or event.xdata is None:
            self.annotations['main'].set_visible(False)
            self.fig.canvas.draw_idle()
            return
        
        # Find the closest timestamp
        try:
            hover_time = pd.to_datetime(event.xdata, unit='D', origin='unix')
            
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
        
        if self.fig:
            plt.close(self.fig)
        
        print("✅ Dashboard stopped")
    
    def get_current_spreads(self) -> Dict[str, float]:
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


def create_dashboard(symbol: str, 
                    exchanges: List[str],
                    playbook_repo: PlaybookRepository,
                    timeseries_repo: TimeseriesRepository,
                    update_interval_ms: int = 100,
                    price_range: Tuple[float, float] = (100000, 120000),
                    time_window_minutes: int = 1) -> RealTimeDashboard:
    """
    Create a real-time dashboard for monitoring arbitrage opportunities.
    
    Args:
        symbol: Trading symbol to monitor
        exchanges: List of exchange names
        playbook_repo: Playbook repository
        timeseries_repo: Timeseries repository
        update_interval_ms: Update interval in milliseconds
        price_range: Tuple of (min_price, max_price) for the main chart
        time_window_minutes: Time window in minutes to display
        
    Returns:
        RealTimeDashboard instance
    """
    return RealTimeDashboard(
        playbook_repo=playbook_repo,
        timeseries_repo=timeseries_repo,
        symbol=symbol,
        exchanges=exchanges,
        update_interval_ms=update_interval_ms,
        price_range=price_range,
        time_window_minutes=time_window_minutes
    )


async def main():
    """Example usage of the real-time dashboard."""
    # This would typically be called from your main application
    # with proper dependency injection
    pass


if __name__ == '__main__':
    asyncio.run(main())
