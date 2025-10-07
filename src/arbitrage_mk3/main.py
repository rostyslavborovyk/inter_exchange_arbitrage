"""Main entry point for the arbitrage scanner."""
from arbitrage_mk3.scanner import Scanner


def main():
    """Run the arbitrage scanner."""
    scanner = Scanner(["XION"])
    scanner.run()


if __name__ == "__main__":
    main()
