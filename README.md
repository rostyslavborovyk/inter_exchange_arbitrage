# Inter-exchange arbitrage

A real-time cryptocurrency arbitrage trading system that monitors price differences across multiple exchanges (HTX, Bybit, Binance) to identify and execute profitable trading opportunities. 
This is a learning project with suboptimal implementation in most of the components. 

![Plot](img/plot.png)

## Overview

This system continuously scans orderbook data from multiple cryptocurrency exchanges to detect arbitrage opportunities where the same asset is priced differently across exchanges. 
It uses real-time WebSocket connections and REST API polling to collect market data, analyzes price spreads using statistical methods, and can automatically execute trades when profitable opportunities are identified.

## Features

- **Real-time Market Data Collection**: WebSocket and HTTP-based orderbook collectors for multiple exchanges
- **Arbitrage Opportunity Detection**: Automated scanning and analysis of price spreads across exchanges
- **Strategy Engine**: Configurable trading strategies with customizable thresholds for spread and volume
- **Real-time Dashboard**: Interactive monitoring interface with live price charts and opportunity visualization
- **Order Execution**: Automated trade execution based on identified arbitrage signals
