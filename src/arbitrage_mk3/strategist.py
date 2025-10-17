"""Strategist for analyzing arbitrage opportunities."""
import asyncio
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
from arbitrage_mk3.playbook import PlaybookRepository
from arbitrage_mk3.timeseries_repository import TimeseriesRepository


class Strategist:
    """Analyzes playbooks to identify and evaluate arbitrage opportunities."""

    def __init__(
        self,
        playbook_repo: PlaybookRepository,
        timeseries_repo: TimeseriesRepository,
        exchanges: list,
    ):
        """
        Initialize the strategist.

        Args:
            playbook_repo: Repository for fetching playbooks
        """
        self._playbook_repo = playbook_repo
        self._timeseries_repo = timeseries_repo
        # Capture exchange ids for scanning latest data
        try:
            self._exchange_ids = [ex.id for ex in exchanges]
        except Exception:
            self._exchange_ids = []
        self._min_spread_threshold = settings.STRATEGIST_MIN_SPREAD_THRESHOLD
        self._min_volume_usdt = settings.STRATEGIST_MIN_VOLUME_USDT

    async def _fetch_latest_for_symbol(self, symbol: str) -> dict[str, dict]:
        """Fetch latest per-exchange data concurrently for a symbol using RedisTimeSeries."""
        tasks = [
            asyncio.to_thread(self._timeseries_repo.get_latest_orderbook_data, exchange_name, symbol)
            for exchange_name in self._exchange_ids
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        exchange_to_data: dict[str, dict] = {}
        for exchange_name, latest in zip(self._exchange_ids, results):
            if isinstance(latest, Exception) or latest is None:
                continue
            if latest.highest_bid is None or latest.lowest_ask is None:
                continue
            exchange_to_data[exchange_name] = {
                "best_bid": float(latest.highest_bid) if latest.highest_bid is not None else 0.0,
                "best_ask": float(latest.lowest_ask) if latest.lowest_ask is not None else float("inf"),
                "bid_volume": float(latest.bid_size) if latest.bid_size is not None else 0.0,
                "ask_volume": float(latest.ask_size) if latest.ask_size is not None else 0.0,
            }
        return exchange_to_data

    async def _analyze_playbook(self, playbook: Playbook) -> PlaybookStrategy:
        """
        Analyze a playbook for arbitrage opportunities across all exchange pairs.

        Args:
            playbook: The playbook to analyze

        Returns:
            AnalyzedPlaybookStrategy with opportunity details
        """
        opportunities = []
        
        # Fetch latest data for this symbol across configured exchanges concurrently
        exchange_to_data = await self._fetch_latest_for_symbol(playbook.symbol)
        
        # Compare every pair of exchanges
        valid_exchanges = list(exchange_to_data.keys())
        for i, exchange1_name in enumerate(valid_exchanges):
            for exchange2_name in valid_exchanges[i+1:]:
                ex1 = exchange_to_data[exchange1_name]
                ex2 = exchange_to_data[exchange2_name]

                # Get best bid (highest buy price) and ask (lowest sell price) from each exchange
                ex1_best_bid = ex1["best_bid"]
                ex1_best_ask = ex1["best_ask"]
                ex1_bid_volume = ex1["bid_volume"]
                ex1_ask_volume = ex1["ask_volume"]

                ex2_best_bid = ex2["best_bid"]
                ex2_best_ask = ex2["best_ask"]
                ex2_bid_volume = ex2["bid_volume"]
                ex2_ask_volume = ex2["ask_volume"]

                print("Exchange latest data")
                print(ex1)
                print(ex2)

                # Opportunity 1: Buy on exchange1, sell on exchange2
                if ex1_best_ask < ex2_best_bid:
                    spread_percent = ((ex2_best_bid - ex1_best_ask) / ex1_best_ask) * 100
                    volume = min(ex1_ask_volume, ex2_bid_volume)
                    profit_usdt = (ex2_best_bid - ex1_best_ask) * volume

                    opportunities.append(
                        ArbitrageOpportunity(
                            symbol=playbook.symbol,
                            direction=ArbitrageOpportunityDirection(
                                from_exchange=exchange1_name,
                                to_exchange=exchange2_name,
                            ),
                            buy_price=ex1_best_ask,
                            sell_price=ex2_best_bid,
                            spread_percent=spread_percent,
                            buy_volume=ex1_ask_volume,
                            sell_volume=ex2_bid_volume,
                            max_profit_usdt=profit_usdt,
                        )
                    )

                # Opportunity 2: Buy on exchange2, sell on exchange1
                if ex2_best_ask < ex1_best_bid:
                    spread_percent = ((ex1_best_bid - ex2_best_ask) / ex2_best_ask) * 100
                    volume = min(ex2_ask_volume, ex1_bid_volume)
                    profit_usdt = (ex1_best_bid - ex2_best_ask) * volume

                    opportunities.append(
                        ArbitrageOpportunity(
                            symbol=playbook.symbol,
                            direction=ArbitrageOpportunityDirection(
                                from_exchange=exchange2_name,
                                to_exchange=exchange1_name,
                            ),
                            buy_price=ex2_best_ask,
                            sell_price=ex1_best_bid,
                            spread_percent=spread_percent,
                            buy_volume=ex2_ask_volume,
                            sell_volume=ex1_bid_volume,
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
        target_spread = max(0.1, opportunity.spread_percent * settings.STRATEGIST_TARGET_SPREAD_INITIAL_PERCENTAGE)  # Wait until spread narrows to 30% of current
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

    async def run(self) -> list[tuple[str, PlaybookStrategy]]:
        """
        Run one iteration of strategy analysis on all stored playbooks using latest TS data.

        Returns:
            List of tuples containing (symbol, strategy) for each analyzed playbook
        """
        symbols = await asyncio.to_thread(self._playbook_repo.get_all_symbols)
        results = []

        for symbol in symbols:
            # Fetch the playbook (do not enrich here; we read TS directly)
            playbook = await asyncio.to_thread(self._playbook_repo.get, symbol, False)
            if playbook:
                strategy = await self._analyze_playbook(playbook)

                # Update the playbook with the new strategy
                playbook.strategy = strategy
                await asyncio.to_thread(self._playbook_repo.store, playbook)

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

    async def run_continuous(self) -> None:
        """
        Run strategy analysis continuously at 1-second intervals and print results.
        """
        print(f"🔍 [Strategist] Started (interval: 1s)")
        print(f"   Min spread threshold: {self._min_spread_threshold}%")
        print(f"   Min volume: ${self._min_volume_usdt} USDT")

        try:
            while True:
                print(f"🔍 [Strategist] Analyzing playbooks...")
                await self.run()
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            print("\n⏹️  [Strategist] Stopped")
