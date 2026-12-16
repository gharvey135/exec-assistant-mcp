import pytest

from exec_assistant_mcp.factory import build_demo


@pytest.fixture
def demo():
    """(assistant, world, clock) over a fresh copy of the synthetic week."""
    return build_demo()


@pytest.fixture
def assistant(demo):
    return demo[0]


@pytest.fixture
def world(demo):
    return demo[1]


@pytest.fixture
def clock(demo):
    return demo[2]
