import time

from arbitrage_mk3.repository import PlaybookRepository


class Strategist:
    def __init__(self, repo: PlaybookRepository) -> None:
        self._interval = 5
        self._playbook_repo = repo

    def _run_iteration(self) -> None:
        """
        Scans the playbooks in the playbook repo.
        When it finds a playbook with order book data where the spreads between exchanges
        is more than the set amount, it updates a playbook with a strategy.
        Strategy should include the steps that should be performed to get profit.
        Strategy should contain stages that are performed consequently.
        Stage should contain actions that are performed in parallel.

        An example description of a strategy:

        Strategist detects that there is a spread that is significant between the exchanges.
        Strategist creates a strategy with stages and actions:
         1. Enter short and long positions.
         2. Wait until spread narrows down.
         3. Exit positions.
        """

    def run(self) -> None:
        while True:
            self._run_iteration()
            time.sleep(self._interval)
