"""Main entry point for the arbitrage scanner."""
from arbitrage_mk3.repository import PlaybookRepository
from arbitrage_mk3.scanner import Scanner
from arbitrage_mk3.strategist import Strategist


def main():
    """Run the arbitrage scanner."""
    playbook_repo = PlaybookRepository()

    scanner = Scanner(["XION"], playbook_repo)
    strategist = Strategist(playbook_repo)

    scanner.run()
    strategist._run_iteration()


if __name__ == "__main__":
    main()
