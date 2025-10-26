#!/usr/bin/env python3
"""
Redis subscriber for arbitrage signals.
This script demonstrates how to listen to signals published by the convergence_divergence_btc strategy.
"""

import json
import redis
from arbitrage_mk3.core.config import settings


def main():
    """Subscribe to arbitrage signals and print them."""
    # Initialize Redis client
    redis_client = redis.Redis(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        db=settings.REDIS_DB,
        password=settings.REDIS_PASSWORD if settings.REDIS_PASSWORD else None,
        decode_responses=True
    )
    
    # Create pubsub object
    pubsub = redis_client.pubsub()
    
    # Subscribe to the signal channel
    pubsub.subscribe(settings.REDIS_SIGNAL_CHANNEL)
    
    print(f"Listening for signals on Redis channel: {settings.REDIS_SIGNAL_CHANNEL}")
    print("Press Ctrl+C to stop...")
    
    try:
        for message in pubsub.listen():
            if message['type'] == 'message':
                try:
                    signal_data = json.loads(message['data'])
                    print(f"\n📡 Received signal:")
                    print(f"   Timestamp: {signal_data['timestamp']}")
                    print(f"   Strategy: {signal_data['strategy']}")
                    print(f"   Action: {signal_data['action']}")
                    print(f"   Buy Exchange: {signal_data['buy_exchange']}")
                    print(f"   Sell Exchange: {signal_data['sell_exchange']}")
                    print(f"   Timeout: {signal_data['timeout_seconds']}s")
                    print("-" * 50)
                except json.JSONDecodeError as e:
                    print(f"Error parsing signal data: {e}")
                except KeyError as e:
                    print(f"Missing field in signal data: {e}")
    except KeyboardInterrupt:
        print("\n👋 Stopping subscriber...")
    finally:
        pubsub.close()
        redis_client.close()


if __name__ == '__main__':
    main()
