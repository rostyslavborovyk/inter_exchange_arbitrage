import pandas as pd

# Assuming your files are named 'exchange_a.csv' and 'exchange_b.csv'
df_a = pd.read_csv('../data_collection/bybit_xrp.csv')
df_b = pd.read_csv('../data_collection/htx_xrp.csv')

# Pre-processing step (must be applied to both)
for df in [df_a, df_b]:
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
    df.set_index('timestamp', inplace=True)

# Rename columns to distinguish between exchanges
df_a_renamed = df_a[['highest_bid', 'lowest_ask']].rename(columns={
    'highest_bid': 'bid_bybit',
    'lowest_ask': 'ask_bybit'
})

df_b_renamed = df_b[['highest_bid', 'lowest_ask']].rename(columns={
    'highest_bid': 'bid_htx',
    'lowest_ask': 'ask_htx'
})

# Merge the two DataFrames on the 'timestamp' index
df_combined = pd.merge(df_a_renamed, df_b_renamed, left_index=True, right_index=True, how='outer')

import matplotlib.pyplot as plt
import pandas as pd

# ----------------------------------------------------
# ⚠️ NECESSARY FIX: Handle NaN values to connect the line
# ----------------------------------------------------
# Assuming df_combined is already created.
# This fills gaps with the last valid price (Last Observation Carried Forward)
df_combined['bid_bybit'].fillna(method='ffill', inplace=True)
df_combined['ask_bybit'].fillna(method='ffill', inplace=True)
df_combined['bid_htx'].fillna(method='ffill', inplace=True)
df_combined['ask_htx'].fillna(method='ffill', inplace=True)
# ----------------------------------------------------

plt.figure(figsize=(15, 7))

# Plot Exchange A (using solid lines)
plt.plot(df_combined.index, df_combined['bid_bybit'], label='Highest Bid (Exchange Bybit)', color='blue', linestyle='-')
# Uncomment these lines once the data is clean:
plt.plot(df_combined.index, df_combined['ask_bybit'], label='Lowest Ask (Exchange Bybit)', color='blue', linestyle='--')

# Plot Exchange B (using dashed lines for distinction)
# Uncomment these lines once the data is clean:
plt.plot(df_combined.index, df_combined['bid_htx'], label='Highest Bid (Exchange HTX)', color='red', linestyle='-')
plt.plot(df_combined.index, df_combined['ask_htx'], label='Lowest Ask (Exchange HTX)', color='red', linestyle='--')

plt.title('XRP/USDT Bid/Ask Price Comparison Across Exchanges')
plt.xlabel('Timestamp')
plt.ylabel('Price (USDT)')
plt.legend()
plt.grid(True, alpha=0.5)
plt.tight_layout()
plt.show()
