import pytest

from text2sql.db import connect_readonly
from text2sql.sample_data import build_database


@pytest.fixture(scope="session")
def db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("data") / "retail.db"
    build_database(path, n_sales=400, n_customers=60, n_stores=8, n_products=10, seed=1)
    return path


@pytest.fixture()
def conn(db_path):
    connection = connect_readonly(db_path)
    yield connection
    connection.close()


class FakeLLM:
    """Returns scripted replies, one per call, and records the prompts it saw."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def complete(self, system, user):
        self.prompts.append(user)
        return self.replies.pop(0)
