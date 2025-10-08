import pathlib

import pytest

from arbitrage_mk3 import PlaybookRepository

TESTS_DIR = pathlib.Path().resolve().parent


@pytest.fixture(scope="session", autouse=True)
def load_data():
    playbook_repo = PlaybookRepository()

    with open(TESTS_DIR / "fixtures" / "data" / "playbooks" / "xion.json") as f:
        playbook = playbook_repo._deserialize_playbook(f.read())
        playbook_repo.store(playbook)
        yield
        playbook_repo.delete(playbook.symbol)
