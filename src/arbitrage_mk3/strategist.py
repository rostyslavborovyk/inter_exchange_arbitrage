"""Strategist for analyzing arbitrage opportunities."""
from arbitrage_mk3.config import settings
from arbitrage_mk3.models import (
    Action,
    ActionType,
    ArbitrageOpportunity,
    ArbitrageOpportunityDirection,
    ExecutionInstructions,
    OrderSide,
    Playbook,
    PlaybookStrategy,
    Stage,
)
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
        htx_best_bid = htx_ob.bids[0][0] if htx_ob.bids else 0
        htx_best_ask = htx_ob.asks[0][0] if htx_ob.asks else float("inf")
        htx_bid_volume = htx_ob.bids[0][1] if htx_ob.bids else 0
        htx_ask_volume = htx_ob.asks[0][1] if htx_ob.asks else 0

        bybit_best_bid = bybit_ob.bids[0][0] if bybit_ob.bids else 0
        bybit_best_ask = bybit_ob.asks[0][0] if bybit_ob.asks else float("inf")
        bybit_bid_volume = bybit_ob.bids[0][1] if bybit_ob.bids else 0
        bybit_ask_volume = bybit_ob.asks[0][1] if bybit_ob.asks else 0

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

        # Generate execution instructions if profitable
        execution_instructions = None
        if is_profitable and best_opportunity:
            execution_instructions = self._generate_execution_instructions(best_opportunity)

        return PlaybookStrategy(
            opportunity=best_opportunity,
            is_profitable=is_profitable,
            min_spread_threshold=self._min_spread_threshold,
            execution_instructions=execution_instructions,
        )

    def _generate_execution_instructions(
        self, opportunity: ArbitrageOpportunity
    ) -> ExecutionInstructions:
        """
        Generate execution instructions for a profitable opportunity.

        Args:
            opportunity: The arbitrage opportunity to execute

        Returns:
            ExecutionInstructions with three stages
        """
        # Determine which exchange to buy and sell on
        buy_exchange = opportunity.direction.from_exchange
        sell_exchange = opportunity.direction.to_exchange

        # Calculate amounts (use the minimum of buy/sell volumes)
        amount = min(opportunity.buy_volume, opportunity.sell_volume)

        # Stage 1: Enter positions (parallel execution)
        stage1_actions = [
            Action(
                action_type=ActionType.ENTER_LONG,
                exchange=buy_exchange,
                symbol=opportunity.symbol,
                side=OrderSide.BUY,
                amount=amount,
                price=opportunity.buy_price,
                description=f"Enter LONG position on {buy_exchange}: BUY {amount:.4f} {opportunity.symbol} @ ${opportunity.buy_price:.6f}",
            ),
            Action(
                action_type=ActionType.ENTER_SHORT,
                exchange=sell_exchange,
                symbol=opportunity.symbol,
                side=OrderSide.SELL,
                amount=amount,
                price=opportunity.sell_price,
                description=f"Enter SHORT position on {sell_exchange}: SELL {amount:.4f} {opportunity.symbol} @ ${opportunity.sell_price:.6f}",
            ),
        ]

        stage1 = Stage(
            stage_number=1,
            name="Enter Positions",
            actions=stage1_actions,
            description=f"Open LONG on {buy_exchange} and SHORT on {sell_exchange} simultaneously",
        )

        # Stage 2: Wait for spread to narrow
        target_spread = max(0.1, opportunity.spread_percent * 0.3)  # Wait until spread narrows to 30% of current
        stage2_actions = [
            Action(
                action_type=ActionType.WAIT_FOR_SPREAD,
                exchange="both",
                symbol=opportunity.symbol,
                target_spread_percent=target_spread,
                description=f"Monitor spread until it narrows to ≤{target_spread:.2f}% (currently {opportunity.spread_percent:.2f}%)",
            )
        ]

        stage2 = Stage(
            stage_number=2,
            name="Wait for Convergence",
            actions=stage2_actions,
            description=f"Wait until the spread narrows from {opportunity.spread_percent:.2f}% to ≤{target_spread:.2f}%",
        )

        # Stage 3: Exit positions (parallel execution)
        stage3_actions = [
            Action(
                action_type=ActionType.EXIT_LONG,
                exchange=buy_exchange,
                symbol=opportunity.symbol,
                side=OrderSide.SELL,
                amount=amount,
                description=f"Exit LONG position on {buy_exchange}: SELL {amount:.4f} {opportunity.symbol}",
            ),
            Action(
                action_type=ActionType.EXIT_SHORT,
                exchange=sell_exchange,
                symbol=opportunity.symbol,
                side=OrderSide.BUY,
                amount=amount,
                description=f"Exit SHORT position on {sell_exchange}: BUY {amount:.4f} {opportunity.symbol}",
            ),
        ]

        stage3 = Stage(
            stage_number=3,
            name="Exit Positions",
            actions=stage3_actions,
            description=f"Close both positions simultaneously to lock in profit",
        )

        # Calculate capital requirements and expected profit
        capital_required = (opportunity.buy_price * amount) + (opportunity.sell_price * amount)
        expected_profit = opportunity.max_profit_usdt

        # Determine risk level based on spread and volume
        if opportunity.spread_percent < 0.5:
            risk_level = "high"
        elif opportunity.spread_percent < 1.0:
            risk_level = "medium"
        else:
            risk_level = "low"

        notes = (
            f"Arbitrage opportunity: {opportunity.symbol}\n"
            f"Direction: {buy_exchange} → {sell_exchange}\n"
            f"Entry spread: {opportunity.spread_percent:.2f}%\n"
            f"Expected profit: ${expected_profit:.2f} USDT\n"
            f"Capital required: ${capital_required:.2f} USDT\n"
            f"ROI: {(expected_profit / capital_required * 100):.2f}%"
        )

        return ExecutionInstructions(
            stages=[stage1, stage2, stage3],
            total_capital_required=capital_required,
            expected_profit=expected_profit,
            risk_level=risk_level,
            notes=notes,
        )

    def _print_execution_instructions(self, instructions: ExecutionInstructions) -> None:
        """
        Print execution instructions in a formatted way.

        Args:
            instructions: ExecutionInstructions to display
        """
        print()
        print("📋 EXECUTION INSTRUCTIONS:")
        print("-" * 70)
        print(f"💰 Capital Required: ${instructions.total_capital_required:.2f} USDT")
        print(f"💵 Expected Profit: ${instructions.expected_profit:.2f} USDT")
        print(f"📊 ROI: {(instructions.expected_profit / instructions.total_capital_required * 100):.2f}%")
        print(f"⚠️  Risk Level: {instructions.risk_level.upper()}")
        print()

        for stage in instructions.stages:
            print(f"STAGE {stage.stage_number}: {stage.name}")
            print(f"  Description: {stage.description}")
            
            if len(stage.actions) > 1:
                print(f"  ⚡ Actions (execute in parallel):")
            else:
                print(f"  📌 Action:")
            
            for action in stage.actions:
                if action.action_type == ActionType.WAIT_FOR_SPREAD:
                    print(f"    • {action.description}")
                else:
                    print(f"    • {action.description}")
            print()

        if instructions.notes:
            print("📝 Notes:")
            for line in instructions.notes.split("\n"):
                if line.strip():
                    print(f"  {line}")
            print()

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
                    print("=" * 70)
                    print(f"Symbol: {opp.symbol}")
                    print(f"Direction: {opp.direction.from_exchange} → {opp.direction.to_exchange}")
                    print(f"Buy Price: ${opp.buy_price:.6f} on {opp.direction.from_exchange}")
                    print(f"Sell Price: ${opp.sell_price:.6f} on {opp.direction.to_exchange}")
                    print(f"Spread: {opp.spread_percent:.2f}%")
                    print(f"Max Profit: ${opp.max_profit_usdt:.2f} USDT")
                    print(f"Volume: {min(opp.buy_volume, opp.sell_volume):.4f} {opp.symbol}")

                    # Display execution instructions if available
                    if strategy.execution_instructions:
                        self._print_execution_instructions(strategy.execution_instructions)
                    
                    print("=" * 70)

        if not any(strategy.is_profitable for _, strategy in results):
            print("ℹ️  [Strategist] No profitable opportunities at this time.")

        return results

    def run_continuous(self) -> None:
        """
        Run strategy analysis continuously at specified intervals.

        Args:
            interval_seconds: Time between iterations in seconds
        """
        import time

        print(f"🔍 [Strategist] Started (interval: {settings.STRATEGIST_SCAN_INTERVAL}s)")
        print(f"   Min spread threshold: {self._min_spread_threshold}%")
        print(f"   Min volume: ${self._min_volume_usdt} USDT")

        try:
            while True:
                print(f"🔍 [Strategist] Analyzing playbooks...")
                self.run()
                time.sleep(settings.STRATEGIST_SCAN_INTERVAL)
        except KeyboardInterrupt:
            print("\n⏹️  [Strategist] Stopped")
