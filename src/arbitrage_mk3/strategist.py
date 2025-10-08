"""Strategist for analyzing arbitrage opportunities."""
from arbitrage_mk3.models import Playbook, PlaybookStrategy, ArbitrageOpportunity, ArbitrageOpportunityDirection
from arbitrage_mk3.repository import PlaybookRepository


class Strategist:
    """Analyzes playbooks to identify and evaluate arbitrage opportunities."""

    def __init__(
        self,
        playbook_repo: PlaybookRepository,
        min_spread_threshold: float = 0.0,
        min_volume_usdt: float = 10.0,
    ):
        """
        Initialize the strategist.

        Args:
            playbook_repo: Repository for fetching playbooks
            min_spread_threshold: Minimum spread percentage to consider (default 0.5%)
            min_volume_usdt: Minimum volume in USDT to consider (default 100 USDT)
        """
        self._playbook_repo = playbook_repo
        self._min_spread_threshold = min_spread_threshold
        self._min_volume_usdt = min_volume_usdt

    def _analyze_playbook(self, playbook: Playbook) -> PlaybookStrategy:
        """
        Analyze a playbook for arbitrage opportunities.

        Args:
            playbook: The playbook to analyze

        Returns:
            AnalyzedPlaybookStrategy with opportunity details
        """
        htx_ob = playbook.data.htx
        bybit_ob = playbook.data.bybit

        # Get best bid (highest buy price) and ask (lowest sell price) from each exchange
        htx_best_bid = htx_ob["bids"][0][0] if htx_ob["bids"] else 0
        htx_best_ask = htx_ob["asks"][0][0] if htx_ob["asks"] else float("inf")
        htx_bid_volume = htx_ob["bids"][0][1] if htx_ob["bids"] else 0
        htx_ask_volume = htx_ob["asks"][0][1] if htx_ob["asks"] else 0

        bybit_best_bid = bybit_ob["bids"][0][0] if bybit_ob["bids"] else 0
        bybit_best_ask = bybit_ob["asks"][0][0] if bybit_ob["asks"] else float("inf")
        bybit_bid_volume = bybit_ob["bids"][0][1] if bybit_ob["bids"] else 0
        bybit_ask_volume = bybit_ob["asks"][0][1] if bybit_ob["asks"] else 0

        opportunities = []

        # Opportunity 1: Buy on HTX, sell on Bybit
        if htx_best_ask < bybit_best_bid:
            spread_percent = ((bybit_best_bid - htx_best_ask) / htx_best_ask) * 100
            volume = min(htx_ask_volume, bybit_bid_volume)
            profit_usdt = (bybit_best_bid - htx_best_ask) * volume

            opportunities.append(
                ArbitrageOpportunity(
                    symbol=playbook.symbol,
                    direction=ArbitrageOpportunityDirection(
                        from_exchange="htx",
                        to_exchange="bybit",
                    ),
                    buy_price=htx_best_ask,
                    sell_price=bybit_best_bid,
                    spread_percent=spread_percent,
                    buy_volume=htx_ask_volume,
                    sell_volume=bybit_bid_volume,
                    max_profit_usdt=profit_usdt,
                )
            )

        # Opportunity 2: Buy on Bybit, sell on HTX
        if bybit_best_ask < htx_best_bid:
            spread_percent = ((htx_best_bid - bybit_best_ask) / bybit_best_ask) * 100
            volume = min(bybit_ask_volume, htx_bid_volume)
            profit_usdt = (htx_best_bid - bybit_best_ask) * volume

            opportunities.append(
                ArbitrageOpportunity(
                    symbol=playbook.symbol,
                    direction=ArbitrageOpportunityDirection(
                        from_exchange="bybit",
                        to_exchange="htx",
                    ),
                    buy_price=bybit_best_ask,
                    sell_price=htx_best_bid,
                    spread_percent=spread_percent,
                    buy_volume=bybit_ask_volume,
                    sell_volume=htx_bid_volume,
                    max_profit_usdt=profit_usdt,
                )
            )

        # Find the best opportunity
        best_opportunity = None
        is_profitable = False

        if opportunities:
            # Sort by spread percentage and max profit
            opportunities.sort(key=lambda x: (x.spread_percent, x.max_profit_usdt), reverse=True)
            best_opportunity = opportunities[0]

            # Check if it meets our profitability criteria
            is_profitable = (
                best_opportunity.spread_percent >= self._min_spread_threshold
                and best_opportunity.max_profit_usdt >= self._min_volume_usdt
            )

        return PlaybookStrategy(
            opportunity=best_opportunity,
            is_profitable=is_profitable,
            min_spread_threshold=self._min_spread_threshold,
        )

    def run(self) -> list[tuple[str, PlaybookStrategy]]:
        """
        Run one iteration of strategy analysis on all stored playbooks.

        Returns:
            List of tuples containing (symbol, strategy) for each analyzed playbook
        """
        symbols = self._playbook_repo.get_all_symbols()
        results = []

        for symbol in symbols:
            playbook = self._playbook_repo.get(symbol)
            if playbook:
                strategy = self._analyze_playbook(playbook)

                # Update the playbook with the new strategy
                playbook.strategy = strategy
                self._playbook_repo.store(playbook)

                results.append((symbol, strategy))

                # Log the opportunity if profitable
                if strategy.is_profitable and strategy.opportunity:
                    opp = strategy.opportunity
                    print()
                    print("=" * 70)
                    print("🎯 [Strategist] PROFITABLE OPPORTUNITY FOUND!")
                    print(opp)

        if not any(strategy.is_profitable for _, strategy in results):
            print("ℹ️  [Strategist] No profitable opportunities at this time.")

        return results

    def run_continuous(self, interval_seconds: int = 5) -> None:
        """
        Run strategy analysis continuously at specified intervals.

        Args:
            interval_seconds: Time between iterations in seconds
        """
        import time

        print(f"🔍 [Strategist] Started (interval: {interval_seconds}s)")
        print(f"   Min spread threshold: {self._min_spread_threshold}%")
        print(f"   Min volume: ${self._min_volume_usdt} USDT")

        try:
            while True:
                print(f"🔍 [Strategist] Analyzing playbooks...")
                self.run()
                time.sleep(interval_seconds)
        except KeyboardInterrupt:
            print("\n⏹️  [Strategist] Stopped")
