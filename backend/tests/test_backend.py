import pytest

from backend.service import investigate


def test_unknown_payment():
    with pytest.raises(KeyError):
        investigate("nope")
