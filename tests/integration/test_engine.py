from arbitrage_mk3 import Engine, PlaybookRepository


def test_engine() -> None:
    playbook_repo = PlaybookRepository()
    engine = Engine(playbook_repo)

    playbook = playbook_repo.get("XION_TEST")
    engine.execute_playbook(playbook)
