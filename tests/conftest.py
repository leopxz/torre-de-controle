import pytest

from torre import main


@pytest.fixture(autouse=True)
def clean_storage() -> None:
    main._automations.clear()
