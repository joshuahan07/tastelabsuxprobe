import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

FIXTURE_SITE = Path(__file__).resolve().parent / "fixtures" / "site"


@pytest.fixture(scope="session")
def browser():
    """One headless Chromium for the whole test session (each test serves its own origin)."""
    from agent.browser import Browser

    with Browser() as b:
        yield b


@pytest.fixture
def fixture_site():
    return FIXTURE_SITE


@pytest.fixture
def served(fixture_site):
    from agent.browser import serve_directory

    with serve_directory(fixture_site) as base_url:
        yield base_url
