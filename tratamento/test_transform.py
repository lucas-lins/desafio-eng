from datetime import date
from decimal import Decimal

import pytest

from tratamento import transform as tr


def test_dates():
    assert tr.parse_date("09/10/2025") == date(2025, 10, 9)
    assert tr.parse_end_date("SEM DATA FINAL CADASTRADA") is None
    assert tr.parse_end_date(" ") is None
    with pytest.raises(ValueError):
        tr.parse_date("31/02/2025")


def test_days():
    assert tr.parse_days("1 dia") == 1
    assert tr.parse_days("10 dias") == 10
    assert tr.parse_days(0) == 0
    with pytest.raises(ValueError):
        tr.parse_days("-3 dias")


def test_progress():
    assert tr.parse_progress("7%") == Decimal("7")
    assert tr.parse_progress("66,7") == Decimal("66.7")
    assert tr.parse_progress("0%") == 0
    assert tr.parse_progress("100%") == 100
    assert tr.parse_progress(None) is None


def test_invalid_progress():
    for value in ("-1%", "101%", "abc"):
        with pytest.raises(ValueError):
            tr.parse_progress(value)