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

    df_combined['bid_binance'].fillna(method='ffill', inplace=True)
    df_combined['ask_binance'].fillna(method='ffill', inplace=True)
    df_combined['bid_htx'].fillna(method='ffill', inplace=True)
    df_combined['ask_htx'].fillna(method='ffill', inplace=True)

    return df_combined


def build_plot(df_combined, symbol):
    fig, (ax_main, ax_spread, ax_pnl) = plt.subplots(3, 1, figsize=(15, 14), height_ratios=[2, 1, 1])

    # Main price plot
    ax_main.plot(df_combined.index, df_combined['bid_binance'], label='Bid Bybit (USDC)', color='blue',
             linestyle='-')
    ax_main.plot(df_combined.index, df_combined['ask_binance'], label='Ask Bybit (USDC)', color='blue',
             linestyle='--')
    ax_main.plot(df_combined.index, df_combined['bid_htx'], label='Bid HTX (USDT)', color='red', linestyle='-')
    ax_main.plot(df_combined.index, df_combined['ask_htx'], label='Ask HTX (USDT)', color='red', linestyle='--')
    
    ax_main.set_title(f'{symbol.upper()} Price Comparison: Bybit (USDC) vs HTX (USDT)')
    ax_main.set_xlabel('Timestamp')
    ax_main.set_ylabel('Price')
    ax_main.legend()
    ax_main.grid(True, alpha=0.5)
    
    # Spread plot - show bidirectional arbitrage opportunities
    # Divergence (opening): Buy cheap, sell expensive
    # Direction 1: Buy on Bybit, Sell on HTX
    spread_divergence = df_combined['bid_htx'] - df_combined['ask_binance']
    # Convergence (closing): Reverse of divergence
    # Direction 2: Buy on HTX, Sell on Bybit
    spread_convergence = df_combined['bid_binance'] - df_combined['ask_htx']
    
    ax_spread.plot(df_combined.index, spread_divergence, 
                   label='Divergence: Buy Bybit → Sell HTX', 
                   color='red', alpha=0.7, linewidth=1.5)
    ax_spread.plot(df_combined.index, spread_convergence, 
                   label='Convergence: Buy HTX → Sell Bybit', 
                   color='green', alpha=0.7, linewidth=1.5)
    ax_spread.axhline(y=0, color='black', linestyle='--', alpha=0.5, linewidth=1)
    ax_spread.fill_between(df_combined.index, 0, spread_divergence, 
                           where=(spread_divergence > 0), alpha=0.2, color='red', interpolate=True)
    ax_spread.fill_between(df_combined.index, 0, spread_convergence, 
                           where=(spread_convergence > 0), alpha=0.2, color='green', interpolate=True)
    ax_spread.set_xlabel('Timestamp')
    ax_spread.set_ylabel('Arbitrage Spread')
    ax_spread.set_title('Arbitrage Opportunities (Positive = Profitable)')
    ax_spread.legend()
    ax_spread.grid(True, alpha=0.5)
    
    # P&L plot (will be updated dynamically)
    ax_pnl.set_xlabel('Timestamp')
    ax_pnl.set_ylabel('P&L')
    ax_pnl.set_title('Convergence Trade P&L (click to place Line 1, then Line 2)')
    ax_pnl.grid(True, alpha=0.5)
    
    # Create interactive vertical lines (initially None)
    vline1_main = None
    vline1_spread = None
    vline1_pnl = None
    vline2_main = None
    vline2_spread = None
    vline2_pnl = None
    
    # Annotation boxes for displaying values
    annotation_main = ax_main.annotate('', xy=(0, 0), xytext=(10, 10),
                                       textcoords='offset points',
                                       bbox=dict(boxstyle='round,pad=0.5', fc='yellow', alpha=0.8),
                                       fontsize=8)
    annotation_main.set_visible(False)
    
    annotation_pnl = ax_pnl.annotate('', xy=(0.02, 1.3), xycoords='axes fraction',
                                     xytext=(0, 0), textcoords='offset points',
                                     bbox=dict(boxstyle='round,pad=0.5', fc='lightgreen', alpha=1.0),
                                     fontsize=9, weight='bold',
                                     verticalalignment='top', horizontalalignment='left')
    annotation_pnl.set_visible(False)
    
    # State for tracking lines and trades
    class TradeState:
        line1_timestamp = None
        line1_idx = None
        line2_timestamp = None
        line2_idx = None
        active_line = 1  # Which line to place next (1 or 2)
        dragging = False
        dragging_line = None  # Which line is being dragged (1 or 2)
        hovering_line = None  # Which line is being hovered over (1 or 2)
        
        # Initial balances
        initial_usdt_htx = 100
        initial_xrp_htx = 100
        initial_usdc_bybit = 100
        initial_xrp_bybit = 100
    
    trade_state = TradeState()
    
    def calculate_pnl():
        """Calculate P&L from the convergence trade."""
        nonlocal vline1_main, vline1_spread, vline1_pnl
        nonlocal vline2_main, vline2_spread, vline2_pnl
        
        if trade_state.line1_idx is None or trade_state.line2_idx is None:
            return
        
        # Get prices at both timestamps
        row1 = df_combined.iloc[trade_state.line1_idx]
        row2 = df_combined.iloc[trade_state.line2_idx]
        
        # Starting balances
        usdt_htx = trade_state.initial_usdt_htx
        xrp_htx = trade_state.initial_xrp_htx
        usdc_bybit = trade_state.initial_usdc_bybit
        xrp_bybit = trade_state.initial_xrp_bybit
        
        # Trade 1: At maximum spread - sell XRP where it's more expensive
        trade_amount = 100  # Trade 100 XRP
        
        # Determine which exchange has higher price at line 1
        if row1['bid_htx'] > row1['bid_binance']:
            # HTX is more expensive - sell XRP on HTX, buy on Bybit
            # Sell on HTX
            usdt_htx += trade_amount * row1['bid_htx']
            xrp_htx -= trade_amount
            # Buy on Bybit
            usdc_bybit -= trade_amount * row1['ask_binance']
            xrp_bybit += trade_amount
            trade1_direction = "Sell HTX, Buy Bybit"
            trade1_htx_price = row1['bid_htx']
            trade1_htx_action = "SELL"
            trade1_bybit_price = row1['ask_binance']
            trade1_bybit_action = "BUY"
        else:
            # Bybit is more expensive - sell XRP on Bybit, buy on HTX
            # Sell on Bybit
            usdc_bybit += trade_amount * row1['bid_binance']
            xrp_bybit -= trade_amount
            # Buy on HTX
            usdt_htx -= trade_amount * row1['ask_htx']
            xrp_htx += trade_amount
            trade1_direction = "Sell Bybit, Buy HTX"
            trade1_htx_price = row1['ask_htx']
            trade1_htx_action = "BUY"
            trade1_bybit_price = row1['bid_binance']
            trade1_bybit_action = "SELL"
        
        # Trade 2: At minimum spread - reverse to return to initial XRP positions
        # Reverse the operation from Trade 1
        if row1['bid_htx'] > row1['bid_binance']:
            # Reverse: buy XRP on HTX, sell on Bybit
            # Buy on HTX
            usdt_htx -= trade_amount * row2['ask_htx']
            xrp_htx += trade_amount
            # Sell on Bybit
            usdc_bybit += trade_amount * row2['bid_binance']
            xrp_bybit -= trade_amount
            trade2_direction = "Buy HTX, Sell Bybit"
            trade2_htx_price = row2['ask_htx']
            trade2_htx_action = "BUY"
            trade2_bybit_price = row2['bid_binance']
            trade2_bybit_action = "SELL"
        else:
            # Reverse: buy XRP on Bybit, sell on HTX
            # Buy on Bybit
            usdc_bybit -= trade_amount * row2['ask_binance']
            xrp_bybit += trade_amount
            # Sell on HTX
            usdt_htx += trade_amount * row2['bid_htx']
            xrp_htx -= trade_amount
            trade2_direction = "Buy Bybit, Sell HTX"
            trade2_htx_price = row2['bid_htx']
            trade2_htx_action = "SELL"
            trade2_bybit_price = row2['ask_binance']
            trade2_bybit_action = "BUY"
        
        # Calculate P&L (assuming USDT ≈ USDC for P&L calculation)
        usdt_change = usdt_htx - trade_state.initial_usdt_htx
        usdc_change = usdc_bybit - trade_state.initial_usdc_bybit
        xrp_htx_change = xrp_htx - trade_state.initial_xrp_htx
        xrp_bybit_change = xrp_bybit - trade_state.initial_xrp_bybit
        
        total_pnl = usdt_change + usdc_change  # Approximate P&L
        
        # Calculate spreads for display
        spread1 = abs(trade1_htx_price - trade1_bybit_price)
        spread2 = abs(trade2_htx_price - trade2_bybit_price)
        
        # Update P&L annotation
        text_pnl = (
            f'CONVERGENCE TRADE P&L\n'
            f'\n'
            f'   Line 1 (Divergence) @ {trade_state.line1_timestamp.strftime("%H:%M:%S")}\n'
            f'   Action: {trade1_direction}\n'
            f'   HTX: {trade1_htx_action} @ {trade1_htx_price:.6f} USDT | Bybit: {trade1_bybit_action} @ {trade1_bybit_price:.6f} USDC\n'
            f'   Spread: {spread1:.6f}\n'
            f'\n'
            f'   Line 2 (Convergence) @ {trade_state.line2_timestamp.strftime("%H:%M:%S")}\n'
            f'   Action: {trade2_direction}\n'
            f'   HTX: {trade2_htx_action} @ {trade2_htx_price:.6f} USDT | Bybit: {trade2_bybit_action} @ {trade2_bybit_price:.6f} USDC\n'
            f'   Spread: {spread2:.6f}\n'
            f'\n'
            f'   FINAL BALANCES:\n'
            f'   HTX:   {usdt_htx:.2f} USDT ({usdt_change:+.4f}), {xrp_htx:.2f} XRP ({xrp_htx_change:+.2f})\n'
            f'   Bybit: {usdc_bybit:.2f} USDC ({usdc_change:+.4f}), {xrp_bybit:.2f} XRP ({xrp_bybit_change:+.2f})\n'
            f'\n'
            f'{"^" if total_pnl > 0 else "-"} NET P&L: {total_pnl:+.4f} USD (USDT+USDC combined)'
        )
        
        # Position in upper left corner of P&L plot (fixed position)
        annotation_pnl.set_text(text_pnl)
        
        # Update background color based on P&L
        if total_pnl > 0:
            annotation_pnl.get_bbox_patch().set_facecolor('lightgreen')
        else:
            annotation_pnl.get_bbox_patch().set_facecolor('lightcoral')
        
        annotation_pnl.set_visible(True)

        fig.canvas.draw_idle()
    
    def on_click(event):
        nonlocal vline1_main, vline1_spread, vline1_pnl
        nonlocal vline2_main, vline2_spread, vline2_pnl
        
        if event.inaxes not in [ax_main, ax_spread, ax_pnl]:
            return
        
        # Right-click cancels dragging
        if event.button == 3:  # Right mouse button
            if trade_state.dragging:
                trade_state.dragging = False
                trade_state.dragging_line = None
                print("❌ Drag cancelled")
                fig.canvas.draw_idle()
            return
        
        # Left-click only
        if event.button != 1:
            return
        
        # Check if clicking near existing lines to drag them
        if event.xdata is not None:
            x_date = pd.to_datetime(event.xdata, unit='D', origin='unix')
            
            # Calculate adaptive threshold based on visible x-axis range (2% of visible range)
            x_range = ax_main.get_xlim()
            x_range_days = x_range[1] - x_range[0]
            threshold_seconds = (x_range_days * 24 * 3600) * 0.02  # 2% of visible range
            threshold = pd.Timedelta(seconds=max(threshold_seconds, 10))  # At least 10 seconds
            
            # If currently dragging, ignore new clicks (will release to place)
            if trade_state.dragging:
                return
            
            # Check if near line 1 or line 2 to start dragging
            line1_dist = abs(x_date - trade_state.line1_timestamp) if trade_state.line1_timestamp else pd.Timedelta(days=999)
            line2_dist = abs(x_date - trade_state.line2_timestamp) if trade_state.line2_timestamp else pd.Timedelta(days=999)
            
            if line1_dist < threshold and line1_dist < line2_dist:
                trade_state.dragging = True
                trade_state.dragging_line = 1
                print(f"🔄 Dragging Line 1 (RED) - Release to place, Right-click to cancel")
                return
            elif line2_dist < threshold:
                trade_state.dragging = True
                trade_state.dragging_line = 2
                print(f"🔄 Dragging Line 2 (GREEN) - Release to place, Right-click to cancel")
                return
            
            # Not dragging - place new line
            try:
                time_diffs = abs(df_combined.index - x_date)
                idx = time_diffs.argmin()
                timestamp = df_combined.index[idx]
                
                if trade_state.active_line == 1:
                    # Place line 1 (red - divergence point)
                    trade_state.line1_timestamp = timestamp
                    trade_state.line1_idx = idx
                    
                    # Remove old lines if they exist
                    if vline1_main: vline1_main.remove()
                    if vline1_spread: vline1_spread.remove()
                    if vline1_pnl: vline1_pnl.remove()
                    
                    # Create new lines
                    vline1_main = ax_main.axvline(timestamp, color='red', linewidth=2, alpha=0.8, label='Line 1: Divergence')
                    vline1_spread = ax_spread.axvline(timestamp, color='red', linewidth=2, alpha=0.8)
                    vline1_pnl = ax_pnl.axvline(timestamp, color='red', linewidth=2, alpha=0.8)
                    
                    ax_main.legend()
                    trade_state.active_line = 2
                    print(f"✅ Line 1 placed at {timestamp.strftime('%H:%M:%S')} - Now click to place Line 2")
                    
                elif trade_state.active_line == 2:
                    # Place line 2 (green - convergence point)
                    trade_state.line2_timestamp = timestamp
                    trade_state.line2_idx = idx
                    
                    # Remove old lines if they exist
                    if vline2_main: vline2_main.remove()
                    if vline2_spread: vline2_spread.remove()
                    if vline2_pnl: vline2_pnl.remove()
                    
                    # Create new lines
                    vline2_main = ax_main.axvline(timestamp, color='green', linewidth=2, alpha=0.8, label='Line 2: Convergence')
                    vline2_spread = ax_spread.axvline(timestamp, color='green', linewidth=2, alpha=0.8)
                    vline2_pnl = ax_pnl.axvline(timestamp, color='green', linewidth=2, alpha=0.8)
                    
                    ax_main.legend()
                    trade_state.active_line = 1  # Reset for next round
                    print(f"✅ Line 2 placed at {timestamp.strftime('%H:%M:%S')} - Calculating P&L...")
                    
                    # Calculate P&L
                    calculate_pnl()
                
                fig.canvas.draw_idle()
                
            except Exception as e:
                print(f"Error placing line: {e}")
    
    def on_release(event):
        # Only handle left mouse button release
        if event.button == 1 and trade_state.dragging:
            trade_state.dragging = False
            dragged_line = trade_state.dragging_line
            trade_state.dragging_line = None
            print(f"✅ Line {dragged_line} placed")
            # Recalculate P&L if both lines are placed
            if trade_state.line1_idx is not None and trade_state.line2_idx is not None:
                calculate_pnl()
            fig.canvas.draw_idle()
    
    def on_motion(event):
        nonlocal vline1_main, vline1_spread, vline1_pnl
        nonlocal vline2_main, vline2_spread, vline2_pnl
        
        if event.inaxes not in [ax_main, ax_spread, ax_pnl]:
            # Reset hover state when outside axes
            if trade_state.hovering_line is not None:
                trade_state.hovering_line = None
                # Reset line widths
                if vline1_main:
                    vline1_main.set_linewidth(2)
                    vline1_spread.set_linewidth(2)
                    vline1_pnl.set_linewidth(2)
                if vline2_main:
                    vline2_main.set_linewidth(2)
                    vline2_spread.set_linewidth(2)
                    vline2_pnl.set_linewidth(2)
                fig.canvas.draw_idle()
            return
        
        if event.xdata is None:
            return
        
        # Handle dragging
        if trade_state.dragging:
            try:
                x_date = pd.to_datetime(event.xdata, unit='D', origin='unix')
                time_diffs = abs(df_combined.index - x_date)
                idx = time_diffs.argmin()
                timestamp = df_combined.index[idx]
                
                if trade_state.dragging_line == 1:
                    # Update line 1
                    trade_state.line1_timestamp = timestamp
                    trade_state.line1_idx = idx
                    
                    if vline1_main:
                        vline1_main.set_xdata([timestamp, timestamp])
                        vline1_spread.set_xdata([timestamp, timestamp])
                        vline1_pnl.set_xdata([timestamp, timestamp])
                    
                elif trade_state.dragging_line == 2:
                    # Update line 2
                    trade_state.line2_timestamp = timestamp
                    trade_state.line2_idx = idx
                    
                    if vline2_main:
                        vline2_main.set_xdata([timestamp, timestamp])
                        vline2_spread.set_xdata([timestamp, timestamp])
                        vline2_pnl.set_xdata([timestamp, timestamp])
                
                fig.canvas.draw_idle()
                
            except Exception as e:
                print(f"Error during drag: {e}")
        else:
            # Check if hovering over a line (for visual feedback)
            try:
                x_date = pd.to_datetime(event.xdata, unit='D', origin='unix')
                
                # Calculate threshold same as in on_click
                x_range = ax_main.get_xlim()
                x_range_days = x_range[1] - x_range[0]
                threshold_seconds = (x_range_days * 24 * 3600) * 0.02
                threshold = pd.Timedelta(seconds=max(threshold_seconds, 10))
                
                # Check distance to lines
                line1_dist = abs(x_date - trade_state.line1_timestamp) if trade_state.line1_timestamp else pd.Timedelta(days=999)
                line2_dist = abs(x_date - trade_state.line2_timestamp) if trade_state.line2_timestamp else pd.Timedelta(days=999)
                
                new_hovering = None
                if line1_dist < threshold and line1_dist < line2_dist:
                    new_hovering = 1
                elif line2_dist < threshold:
                    new_hovering = 2
                
                # Update line appearance if hover state changed
                if new_hovering != trade_state.hovering_line:
                    # Reset all lines to normal
                    if vline1_main:
                        vline1_main.set_linewidth(2)
                        vline1_spread.set_linewidth(2)
                        vline1_pnl.set_linewidth(2)
                    if vline2_main:
                        vline2_main.set_linewidth(2)
                        vline2_spread.set_linewidth(2)
                        vline2_pnl.set_linewidth(2)
                    
                    # Highlight hovered line
                    if new_hovering == 1 and vline1_main:
                        vline1_main.set_linewidth(3)
                        vline1_spread.set_linewidth(3)
                        vline1_pnl.set_linewidth(3)
                    elif new_hovering == 2 and vline2_main:
                        vline2_main.set_linewidth(3)
                        vline2_spread.set_linewidth(3)
                        vline2_pnl.set_linewidth(3)
                    
                    trade_state.hovering_line = new_hovering
                    fig.canvas.draw_idle()
                    
            except Exception as e:
                pass
    
    def update_hover(event):
        if event.xdata is None or event.inaxes not in [ax_main, ax_spread]:
            annotation_main.set_visible(False)
            fig.canvas.draw_idle()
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
            return
        
        # Get values at this timestamp
        row = df_combined.iloc[idx]
        bid_binance = row['bid_binance']
        ask_binance = row['ask_binance']
        bid_htx = row['bid_htx']
        ask_htx = row['ask_htx']
        
        # Calculate both arbitrage spreads
        spread_divergence = bid_htx - ask_binance  # Buy Bybit, Sell HTX
        spread_convergence = bid_binance - ask_htx  # Buy HTX, Sell Bybit
        
        # Update main plot annotation
        text_main = (
            f'Time: {timestamp.strftime("%H:%M:%S")}\n'
            f'Binance - Bid: {bid_binance:.6f} USDC, Ask: {ask_binance:.6f} USDC\n'
            f'HTX - Bid: {bid_htx:.6f} USDT, Ask: {ask_htx:.6f} USDT\n'
            f'Divergence (Buy Binance→Sell HTX): {spread_divergence:.6f} {"✅" if spread_divergence > 0 else ""}\n'
            f'Convergence (Buy HTX→Sell Binance): {spread_convergence:.6f} {"✅" if spread_convergence > 0 else ""}'
        )
        
        # Position annotation in main plot
        y_pos_main = (ax_main.get_ylim()[0] + ax_main.get_ylim()[1]) / 2
        annotation_main.xy = (timestamp, y_pos_main)
        annotation_main.set_text(text_main)
        annotation_main.set_visible(True)
        
        fig.canvas.draw_idle()
    
    # Connect events
    fig.canvas.mpl_connect('button_press_event', on_click)
    fig.canvas.mpl_connect('button_release_event', on_release)
    fig.canvas.mpl_connect('motion_notify_event', on_motion)
    
    # Add hover event for tooltip
    def on_hover(event):
        update_hover(event)
    
    fig.canvas.mpl_connect('motion_notify_event', on_hover)
    
    plt.tight_layout()
    print("\n" + "="*70)
    print("📊 CONVERGENCE TRADING STRATEGY ANALYZER")
    print("="*70)
    print("\n🎯 INITIAL STATE:")
    print(f"   HTX:   {trade_state.initial_usdt_htx} USDT + {trade_state.initial_xrp_htx} XRP")
    print(f"   Bybit: {trade_state.initial_usdc_bybit} USDC + {trade_state.initial_xrp_bybit} XRP")
    print("\n📝 INSTRUCTIONS:")
    print("   1. Click to place RED LINE (Line 1) at divergence point (max spread)")
    print("   2. Click to place GREEN LINE (Line 2) at convergence point (min spread)")
    print("   3. The system will calculate your P&L from the convergence trade")
    print("   4. To move a line: Click and hold near it, drag, then release")
    print("   5. Right-click while dragging to cancel the move")
    print("   6. Lines will highlight when you hover over them")
    print("\n💡 ARBITRAGE SPREADS:")
    print("   • RED (Divergence): Buy on Bybit → Sell on HTX (HTX bid - Bybit ask)")
    print("   • GREEN (Convergence): Buy on HTX → Sell on Bybit (Bybit bid - HTX ask)")
    print("   • Positive values = Profitable arbitrage opportunity")
    print("   • Shaded areas show when each direction is profitable")
    print("\n🎲 STRATEGY:")
    print("   • Line 1: Enter when spread is wide (sell expensive, buy cheap)")
    print("   • Line 2: Exit when spread narrows (reverse the trade)")
    print("   • Profit from the spread difference between entry and exit")
    print("\n" + "="*70 + "\n")
    plt.show()


def _get_last_slug() -> str:
    with open("data/slugs.txt") as f:
        slugs = f.readlines()
    return slugs[-1].strip()


def main():
    path = pathlib.Path("data")
    # slug = "2025-10-12T11:56:35"
    slug = _get_last_slug()
    df_paths = path.glob(f"**/{slug}*")

    paths = [path for path in df_paths]
    symbol = paths[0].name.split("_")[-2]

    dfs = [get_df(path) for path in paths]
    df = combine_dfs(dfs)
    build_plot(df, symbol)


if __name__ == '__main__':
    main()
