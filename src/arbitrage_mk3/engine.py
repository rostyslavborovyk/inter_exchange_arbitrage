"""Execution engine for arbitrage strategies."""
import concurrent.futures
import datetime
import time
from typing import Any

from arbitrage_mk3.exchanges import CustomHTX, CustomBYBIT
from arbitrage_mk3.models import (
    Action,
    ActionType,
    ExecutionStatus,
    Playbook,
    Stage,
)
from arbitrage_mk3.repository import PlaybookRepository


class Engine:
    """Executes profitable arbitrage strategies in sandbox mode."""

    def __init__(
        self,
        playbook_repo: PlaybookRepository,
        sandbox_mode: bool = True,
        max_workers: int = 4,
    ):
        """
        Initialize the execution engine.

        Args:
            playbook_repo: Repository for storing and retrieving playbooks
            sandbox_mode: If True, use exchange sandbox/testnet APIs (default: True)
            max_workers: Maximum number of parallel action executors (default: 4)
        """
        self._playbook_repo = playbook_repo
        self._sandbox_mode = sandbox_mode
        self._max_workers = max_workers

        # Initialize sandbox exchange instances
        self._exchanges = self._initialize_exchanges()

    def _initialize_exchanges(self) -> dict[str, Any]:
        """
        Initialize exchange instances with sandbox mode enabled.

        Returns:
            Dictionary of exchange instances keyed by exchange name
        """
        exchanges = {}

        # # HTX Exchange (Sandbox)
        # htx = CustomHTX({
        #     'enableRateLimit': True,
        #     'options': {
        #         'defaultType': 'spot',
        #         'sandboxMode': self._sandbox_mode,
        #     }
        # })
        # htx.set_sandbox_mode(self._sandbox_mode)
        # exchanges['htx'] = htx

        # Bybit Exchange (Sandbox)
        bybit = CustomBYBIT({
            'enableRateLimit': True,
            'options': {
                'defaultType': 'spot',
                'sandboxMode': self._sandbox_mode,
            }
        })
        bybit.set_sandbox_mode(self._sandbox_mode)
        exchanges['bybit'] = bybit

        return exchanges

    def _try_lock_playbook(self, playbook: Playbook) -> bool:
        """
        Attempt to lock a playbook for execution.

        Args:
            playbook: Playbook to lock

        Returns:
            True if lock acquired, False if already locked
        """
        # Check current status
        current_playbook = self._playbook_repo.get(playbook.symbol)
        if not current_playbook:
            return False

        # Only lock if currently IDLE
        if current_playbook.execution_status != ExecutionStatus.IDLE:
            return False

        # Set to LOCKED
        current_playbook.execution_status = ExecutionStatus.LOCKED
        current_playbook.execution_started_at = datetime.datetime.now()
        current_playbook.execution_error = None
        self._playbook_repo.store(current_playbook)

        print(f"🔒 [Engine] Locked playbook: {playbook.symbol}")
        return True

    def _unlock_playbook(
        self,
        playbook: Playbook,
        status: ExecutionStatus,
        error: str | None = None,
    ) -> None:
        """
        Unlock a playbook after execution.

        Args:
            playbook: Playbook to unlock
            status: Final execution status
            error: Error message if failed
        """
        current_playbook = self._playbook_repo.get(playbook.symbol)
        if not current_playbook:
            return

        current_playbook.execution_status = status
        current_playbook.execution_completed_at = datetime.datetime.now()
        if error:
            current_playbook.execution_error = error

        self._playbook_repo.store(current_playbook)

        status_icon = "✅" if status == ExecutionStatus.COMPLETED else "❌"
        print(f"{status_icon} [Engine] Unlocked playbook: {playbook.symbol} (Status: {status.value})")

    def _update_stage_status(self, playbook: Playbook, stage_number: int) -> None:
        """
        Update playbook status to reflect current stage.

        Args:
            playbook: Playbook being executed
            stage_number: Current stage number (1, 2, or 3)
        """
        current_playbook = self._playbook_repo.get(playbook.symbol)
        if not current_playbook:
            return

        status_map = {
            1: ExecutionStatus.STAGE_1,
            2: ExecutionStatus.STAGE_2,
            3: ExecutionStatus.STAGE_3,
        }

        current_playbook.execution_status = status_map.get(stage_number, ExecutionStatus.LOCKED)
        self._playbook_repo.store(current_playbook)

    def _execute_action(self, action: Action) -> dict[str, Any]:
        """
        Execute a single action.

        Args:
            action: Action to execute

        Returns:
            Dictionary with execution result
        """
        result = {
            'action': action.description,
            'success': False,
            'error': None,
            'response': None,
        }

        try:
            if action.action_type == ActionType.WAIT_FOR_SPREAD:
                result.update(self._execute_wait_for_spread(action))
            elif action.action_type in [ActionType.ENTER_LONG, ActionType.EXIT_SHORT]:
                # Both require BUY orders
                result.update(self._execute_order(action, 'buy'))
            elif action.action_type in [ActionType.ENTER_SHORT, ActionType.EXIT_LONG]:
                # Both require SELL orders
                result.update(self._execute_order(action, 'sell'))
            else:
                result['error'] = f"Unknown action type: {action.action_type}"

        except Exception as e:
            result['error'] = str(e)
            print(f"❌ [Engine] Action failed: {action.description} - {e}")

        return result

    def _execute_order(self, action: Action, side: str) -> dict[str, Any]:
        """
        Execute a market order.

        Args:
            action: Action containing order details
            side: Order side ('buy' or 'sell')

        Returns:
            Dictionary with execution result
        """
        exchange = self._exchanges.get(action.exchange)
        if not exchange:
            return {
                'success': False,
                'error': f"Exchange not found: {action.exchange}"
            }

        # Create market order
        symbol = f"{action.symbol}/USDT" if action.exchange == "htx" else f"{action.symbol}/USDC"
        
        print(f"📝 [Engine] Sandbox {side.upper()}: {action.amount} {symbol} on {action.exchange}")
        
        # In sandbox mode, simulate the order
        if self._sandbox_mode:
            # Simulate order execution
            order = {
                'id': f"sandbox_{datetime.datetime.now().timestamp()}",
                'symbol': symbol,
                'type': 'market',
                'side': side,
                'amount': action.amount,
                'price': action.price,
                'status': 'closed',
                'filled': action.amount,
                'timestamp': datetime.datetime.now().timestamp(),
            }
            print(f"✅ [Engine] Sandbox order executed: {order['id']}")
        else:
            # Real order execution (use with caution!)
            order = exchange.create_market_order(symbol, side, action.amount)
            print(f"✅ [Engine] Real order executed: {order['id']}")

        return {
            'success': True,
            'response': order,
        }

    def _execute_wait_for_spread(self, action: Action) -> dict[str, Any]:
        """
        Execute wait for spread action (monitoring).

        Args:
            action: Wait action with target spread

        Returns:
            Dictionary with execution result
        """
        print(f"⏳ [Engine] Waiting for spread to narrow to {action.target_spread_percent}%...")
        
        # In sandbox mode, simulate waiting
        if self._sandbox_mode:
            # Simulate wait time (reduced for testing)
            wait_time = 5  # 5 seconds in sandbox
            print(f"⏳ [Engine] Sandbox mode: simulating {wait_time}s wait...")
            time.sleep(wait_time)
            print(f"✅ [Engine] Spread condition met (simulated)")
        else:
            # Real monitoring would check actual spreads
            # For now, we'll implement a simple timeout
            timeout = 300  # 5 minutes max wait
            start_time = time.time()
            
            while time.time() - start_time < timeout:
                # TODO: Actually check current spread from order books
                # For now, just simulate with timeout
                time.sleep(10)
                print(f"⏳ [Engine] Still waiting... ({int(time.time() - start_time)}s elapsed)")
                # Would break here if spread condition met
            
            print(f"✅ [Engine] Wait completed (timeout reached)")

        return {
            'success': True,
            'response': {'waited': True, 'sandbox': self._sandbox_mode},
        }

    def _execute_stage(self, stage: Stage, playbook: Playbook) -> list[dict[str, Any]]:
        """
        Execute a stage (all actions in parallel).

        Args:
            stage: Stage containing actions to execute
            playbook: Playbook being executed

        Returns:
            List of action execution results
        """
        print()
        print(f"🎬 [Engine] Executing STAGE {stage.stage_number}: {stage.name}")
        print(f"   Description: {stage.description}")
        
        # Update status
        self._update_stage_status(playbook, stage.stage_number)

        results = []

        if len(stage.actions) == 1:
            # Single action - execute directly
            print(f"   Executing action...")
            result = self._execute_action(stage.actions[0])
            results.append(result)
        else:
            # Multiple actions - execute in parallel
            print(f"   Executing {len(stage.actions)} actions in parallel...")
            with concurrent.futures.ThreadPoolExecutor(max_workers=self._max_workers) as executor:
                futures = {
                    executor.submit(self._execute_action, action): action
                    for action in stage.actions
                }

                for future in concurrent.futures.as_completed(futures):
                    action = futures[future]
                    try:
                        result = future.result()
                        results.append(result)
                    except Exception as e:
                        results.append({
                            'action': action.description,
                            'success': False,
                            'error': str(e),
                        })

        # Check if all actions succeeded
        all_success = all(r['success'] for r in results)
        failed_actions = [r for r in results if not r['success']]

        if all_success:
            print(f"✅ [Engine] Stage {stage.stage_number} completed successfully")
        else:
            print(f"❌ [Engine] Stage {stage.stage_number} had {len(failed_actions)} failed action(s)")
            for failed in failed_actions:
                print(f"   ❌ {failed['action']}: {failed['error']}")

        return results

    def execute_playbook(self, playbook: Playbook) -> bool:
        """
        Execute a single playbook's strategy.

        Args:
            playbook: Playbook with profitable strategy to execute

        Returns:
            True if execution succeeded, False otherwise
        """
        # Validate playbook has execution instructions
        if not playbook.strategy or not playbook.strategy.execution_instructions:
            print(f"⚠️  [Engine] Playbook {playbook.symbol} has no execution instructions")
            return False

        # Try to lock the playbook
        if not self._try_lock_playbook(playbook):
            print(f"⚠️  [Engine] Playbook {playbook.symbol} is already locked or unavailable")
            return False

        print()
        print("=" * 70)
        print(f"🚀 [Engine] Executing playbook: {playbook.symbol}")
        print(f"   Mode: {'SANDBOX' if self._sandbox_mode else 'LIVE'}")
        print(f"   Capital Required: ${playbook.strategy.execution_instructions.total_capital_required:.2f}")
        print(f"   Expected Profit: ${playbook.strategy.execution_instructions.expected_profit:.2f}")
        print("=" * 70)

        try:
            instructions = playbook.strategy.execution_instructions
            all_results = []

            # Execute stages sequentially
            for stage in instructions.stages:
                stage_results = self._execute_stage(stage, playbook)
                all_results.extend(stage_results)

                # Check if stage failed
                if not all(r['success'] for r in stage_results):
                    error_msg = f"Stage {stage.stage_number} failed"
                    self._unlock_playbook(playbook, ExecutionStatus.FAILED, error_msg)
                    print()
                    print("=" * 70)
                    print(f"❌ [Engine] Execution FAILED for {playbook.symbol}")
                    print("=" * 70)
                    return False

            # All stages completed successfully
            self._unlock_playbook(playbook, ExecutionStatus.COMPLETED)
            print()
            print("=" * 70)
            print(f"✅ [Engine] Execution COMPLETED for {playbook.symbol}")
            print(f"   Total stages: {len(instructions.stages)}")
            print(f"   Total actions: {len(all_results)}")
            print("=" * 70)
            return True

        except Exception as e:
            error_msg = f"Execution error: {str(e)}"
            self._unlock_playbook(playbook, ExecutionStatus.FAILED, error_msg)
            print()
            print("=" * 70)
            print(f"❌ [Engine] Execution FAILED for {playbook.symbol}: {e}")
            print("=" * 70)
            return False

    def run(self) -> None:
        """
        Main execution loop: find and execute profitable playbooks.
        """
        print()
        print("🔍 [Engine] Scanning for profitable playbooks...")

        symbols = self._playbook_repo.get_all_symbols()
        executed_count = 0

        for symbol in symbols:
            playbook = self._playbook_repo.get(symbol)

            if not playbook:
                continue

            # Check if playbook is profitable and ready to execute
            if (
                playbook.strategy
                and playbook.strategy.is_profitable
                and playbook.strategy.execution_instructions
                and playbook.execution_status == ExecutionStatus.IDLE
            ):
                print(f"✨ [Engine] Found profitable playbook: {symbol}")
                success = self.execute_playbook(playbook)
                if success:
                    executed_count += 1

        if executed_count == 0:
            print("ℹ️  [Engine] No executable playbooks found")
        else:
            print(f"✅ [Engine] Executed {executed_count} playbook(s)")

    def run_continuous(self, interval_seconds: int = 30) -> None:
        """
        Run engine continuously, checking for executable playbooks.

        Args:
            interval_seconds: Time between execution checks (default: 30)
        """
        print(f"🚀 [Engine] Started continuous execution (interval: {interval_seconds}s)")
        print(f"   Mode: {'SANDBOX' if self._sandbox_mode else 'LIVE'}")

        try:
            while True:
                self.run()
                time.sleep(interval_seconds)
        except KeyboardInterrupt:
            print("\n⏹️  [Engine] Stopped")
