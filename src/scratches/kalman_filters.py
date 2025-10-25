import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from pykalman import KalmanFilter
from statsmodels.tsa.arima.model import ARIMA

# -------------------------------
# 1. Generate synthetic tick data
# -------------------------------

np.random.seed(42)
n_ticks = 1000
true_price = np.cumsum(np.random.normal(0, 0.02, n_ticks))  # latent efficient price
micro_noise = np.random.normal(0, 0.05, n_ticks)             # microstructure noise
observed_price = true_price + micro_noise                    # observed mid-price

# -------------------------------
# 2. Kalman Filter: Estimate latent price
# -------------------------------

kf = KalmanFilter(
    transition_matrices=[1],
    observation_matrices=[1],
    transition_covariance=[[0.001]],
    observation_covariance=[[0.01]],
    initial_state_mean=observed_price[0]
)

state_means, _ = kf.filter(observed_price)

# -------------------------------
# 3. ARIMA model on filtered signal
# -------------------------------

# compute 1-step returns from smoothed price
returns = np.diff(state_means.flatten())

# Fit ARIMA(1,0,1)
model = ARIMA(returns, order=(1, 0, 1))
fit = model.fit()

# Forecast next few ticks
forecast = fit.forecast(steps=10)

# -------------------------------
# 4. Visualization
# -------------------------------

plt.figure(figsize=(10,5))
plt.plot(observed_price, color='gray', alpha=0.5, label='Observed (noisy mid-price)')
plt.plot(true_price, 'g', label='True latent price')
plt.plot(state_means, 'r', label='Kalman Filter Estimate')
plt.title("Kalman Filter: Efficient Price Estimation in HFT Context")
plt.legend()
plt.show()

print("\nARIMA(1,0,1) coefficients:")
print(fit.params)
print("\nNext 10-tick return forecasts:")
print(forecast)
