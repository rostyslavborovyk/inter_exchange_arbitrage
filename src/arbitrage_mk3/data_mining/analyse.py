import pathlib

import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.widgets import Cursor


def get_df(path: pathlib.Path) -> pd.DataFrame:
    df = pd.read_csv(path)

    exchange_name = str(path).split("/")[-2]

    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
    df.set_index('timestamp', inplace=True)

    df_renamed = df[['highest_bid', 'lowest_ask']].rename(columns={
        'highest_bid': f'bid_{exchange_name}',
        'lowest_ask': f'ask_{exchange_name}'
    })

    return df_renamed


def combine_dfs(dfs: list[pd.DataFrame]) -> pd.DataFrame:
    df_combined = pd.merge(*dfs, left_index=True, right_index=True, how='outer')

    # Remove duplicate index entries by keeping the last occurrence
    df_combined = df_combined[~df_combined.index.duplicated(keep='last')]
    
    # Sort by index to ensure chronological order
    df_combined.sort_index(inplace=True)

    df_combined['bid_bybit'].fillna(method='ffill', inplace=True)
    df_combined['ask_bybit'].fillna(method='ffill', inplace=True)
    df_combined['bid_htx'].fillna(method='ffill', inplace=True)
    df_combined['ask_htx'].fillna(method='ffill', inplace=True)

    return df_combined


def build_plot(df_combined):
    fig, (ax_main, ax_spread) = plt.subplots(2, 1, figsize=(15, 10), height_ratios=[2, 1])
    
    # Main price plot
    ax_main.plot(df_combined.index, df_combined['bid_bybit'], label='Highest Bid (Bybit)', color='blue',
             linestyle='-')
    ax_main.plot(df_combined.index, df_combined['ask_bybit'], label='Lowest Ask (Bybit)', color='blue',
             linestyle='--')
    ax_main.plot(df_combined.index, df_combined['bid_htx'], label='Highest Bid (HTX)', color='red', linestyle='-')
    ax_main.plot(df_combined.index, df_combined['ask_htx'], label='Lowest Ask (HTX)', color='red', linestyle='--')
    
    ax_main.set_title('XRP/USDT Bid/Ask Price Comparison Across Exchanges')
    ax_main.set_xlabel('Timestamp')
    ax_main.set_ylabel('Price (USDT)')
    ax_main.legend()
    ax_main.grid(True, alpha=0.5)
    
    # Spread plot (arbitrage opportunities)
    # Buy on Bybit, Sell on HTX: bid_htx - ask_bybit
    spread_bybit_to_htx = df_combined['bid_htx'] - df_combined['ask_bybit']
    # Buy on HTX, Sell on Bybit: bid_bybit - ask_htx
    spread_htx_to_bybit = df_combined['bid_bybit'] - df_combined['ask_htx']
    
    ax_spread.plot(df_combined.index, spread_bybit_to_htx, label='Spread: Buy Bybit → Sell HTX', color='green', alpha=0.7)
    ax_spread.plot(df_combined.index, spread_htx_to_bybit, label='Spread: Buy HTX → Sell Bybit', color='orange', alpha=0.7)
    ax_spread.axhline(y=0, color='black', linestyle='--', alpha=0.5)
    ax_spread.set_xlabel('Timestamp')
    ax_spread.set_ylabel('Spread (USDT)')
    ax_spread.set_title('Arbitrage Spread Over Time')
    ax_spread.legend()
    ax_spread.grid(True, alpha=0.5)
    
    # Create interactive vertical line
    vline_main = ax_main.axvline(df_combined.index[len(df_combined)//2], color='purple', linewidth=2, alpha=0.7)
    vline_spread = ax_spread.axvline(df_combined.index[len(df_combined)//2], color='purple', linewidth=2, alpha=0.7)
    
    # Annotation boxes for displaying values
    annotation_main = ax_main.annotate('', xy=(0, 0), xytext=(10, 10),
                                       textcoords='offset points',
                                       bbox=dict(boxstyle='round,pad=0.5', fc='yellow', alpha=0.8),
                                       fontsize=9)
    annotation_main.set_visible(False)
    
    annotation_spread = ax_spread.annotate('', xy=(0, 0), xytext=(10, 10),
                                           textcoords='offset points',
                                           bbox=dict(boxstyle='round,pad=0.5', fc='yellow', alpha=0.8),
                                           fontsize=9)
    annotation_spread.set_visible(False)
    
    # State for tracking drag
    class DragState:
        dragging = False
    
    drag_state = DragState()
    
    def on_click(event):
        if event.inaxes in [ax_main, ax_spread]:
            drag_state.dragging = True
            update_vline(event)
    
    def on_release(event):
        drag_state.dragging = False
    
    def on_motion(event):
        if drag_state.dragging and event.inaxes in [ax_main, ax_spread]:
            update_vline(event)
    
    def update_vline(event):
        if event.xdata is None:
            return
        
        # Find nearest timestamp using a more robust method
        try:
            x_date = pd.to_datetime(event.xdata, unit='D', origin='unix')
            
            # Find the nearest timestamp by calculating time differences
            time_diffs = abs(df_combined.index - x_date)
            idx = time_diffs.argmin()
            
            if idx < 0 or idx >= len(df_combined):
                return
            
            timestamp = df_combined.index[idx]
        except Exception as e:
            print(f"Error finding nearest timestamp: {e}")
            return
        
        # Update vertical lines
        vline_main.set_xdata([timestamp, timestamp])
        vline_spread.set_xdata([timestamp, timestamp])
        
        # Get values at this timestamp
        row = df_combined.iloc[idx]
        bid_bybit = row['bid_bybit']
        ask_bybit = row['ask_bybit']
        bid_htx = row['bid_htx']
        ask_htx = row['ask_htx']
        
        spread_bybit_to_htx_val = bid_htx - ask_bybit
        spread_htx_to_bybit_val = bid_bybit - ask_htx
        spread_bybit_to_htx_pct = (spread_bybit_to_htx_val / ask_bybit) * 100 if ask_bybit > 0 else 0
        spread_htx_to_bybit_pct = (spread_htx_to_bybit_val / ask_htx) * 100 if ask_htx > 0 else 0
        
        # Update main plot annotation
        text_main = (
            f'Time: {timestamp.strftime("%H:%M:%S")}\n'
            f'Bybit - Bid: {bid_bybit:.6f}, Ask: {ask_bybit:.6f}\n'
            f'HTX - Bid: {bid_htx:.6f}, Ask: {ask_htx:.6f}'
        )
        
        # Position annotation in main plot
        y_pos_main = (ax_main.get_ylim()[0] + ax_main.get_ylim()[1]) / 2
        annotation_main.xy = (timestamp, y_pos_main)
        annotation_main.set_text(text_main)
        annotation_main.set_visible(True)
        
        # Update spread plot annotation
        profit_indicator_1 = '✅ PROFITABLE' if spread_bybit_to_htx_val > 0 else '❌ No arbitrage'
        profit_indicator_2 = '✅ PROFITABLE' if spread_htx_to_bybit_val > 0 else '❌ No arbitrage'
        
        text_spread = (
            f'Buy Bybit → Sell HTX:\n'
            f'  Spread: {spread_bybit_to_htx_val:.6f} USDT ({spread_bybit_to_htx_pct:.3f}%)\n'
            f'  {profit_indicator_1}\n'
            f'\n'
            f'Buy HTX → Sell Bybit:\n'
            f'  Spread: {spread_htx_to_bybit_val:.6f} USDT ({spread_htx_to_bybit_pct:.3f}%)\n'
            f'  {profit_indicator_2}'
        )
        
        y_pos_spread = (ax_spread.get_ylim()[0] + ax_spread.get_ylim()[1]) / 2
        annotation_spread.xy = (timestamp, y_pos_spread)
        annotation_spread.set_text(text_spread)
        annotation_spread.set_visible(True)
        
        fig.canvas.draw_idle()
    
    # Connect events
    fig.canvas.mpl_connect('button_press_event', on_click)
    fig.canvas.mpl_connect('button_release_event', on_release)
    fig.canvas.mpl_connect('motion_notify_event', on_motion)
    
    # Initialize with middle position
    class FakeEvent:
        def __init__(self, xdata, inaxes):
            self.xdata = xdata
            self.inaxes = inaxes
    
    middle_date = df_combined.index[len(df_combined)//2]
    middle_xdata = (middle_date - pd.Timestamp("1970-01-01")) / pd.Timedelta('1D')
    update_vline(FakeEvent(middle_xdata, ax_main))
    
    plt.tight_layout()
    print("\n📊 Interactive Plot Controls:")
    print("   - Click and drag the purple line to move it")
    print("   - The yellow boxes show prices and spreads at that point in time")
    print("   - Positive spread = profitable arbitrage opportunity\n")
    plt.show()


def main():
    path = pathlib.Path("data")
    slug = "2025-10-12T12:00:37"
    df_paths = path.glob(f"**/{slug}*")

    dfs = [get_df(path) for path in df_paths]
    df = combine_dfs(dfs)
    build_plot(df)


if __name__ == '__main__':
    main()
